"""Recover and process opted-in observations from the selected native spool."""

from __future__ import annotations

import logging
from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass
from threading import Event, Thread
from typing import TYPE_CHECKING

from memorii.core.harness_state.consumer import (
    ConsumerDeliveryError,
    NativeProcessingAuthorization,
    NativeProcessingOutcome,
)
from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.managed_ingress import spooled_host_commands
from memorii.core.harness_state.native_memory_authority import (
    NativeMemoryAuthority,
    NativeMemoryAuthorityError,
    NativeMemoryGrant,
)
from memorii.core.harness_state.native_memory_submission import submit_native_observation_fact
from memorii.core.harness_state.native_processing_authority import NativeProcessingAuthority, NativeProcessingGrant
from memorii.core.harness_state.native_processing_prospect import read_native_processing_prospect
from memorii.core.harness_state.native_source_release import native_source_release_coordinates
from memorii.core.harness_state.native_sources import resolve_enrolled_runtime_source
from memorii.core.memory_plane.file_lock import locked_file
from memorii.core.persistence.key_owner import NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE
from memorii.core.persistence.runtime_api import RuntimeCommandError, operation_origin_namespace
from memorii.core.persistence.runtime_contracts import canonical_runtime_digest
from memorii.core.persistence.runtime_repository import RuntimeStateError, RuntimeStateRepository
from memorii.core.provider.native_committed_writer import NativeStructuredWriteError
from memorii.core.provider.runtime_source_authority import RuntimeSourceAuthorityError
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import native_bootstrap_package_digest
from memorii.core.semantic_ingestion.native_project_assertions import (
    NATIVE_PROJECT_ASSERTION_PARSER,
    propose_native_project_assertion,
)
from memorii.core.storage_administration.operator import OperatorError, require_owner_capability
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService

if TYPE_CHECKING:
    from collections.abc import Iterator

    from memorii.core.harness_state.consumer import ManagedRuntimeSpool, ManagedSpoolEntry, ManagedSpoolItem
    from memorii.core.harness_state.write_authority import ResolvedHostCommandAuthority
    from memorii.core.memory_evolution.ingestion_contracts import OperationFenceBinding
    from memorii.core.memory_plane.models import CanonicalMemoryRecord
    from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
    from memorii.core.persistence.runtime_contracts import OperationOrigin
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
    from memorii.core.storage_administration.operator import OwnerCapability

logger = logging.getLogger(__name__)
_PAGE_SIZE = 16


def _authorization_digest(binding: str, proof: OperationOrigin) -> str:
    return canonical_runtime_digest(("native-derived-processing", binding, proof.proof_digest()))


@dataclass(frozen=True)
class NativeProcessingBinding:
    digest: str
    grant: NativeMemoryGrant | NativeProcessingGrant


def require_native_processing_signature(
    administration: StorageAdministrationService, proof: OperationOrigin, authorization: NativeProcessingAuthorization,
) -> None:
    if not administration._signing.verify(
        administration._signer_key_id, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE,
        _authorization_digest(authorization.binding, proof), authorization.signature,
    ):
        raise NativeMemoryAuthorityError("denied: native processing signature is invalid")


def authorize_native_processing(
    administration: StorageAdministrationService,
    command: ResolvedHostCommandAuthority,
    task_id: str,
    state: InstallationControlState,
    publication: RuntimePublicationState,
    proof: OperationOrigin,
    *,
    source: CanonicalMemoryRecord,
    fence: OperationFenceBinding,
    live_recovery: LiveRecoveryAuthority | None = None,
) -> NativeProcessingAuthorization | None:
    """Sign the exact admitted command only for retained, still-current eligibility."""
    origin = proof.coordinate
    if (
        (origin.installation_id, origin.repository_id, origin.generation_id, origin.principal, origin.client_namespace)
        != (
            publication.installation_id, publication.repository_id, publication.data_generation_id,
            command.principal, command.client_namespace,
        )
        or not origin.operation_id.startswith("native-source:")
        or origin.operation_id != fence.operation_id
        or not administration.verify_operation_origin(proof)
    ):
        raise NativeMemoryAuthorityError("denied: native processing origin differs from its command grant")
    prospect = read_native_processing_prospect(administration, source, fence=fence)
    if prospect is None:
        return None
    binding = native_processing_binding(
        administration, command, task_id, state, publication, live_recovery=live_recovery,
    )
    if binding is None or binding.digest != prospect.binding:
        return None
    signature = administration._signing.sign(
        administration._signer_key_id, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE,
        _authorization_digest(binding.digest, proof),
    )
    return NativeProcessingAuthorization(binding=binding.digest, signature=signature)


def native_processing_binding(
    administration: StorageAdministrationService,
    command: ResolvedHostCommandAuthority,
    task_id: str,
    state: InstallationControlState,
    publication: RuntimePublicationState,
    *,
    live_recovery: LiveRecoveryAuthority | None = None,
    verify_provider_grants: bool = True,
) -> NativeProcessingBinding | None:
    """Resolve current processing separately from the owner-attested capture profile."""
    profile = command.native_capture_profile
    if profile is None or profile.local_producer is None or command.native_source is None:
        return None
    try:
        if live_recovery is None:
            administration.require_unregistered_recovery()
            credential = IssuedCredential(principal=command.principal, credential_id=command.client_namespace)
            processing = NativeMemoryAuthority(administration).resolve_in_fence(
                credential, task_id, command.native_source, state, publication, permission="process",
            )
        else:
            authority = NativeProcessingAuthority(administration, live_recovery=live_recovery)
            resolve = authority.resolve_in_fence if verify_provider_grants else authority.resolve_sealed_scope
            processing = resolve(command, task_id, state, publication)
    except NativeMemoryAuthorityError:
        return None
    deployment = processing.deployment
    if profile.local_producer.catalog_digest != deployment.catalog_digest:
        return None
    digest = canonical_runtime_digest((
        NATIVE_PROJECT_ASSERTION_PARSER, deployment.deployment_id, processing.grant_id,
        command.grant_id, command.grant_epoch, profile.model_dump(mode="json"),
    ))
    return NativeProcessingBinding(digest, processing)


class NativeProcessingWorker:
    """Single owner across processes, with bounded pages and no source logging."""

    def __init__(
        self, administration: StorageAdministrationService, *, capability: OwnerCapability,
        spool: ManagedRuntimeSpool, publication: RuntimePublicationState,
        live_recovery: LiveRecoveryAuthority | None = None,
    ) -> None:
        require_owner_capability(administration, capability)
        if live_recovery is not None and live_recovery.administration is not administration:
            raise NativeMemoryAuthorityError("denied: native processing custody belongs to another installation owner")
        self._administration = administration
        self._spool = spool
        self._capability = capability
        self._live_recovery = live_recovery
        self._generation = (publication.installation_id, publication.repository_id, publication.data_generation_id)
        self._control = administration.installation_root / "control"

    def process_page(self, after_sequence: int = 0, *, stop: Event | None = None) -> int:
        """Advance at most one page. Transient failures remain on the due index."""
        with locked_file(self._control / "native-processing.lock", exclusive=True, private=True, blocking=False):
            page = self._spool.pending_native_processing(
                after_sequence=after_sequence, limit=_PAGE_SIZE, generation=self._generation,
            )
            for item, authorization in page:
                if stop is not None and stop.is_set():
                    return 0
                with nullcontext() if self._live_recovery is None else self._live_recovery.lease(blocking=False):
                    self._process_one(item, authorization)
            return page[-1][0].sequence if len(page) == _PAGE_SIZE else 0

    def _process_one(self, item: ManagedSpoolItem, authorization: NativeProcessingAuthorization) -> None:
        try:
            outcome = self._process(item.entry, authorization)
        except (NativeMemoryAuthorityError, RuntimeSourceAuthorityError):
            logger.info("native_processing_held")
            outcome = "held"
        except (NativeStructuredWriteError, RuntimeCommandError, StorageAdministrationError, RuntimeStateError):
            logger.warning("native_processing_retry_pending")
            return
        if outcome is not None:
            self._spool.finish_native_processing(item, authorization=authorization, outcome=outcome)

    def _process(self, entry: ManagedSpoolEntry, authorization: NativeProcessingAuthorization) -> NativeProcessingOutcome | None:
        administration = self._administration
        proof = entry.operation_origin
        origin = proof.coordinate
        command = entry.delivery.command
        task_id = command.task_id
        if task_id is None:
            raise NativeMemoryAuthorityError("denied: native processing task is missing")
        require_native_processing_signature(administration, proof, authorization)
        credential = IssuedCredential(principal=origin.principal, credential_id=origin.client_namespace)

        def require_binding(state: InstallationControlState, publication: RuntimePublicationState) -> NativeProcessingBinding:
            require_owner_capability(administration, self._capability)
            current = NativeMemoryAuthority(administration)._resolve_command(credential, task_id, state, publication)
            binding = native_processing_binding(
                administration, current, task_id, state, publication, live_recovery=self._live_recovery,
            )
            if binding is None or binding.digest != authorization.binding:
                raise NativeMemoryAuthorityError("denied: native processing binding changed")
            return binding

        if entry.state == "pending":
            # A stopped capture can leave a signed spool row on either side
            # of the command commit. Dispatch reuses its exact signed receipt.
            lock = self._control / "runtime-write-grants" / f"capture-{canonical_runtime_digest(task_id)}.lock"
            with locked_file(lock, exclusive=True):
                with administration.verified_operation_context() as (state, publication):
                    require_binding(state, publication)
                receipt = spooled_host_commands(administration, proof, require_native_enrollment=True).dispatch(
                    command, operation_origin=proof,
                )
                self._spool.mark_committed(entry, receipt=receipt)
            entry = entry.model_copy(update={"state": "committed"})

        repository = RuntimeStateRepository(administration.partition())
        package_digest = native_bootstrap_package_digest()
        with administration.verified_operation_context() as (state, publication):
            deployment = require_binding(state, publication).grant.deployment
            if deployment.package_digest != package_digest:
                raise NativeMemoryAuthorityError("denied: installed native producer package changed")
            _, fence, _ = native_source_release_coordinates(administration, entry, state, publication)
            revoked = RefreshingRevokedIdentityView(self._control)
            if revoked.is_revoked_task(task_id) or revoked.is_revoked_source(fence.source_id) or revoked.is_revoked_record(fence.source_id):
                raise NativeMemoryAuthorityError("denied: native processing source is suppressed")
            with repository.partition.transaction(write=False) as connection:
                receipt = repository.get_command_receipt_in(connection, operation_origin_namespace(origin), origin.operation_id)
                if (
                    receipt is None or receipt.status != "committed" or receipt.operation_origin != origin
                    or receipt.origin_proof_digest != proof.proof_digest()
                    or receipt.source_admission is None
                ):
                    raise NativeMemoryAuthorityError("denied: signed native processing receipt is unavailable")
                current_source = resolve_enrolled_runtime_source(
                    administration, connection, repository, command, origin, publication,
                )
                if receipt.source_admission != current_source:
                    raise NativeMemoryAuthorityError("denied: native processing source differs from its receipt")
            source = administration.memory_plane_store().get_record(fence.source_id)
            if source is None:
                raise NativeMemoryAuthorityError("denied: native processing source is unavailable")

        # No spool, task or publication fence is held while running the rule.
        produced = propose_native_project_assertion(source.text)
        if produced is None:
            return "abstained"
        proposal, evidence_quote = produced
        commit = submit_native_observation_fact(
            administration, capability=self._capability, entry=entry, proposal=proposal,
            evidence_quote=evidence_quote, automatic_authorization=authorization, live_recovery=self._live_recovery,
        )
        match commit.response.status:
            case "committed":
                return "committed"
            case "abstained" | "rejected":
                return "abstained"
            case "denied" | "authorization_revoked_before_commit":
                return "held"
            case "unavailable":
                return None


@contextmanager
def run_native_processing(
    administration: StorageAdministrationService, *, capability: OwnerCapability,
    spool: ManagedRuntimeSpool, publication: RuntimePublicationState,
    live_recovery: LiveRecoveryAuthority | None = None,
) -> Iterator[None]:
    """Supervise processing for the selected native listener and custody seal."""
    stop = Event()
    generation = (publication.installation_id, publication.repository_id, publication.data_generation_id)

    def process() -> None:
        try:
            with ExitStack() as lifetime:
                worker = None
                cursor = 0
                while not stop.is_set():
                    try:
                        if worker is None and spool.pending_native_processing(
                            after_sequence=0, generation=generation, limit=1,
                        ):
                            worker_administration = administration
                            if live_recovery is None:
                                worker_administration = lifetime.enter_context(StorageAdministrationService(
                                    administration.installation_root, signer_key_id=administration._signer_key_id,
                                    use_registered_writers=True,
                                ))
                            worker = NativeProcessingWorker(
                                worker_administration, capability=capability, spool=spool, publication=publication,
                                live_recovery=live_recovery,
                            )
                        if worker is not None:
                            cursor = worker.process_page(cursor, stop=stop)
                    except BlockingIOError:
                        cursor = 0
                    except (OSError, ConsumerDeliveryError, StorageAdministrationError):
                        logger.warning("native_processing_page_unavailable")
                        cursor = 0
                    stop.wait(1.0)
        except (OSError, OperatorError, StorageAdministrationError):
            logger.error("native_processing_worker_unavailable")

    thread = Thread(target=process, name="memorii-native-processing")
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()

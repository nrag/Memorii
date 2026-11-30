"""Process one owner-approved typed proposal against its signed native source."""

from __future__ import annotations

from contextlib import nullcontext
from typing import TYPE_CHECKING

from memorii.core.harness_state.consumer import ManagedSpoolEntry
from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.native_memory_authority import (
    NativeMemoryAuthority,
    NativeMemoryAuthorityError,
    NativeMemoryGrant,
)
from memorii.core.harness_state.native_processing_authority import NativeProcessingGrant
from memorii.core.harness_state.native_source_release import native_source_release_coordinates
from memorii.core.harness_state.native_sources import native_source_ingress, resolve_enrolled_runtime_source
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedIngressContext, OperationFenceBinding
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.runtime_api import RuntimeCommandError
from memorii.core.persistence.runtime_repository import RuntimeStateRepository
from memorii.core.provider.runtime_source_authority import RuntimeSourceAuthorityError
from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService

if TYPE_CHECKING:
    from memorii.core.harness_state.consumer import NativeProcessingAuthorization
    from memorii.core.provider.native_committed_writer import NativeStructuredCommit
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority


def activate_native_memory_processing(
    administration: StorageAdministrationService, *, capability: OwnerCapability, grant: NativeMemoryGrant,
) -> None:
    """Install a processing grant's writer before it can capture promotable sources."""
    from memorii.core.provider.native_committed_writer import initialize_native_structured_writer

    require_owner_capability(administration, capability)
    deployment = grant.deployment
    credential = IssuedCredential(principal=deployment.principal, credential_id=grant.credential_id)
    authority = NativeMemoryAuthority(administration)
    tasks = RuntimeStateRepository(administration.partition())

    def resolve_ingress(
        state: InstallationControlState, publication: RuntimePublicationState,
    ) -> AuthenticatedIngressContext:
        require_owner_capability(administration, capability)
        current = authority.resolve_processing_in_fence(credential, deployment.task_id, state, publication)
        if current != grant:
            raise NativeMemoryAuthorityError("denied: native writer processing authority changed")
        command = authority._resolve_command(credential, deployment.task_id, state, publication)
        return native_source_ingress(command, deployment.task_id)

    def require_task() -> None:
        task = tasks.get_task(deployment.task_id)
        if task is None or task.principal != deployment.principal or task.lifecycle != "active":
            raise NativeMemoryAuthorityError("denied: native writer task is unavailable")

    with administration.verified_operation_context() as verified:
        ingress = resolve_ingress(*verified)
        require_task()

    def is_current() -> bool:
        try:
            return resolve_ingress(*administration.current_publication_in_fence()) == ingress
        except (NativeMemoryAuthorityError, StorageAdministrationError):
            return False

    def validate_write() -> None:
        if not is_current():
            raise NativeMemoryAuthorityError("denied: native writer processing authority changed")
        require_task()

    initialize_native_structured_writer(
        administration=administration, deployment=deployment, ingress=ingress,
        authority_is_current=is_current, validate_write_authority=validate_write,
    )


def submit_native_observation_fact(
    administration: StorageAdministrationService,
    *,
    capability: OwnerCapability,
    entry: ManagedSpoolEntry,
    proposal: ProviderSemanticProposal,
    evidence_quote: str,
    automatic_authorization: NativeProcessingAuthorization | None = None,
    live_recovery: LiveRecoveryAuthority | None = None,
) -> NativeStructuredCommit:
    from memorii.core.harness_state.native_processing import (
        native_processing_binding,
        require_native_processing_signature,
    )
    from memorii.core.provider.native_committed_writer import submit_native_structured_fact

    require_owner_capability(administration, capability)
    origin = entry.operation_origin.coordinate
    command = entry.delivery.command
    if command.task_id is None or entry.state != "committed":
        raise NativeMemoryAuthorityError("denied: signed committed native observation is required")
    if live_recovery is not None and automatic_authorization is None:
        raise NativeMemoryAuthorityError("denied: registered native processing requires signed automatic admission")
    if automatic_authorization is not None:
        require_native_processing_signature(administration, entry.operation_origin, automatic_authorization)
    spool = open_managed_spool(administration)
    if spool.find(origin) != entry:
        raise NativeMemoryAuthorityError("denied: native observation is absent from the selected spool")
    credential = IssuedCredential(principal=origin.principal, credential_id=origin.client_namespace)
    authority = NativeMemoryAuthority(administration, live_recovery=live_recovery)
    repository = RuntimeStateRepository(administration.partition())

    def resolve_scope(
        state: InstallationControlState, publication: RuntimePublicationState,
        *, verify_provider_grants: bool = True,
    ) -> tuple[NativeMemoryGrant | NativeProcessingGrant, AuthenticatedIngressContext, OperationFenceBinding]:
        require_owner_capability(administration, capability)
        try:
            if automatic_authorization is None:
                grant = authority.resolve_processing_in_fence(credential, origin_task, state, publication)
            else:
                command_grant = authority._resolve_command(credential, origin_task, state, publication)
                binding = native_processing_binding(
                    administration, command_grant, origin_task, state, publication, live_recovery=live_recovery,
                    verify_provider_grants=verify_provider_grants,
                )
                if binding is None or binding.digest != automatic_authorization.binding:
                    raise NativeMemoryAuthorityError("denied: native producer binding changed")
                grant = binding.grant
            ingress, fence, _ = native_source_release_coordinates(administration, entry, state, publication)
            return grant, ingress, fence
        except (RuntimeSourceAuthorityError, RuntimeCommandError) as exc:
            raise NativeMemoryAuthorityError("denied: signed native observation authority is unavailable") from exc

    def validate_source(fence: OperationFenceBinding, publication: RuntimePublicationState) -> None:
        try:
            with repository.partition.transaction(write=False) as connection:
                task = repository.get_task_in(connection, origin_task)
                if task is None or task.principal != origin.principal or task.lifecycle != "active":
                    raise NativeMemoryAuthorityError("denied: native observation task is unavailable")
                receipt = resolve_enrolled_runtime_source(
                    administration, connection, repository, command, origin, publication,
                )
            if receipt.source_id != fence.source_id or receipt.provider_source_digest != fence.source_digest:
                raise NativeMemoryAuthorityError("integrity_error: native observation coordinates diverged")
        except (RuntimeSourceAuthorityError, RuntimeCommandError) as exc:
            raise NativeMemoryAuthorityError("denied: signed native observation is unavailable") from exc

    origin_task = command.task_id
    with administration.verified_operation_context() as (state, publication):
        admitted = resolve_scope(state, publication)
        validate_source(admitted[2], publication)
    grant, ingress, fence = admitted

    def require_current() -> None:
        # Store write authorization invokes this under the publication fence.
        state, publication = administration.current_publication_in_fence()
        if resolve_scope(state, publication) != admitted:
            raise NativeMemoryAuthorityError("denied: native processing authorization changed")
        validate_source(fence, publication)

    def is_current() -> bool:
        # The semantic CAS also invokes this inside an open partition write.
        # Only sample control scopes here. The publisher independently checks
        # the retained source in require_current before opening that write.
        try:
            return resolve_scope(
                *administration.current_publication_in_fence(), verify_provider_grants=False,
            ) == admitted
        except (NativeMemoryAuthorityError, StorageAdministrationError):
            return False

    publication_scope = (
        live_recovery._primary_native_publication(source_id=fence.source_id, source_digest=fence.source_digest)
        if live_recovery is not None and not live_recovery.has_recovered_semantics else nullcontext()
    )
    with publication_scope:
        return submit_native_structured_fact(
            administration=administration, deployment=grant.deployment, ingress=ingress,
            source_id=fence.source_id, source_digest=fence.source_digest,
            authority_is_current=is_current, validate_write_authority=require_current,
            proposal=proposal, evidence_quote=evidence_quote, automatic=automatic_authorization is not None,
            live_recovery=live_recovery,
            processing_grant=grant if isinstance(grant, NativeProcessingGrant) else None,
        )

"""Retained authority for registered native serving and recovered scoped reads."""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import chain
from pathlib import Path
from threading import Event, get_ident
from time import monotonic
from typing import TYPE_CHECKING

from memorii.core.harness_state.grant_registry import GrantEpochRegistry, GrantRegistryError
from memorii.core.memory_plane.store import MemoryPlaneCorruptionError, MemoryPlaneRevisionConflictError
from memorii.core.persistence.contracts import (
    RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
    InstallationControlState,
    RuntimePublicationState,
)
from memorii.core.persistence.key_owner import verify_public_signature
from memorii.core.scoped_context.authority import (
    InProcessScopedReadAuthority,
    ResolvedScopedReadGrant,
    ScopedReadReleaseError,
)
from memorii.core.storage_administration.catalog_release import (
    CATALOG_RELEASE_SECONDS,
    catalog_publication_view_in_fence,
)
from memorii.core.storage_administration.control_recovery_export import (
    read_recovery_suppressions,
    recovery_suppression_digests,
)
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.operator_backup import backup_lifetime_guard
from memorii.core.storage_administration.provider_authority_recovery import pin_provider_authority_inventory
from memorii.core.storage_administration.read_grant_recovery import (
    ReadGrantRecoveryOwner,
    RecoveryWatermark,
    RetainedReadGrantProof,
)
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    InstallationRecoveryHead,
    RecoveryAuthorityError,
    RecoverySealChangedError,
)
from memorii.core.storage_administration.replacement_restore import (
    InstallationRecoveryActivation,
    load_replacement_activation_for_authority,
    verify_replacement_marker_semantics,
)
from memorii.core.storage_administration.revoked_identity_view import (
    RevokedIdentityView,
    identities_from_suppression_records,
)
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService
from memorii.stores.sqlite.catalog_publication_proof import CatalogPublicationProof
from memorii.stores.sqlite.control import ControlJournalChainError, ControlStateError
from memorii.stores.sqlite.partition import PartitionDataRepository

if TYPE_CHECKING:
    from memorii.core.storage_administration.replacement_restore import HistoricalReplayConfiguration
    from memorii.core.storage_administration.replacement_semantics import VerifiedReplacementSemanticProof
    from memorii.core.storage_administration.writer_recovery_witness import SemanticWriterRecoveryWitness


@dataclass(frozen=True)
class RecoveredProviderReleaseContext:
    """One sealed scoped result handoff. It grants no mutation authority."""

    seal_digest: str
    publication: RuntimePublicationState
    grant: ResolvedScopedReadGrant
    revoked: RevokedIdentityView


@dataclass
class _Lease:
    thread_id: int
    active: bool = True


class LiveRecoveryAuthority:
    """Pin one seal and revalidate it with custody held before publication."""

    def __init__(
        self, administration: StorageAdministrationService, custody: IndependentRecoveryCustody,
        head: InstallationRecoveryHead, proof: RetainedReadGrantProof, public_key: bytes,
    ) -> None:
        self.administration = administration
        self._custody = custody
        self._head = head
        self._proof = proof
        self._public_key = public_key
        self._registry = GrantEpochRegistry(administration.installation_root / "control" / "grants")
        self._lease_state: ContextVar[_Lease | None] = ContextVar("live_recovery_lease", default=None)
        self._retired = Event()
        self._verified_position: tuple[tuple[int, str], str] | None = None
        self._verified_catalog_journal_position: tuple[tuple[int, str], str] | None = None
        self._recovered_marker: InstallationRecoveryActivation | None = None
        self._recovered_scoped_reads: InProcessScopedReadAuthority | None = None
        self._recovered_semantic_context: VerifiedReplacementSemanticProof | None = None
        self._recovered_historical_replay: HistoricalReplayConfiguration | None = None
        self._active_provider_inventory_digest: str | None = None
        self._primary_native_writer: SemanticWriterRecoveryWitness | None = None
        self._verified_primary_provider_publication: str | None = None
        self._primary_native_source: ContextVar[tuple[str, str] | None] = ContextVar("primary_native_source", default=None)

    @classmethod
    def acquire(
        cls, owner: ReadGrantRecoveryOwner, *, capability: OwnerCapability,
        historical_replay: HistoricalReplayConfiguration | None = None,
    ) -> LiveRecoveryAuthority:
        """Authenticate current authority and any selected semantic recovery before opening."""
        service, custody = owner._service, owner._custody
        require_owner_capability(service, capability)
        with (
            backup_lifetime_guard(service, exclusive=False),
            tempfile.TemporaryDirectory(prefix=".live-recovery-", dir=owner._control) as scratch,
        ):
            head = custody.current_sealed()
            proof = owner._retained_grant_proof(Path(scratch), head)
            authority = cls(service, custody, head, proof, owner._public_key)
            with authority.lease(), service._publication_fence(), owner._registry.recovery_lease():
                watermark = owner._settled_watermark(capability, read_only=False)
                owner._registry.require_recovery_custody(custody._identity[0])
                owner._require_ordinary_watermark(proof, watermark)
                service._verified_snapshot_locked()
                authority.validate_in_fence(watermark.state, watermark.publication)
                marker = load_replacement_activation_for_authority(
                    service, installation_id=watermark.publication.installation_id, repository_id=watermark.publication.repository_id,
                )
                if marker is not None and marker.semantic_proof is not None:
                    authority._active_provider_inventory_digest = authority._pin_semantic_provider_inventory(watermark)
                    authority._bind_recovered_semantics(
                        marker, historical_replay, current_publication=watermark.publication,
                    )
                elif marker is None and proof.writer_witness is not None:
                    from memorii.core.harness_state.native_memory_authority import (
                        NativeMemoryAuthority,
                        NativeMemoryDeployment,
                    )

                    deployment = NativeMemoryAuthority(service)._load("deployment.json")
                    if isinstance(deployment, NativeMemoryDeployment) and (
                        deployment.installation_id, deployment.repository_id, deployment.generation_id
                    ) == (
                        watermark.publication.installation_id, watermark.publication.repository_id,
                        watermark.publication.data_generation_id,
                    ) and deployment.issued_at <= datetime.now(UTC) < deployment.expires_at:
                        authority._primary_native_writer = proof.writer_witness
                        authority._active_provider_inventory_digest = authority._pin_semantic_provider_inventory(watermark)
                        authority._verified_primary_provider_publication = watermark.publication.payload_digest()
                return authority

    @classmethod
    def acquire_recovered_provider(
        cls, owner: ReadGrantRecoveryOwner, *, capability: OwnerCapability,
        historical_replay: HistoricalReplayConfiguration,
    ) -> LiveRecoveryAuthority:
        """Verify the exact sealed semantic replacement for read-only host recall."""
        service, custody = owner._service, owner._custody
        require_owner_capability(service, capability)
        with (
            backup_lifetime_guard(service, exclusive=False),
            tempfile.TemporaryDirectory(prefix=".provider-recovery-", dir=owner._control) as scratch,
        ):
            head = custody.current_sealed()
            proof = owner._retained_grant_proof(Path(scratch), head)
            authority = cls(service, custody, head, proof, owner._public_key)
            with authority.lease(), service._publication_fence(), owner._registry.recovery_lease():
                watermark = owner._maintenance_watermark(capability)
                owner._require_ordinary_watermark(proof, watermark)
                marker, _ = authority._require_recovered_provider_in_fence(watermark.state, watermark.publication)
                authority._pin_semantic_provider_inventory(watermark)
                authority._bind_recovered_semantics(marker, historical_replay)
        return authority

    def _pin_semantic_provider_inventory(self, watermark: RecoveryWatermark) -> str:
        # The retained watermark merges independent denials so maintenance can
        # inspect older archives. Serving consults the actual records.
        retained = watermark.provider_authority
        if retained is None:
            raise RecoveryAuthorityError("needs_reconciliation: the selected publication lacks provider authority")
        observed = pin_provider_authority_inventory(self.administration, watermark.publication)
        retained.require_structured_denials_materialized(observed)
        retained.require_learned_catalog_materialized(observed)
        return observed.digest()

    def _bind_recovered_semantics(
        self, marker: InstallationRecoveryActivation, historical_replay: HistoricalReplayConfiguration | None,
        *, current_publication: RuntimePublicationState | None = None,
    ) -> None:
        proof = self._proof
        if (
            historical_replay is None or marker.semantic_proof is None
            or marker.activation_journal != proof.replacement_activation
            or marker.plan.custody_id != proof.anchor.custody_id
            or proof.receipt_issuer is None or proof.receipt_issuer != marker.receipt_issuer
            or proof.writer_witness is None or proof.writer_witness.digest() != marker.semantic_writer_witness_digest
        ):
            raise StorageAdministrationError("unavailable: current custody does not authenticate the selected semantic activation")
        try:
            semantics = verify_replacement_marker_semantics(
                self.administration, marker, historical_replay, self._public_key,
                current_publication=current_publication,
            )
        except (OSError, ValueError, RecoveryAuthorityError, MemoryPlaneCorruptionError, MemoryPlaneRevisionConflictError) as exc:
            raise StorageAdministrationError("unavailable: recovered semantic replay could not be verified") from exc
        if semantics is None:
            raise StorageAdministrationError("unavailable: sealed provider semantics are missing")
        self._recovered_marker = marker
        self._recovered_semantic_context = semantics
        self._recovered_historical_replay = historical_replay
        self._recovered_scoped_reads = InProcessScopedReadAuthority(now_provider=lambda: datetime.now(UTC))

    @property
    def has_recovered_semantics(self) -> bool:
        return self._recovered_semantic_context is not None

    @property
    def has_native_processing_writer(self) -> bool:
        """Report the sealed writer for deterministic native processing only."""
        return self.has_recovered_semantics or self._primary_native_writer is not None

    @contextmanager
    def _primary_native_publication(self, *, source_id: str, source_digest: str) -> Iterator[None]:
        """Bind an authenticated primary native submission to one source."""
        if self._primary_native_writer is None or not self._holds_current_lease() or self._primary_native_source.get() is not None:
            raise StorageAdministrationError("denied: primary native publication requires its current writer")
        token = self._primary_native_source.set((source_id, source_digest))
        try:
            yield
        finally:
            self._primary_native_source.reset(token)

    @property
    def recovered_scoped_read_authority(self) -> InProcessScopedReadAuthority:
        """The trusted host provisions new handles on this generation-local registry."""
        if self._recovered_scoped_reads is None:
            raise StorageAdministrationError("unavailable: recovered scoped provider is not configured")
        return self._recovered_scoped_reads

    @property
    def recovered_publication(self) -> RuntimePublicationState:
        """The only verified publication this read-only composition can serve."""
        if self._recovered_marker is None:
            raise StorageAdministrationError("unavailable: recovered scoped provider is not configured")
        return self._recovered_marker.publication

    @property
    def recovered_plan_digest(self) -> str:
        """Select the exact verification-only checkpoint slot for this recovery."""
        if self._recovered_marker is None:
            raise StorageAdministrationError("unavailable: recovered scoped provider is not configured")
        return self._recovered_marker.plan.digest()

    @property
    def recovered_semantic_context(self) -> VerifiedReplacementSemanticProof:
        """Internal replay material for trusted provider composition."""
        if self._recovered_semantic_context is None:
            raise StorageAdministrationError("unavailable: recovered scoped provider is not configured")
        return self._recovered_semantic_context

    @property
    def recovered_historical_replay(self) -> HistoricalReplayConfiguration:
        """The pinned decoder and historical target verified during acquisition."""
        if self._recovered_historical_replay is None:
            raise StorageAdministrationError("unavailable: recovered scoped provider is not configured")
        return self._recovered_historical_replay

    @contextmanager
    def recovered_provider_release(
        self, *, expected_publication_digest: str, handle: object, task_id: str, state_id: str,
    ) -> Iterator[RecoveredProviderReleaseContext]:
        """Recheck both the independent seal and host scope across one bounded handoff.

        Materialize the candidate outside this fence when its reader also
        acquires the publication lock. Use the yielded grant and suppression
        view to validate the candidate before making it externally visible.
        """
        reads = self.recovered_scoped_read_authority
        service = self.administration
        with (
            self.lease(blocking=False) as seal,
            service.publication_release_context() as (state, publication),
            self._registry.recovery_lease(),
        ):
            if expected_publication_digest != publication.payload_digest():
                raise StorageAdministrationError("unavailable: recovered scoped publication differs from its candidate")
            if self._proof.control.mode == "active":
                revoked = self.require_active_semantic_in_fence(state, publication)
            else:
                marker, revoked = self._require_recovered_provider_in_fence(state, publication)
                if marker != self._recovered_marker:
                    raise StorageAdministrationError("unavailable: recovered provider activation changed")
            if revoked.is_revoked_task(task_id):
                raise StorageAdministrationError("denied: recovered scoped task is suppressed")
            with ExitStack() as scope:
                try:
                    grant = scope.enter_context(reads.current_release(handle, task_id=task_id, state_id=state_id))
                except ScopedReadReleaseError as exc:
                    raise StorageAdministrationError("denied: recovered scoped grant is not current") from exc
                yield RecoveredProviderReleaseContext(seal, publication, grant, revoked)

    def _require_recovered_provider_in_fence(
        self, state: InstallationControlState, publication: RuntimePublicationState,
    ) -> tuple[InstallationRecoveryActivation, RevokedIdentityView]:
        service, proof = self.administration, self._proof
        if (
            not self._holds_current_lease() or state.mode != "read_only" or state != proof.control
            or publication != proof.publication
            or publication.payload_digest() != proof.anchor.publication_digest
        ):
            raise StorageAdministrationError("unavailable: recovered scoped serving requires its exact sealed read-only publication")
        try:
            control = service._control
            marker = load_replacement_activation_for_authority(
                service, installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            if (
                marker is None or marker.semantic_proof is None or marker.historical_receipt is None
                or marker.publication != publication
                or proof.replacement_activation != marker.activation_journal
                or control.read_latest_replacement_activation() != marker.activation_journal
                or proof.receipt_issuer is None or proof.receipt_issuer != marker.receipt_issuer
                or proof.writer_witness is None or proof.writer_witness.digest() != marker.semantic_writer_witness_digest
                or proof.active_authority is None
                or control.next_journal_position() != (proof.anchor.journal_ordinal + 1, proof.anchor.journal_tip)
                or control.read_managed_spool_binding() != proof.spool_binding
                or service._trust_registry_digest() != publication.trust_registry_digest
            ):
                raise RecoveryAuthorityError("needs_reconciliation: recovered provider authority differs from the sealed replacement")
            proof.active_authority.require_current(service, publication)
            self._registry.require_recovery_custody(self._custody._identity[0])
            root = service.installation_root / "control"
            suppressions = (
                read_recovery_suppressions(root / "suppressions"), read_recovery_suppressions(root / "suppressions-archive"),
            )
            if (
                self._registry.recovery_snapshot().digest() != proof.denial_digest
                or recovery_suppression_digests(suppressions) != proof.suppression_digests
                or service._verified_snapshot_locked().tuple_digest != proof.anchor.publication_digest
            ):
                raise RecoveryAuthorityError("needs_reconciliation: recovered provider read authority changed")
            return marker, RevokedIdentityView(identities_from_suppression_records(chain.from_iterable(suppressions)))
        except (
            OSError, ValueError, RecoveryAuthorityError, GrantRegistryError,
            ControlJournalChainError, ControlStateError, sqlite3.DatabaseError,
        ) as exc:
            raise StorageAdministrationError("unavailable: recovered provider authority could not be verified") from exc

    @contextmanager
    def lease(self, *, blocking: bool = True) -> Iterator[str]:
        """Hold current custody across a native operation or one socket send."""
        if self._holds_current_lease():
            raise StorageAdministrationError("live recovery lease cannot be entered recursively")
        if self._retired.is_set():
            raise StorageAdministrationError("unavailable: live recovery listener is retired")
        with ExitStack() as stack:
            try:
                stack.enter_context(backup_lifetime_guard(self.administration, exclusive=False, blocking=blocking))
                stack.enter_context(self._custody.guard_current_seal(self._head, blocking=blocking))
                self._custody.require_replacement_cleanup_complete()
            except BlockingIOError:
                raise
            except RecoverySealChangedError as exc:
                self._retired.set()
                raise StorageAdministrationError("unavailable: live recovery listener is retired") from exc
            except (OSError, RecoveryAuthorityError) as exc:
                raise StorageAdministrationError("unavailable: live recovery seal is not current") from exc
            state = _Lease(get_ident())
            token = self._lease_state.set(state)
            try:
                yield self._head.digest()
            finally:
                state.active = False
                self._lease_state.reset(token)

    def _holds_current_lease(self) -> bool:
        state = self._lease_state.get()
        return state is not None and state.active and state.thread_id == get_ident()

    @contextmanager
    def semantic_write_lease(self) -> Iterator[None]:
        """Reuse a native request's custody lease or pin it before publication."""
        if (
            (not self.has_recovered_semantics and self._primary_native_source.get() is None)
            or self._proof.control.mode != "active"
        ):
            raise StorageAdministrationError("denied: active semantic custody is not configured")
        if self._holds_current_lease():
            yield
        else:
            with self.lease():
                yield

    def wait_until_retired(self) -> None:
        """Detect a successor even when the listener has no incoming requests."""
        while not self._retired.wait(0.5):
            try:
                with self.lease(blocking=False):
                    pass
            except (BlockingIOError, StorageAdministrationError):
                continue

    def validate_in_fence(self, state: InstallationControlState, publication: RuntimePublicationState) -> None:
        """Check control and authority before dispatch or a nonblocking response write."""
        self._require_active_in_fence(state, publication)

    def require_active_semantic_in_fence(
        self, state: InstallationControlState, publication: RuntimePublicationState,
    ) -> RevokedIdentityView:
        """Check semantic custody and sample suppression at the current signed tuple."""
        if not self.has_recovered_semantics:
            raise StorageAdministrationError("denied: active semantic custody is not configured")
        return self._require_active_in_fence(state, publication)

    @contextmanager
    def active_catalog_release(
        self, partition: PartitionDataRepository, *, validate_scope: Callable[[RevokedIdentityView], None],
    ) -> Iterator[tuple[int, CatalogPublicationProof]]:
        """Protect a browse or inspection under the same custody and publication view."""
        if not self.has_recovered_semantics:
            raise StorageAdministrationError("denied: active semantic custody is not configured")
        service = self.administration
        deadline = monotonic() + CATALOG_RELEASE_SECONDS
        try:
            with (
                (nullcontext() if self._holds_current_lease() else self.lease(blocking=False)),
                service.publication_release_context(deadline=deadline) as (state, publication),
                self._registry.recovery_lease(blocking=False),
                catalog_publication_view_in_fence(service, partition, state, publication, deadline=deadline) as proof,
            ):
                if proof is None:
                    raise StorageAdministrationError("unavailable: recovered catalog requires the v8 publication proof")
                validate_scope(self._require_active_in_fence(state, publication, catalog_proof=proof))
                yield publication.vector.memory_data_revision, proof
                validate_scope(self._require_active_in_fence(state, publication, catalog_proof=proof))
        except (OSError, ValueError, sqlite3.DatabaseError) as exc:
            raise StorageAdministrationError("unavailable: recovered catalog release could not be verified") from exc

    def require_active_native_writer_in_fence(
        self, state: InstallationControlState, publication: RuntimePublicationState,
    ) -> RevokedIdentityView:
        if not self.has_native_processing_writer:
            raise StorageAdministrationError("denied: active native writer custody is not configured")
        revoked = self._require_active_in_fence(state, publication)
        if self._primary_native_writer is not None:
            digest = publication.payload_digest()
            if digest != self._verified_primary_provider_publication:
                self.require_provider_authority_inventory(pin_provider_authority_inventory(self.administration, publication).digest())
                self._verified_primary_provider_publication = digest
            else:
                with self.administration._verified_recovery_view(publication):
                    pass
        return revoked

    def require_provider_authority_inventory(self, digest: str) -> None:
        """Require the exact provider rows pinned on this verified active lease."""
        if (
            not self._holds_current_lease() or self._active_provider_inventory_digest is None
            or digest != self._active_provider_inventory_digest
        ):
            raise StorageAdministrationError("unavailable: current provider authority differs from its active seal")

    def _require_active_in_fence(
        self, state: InstallationControlState, publication: RuntimePublicationState, *,
        catalog_proof: CatalogPublicationProof | None = None,
    ) -> RevokedIdentityView:
        service, proof = self.administration, self._proof
        if not self._holds_current_lease() or state.mode != "active" or state != proof.control:
            raise StorageAdministrationError("unavailable: live recovery requires sealed active mode")
        control = service._control
        try:
            digest = publication.payload_digest()
            if not verify_public_signature(self._public_key, RUNTIME_PUBLICATION_SIGNATURE_PURPOSE, digest, publication.signature):
                raise RecoveryAuthorityError("integrity_error: current publication signature is invalid")
            marker = load_replacement_activation_for_authority(
                service, installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            activation = marker.activation_journal if marker is not None else None
            if (
                proof.active_authority is None
                or proof.recovery_registration is None
                or control.read_recovery_registration() != proof.recovery_registration
                or proof.replacement_activation != activation
                or control.read_latest_replacement_activation() != activation
                or (self._recovered_marker is not None and marker != self._recovered_marker)
                or publication.data_generation_id != proof.publication.data_generation_id
                or publication.runtime_history_ancestry != proof.publication.runtime_history_ancestry
                or publication.eligibility_epoch != proof.anchor.eligibility_epoch
                or publication.trust_registry_digest != proof.publication.trust_registry_digest
                or service._trust_registry_digest() != publication.trust_registry_digest
                or proof.spool_binding is None or control.read_managed_spool_binding() != proof.spool_binding
            ):
                raise RecoveryAuthorityError("needs_reconciliation: live recovery authority changed")
            proof.active_authority.require_current(service, publication)
            self._registry.require_recovery_custody(self._custody._identity[0])
            if self._registry.recovery_snapshot().digest() != proof.denial_digest:
                raise RecoveryAuthorityError("needs_reconciliation: live read denials changed")
            root = service.installation_root / "control"
            suppressions = (
                read_recovery_suppressions(root / "suppressions"), read_recovery_suppressions(root / "suppressions-archive"),
            )
            if recovery_suppression_digests(suppressions) != proof.suppression_digests:
                raise RecoveryAuthorityError("needs_reconciliation: live suppression authority changed")
            position = control.next_journal_position()
            if catalog_proof is not None:
                inventory = catalog_proof.statement.provider_inventory_digest
                if inventory is None or catalog_proof.statement.publication_digest != digest:
                    raise RecoveryAuthorityError("integrity_error: current catalog inventory proof is missing")
                self.require_provider_authority_inventory(inventory)
                if (position, digest) != self._verified_catalog_journal_position:
                    control.require_ordinary_publication_suffix(
                        prior_ordinal=proof.anchor.journal_ordinal, prior_tip=proof.anchor.journal_tip,
                        prior_publication_digest=proof.anchor.publication_digest, current_position=position,
                        current_publication_digest=digest, journal_verifier=self._verify_journal_signature,
                    )
                    self._verified_catalog_journal_position = (position, digest)
            elif (position, digest) != self._verified_position:
                control.require_ordinary_publication_suffix(
                    prior_ordinal=proof.anchor.journal_ordinal, prior_tip=proof.anchor.journal_tip,
                    prior_publication_digest=proof.anchor.publication_digest, current_position=position,
                    current_publication_digest=digest, journal_verifier=self._verify_journal_signature,
                )
                if self.has_recovered_semantics:
                    self.require_provider_authority_inventory(pin_provider_authority_inventory(service, publication).digest())
                self._verified_position = (position, digest)
            elif self.has_recovered_semantics:
                with service._verified_recovery_view(publication):
                    pass
            return RevokedIdentityView(identities_from_suppression_records(chain.from_iterable(suppressions)))
        except (
            OSError, ValueError, RecoveryAuthorityError, GrantRegistryError,
            ControlJournalChainError, ControlStateError, sqlite3.DatabaseError,
        ) as exc:
            raise StorageAdministrationError("unavailable: live recovery authority could not be verified") from exc

    def _verify_journal_signature(self, key_id: str, purpose: str, digest: str, signature: str) -> bool:
        return key_id == self.administration._signer_key_id and verify_public_signature(self._public_key, purpose, digest, signature)

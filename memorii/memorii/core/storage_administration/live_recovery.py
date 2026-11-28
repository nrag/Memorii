"""Retained authority for one registered native serving process."""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from pathlib import Path
from threading import Event

from memorii.core.harness_state.grant_registry import GrantEpochRegistry, GrantRegistryError
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.key_owner import verify_public_signature
from memorii.core.storage_administration.control_recovery_export import (
    read_recovery_suppressions,
    recovery_suppression_digests,
)
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.operator_backup import backup_lifetime_guard
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner, RetainedReadGrantProof
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    InstallationRecoveryHead,
    RecoveryAuthorityError,
    RecoverySealChangedError,
)
from memorii.core.storage_administration.replacement_restore import load_replacement_activation_for_authority
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService
from memorii.stores.sqlite.control import ControlJournalChainError, ControlStateError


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
        self._lease_active: ContextVar[bool] = ContextVar("live_recovery_lease", default=False)
        self._retired = Event()
        self._verified_position: tuple[tuple[int, str], str] | None = None

    @classmethod
    def acquire(cls, owner: ReadGrantRecoveryOwner, *, capability: OwnerCapability) -> LiveRecoveryAuthority:
        """Authenticate the independent bundle before the native listener opens."""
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
                if service._control.read_latest_replacement_activation() is None:
                    raise RecoveryAuthorityError("unsupported_configuration: native serving requires a sealed replacement activation")
                owner._registry.require_recovery_custody(custody._identity[0])
                owner._require_ordinary_watermark(proof, watermark)
                service._verified_snapshot_locked()
                authority.validate_in_fence(watermark.state, watermark.publication)
                return authority

    @contextmanager
    def lease(self, *, blocking: bool = True) -> Iterator[str]:
        """Hold current custody across a native operation or one socket send."""
        if self._lease_active.get():
            raise StorageAdministrationError("live recovery lease cannot be entered recursively")
        if self._retired.is_set():
            raise StorageAdministrationError("unavailable: live recovery listener is retired")
        with ExitStack() as stack:
            try:
                stack.enter_context(self._custody.guard_current_seal(self._head, blocking=blocking))
                self._custody.require_replacement_cleanup_complete()
            except BlockingIOError:
                raise
            except RecoverySealChangedError as exc:
                self._retired.set()
                raise StorageAdministrationError("unavailable: live recovery listener is retired") from exc
            except (OSError, RecoveryAuthorityError) as exc:
                raise StorageAdministrationError("unavailable: live recovery seal is not current") from exc
            token = self._lease_active.set(True)
            try:
                yield self._head.digest()
            finally:
                self._lease_active.reset(token)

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
        service, proof = self.administration, self._proof
        if not self._lease_active.get() or state.mode != "active" or state != proof.control:
            raise StorageAdministrationError("unavailable: live recovery requires sealed active mode")
        control = service._control
        try:
            marker = load_replacement_activation_for_authority(
                service, installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            if (
                proof.active_authority is None
                or marker is None or marker.publication.data_generation_id != publication.data_generation_id
                or control.read_latest_replacement_activation() != marker.activation_journal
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
            digest = publication.payload_digest()
            if (position, digest) != self._verified_position:
                control.require_ordinary_publication_suffix(
                    prior_ordinal=proof.anchor.journal_ordinal, prior_tip=proof.anchor.journal_tip,
                    prior_publication_digest=proof.anchor.publication_digest, current_position=position,
                    current_publication_digest=digest, journal_verifier=self._verify_journal_signature,
                )
                self._verified_position = (position, digest)
        except (
            OSError, ValueError, RecoveryAuthorityError, GrantRegistryError,
            ControlJournalChainError, ControlStateError, sqlite3.DatabaseError,
        ) as exc:
            raise StorageAdministrationError("unavailable: live recovery authority could not be verified") from exc

    def _verify_journal_signature(self, key_id: str, purpose: str, digest: str, signature: str) -> bool:
        return key_id == self.administration._signer_key_id and verify_public_signature(self._public_key, purpose, digest, signature)

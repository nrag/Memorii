"""Refresh independent recovery authority for a registered read-only backup."""
from __future__ import annotations

import tempfile
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

from memorii.core.harness_state.grant_registry import GrantDenialSnapshot
from memorii.core.persistence.contracts import canonical_json_digest
from memorii.core.storage_administration.operator import OwnerCapability
from memorii.core.storage_administration.read_grant_recovery import (
    PinnedRecoveryControl,
    ReadGrantRecoveryOwner,
    RecoveryWatermark,
    RetainedReadGrantProof,
)
from memorii.core.storage_administration.recovery_authority import (
    InstallationRecoveryAnchor,
    InstallationRecoveryHead,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    RecoveryParticipantExpectation,
    SealedRecoveryHead,
    require_separate_recovery_media,
)


@dataclass(frozen=True)
class RegisteredBackupSnapshot:
    owner: ReadGrantRecoveryOwner
    capability: OwnerCapability
    workspace: Path
    prior: InstallationRecoveryHead
    retained: RetainedReadGrantProof
    watermark: RecoveryWatermark
    denials: GrantDenialSnapshot
    pinned: PinnedRecoveryControl
    pending: InstallationRecoveryHead
    effect: RecoveryParticipantExpectation

    def retain(self) -> InstallationRecoveryAnchor:
        return self.owner._retain_bundle(
            self.workspace, self.pinned, self.watermark, self.denials,
            receipt_issuer=self.retained.receipt_issuer,
        )

    def seal_in_fence(self, anchor: InstallationRecoveryAnchor) -> None:
        owner = self.owner
        with owner._registry.recovery_lease():
            if (
                owner._custody._read() != self.prior
                or owner._maintenance_watermark(self.capability) != self.watermark
                or owner._registry.recovery_snapshot() != self.denials
            ):
                raise RecoveryAuthorityError("conflict: registered authority changed during backup")
            self.pinned.require_current(owner._service, self.watermark.publication)
            pending = self.pending.payload
            assert isinstance(pending, PendingRecoveryHead)
            if isinstance(self.prior.payload, SealedRecoveryHead):
                owner._custody._prepare_locked(self.pending)
            owner._custody._seal_locked(
                owner._sign(SealedRecoveryHead(
                    anchor=anchor, predecessor=pending.predecessor,
                    operation_digest=pending.operation_digest, pending_digest=self.pending.digest(),
                    outcome="applied",
                )),
                effects={self.effect.participant_id: self.effect.effect_digest},
            )


@contextmanager
def open_registered_backup(
    owner: ReadGrantRecoveryOwner, archive: Path,
) -> Iterator[tuple[Path, InstallationRecoveryHead, RetainedReadGrantProof]]:
    """Hold independent writer custody after the caller takes the backup lifetime guard."""
    custody = owner._custody
    require_separate_recovery_media(owner._service.installation_root, custody.directory, archive)
    with (
        custody._writer_lease(),
        tempfile.TemporaryDirectory(prefix=".registered-backup-", dir=owner._control) as scratch,
    ):
        workspace = Path(scratch)
        head = custody._read()
        yield workspace, head, owner._retained_grant_proof(workspace, head)


def pin_registered_backup(
    owner: ReadGrantRecoveryOwner, capability: OwnerCapability, snapshots: ExitStack,
    inputs: tuple[Path, InstallationRecoveryHead, RetainedReadGrantProof], *, archive: Path, reason: str,
) -> RegisteredBackupSnapshot:
    """Pin exact authority under the same publication fence as the archive sources."""
    workspace, prior, retained = inputs
    with owner._registry.recovery_lease():
        owner._registry.require_recovery_custody(owner._custody._identity[0])
        watermark = owner._maintenance_watermark(capability)
        owner._require_ordinary_watermark(retained, watermark)
        owner._require_retained_watermark(retained, watermark)
        denials = owner._registry.recovery_snapshot()
        pinned = owner._pin_control(snapshots)
    predecessor = prior.payload.predecessor if isinstance(prior.payload, PendingRecoveryHead) else prior.digest()
    operation = canonical_json_digest({
        "archive": str(archive.resolve()), "reason": reason, "predecessor": predecessor,
        "watermark": watermark.digest(),
    })
    effect = RecoveryParticipantExpectation(
        participant_id="storage-owner", revision=watermark.state.control_revision,
        pre_state_digest=retained.anchor.publication_digest, effect_digest=watermark.digest(),
    )
    pending = owner._sign(PendingRecoveryHead(
        predecessor=predecessor, prior_anchor=retained.anchor, operation="backup",
        operation_digest=operation, participants=(effect,),
    ))
    if isinstance(prior.payload, PendingRecoveryHead) and prior != pending:
        raise RecoveryAuthorityError("needs_reconciliation: pending custody is not this backup operation")
    return RegisteredBackupSnapshot(owner, capability, workspace, prior, retained, watermark, denials, pinned, pending, effect)

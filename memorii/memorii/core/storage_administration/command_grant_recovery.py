"""Independently seal a command grant epoch in stopped, read-only maintenance."""

from __future__ import annotations

import hashlib
import tempfile
from contextlib import ExitStack
from pathlib import Path

from memorii.core.harness_state.grant_registry import GrantRegistryError
from memorii.core.harness_state.write_authority import (
    COMMAND_GRANT_OWNER_ID,
    CommandGrantRecoveryRevocation,
    HostCommandAuthorityError,
    ManagedHostCommandAuthority,
)
from memorii.core.storage_administration.active_authority import (
    COMMAND_INDEX,
    ActiveAuthorityCommitments,
    ActiveAuthorityTransition,
)
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.operator_backup import backup_lifetime_guard, fsync_directory
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import (
    InstallationRecoveryHead,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    SealedRecoveryHead,
    decode_recovery_json,
)
from memorii.stores.sqlite.private_storage import ensure_private_directory, read_private_file, write_private_file

_PLAN_LIMIT = 256 * 1024


def _read_plan(path: Path) -> CommandGrantRecoveryRevocation | None:
    try:
        content = read_private_file(path, limit=_PLAN_LIMIT + 1)
    except FileNotFoundError:
        return None
    if len(content) > _PLAN_LIMIT:
        raise RecoveryAuthorityError("integrity_error: command grant recovery intent exceeds its byte limit")
    return CommandGrantRecoveryRevocation.model_validate(decode_recovery_json(content))


def revoke_command_grant_with_recovery(
    owner: ReadGrantRecoveryOwner, grant_id: str, *, operation_id: str, capability: OwnerCapability,
) -> InstallationRecoveryHead:
    """Apply or resume one exact command revocation under independent custody."""
    if not grant_id or not 0 < len(operation_id) <= 512:
        raise ValueError("grant id and bounded operation id are required")
    service, custody, registry = owner._service, owner._custody, owner._registry
    require_owner_capability(service, capability)
    authority = ManagedHostCommandAuthority(service)
    operations = owner._control / "command-grant-recovery"
    path = operations / f"{hashlib.sha256(operation_id.encode()).hexdigest()}.json"
    try:
        with (
            backup_lifetime_guard(service, exclusive=False),
            tempfile.TemporaryDirectory(prefix=".command-grant-recovery-", dir=owner._control) as scratch,
            custody._writer_lease(),
            ExitStack() as pins,
        ):
            workspace = Path(scratch)
            current = custody._read()
            retained = owner._retained_grant_proof(workspace, current)
            with service._publication_fence(), registry.recovery_lease():
                watermark = owner._maintenance_watermark(capability)
                registry.require_recovery_custody(custody._identity[0])
                read_denials = registry.recovery_snapshot()
                if read_denials.digest() != retained.denial_digest:
                    raise RecoveryAuthorityError("needs_reconciliation: live read grants differ from retained state")
                plan = _read_plan(path)
                if plan is not None and (plan.operation_id != operation_id or not plan.effect.matches_grant(grant_id)):
                    raise RecoveryAuthorityError("conflict: operation id identifies a different command grant revocation")
                if isinstance(current.payload, SealedRecoveryHead):
                    owner._require_retained_watermark(retained, watermark)
                    if plan is not None and current.payload.outcome == "applied" and current.payload.operation_digest == plan.digest():
                        observed = authority.plan_recovery_revocation(grant_id, publication=watermark.publication)
                        if (
                            observed.scope_digest != plan.effect.scope_digest
                            or observed.before_epoch != plan.effect.before_epoch + 1
                            or observed.before_digest != plan.effect.effect_digest
                        ):
                            raise RecoveryAuthorityError("needs_reconciliation: sealed command grant revocation scope changed")
                        return current
                    effect = authority.plan_recovery_revocation(grant_id, publication=watermark.publication)
                    active_transition = None
                    if plan is None or plan.active_transition is not None:
                        active_transition = ActiveAuthorityTransition(
                            before=ActiveAuthorityCommitments.capture(service, watermark.publication),
                            after=ActiveAuthorityCommitments.capture(service, watermark.publication, planned_files={
                                COMMAND_INDEX: authority._planned_recovery_revocation_bytes(grant_id, effect),
                            }),
                        )
                    expected = CommandGrantRecoveryRevocation(
                        operation_id=operation_id, predecessor=current.digest(), local_authority_digest=watermark.digest(),
                        effect=effect, active_transition=active_transition,
                    )
                    if plan is None:
                        plan = expected
                        ensure_private_directory(operations)
                        # Custody and publication already serialize this intent.
                        # A replace avoids a link/unlink crash window.
                        write_private_file(path, plan.model_dump_json().encode("utf-8"))
                    elif plan != expected:
                        raise RecoveryAuthorityError("conflict: command grant recovery operation id was already used")
                    if plan.active_transition is not None:
                        plan.active_transition.require_unapplied(
                            service, watermark.publication, retained=retained.active_authority,
                        )
                    # A retry can observe a rename whose directory fsync
                    # failed. Commit both names before advancing custody.
                    fsync_directory(operations)
                    fsync_directory(owner._control)
                    pending = owner._sign(PendingRecoveryHead(
                        predecessor=plan.predecessor, prior_anchor=retained.anchor, operation="grant",
                        operation_digest=plan.digest(), participants=(plan.effect.participant(),),
                    ))
                    custody._prepare_locked(pending)
                else:
                    pending = current
                    if plan is None:
                        raise RecoveryAuthorityError("needs_reconciliation: exact pending command grant intent is unavailable")
                payload = pending.payload
                if not isinstance(payload, PendingRecoveryHead) or (
                    payload.operation != "grant" or payload.operation_digest != plan.digest()
                    or payload.predecessor != plan.predecessor or payload.participants != (plan.effect.participant(),)
                ):
                    raise RecoveryAuthorityError("needs_reconciliation: pending operation is not this command grant revocation")
                before = watermark._replace(command_denials=plan.effect.prior_snapshot(watermark.command_denials))
                owner._require_retained_watermark(retained, before, planned_active_change=plan.active_transition is not None)
                if plan.active_transition is not None:
                    plan.active_transition.require_current_partial(service, watermark.publication, retained=retained.active_authority)
                if before.digest() != plan.local_authority_digest:
                    raise RecoveryAuthorityError("needs_reconciliation: command grant recovery pre-state changed")
                command_denials = authority._apply_recovery_revocation(
                    grant_id, publication=watermark.publication, plan=plan, custody=custody,
                )
                applied = watermark._replace(command_denials=command_denials)
                if plan.active_transition is not None:
                    plan.active_transition.after.require_current(service, watermark.publication)
                pinned = owner._pin_control(pins, include_active=plan.active_transition is not None)
            anchor = owner._retain_bundle(workspace, pinned, applied, read_denials, receipt_issuer=retained.receipt_issuer)
            successor = owner._sign(SealedRecoveryHead(
                anchor=anchor, outcome="applied", predecessor=plan.predecessor,
                pending_digest=pending.digest(), operation_digest=plan.digest(),
            ))
            with service._publication_fence(), registry.recovery_lease():
                if owner._maintenance_watermark(capability) != applied or registry.recovery_snapshot() != read_denials:
                    raise RecoveryAuthorityError("conflict: command grant authority advanced before its independent seal")
                pinned.require_current(service, applied.publication)
                custody._seal_locked(successor, effects={COMMAND_GRANT_OWNER_ID: command_denials.digest()})
            return successor
    except HostCommandAuthorityError as exc:
        if str(exc).startswith("not_found:"):
            raise RecoveryAuthorityError("invalid_request: command grant does not exist in the current generation") from exc
        raise RecoveryAuthorityError("needs_reconciliation: command grant recovery effect could not be verified") from exc
    except GrantRegistryError as exc:
        raise RecoveryAuthorityError("needs_reconciliation: command grant recovery could not verify read-grant custody") from exc

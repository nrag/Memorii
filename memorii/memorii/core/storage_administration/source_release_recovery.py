"""Independently seal one native source-release publication in maintenance."""

from __future__ import annotations

import hashlib
import tempfile
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path

from memorii.core.harness_state.grant_registry import GrantRegistryError
from memorii.core.persistence.contracts import RuntimePublicationState
from memorii.core.persistence.runtime_repository import (
    SOURCE_RELEASE_RECOVERY_BINDING,
    RuntimeStateError,
    _publish_source_release_revocation_in_fence,
)
from memorii.core.provider.runtime_source_authority import RuntimeSourceAuthorityError
from memorii.core.provider.runtime_source_release import RuntimeSourceReleaseAuthority, SourceReleaseRecoveryRevocation
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.operator_backup import backup_lifetime_guard, fsync_directory
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import (
    InstallationRecoveryAnchor,
    InstallationRecoveryHead,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    SealedRecoveryHead,
    decode_recovery_json,
)
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.stores.sqlite.private_storage import ensure_private_directory, read_private_file, write_private_file

_PLAN_LIMIT = 256 * 1024


def _read_plan(path: Path) -> SourceReleaseRecoveryRevocation | None:
    try:
        content = read_private_file(path, limit=_PLAN_LIMIT + 1)
    except FileNotFoundError:
        return None
    if len(content) > _PLAN_LIMIT:
        raise RecoveryAuthorityError("integrity_error: source release recovery plan exceeds its byte limit")
    return SourceReleaseRecoveryRevocation.model_validate(decode_recovery_json(content))


def _require_exact_pending(head: InstallationRecoveryHead, plan: SourceReleaseRecoveryRevocation) -> None:
    payload = head.payload
    if not isinstance(payload, PendingRecoveryHead) or (
        payload.operation != "grant" or payload.operation_digest != plan.digest()
        or payload.predecessor != plan.predecessor or payload.participants != (plan.effect.participant(),)
        or payload.prior_anchor.publication_digest != plan.prior_publication.payload_digest()
    ):
        raise RecoveryAuthorityError("needs_reconciliation: pending operation is not this source release revocation")


def _require_publication_suffix(
    service: StorageAdministrationService, anchor: InstallationRecoveryAnchor, plan: SourceReleaseRecoveryRevocation,
) -> None:
    """Recognize only exact prior-abort or candidate-finalize journal edges."""
    service._control.validate_journal()
    journal = service._control.read_journal()
    ordinal = anchor.journal_ordinal
    if len(journal) < ordinal or journal[ordinal - 1].entry_digest != anchor.journal_tip:
        raise RecoveryAuthorityError("integrity_error: source release recovery journal is not an anchored continuation")
    old, new = plan.prior_publication.payload_digest(), plan.publication.payload_digest()
    prepared = False
    finalized = False
    for entry in journal[ordinal:]:
        if entry.operation == "publication_prepared" and (entry.before_digest, entry.after_digest) == (old, new) and not prepared:
            prepared = True
        elif entry.operation == "publication_aborted" and (entry.before_digest, entry.after_digest) == (old, None) and prepared and not finalized:
            prepared = False
        elif entry.operation == "publication_finalized" and entry.after_digest == new and entry.before_digest in (None, old) and prepared:
            finalized = True
        else:
            raise RecoveryAuthorityError("needs_reconciliation: unrelated control history interrupts source release recovery")
    current = service._control.read_publication_state(plan.prior_publication.repository_id)
    if (current == plan.publication and not finalized) or (current == plan.prior_publication and (prepared or finalized)):
        raise RecoveryAuthorityError("integrity_error: source release recovery journal differs from the selected publication")


def revoke_source_release_with_recovery(
    owner: ReadGrantRecoveryOwner, grant_id: str, *, operation_id: str, capability: OwnerCapability,
) -> InstallationRecoveryHead:
    """In read-only maintenance, bind and apply only the independently prepared source denial."""
    if not grant_id or not 0 < len(operation_id) <= 512:
        raise ValueError("grant id and bounded operation id are required")
    service, custody, registry = owner._service, owner._custody, owner._registry
    require_owner_capability(service, capability)
    authority = RuntimeSourceReleaseAuthority(service)
    operations = owner._control / "source-release-recovery"
    path = operations / f"{hashlib.sha256(operation_id.encode()).hexdigest()}.json"
    try:
        with (
            backup_lifetime_guard(service, exclusive=False),
            tempfile.TemporaryDirectory(prefix=".source-release-recovery-", dir=owner._control) as scratch,
            custody._writer_lease(),
            ExitStack() as pins,
        ):
            workspace = Path(scratch)
            current = custody._read()
            retained = owner._retained_grant_proof(workspace, current)
            pending = current if isinstance(current.payload, PendingRecoveryHead) else None
            predecessor = current.payload.predecessor if isinstance(current.payload, PendingRecoveryHead) else current.digest()
            with service._publication_fence(), registry.recovery_lease():
                if service._require_operational().mode != "read_only":
                    raise RecoveryAuthorityError("conflict: source release recovery requires stopped read-only maintenance")
                registry.require_recovery_custody(custody._identity[0])
                read_denials = registry.recovery_snapshot()
                if read_denials.digest() != retained.denial_digest:
                    raise RecoveryAuthorityError("needs_reconciliation: live read grants differ from retained state")
                plan = _read_plan(path)
                if plan is not None and (plan.operation_id != operation_id or plan.effect.grant_id != grant_id):
                    raise RecoveryAuthorityError("conflict: operation id identifies a different source release revocation")
                intent = service._control.read_pending_intent(service._repository_id())
                if pending is not None:
                    if plan is None:
                        raise RecoveryAuthorityError("needs_reconciliation: exact pending source release intent is unavailable")
                    _require_exact_pending(pending, plan)
                if intent is not None:
                    if (
                        pending is None or plan is None or intent.intent_id != plan.digest()
                        or intent.operation_binding != SOURCE_RELEASE_RECOVERY_BINDING
                        or intent.expected_old_discriminator != plan.prior_publication.payload_digest()
                        or intent.candidate_state != plan.publication
                    ):
                        raise RecoveryAuthorityError("needs_reconciliation: local runtime intent is outside source release custody")
                    service.resolve_pending_publication()
                watermark = owner._maintenance_watermark(capability)
                if isinstance(current.payload, SealedRecoveryHead):
                    owner._require_retained_watermark(retained, watermark)
                    if plan is not None and current.payload.outcome == "applied" and current.payload.operation_digest == plan.digest():
                        if watermark.publication != plan.publication or watermark.source_release_denials.digest() != plan.effect.after_inventory_digest:
                            raise RecoveryAuthorityError("needs_reconciliation: sealed source release revocation changed")
                        authority.require_recovery_effect(plan.effect)
                        return current
                else:
                    assert plan is not None
                    _require_publication_suffix(service, retained.anchor, plan)
                if plan is not None and watermark.publication not in (plan.prior_publication, plan.publication):
                    raise RecoveryAuthorityError("conflict: source release recovery publication changed")
                if pending is not None and plan is not None and watermark.publication == plan.publication:
                    before = watermark.source_release_denials.with_revocation(grant_id, revoked=False)
                    expected = watermark._replace(
                        publication=plan.prior_publication, source_release_denials=before,
                        position=(retained.anchor.journal_ordinal + 1, retained.anchor.journal_tip),
                    )
                    owner._require_retained_watermark(retained, expected)
                    if expected.digest() != plan.local_authority_digest:
                        raise RecoveryAuthorityError("needs_reconciliation: source release recovery pre-state changed")
                    authority.require_recovery_effect(plan.effect)
                    applied = watermark
                else:
                    before = watermark._replace(position=(retained.anchor.journal_ordinal + 1, retained.anchor.journal_tip))
                    owner._require_retained_watermark(retained, before)
                    effect = authority.plan_recovery_effect(
                        grant_id, publication=before.publication, before=before.source_release_denials,
                        revoked_at=datetime.now(UTC) if plan is None else plan.effect.revoked_at,
                    )

                    def authorize(candidate: RuntimePublicationState) -> SourceReleaseRecoveryRevocation:
                        nonlocal plan, pending
                        expected = SourceReleaseRecoveryRevocation(
                            operation_id=operation_id, predecessor=predecessor,
                            local_authority_digest=before.digest(), prior_publication=before.publication,
                            publication=candidate, effect=effect,
                        )
                        if plan is None:
                            plan = expected
                            ensure_private_directory(operations)
                            write_private_file(path, plan.model_dump_json().encode("utf-8"))
                        elif plan != expected:
                            raise RecoveryAuthorityError("conflict: exact source release recovery plan changed")
                        if pending is None:
                            fsync_directory(operations)
                            fsync_directory(owner._control)
                            pending = owner._sign(PendingRecoveryHead(
                                predecessor=plan.predecessor, prior_anchor=retained.anchor,
                                operation="grant", operation_digest=plan.digest(), participants=(effect.participant(),),
                            ))
                            custody._prepare_locked(pending)
                        return plan

                    _publish_source_release_revocation_in_fence(service, effect, custody=custody, authorize_candidate=authorize)
                    assert plan is not None
                    _require_publication_suffix(service, retained.anchor, plan)
                    applied = owner._maintenance_watermark(capability)
                assert plan is not None and pending is not None
                if applied.publication != plan.publication or applied.source_release_denials.digest() != plan.effect.after_inventory_digest:
                    raise RecoveryAuthorityError("needs_reconciliation: committed source release denial does not match its plan")
                pinned = owner._pin_control(pins)
            anchor = owner._retain_bundle(workspace, pinned, applied, read_denials)
            successor = owner._sign(SealedRecoveryHead(
                anchor=anchor, outcome="applied", predecessor=plan.predecessor,
                pending_digest=pending.digest(), operation_digest=plan.digest(),
            ))
            with service._publication_fence(), registry.recovery_lease():
                if owner._maintenance_watermark(capability) != applied or registry.recovery_snapshot() != read_denials:
                    raise RecoveryAuthorityError("conflict: authority changed before source release seal")
                custody._seal_locked(successor, effects={"runtime-source-release": plan.effect.after_inventory_digest})
            return successor
    except (GrantRegistryError, RuntimeSourceAuthorityError, RuntimeStateError) as exc:
        raise RecoveryAuthorityError("needs_reconciliation: source release revocation could not be verified") from exc

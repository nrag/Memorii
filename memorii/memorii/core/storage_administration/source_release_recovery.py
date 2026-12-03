"""Independently seal one native source-release publication in maintenance."""

from __future__ import annotations

import hashlib
import tempfile
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path

from memorii.core.harness_state.consumer import ManagedSpoolEntry
from memorii.core.harness_state.grant_registry import GrantRegistryError
from memorii.core.harness_state.native_source_release import (
    native_source_release_coordinates,
    require_committed_native_observation,
)
from memorii.core.persistence.contracts import RuntimePublicationState
from memorii.core.persistence.runtime_api import operation_origin_proof_digest
from memorii.core.persistence.runtime_contracts import canonical_runtime_digest
from memorii.core.persistence.runtime_repository import (
    SOURCE_RELEASE_RECOVERY_BINDING,
    RuntimeStateError,
    RuntimeStateRepository,
    publish_source_release_in_fence,
)
from memorii.core.provider.runtime_source_authority import RuntimeSourceAuthorityError
from memorii.core.provider.runtime_source_release import (
    RuntimeSourceReleaseAuthority,
    RuntimeSourceReleaseDenial,
    RuntimeSourceReleaseDenialSnapshot,
    RuntimeSourceReleaseGrant,
    SourceReleaseRecoveryIssuance,
    SourceReleaseRecoveryIssuanceEffect,
    SourceReleaseRecoveryRevocation,
    SourceReleaseSealReceipt,
)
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
from memorii.stores.sqlite.control import ControlJournalChainError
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
    _require_exact_publication_suffix(service, anchor.journal_ordinal, anchor.journal_tip, plan)


def _require_exact_publication_suffix(
    service: StorageAdministrationService, ordinal: int, tip: str,
    plan: SourceReleaseRecoveryRevocation | SourceReleaseRecoveryIssuance,
) -> None:
    try:
        journal = service._control.read_authenticated_journal_suffix(
            prior_ordinal=ordinal, prior_tip=tip, current_position=service._control.next_journal_position(),
        )
    except ControlJournalChainError as exc:
        raise RecoveryAuthorityError("integrity_error: source release recovery journal is not an anchored continuation") from exc
    old, new = plan.prior_publication.payload_digest(), plan.publication.payload_digest()
    prepared = False
    finalized = False
    for entry in journal:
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

                    publish_source_release_in_fence(service, effect, custody=custody, authorize_candidate=authorize)
                    assert plan is not None
                    _require_publication_suffix(service, retained.anchor, plan)
                    applied = owner._maintenance_watermark(capability)
                assert plan is not None and pending is not None
                if applied.publication != plan.publication or applied.source_release_denials.digest() != plan.effect.after_inventory_digest:
                    raise RecoveryAuthorityError("needs_reconciliation: committed source release denial does not match its plan")
                pinned = owner._pin_control(pins)
            anchor = owner._retain_bundle(workspace, pinned, applied, read_denials, receipt_issuer=retained.receipt_issuer)
            successor = owner._sign(SealedRecoveryHead(
                anchor=anchor, outcome="applied", predecessor=plan.predecessor,
                pending_digest=pending.digest(), operation_digest=plan.digest(),
            ))
            with service._publication_fence(), registry.recovery_lease():
                if owner._maintenance_watermark(capability) != applied or registry.recovery_snapshot() != read_denials:
                    raise RecoveryAuthorityError("conflict: authority changed before source release seal")
                pinned.require_current(service, applied.publication)
                custody._seal_locked(successor, effects={"runtime-source-release": plan.effect.after_inventory_digest})
            return successor
    except (GrantRegistryError, RuntimeSourceAuthorityError, RuntimeStateError) as exc:
        raise RecoveryAuthorityError("needs_reconciliation: source release revocation could not be verified") from exc


def issue_native_source_release_with_recovery(
    owner: ReadGrantRecoveryOwner, entry: ManagedSpoolEntry, *, operation_id: str, capability: OwnerCapability,
) -> RuntimeSourceReleaseGrant:
    """Seal release for one current-generation observation while the operator holds the exclusive spool lease."""
    if not 0 < len(operation_id) <= 512:
        raise ValueError("bounded source issuance operation id is required")
    service, custody, registry = owner._service, owner._custody, owner._registry
    require_owner_capability(service, capability)
    operation = hashlib.sha256(operation_id.encode()).hexdigest()
    operations = owner._control / "source-release-recovery"
    plan_path = operations / f"{operation}.issue.json"
    receipt_path = SourceReleaseSealReceipt.path(owner._control, operation)
    authority = RuntimeSourceReleaseAuthority(service)
    try:
        proof = require_committed_native_observation(entry)
        with (
            backup_lifetime_guard(service, exclusive=False),
            tempfile.TemporaryDirectory(prefix=".source-issuance-", dir=owner._control) as scratch,
            custody._writer_lease(), ExitStack() as pins,
        ):
            workspace = Path(scratch)
            current = custody._read()
            retained = owner._retained_grant_proof(workspace, current)
            pending = current if isinstance(current.payload, PendingRecoveryHead) else None
            try:
                content = read_private_file(plan_path, limit=_PLAN_LIMIT + 1)
            except FileNotFoundError:
                plan = None
            else:
                if len(content) > _PLAN_LIMIT:
                    raise RecoveryAuthorityError("integrity_error: source issuance plan exceeds its byte limit")
                plan = SourceReleaseRecoveryIssuance.model_validate(decode_recovery_json(content))
                if (
                    plan.effect.grant.custody_operation != operation
                    or plan.effect.grant.observation_proof_digest != operation_origin_proof_digest(proof)
                ):
                    raise RecoveryAuthorityError("conflict: operation id identifies another native observation")
            with service._publication_fence(), registry.recovery_lease():
                registry.require_recovery_custody(custody._identity[0])
                read_denials = registry.recovery_snapshot()
                if read_denials.digest() != retained.denial_digest:
                    raise RecoveryAuthorityError("needs_reconciliation: live read grants differ from retained state")
                if pending is not None:
                    payload = pending.payload
                    if not isinstance(payload, PendingRecoveryHead) or plan is None or (
                        payload.operation != "grant" or payload.operation_digest != plan.digest()
                        or payload.predecessor != plan.predecessor or payload.participants != (plan.effect.participant(),)
                    ):
                        raise RecoveryAuthorityError("needs_reconciliation: pending head is outside this source issuance")
                intent = service._control.read_pending_intent(service._repository_id())
                if intent is not None:
                    if pending is None or plan is None or (
                        intent.intent_id != plan.digest() or intent.operation_binding != SOURCE_RELEASE_RECOVERY_BINDING
                        or intent.candidate_state != plan.publication
                        or intent.expected_old_discriminator != plan.prior_publication.payload_digest()
                    ):
                        raise RecoveryAuthorityError("needs_reconciliation: local intent is outside source issuance")
                    service.resolve_pending_publication()
                watermark = owner._settled_watermark(capability, read_only=False)
                if watermark.state.mode != "active" or watermark.state.pending_epoch_increments:
                    raise RecoveryAuthorityError("conflict: source issuance requires stopped active storage with settled eligibility")
                service._verified_snapshot_locked()
                if pending is None:
                    owner._require_ordinary_watermark(retained, watermark)
                    if plan is not None and isinstance(current.payload, SealedRecoveryHead) and current.payload.operation_digest == plan.digest():
                        _require_issued_grant(service, plan.effect.grant)
                        _record_source_issuance_seal(receipt_path, plan, current)
                        return plan.effect.grant
                    if plan is not None and SourceReleaseSealReceipt.verifies(owner._control, plan.effect.grant):
                        _require_issued_grant(service, plan.effect.grant)
                        return plan.effect.grant
                else:
                    assert plan is not None
                    _require_exact_publication_suffix(service, plan.prior_journal_ordinal, plan.prior_journal_tip, plan)
                    base_inventory = RuntimeSourceReleaseDenialSnapshot(denials=tuple(
                        row for row in watermark.source_release_denials.denials
                        if row.grant_digest != canonical_runtime_digest(plan.effect.grant.grant_id)
                    ))
                    base = watermark._replace(
                        publication=plan.prior_publication, position=(plan.prior_journal_ordinal + 1, plan.prior_journal_tip),
                        source_release_denials=base_inventory,
                    )
                    owner._require_unchanged_authority(retained, base)
                    if base.digest() != plan.local_authority_digest:
                        raise RecoveryAuthorityError("needs_reconciliation: source issuance pre-state changed")
                if pending is not None and plan is not None and watermark.publication == plan.publication:
                    _require_issued_grant(service, plan.effect.grant)
                    applied = watermark
                else:
                    if plan is not None and watermark.publication != plan.prior_publication:
                        raise RecoveryAuthorityError("conflict: exact source issuance predecessor changed")
                    ingress, fence, binding = native_source_release_coordinates(service, entry, watermark.state, watermark.publication)
                    partition = service.partition()
                    with partition.transaction(write=False) as connection:
                        grant = authority._plan_issuance(
                            connection, RuntimeStateRepository(partition), publication=watermark.publication,
                            observation_origin=proof, binding=binding, operation_fence=fence,
                            resolve_ingress=lambda: ingress,
                            now=datetime.now(UTC) if plan is None else plan.effect.grant.issued_at, custody_operation=operation,
                        )
                        if partition.read_runtime_source_release_grant(connection, grant.grant_id) is not None:
                            raise RecoveryAuthorityError("conflict: exact source release already exists")
                    before = watermark if plan is None else watermark._replace(position=(plan.prior_journal_ordinal + 1, plan.prior_journal_tip))
                    effect = _plan_source_issuance(before.source_release_denials, grant)

                    def authorize(candidate: RuntimePublicationState) -> SourceReleaseRecoveryIssuance:
                        nonlocal pending, plan
                        expected = SourceReleaseRecoveryIssuance(
                            predecessor=pending.payload.predecessor if pending is not None and isinstance(pending.payload, PendingRecoveryHead) else current.digest(),
                            local_authority_digest=before.digest(), prior_journal_ordinal=before.position[0] - 1,
                            prior_journal_tip=before.position[1], prior_publication=before.publication,
                            publication=candidate, effect=effect,
                        )
                        if plan is None:
                            content = expected.model_dump_json().encode()
                            if len(content) > _PLAN_LIMIT:
                                raise RecoveryAuthorityError("resource_exhausted: source issuance plan exceeds its byte limit")
                            ensure_private_directory(operations)
                            write_private_file(plan_path, content, exclusive=True)
                            fsync_directory(owner._control)
                            plan = expected
                        elif plan != expected:
                            raise RecoveryAuthorityError("needs_reconciliation: exact source issuance plan changed")
                        if pending is None:
                            pending = owner._sign(PendingRecoveryHead(
                                predecessor=plan.predecessor, prior_anchor=retained.anchor, operation="grant",
                                operation_digest=plan.digest(), participants=(effect.participant(),),
                            ))
                            custody._prepare_locked(pending)
                        return plan

                    publish_source_release_in_fence(service, effect, custody=custody, authorize_candidate=authorize)
                    applied = owner._settled_watermark(capability, read_only=False)
                assert plan is not None and pending is not None
                _require_exact_publication_suffix(service, plan.prior_journal_ordinal, plan.prior_journal_tip, plan)
                if applied.publication != plan.publication or applied.source_release_denials.digest() != plan.effect.after_inventory_digest:
                    raise RecoveryAuthorityError("needs_reconciliation: committed source issuance differs from its plan")
                pinned = owner._pin_control(pins)
            anchor = owner._retain_bundle(workspace, pinned, applied, read_denials, receipt_issuer=retained.receipt_issuer)
            successor = owner._sign(SealedRecoveryHead(
                anchor=anchor, outcome="applied", predecessor=plan.predecessor,
                pending_digest=pending.digest(), operation_digest=plan.digest(),
            ))
            with service._publication_fence(), registry.recovery_lease():
                if owner._settled_watermark(capability, read_only=False) != applied or registry.recovery_snapshot() != read_denials:
                    raise RecoveryAuthorityError("conflict: authority changed before source issuance seal")
                pinned.require_current(service, applied.publication)
                custody._seal_locked(successor, effects={"runtime-source-release": plan.effect.after_inventory_digest})
                _record_source_issuance_seal(receipt_path, plan, successor)
            return plan.effect.grant
    except (GrantRegistryError, RuntimeSourceAuthorityError, RuntimeStateError) as exc:
        raise RecoveryAuthorityError("needs_reconciliation: source issuance could not be verified") from exc


def _plan_source_issuance(before: RuntimeSourceReleaseDenialSnapshot, grant: RuntimeSourceReleaseGrant) -> SourceReleaseRecoveryIssuanceEffect:
    key = canonical_runtime_digest(grant.grant_id)
    if any(row.grant_digest == key for row in before.denials):
        raise RecoveryAuthorityError("conflict: retained source release identity already exists")
    new = RuntimeSourceReleaseDenial(
        grant_digest=key, generation_id=grant.binding.generation_id, terminally_revoked=False,
        scope_digest=canonical_runtime_digest(grant.model_dump(mode="json", exclude={"status", "version", "revoked_at"})),
    )
    after = RuntimeSourceReleaseDenialSnapshot(denials=tuple(sorted((*before.denials, new), key=lambda row: row.grant_digest)))
    return SourceReleaseRecoveryIssuanceEffect(
        grant=grant, before_count=len(before.denials), before_inventory_digest=before.digest(), after_inventory_digest=after.digest(),
    )


def _require_issued_grant(service: StorageAdministrationService, grant: RuntimeSourceReleaseGrant) -> None:
    partition = service.partition()
    with partition.transaction(write=False) as connection:
        raw = partition.read_runtime_source_release_grant(connection, grant.grant_id)
    if raw != grant.model_dump_json():
        raise RecoveryAuthorityError("needs_reconciliation: committed source issuance differs from custody")


def _record_source_issuance_seal(path: Path, plan: SourceReleaseRecoveryIssuance, head: InstallationRecoveryHead) -> None:
    expected = SourceReleaseSealReceipt(plan=plan, head=head).model_dump_json().encode()
    try:
        write_private_file(path, expected, exclusive=True)
    except FileExistsError:
        if read_private_file(path, limit=len(expected) + 1) != expected:
            raise RecoveryAuthorityError("integrity_error: source issuance release receipt changed") from None

"""Independently seal one exact logical forget in settled maintenance mode."""

from __future__ import annotations

import hashlib
import tempfile
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import record_digest
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState, canonical_json_digest
from memorii.core.storage_administration.control_recovery_export import (
    MAX_RECOVERY_METADATA_BYTES,
    recovery_suppression_digests,
)
from memorii.core.storage_administration.operator import (
    OwnerCapability,
    StorageAdministrationOperator,
    require_owner_capability,
)
from memorii.core.storage_administration.operator_backup import backup_lifetime_guard, fsync_directory
from memorii.core.storage_administration.operator_governance import (
    ForgetPlan,
    GovernanceOperator,
    build_nonsemantic_forget_directive,
)
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner, RecoveryWatermark
from memorii.core.storage_administration.recovery_authority import (
    InstallationRecoveryHead,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    RecoveryParticipantExpectation,
    SealedRecoveryHead,
    decode_recovery_json,
)
from memorii.core.storage_administration.service import SUPPRESSION_ENFORCEMENT_RECOVERY_BINDING
from memorii.core.storage_administration.suppression_journal import SuppressionRecord, journal_directory
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.stores.sqlite.control import ControlJournalChainError
from memorii.stores.sqlite.private_storage import ensure_private_directory, read_private_file, write_private_file

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_STORAGE = "storage-owner"
_SUPPRESSIONS = "suppression-owner"
_ENFORCEMENT_PLAN_BYTES = 64 * 1024


class _SuppressionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    protocol_version: Literal[1] = 1
    operation_id: str = Field(min_length=1, max_length=512)
    request_digest: _Digest
    predecessor: _Digest
    before_digest: _Digest
    record: SuppressionRecord

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    @property
    def exported_record(self) -> SuppressionRecord:
        return self.record.model_copy(update={"authority_capability_digest": None})


class _SuppressionEnforcementPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    protocol_version: Literal[1] = 1
    operation_id: str = Field(min_length=1, max_length=512)
    suppression_id: _Digest
    predecessor: _Digest
    pre_state: _Digest
    directive_digest: _Digest
    prior_publication: RuntimePublicationState
    candidate: RuntimePublicationState

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    def participants(self) -> tuple[RecoveryParticipantExpectation, ...]:
        ordinal = self.prior_publication.vector.partition_ordinal
        return (
            RecoveryParticipantExpectation(
                participant_id=_STORAGE, revision=ordinal,
                pre_state_digest=self.prior_publication.payload_digest(), effect_digest=self.candidate.payload_digest(),
            ),
            RecoveryParticipantExpectation(
                participant_id=_SUPPRESSIONS, revision=ordinal,
                pre_state_digest=self.pre_state, effect_digest=self.directive_digest,
            ),
        )

    def final_state(self, before: InstallationControlState) -> InstallationControlState:
        consumed = before.pending_epoch_increments
        return before.model_copy(update={
            "eligibility_epoch": before.eligibility_epoch + consumed,
            "pending_epoch_increments": 0,
            "control_revision": before.control_revision + bool(consumed),
        })


def _new_plan(
    owner: ReadGrantRecoveryOwner,
    capability: OwnerCapability,
    request: ForgetPlan,
    operation_id: str,
    predecessor: str,
    before: RecoveryWatermark,
) -> _SuppressionPlan:
    governance = GovernanceOperator(StorageAdministrationOperator(owner._service))
    reviewed = governance.plan_forget(capability=capability, selectors=request.selectors, scope_note=request.scope_note)
    if reviewed != request:
        raise RecoveryAuthorityError("conflict: exact reviewed forget closure changed")
    revoked = {
        f"{item.coordinate_kind}|{item.coordinate_id}" + (f"|{item.record_kind}" if item.record_kind else "")
        for group in before.suppressions
        for record in group
        for item in record.suppressed
    }
    record = governance._make_suppression_record(
        request,
        capability=capability,
        installation_id=before.state.installation_id,
        already_revoked=revoked,
        journal_position=before.position[0],
    )
    if any(record.suppression_id == other.suppression_id for group in before.suppressions for other in group):
        raise RecoveryAuthorityError("conflict: suppression identity already exists")
    return _SuppressionPlan(
        operation_id=operation_id,
        request_digest=canonical_json_digest(request.model_dump(mode="json")),
        predecessor=predecessor,
        before_digest=before.digest(),
        record=record,
    )


def _next_state(state: InstallationControlState) -> InstallationControlState:
    return state.model_copy(
        update={
            "control_revision": state.control_revision + 1,
            "pending_epoch_increments": state.pending_epoch_increments + 1,
        }
    )


def _record_path(owner: ReadGrantRecoveryOwner, record: SuppressionRecord) -> Path:
    return journal_directory(owner._control) / f"forget-{record.applied_at_unix * 1000}-{record.suppression_id}.json"


def _read_record(path: Path) -> SuppressionRecord | None:
    try:
        content = read_private_file(path, limit=MAX_RECOVERY_METADATA_BYTES + 1)
    except FileNotFoundError:
        return None
    if len(content) > MAX_RECOVERY_METADATA_BYTES:
        raise RecoveryAuthorityError("integrity_error: recovery operation exceeds its byte limit")
    return SuppressionRecord.model_validate(decode_recovery_json(content))


def apply_suppression_with_recovery(
    owner: ReadGrantRecoveryOwner,
    request: ForgetPlan,
    *,
    operation_id: str,
    capability: OwnerCapability,
) -> InstallationRecoveryHead:
    """Apply or resume exactly one reviewed forget and seal its current deny state."""
    if not 0 < len(operation_id) <= 512:
        raise ValueError("suppression recovery requires a bounded operation id")
    service, custody, registry = owner._service, owner._custody, owner._registry
    require_owner_capability(service, capability)
    operations = owner._control / "suppression-recovery"
    plan_path = operations / f"{hashlib.sha256(operation_id.encode()).hexdigest()}.json"
    with (
        backup_lifetime_guard(service, exclusive=False),
        tempfile.TemporaryDirectory(prefix=".suppression-recovery-", dir=owner._control) as scratch,
        custody._writer_lease(),
        ExitStack() as stack,
    ):
        workspace = Path(scratch)
        current = custody._read()
        retained = owner._retained_grant_proof(workspace, current)
        with service._publication_fence(), registry.recovery_lease():
            watermark = owner._maintenance_watermark(capability)
            registry.require_recovery_custody(custody._identity[0])
            denials = registry.recovery_snapshot()
            if denials.digest() != retained.denial_digest:
                raise RecoveryAuthorityError("needs_reconciliation: read denials differ from independent authority")
            try:
                raw_plan = read_private_file(plan_path, limit=MAX_RECOVERY_METADATA_BYTES + 1)
            except FileNotFoundError:
                plan = None
            else:
                if len(raw_plan) > MAX_RECOVERY_METADATA_BYTES:
                    raise RecoveryAuthorityError("integrity_error: recovery operation exceeds its byte limit")
                plan = _SuppressionPlan.model_validate(decode_recovery_json(raw_plan))
                if (
                    plan.operation_id != operation_id
                    or plan.request_digest != canonical_json_digest(request.model_dump(mode="json"))
                    or plan.record.authority_capability_digest != capability.capability_digest
                ):
                    raise RecoveryAuthorityError("conflict: operation id identifies a different reviewed suppression")
            if isinstance(current.payload, SealedRecoveryHead):
                owner._require_retained_watermark(retained, watermark)
                if plan is not None and (
                    current.payload.operation_digest == plan.digest() and current.payload.outcome == "applied"
                ):
                    if _read_record(_record_path(owner, plan.record)) != plan.record:
                        raise RecoveryAuthorityError(
                            "needs_reconciliation: sealed local suppression receipt is missing"
                        )
                    return current
                service._verified_snapshot_locked()
                expected = _new_plan(owner, capability, request, operation_id, current.digest(), watermark)
                if plan is None:
                    plan = expected
                    ensure_private_directory(operations)
                    fsync_directory(owner._control)
                    payload = plan.model_dump_json().encode()
                    if len(payload) > MAX_RECOVERY_METADATA_BYTES:
                        raise RecoveryAuthorityError("resource_exhausted: recovery operation exceeds its byte limit")
                    write_private_file(plan_path, payload)
                elif plan != expected.model_copy(
                    update={
                        "record": expected.record.model_copy(update={"applied_at_unix": plan.record.applied_at_unix}),
                    }
                ):
                    raise RecoveryAuthorityError("conflict: suppression operation id was already used")
            elif plan is None:
                raise RecoveryAuthorityError("needs_reconciliation: exact pending suppression plan is unavailable")

            # Derive the exact prior view by removing only this operation's known
            # file effect. Retained bundle proof covers every other row and tier.
            live_record = _read_record(_record_path(owner, plan.record))
            if live_record is not None and live_record != plan.record:
                raise RecoveryAuthorityError("needs_reconciliation: local suppression bytes differ from the plan")
            active, archived = watermark.suppressions
            if (plan.exported_record in active) != (live_record is not None):
                raise RecoveryAuthorityError("needs_reconciliation: suppression is outside its expected path")
            before_suppressions = (tuple(record for record in active if record != plan.exported_record), archived)
            before = watermark._replace(
                state=retained.control,
                position=(retained.anchor.journal_ordinal + 1, retained.anchor.journal_tip),
                suppressions=before_suppressions,
            )
            owner._require_retained_watermark(retained, before)
            if before.digest() != plan.before_digest:
                raise RecoveryAuthorityError(
                    "needs_reconciliation: suppression pre-state differs from its pending proof"
                )
            next_state = _next_state(before.state)
            after_suppressions = (
                tuple(sorted((*before_suppressions[0], plan.exported_record), key=lambda item: item.suppression_id)),
                before_suppressions[1],
            )
            journal = service._journal_entry(
                operation="logical_forget_applied",
                position=before.position,
                before_digest=before.digest(),
                after_digest=canonical_json_digest(
                    {
                        "operation": plan.digest(),
                        "control": next_state.model_dump(mode="json"),
                        "suppression": plan.exported_record.model_dump(mode="json"),
                    }
                ),
            )
            participants = (
                RecoveryParticipantExpectation(
                    participant_id=_STORAGE,
                    revision=before.state.control_revision,
                    pre_state_digest=before.digest(),
                    effect_digest=journal.entry_digest,
                ),
                RecoveryParticipantExpectation(
                    participant_id=_SUPPRESSIONS,
                    revision=len(before_suppressions[0]),
                    pre_state_digest=recovery_suppression_digests(before_suppressions)[0],
                    effect_digest=recovery_suppression_digests(after_suppressions)[0],
                ),
            )
            current_payload = current.payload
            if isinstance(current_payload, SealedRecoveryHead):
                if watermark != before:
                    raise RecoveryAuthorityError("needs_reconciliation: unsealed local suppression effect")
                pending = owner._sign(
                    PendingRecoveryHead(
                        predecessor=plan.predecessor,
                        prior_anchor=retained.anchor,
                        operation="suppression",
                        operation_digest=plan.digest(),
                        participants=participants,
                    )
                )
                custody._prepare_locked(pending)
            else:
                pending = current
                if (
                    current_payload.operation != "suppression"
                    or current_payload.predecessor != plan.predecessor
                    or current_payload.operation_digest != plan.digest()
                    or current_payload.participants != participants
                ):
                    raise RecoveryAuthorityError(
                        "needs_reconciliation: independently pending head is not this suppression"
                    )

            applied = before._replace(
                state=next_state,
                position=(journal.revision + 1, journal.entry_digest),
                suppressions=after_suppressions,
            )
            if (watermark.state, watermark.position) == (before.state, before.position):
                if live_record is None:
                    path = _record_path(owner, plan.record)
                    ensure_private_directory(path.parent)
                    fsync_directory(owner._control)
                    write_private_file(path, (plan.record.model_dump_json() + "\n").encode())
                else:
                    # A prior writer could have stopped after rename but before
                    # syncing the entry, so repeat the barrier before SQLite.
                    fsync_directory(_record_path(owner, plan.record).parent)
                service._control.write_control_state(next_state, journal)
            elif watermark != applied:
                raise RecoveryAuthorityError(
                    "needs_reconciliation: local suppression state differs from its pending proof"
                )
            if owner._maintenance_watermark(capability) != applied:
                raise RecoveryAuthorityError("needs_reconciliation: local suppression receipt did not materialize")
            pinned = owner._pin_control(stack)
        anchor = owner._retain_bundle(workspace, pinned, applied, denials, receipt_issuer=retained.receipt_issuer)
        successor = owner._sign(
            SealedRecoveryHead(
                anchor=anchor,
                outcome="applied",
                predecessor=plan.predecessor,
                pending_digest=pending.digest(),
                operation_digest=plan.digest(),
            )
        )
        with service._publication_fence(), registry.recovery_lease():
            if owner._maintenance_watermark(capability) != applied or registry.recovery_snapshot() != denials:
                raise RecoveryAuthorityError("conflict: local authority advanced while sealing suppression")
            pinned.require_current(service, applied.publication)
            custody._seal_locked(
                successor, effects={effect.participant_id: effect.effect_digest for effect in participants}
            )
    return successor


def _read_enforcement_plan(path: Path) -> _SuppressionEnforcementPlan | None:
    try:
        raw = read_private_file(path, limit=_ENFORCEMENT_PLAN_BYTES + 1)
    except FileNotFoundError:
        return None
    if len(raw) > _ENFORCEMENT_PLAN_BYTES:
        raise RecoveryAuthorityError("integrity_error: suppression enforcement plan exceeds its bound")
    return _SuppressionEnforcementPlan.model_validate(decode_recovery_json(raw))


def _nonsemantic_directive_view(
    owner: ReadGrantRecoveryOwner, watermark: RecoveryWatermark, suppression_id: str,
) -> tuple[CanonicalMemoryRecord, str | None]:
    matches = [record for group in watermark.suppressions for record in group if record.suppression_id == suppression_id]
    if len(matches) != 1:
        raise RecoveryAuthorityError("denied: exactly one retained suppression is required")
    suppression = matches[0]
    directive = build_nonsemantic_forget_directive(suppression).model_copy(update={
        "timestamp": datetime.fromtimestamp(suppression.applied_at_unix, UTC),
    })
    with owner._service._verified_recovery_view(watermark.publication) as (partition, connection):
        for target in suppression.suppressed:
            if target.coordinate_kind == "task" and target.record_kind is None:
                continue
            if target.coordinate_kind == "record" and target.record_kind is None:
                row = connection.execute(
                    "SELECT domain, status FROM memory_current_records WHERE memory_id = ?", (target.coordinate_id,),
                ).fetchone()
                if row is not None and (row["domain"], row["status"]) == (MemoryDomain.TRANSCRIPT, CommitStatus.COMMITTED):
                    continue
            raise RecoveryAuthorityError("unsupported_configuration: suppression requires semantic enforcement")
        row = partition.read_current_record_row(connection, directive.memory_id)
        persisted_digest = None if row is None else record_digest(CanonicalMemoryRecord.model_validate_json(row["record_json"]))
    return directive, persisted_digest


def _require_exact_enforcement_pending(
    pending: PendingRecoveryHead, plan: _SuppressionEnforcementPlan,
) -> None:
    if (
        pending.operation != "suppression" or pending.predecessor != plan.predecessor
        or pending.operation_digest != plan.digest() or pending.participants != plan.participants()
        or pending.prior_anchor.publication_digest != plan.prior_publication.payload_digest()
    ):
        raise RecoveryAuthorityError("needs_reconciliation: independent head does not match this suppression enforcement")


def _require_exact_enforcement_suffix(
    owner: ReadGrantRecoveryOwner, watermark: RecoveryWatermark, pending: PendingRecoveryHead, plan: _SuppressionEnforcementPlan,
) -> None:
    anchor = pending.prior_anchor
    try:
        entries = owner._service._control.read_authenticated_journal_suffix(
            prior_ordinal=anchor.journal_ordinal, prior_tip=anchor.journal_tip, current_position=watermark.position,
            require_same_signer=True,
        )
    except ControlJournalChainError as exc:
        raise RecoveryAuthorityError("integrity_error: suppression enforcement journal could not be authenticated") from exc
    prior, candidate = plan.prior_publication.payload_digest(), plan.candidate.payload_digest()
    prepared = False
    finalized = False
    for entry in entries:
        edge = (entry.operation, entry.before_digest, entry.after_digest)
        if edge == ("publication_prepared", prior, candidate) and not prepared:
            prepared = True
        elif edge == ("publication_aborted", prior, None) and prepared and not finalized:
            prepared = False
        elif edge in (("publication_finalized", None, candidate), ("publication_finalized", prior, candidate)) and prepared:
            finalized = True
        else:
            raise RecoveryAuthorityError("needs_reconciliation: unrelated journal edge in suppression enforcement")
    if (watermark.publication == plan.candidate and not finalized) or (
        watermark.publication == plan.prior_publication and (prepared or finalized)
    ):
        raise RecoveryAuthorityError("needs_reconciliation: suppression enforcement journal differs from its data")


def enforce_nonsemantic_suppression_with_recovery(
    owner: ReadGrantRecoveryOwner,
    suppression_id: str,
    *,
    operation_id: str,
    capability: OwnerCapability,
) -> InstallationRecoveryHead:
    """Publish and seal the exact directive for one retained raw or task suppression."""
    if not 0 < len(operation_id) <= 512 or len(suppression_id) != 64 or any(char not in "0123456789abcdef" for char in suppression_id):
        raise ValueError("suppression enforcement requires bounded operation and suppression IDs")
    service, custody, registry = owner._service, owner._custody, owner._registry
    require_owner_capability(service, capability)
    operations = owner._control / "suppression-enforcement-recovery"
    path = operations / f"{hashlib.sha256(operation_id.encode()).hexdigest()}.json"
    with (
        backup_lifetime_guard(service, exclusive=False),
        tempfile.TemporaryDirectory(prefix=".suppression-enforcement-", dir=owner._control) as scratch,
        custody._writer_lease(),
        ExitStack() as pins,
    ):
        workspace = Path(scratch)
        current = custody._read()
        retained = owner._retained_grant_proof(workspace, current)
        pending = current if isinstance(current.payload, PendingRecoveryHead) else None
        with service._publication_fence(), registry.recovery_lease():
            if service._require_operational().mode != "read_only":
                raise RecoveryAuthorityError("conflict: suppression enforcement requires settled read-only maintenance")
            registry.require_recovery_custody(custody._identity[0])
            denials = registry.recovery_snapshot()
            if denials.digest() != retained.denial_digest:
                raise RecoveryAuthorityError("needs_reconciliation: read denials differ from independent authority")
            plan = _read_enforcement_plan(path)
            if plan is not None and (plan.operation_id, plan.suppression_id) != (operation_id, suppression_id):
                raise RecoveryAuthorityError("conflict: operation ID identifies a different suppression enforcement")
            if isinstance(current.payload, PendingRecoveryHead):
                if plan is None:
                    raise RecoveryAuthorityError("needs_reconciliation: exact pending suppression enforcement plan is unavailable")
                _require_exact_enforcement_pending(current.payload, plan)
            intent = service._control.read_pending_intent(service._repository_id())
            if intent is not None:
                if pending is None or plan is None or (
                    intent.intent_id != plan.digest() or intent.operation_binding != SUPPRESSION_ENFORCEMENT_RECOVERY_BINDING
                    or intent.expected_old_discriminator != plan.prior_publication.payload_digest() or intent.candidate_state != plan.candidate
                ):
                    raise RecoveryAuthorityError("needs_reconciliation: local intent is outside suppression custody")
                service.resolve_pending_publication()
            watermark = owner._maintenance_watermark(capability)
            directive, persisted_digest = _nonsemantic_directive_view(owner, watermark, suppression_id)
            directive_digest = record_digest(directive)
            if isinstance(current.payload, SealedRecoveryHead):
                owner._require_retained_watermark(retained, watermark)
                if plan is not None and current.payload.outcome == "applied" and current.payload.operation_digest == plan.digest():
                    if watermark.publication != plan.candidate or persisted_digest != plan.directive_digest:
                        raise RecoveryAuthorityError("needs_reconciliation: sealed suppression directive changed")
                    return current
                before = watermark
            else:
                assert plan is not None
                if watermark.publication not in (plan.prior_publication, plan.candidate):
                    raise RecoveryAuthorityError("needs_reconciliation: suppression publication changed")
                _require_exact_enforcement_suffix(owner, watermark, current.payload, plan)
                before = watermark._replace(
                    state=retained.control, publication=plan.prior_publication,
                    position=(retained.anchor.journal_ordinal + 1, retained.anchor.journal_tip),
                )
                owner._require_retained_watermark(retained, before)
                if plan.pre_state != before.digest() or plan.directive_digest != directive_digest:
                    raise RecoveryAuthorityError("needs_reconciliation: suppression enforcement pre-state changed")
                if watermark.publication == plan.prior_publication and watermark.state != before.state:
                    raise RecoveryAuthorityError("needs_reconciliation: suppression enforcement control changed")

            if plan is not None and pending is not None and watermark.publication == plan.candidate:
                applied = watermark
            else:
                if persisted_digest is not None:
                    raise RecoveryAuthorityError("conflict: suppression already has a directive")

                def authorize(candidate: RuntimePublicationState) -> str:
                    nonlocal plan, pending
                    prior = before.publication
                    if (
                        candidate.data_generation_id != prior.data_generation_id
                        or candidate.trust_registry_digest != prior.trust_registry_digest
                        or candidate.eligibility_epoch != before.state.eligibility_epoch + before.state.pending_epoch_increments
                        or candidate.vector.partition_ordinal != prior.vector.partition_ordinal + 1
                        or candidate.vector.runtime_position != prior.vector.runtime_position
                    ):
                        raise RecoveryAuthorityError("integrity_error: suppression candidate changed unrelated authority")
                    expected = _SuppressionEnforcementPlan(
                        operation_id=operation_id, suppression_id=suppression_id,
                        predecessor=current.digest() if isinstance(current.payload, SealedRecoveryHead) else current.payload.predecessor,
                        pre_state=before.digest(), directive_digest=directive_digest,
                        prior_publication=before.publication, candidate=candidate,
                    )
                    if plan is None:
                        plan = expected
                        payload = plan.model_dump_json().encode()
                        if len(payload) > _ENFORCEMENT_PLAN_BYTES:
                            raise RecoveryAuthorityError("resource_exhausted: suppression enforcement plan exceeds its bound")
                        ensure_private_directory(operations)
                        fsync_directory(owner._control)
                        write_private_file(path, payload, exclusive=True)
                    elif plan != expected:
                        raise RecoveryAuthorityError("conflict: exact suppression enforcement plan changed")
                    if pending is None:
                        pending = owner._sign(PendingRecoveryHead(
                            predecessor=plan.predecessor, prior_anchor=retained.anchor, operation="suppression",
                            operation_digest=plan.digest(), participants=plan.participants(),
                        ))
                        custody._prepare_locked(pending)
                    verified = custody._read()
                    if verified != pending or not isinstance(verified.payload, PendingRecoveryHead):
                        raise RecoveryAuthorityError("needs_reconciliation: suppression custody changed before publication")
                    _require_exact_enforcement_pending(verified.payload, plan)
                    return plan.digest()

                service._publish_nonsemantic_suppression_in_fence(directive, custody=custody, authorize_candidate=authorize)
                applied = owner._maintenance_watermark(capability)
                _, persisted_digest = _nonsemantic_directive_view(owner, applied, suppression_id)
            assert plan is not None and pending is not None and isinstance(pending.payload, PendingRecoveryHead)
            _require_exact_enforcement_suffix(owner, applied, pending.payload, plan)
            if (
                applied.publication != plan.candidate or persisted_digest != plan.directive_digest
                or applied.state != plan.final_state(before.state)
                or applied.suppressions != before.suppressions or applied.command_denials != before.command_denials
                or applied.source_release_denials != before.source_release_denials or applied.provider_authority != before.provider_authority
            ):
                raise RecoveryAuthorityError("needs_reconciliation: committed suppression effect differs from its exact plan")
            pinned = owner._pin_control(pins)
        anchor = owner._retain_bundle(workspace, pinned, applied, denials, receipt_issuer=retained.receipt_issuer)
        successor = owner._sign(SealedRecoveryHead(
            anchor=anchor, outcome="applied", predecessor=plan.predecessor,
            pending_digest=pending.digest(), operation_digest=plan.digest(),
        ))
        with service._publication_fence(), registry.recovery_lease():
            if owner._maintenance_watermark(capability) != applied or registry.recovery_snapshot() != denials:
                raise RecoveryAuthorityError("conflict: authority changed before suppression enforcement seal")
            pinned.require_current(service, applied.publication)
            custody._seal_locked(successor, effects={item.participant_id: item.effect_digest for item in plan.participants()})
        return successor

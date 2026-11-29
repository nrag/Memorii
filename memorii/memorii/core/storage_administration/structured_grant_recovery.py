"""Independently seal a canonical terminal provider grant revocation."""

from __future__ import annotations

import hashlib
import tempfile
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.persistence.contracts import RuntimePublicationState, canonical_json_digest
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.semantic_ingestion.catalog_authority import structured_grant_state_record_id
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.operator_backup import backup_lifetime_guard, fsync_directory
from memorii.core.storage_administration.provider_authority_recovery import (
    ProviderAuthorityCoordinate,
    ProviderAuthorityInventory,
    pin_provider_authority_inventory,
    provider_authority_coordinate,
)
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import (
    InstallationRecoveryHead,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    RecoveryParticipantExpectation,
    SealedRecoveryHead,
    decode_recovery_json,
)
from memorii.stores.sqlite.control import ControlJournalChainError
from memorii.stores.sqlite.private_storage import ensure_private_directory, read_private_file, write_private_file

STRUCTURED_GRANT_REVOCATION_BINDING = "structured_grant_custody_revocation"
_DIGEST = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_PLAN_LIMIT = 256 << 10
StructuredGrantKind = Literal["source", "fact", "catalog_visibility"]


class StructuredGrantRecoveryEffect(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    prior: ProviderAuthorityCoordinate
    revoked: ProviderAuthorityCoordinate
    before_inventory: _DIGEST
    after_inventory: _DIGEST
    authority_count: int = Field(ge=1, strict=True)

    @model_validator(mode="after")
    def require_terminal_transition(self) -> Self:
        if (
            self.prior.terminally_revoked is not False or self.revoked.terminally_revoked is not True
            or self.prior.record_id_digest != self.revoked.record_id_digest
            or self.prior.grant_scope_digest != self.revoked.grant_scope_digest
        ):
            raise ValueError("structured grant recovery requires one exact terminal transition")
        return self

    def participant(self) -> RecoveryParticipantExpectation:
        return RecoveryParticipantExpectation(
            participant_id="provider-structured-grants", revision=self.authority_count,
            pre_state_digest=self.before_inventory, effect_digest=self.after_inventory,
        )


class StructuredGrantRecoveryPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    operation_id: str = Field(min_length=1, max_length=512)
    grant_kind: StructuredGrantKind
    grant_id: str = Field(min_length=1, max_length=512)
    predecessor: _DIGEST
    before_authority: _DIGEST
    prior_publication: RuntimePublicationState
    publication: RuntimePublicationState
    revoked_at: AwareDatetime
    effect: StructuredGrantRecoveryEffect

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))


def _inventory(inventory: ProviderAuthorityInventory | None) -> ProviderAuthorityInventory:
    if inventory is None:
        raise RecoveryAuthorityError("unsupported_configuration: recovery lacks retained provider authority")
    return inventory


def _replace_coordinate(
    inventory: ProviderAuthorityInventory, expected: ProviderAuthorityCoordinate, replacement: ProviderAuthorityCoordinate,
) -> ProviderAuthorityInventory:
    if expected not in inventory.records:
        raise RecoveryAuthorityError("needs_reconciliation: exact structured grant differs from retained authority")
    return ProviderAuthorityInventory(records=tuple(replacement if record == expected else record for record in inventory.records))


def _read_plan(path: Path) -> StructuredGrantRecoveryPlan | None:
    try:
        contents = read_private_file(path, limit=_PLAN_LIMIT + 1)
    except FileNotFoundError:
        return None
    if len(contents) > _PLAN_LIMIT:
        raise RecoveryAuthorityError("resource_exhausted: structured revoke plan exceeds its byte bound")
    return StructuredGrantRecoveryPlan.model_validate(decode_recovery_json(contents))


def require_exact_recovery_publication_suffix(
    owner: ReadGrantRecoveryOwner, pending: PendingRecoveryHead,
    prior: RuntimePublicationState, candidate: RuntimePublicationState,
) -> None:
    """Verify that only the signed maintenance publication advanced the local journal."""
    control = owner._service._control
    anchor = pending.prior_anchor
    if control.read_pending_intent(prior.repository_id) is not None:
        raise RecoveryAuthorityError("needs_reconciliation: recovery publication intent is unsettled")
    try:
        suffix = control.read_authenticated_journal_suffix(
            prior_ordinal=anchor.journal_ordinal, prior_tip=anchor.journal_tip,
            current_position=control.next_journal_position(), journal_verifier=owner._verify_pinned_journal_signature,
        )
    except ControlJournalChainError as exc:
        raise RecoveryAuthorityError("integrity_error: recovery publication lost its signed journal lineage") from exc
    old, new = prior.payload_digest(), candidate.payload_digest()
    prepared = False
    finalizations = 0
    closed = False
    for entry in suffix:
        if not prepared and (entry.operation, entry.before_digest, entry.after_digest) == ("publication_prepared", old, new):
            prepared = True
        elif prepared and not finalizations and (entry.operation, entry.before_digest, entry.after_digest) == ("publication_aborted", old, None):
            prepared = False
        elif prepared and not closed and entry.operation == "publication_finalized" and entry.after_digest == new and (
            entry.before_digest is None or (entry.before_digest == old and finalizations)
        ):
            finalizations += 1
            closed = entry.before_digest == old
        else:
            raise RecoveryAuthorityError("needs_reconciliation: unrelated history interrupts recovery publication")
    selected = control.read_publication_state(prior.repository_id)
    if selected != (candidate if prepared else prior) or (prepared and finalizations < 2):
        raise RecoveryAuthorityError("needs_reconciliation: recovery journal disagrees with its selected publication")


def revoke_structured_grant_with_recovery(
    owner: ReadGrantRecoveryOwner, *, grant_kind: StructuredGrantKind, grant_id: str,
    operation_id: str, capability: OwnerCapability,
) -> InstallationRecoveryHead:
    """Revoke one existing typed grant in stopped and sealed read-only maintenance."""
    if not 0 < len(operation_id) <= 512 or not 0 < len(grant_id) <= 512:
        raise ValueError("bounded operation and structured grant ids are required")
    service, custody, registry = owner._service, owner._custody, owner._registry
    require_owner_capability(service, capability)
    operations = owner._control / "structured-grant-recovery"
    path = operations / f"{hashlib.sha256(operation_id.encode()).hexdigest()}.json"
    record_id = structured_grant_state_record_id(grant_kind, grant_id)
    identity = hashlib.sha256(record_id.encode()).hexdigest()
    with (
        backup_lifetime_guard(service, exclusive=False),
        tempfile.TemporaryDirectory(prefix=".structured-grant-recovery-", dir=owner._control) as scratch,
        custody._writer_lease(), ExitStack() as pins,
    ):
        workspace = Path(scratch)
        current = custody._read()
        retained = owner._retained_grant_proof(workspace, current)
        pending = current if isinstance(current.payload, PendingRecoveryHead) else None
        plan = _read_plan(path)
        request = (operation_id, grant_kind, grant_id)
        if plan is not None and (plan.operation_id, plan.grant_kind, plan.grant_id) != request:
            raise RecoveryAuthorityError("conflict: operation id selects another structured revoke")
        with service._publication_fence(), registry.recovery_lease():
            if service._require_operational().mode != "read_only":
                raise RecoveryAuthorityError("conflict: structured revoke requires stopped read-only maintenance")
            registry.require_recovery_custody(custody._identity[0])
            denials = registry.recovery_snapshot()
            if denials.digest() != retained.denial_digest:
                raise RecoveryAuthorityError("needs_reconciliation: read grant denials changed")
            if pending is not None:
                payload = pending.payload
                if not isinstance(payload, PendingRecoveryHead) or plan is None or (
                    payload.operation != "grant" or payload.operation_digest != plan.digest() or payload.predecessor != plan.predecessor
                    or payload.participants != (plan.effect.participant(),)
                    or payload.prior_anchor.publication_digest != plan.prior_publication.payload_digest()
                ):
                    raise RecoveryAuthorityError("needs_reconciliation: independent pending head is outside structured revoke")
            intent = service._control.read_pending_intent(service._repository_id())
            if intent is not None:
                if pending is None or plan is None or (
                    intent.intent_id != plan.digest() or intent.operation_binding != STRUCTURED_GRANT_REVOCATION_BINDING
                    or intent.candidate_state != plan.publication or intent.expected_old_discriminator != plan.prior_publication.payload_digest()
                ):
                    raise RecoveryAuthorityError("needs_reconciliation: local publication is outside structured revoke")
                service.resolve_pending_publication()
            watermark = owner._maintenance_watermark(capability)
            inventory = _inventory(watermark.provider_authority)
            if pending is None:
                owner._require_retained_watermark(retained, watermark)
                target = next((row for row in inventory.records if row.record_id_digest == identity), None)
                if target is None or target.terminally_revoked is None:
                    raise RecoveryAuthorityError("denied: structured grant is outside retained authority")
                if target.terminally_revoked:
                    if plan is not None and target != plan.effect.revoked:
                        raise RecoveryAuthorityError("conflict: operation plan differs from sealed structured denial")
                    return current
                before = watermark
            else:
                assert plan is not None and isinstance(pending.payload, PendingRecoveryHead)
                require_exact_recovery_publication_suffix(owner, pending.payload, plan.prior_publication, plan.publication)
                before = watermark._replace(
                    publication=plan.prior_publication,
                    position=(retained.anchor.journal_ordinal + 1, retained.anchor.journal_tip),
                    provider_authority=(
                        _replace_coordinate(inventory, plan.effect.revoked, plan.effect.prior)
                        if watermark.publication == plan.publication else inventory
                    ),
                )
                owner._require_retained_watermark(retained, before)
                if before.digest() != plan.before_authority:
                    raise RecoveryAuthorityError("needs_reconciliation: structured revoke pre-state changed")
            if pending is not None and plan is not None and watermark.publication == plan.publication:
                applied = watermark
            else:
                service._verified_snapshot_locked()
                store = service.memory_plane_store()
                memory = MemoryPlaneService(record_store=PublishedMemoryPlaneStore(service, store))
                writers = SemanticWriterAdmissionStore(memory, bounded_preplanning_ownership_manifest())
                semantic = SemanticIngestionAtomicStore(memory, writers)
                revoked_at = datetime.now(UTC) if plan is None else plan.revoked_at
                try:
                    prepared = semantic.prepare_existing_structured_grant_revocation(
                        grant_kind=grant_kind, grant_id=grant_id, writer_binding=writers.commit_binding(writers.current()),
                        timestamp=revoked_at,
                    )
                except ValueError as exc:
                    raise RecoveryAuthorityError("denied: canonical structured grant or writer is unavailable") from exc
                prior, revoked = (provider_authority_coordinate(record) for record in (prepared.prior, prepared.replacement))
                previous = _inventory(before.provider_authority)
                after = _replace_coordinate(previous, prior, revoked)
                effect = StructuredGrantRecoveryEffect(
                    prior=prior, revoked=revoked, before_inventory=previous.digest(), after_inventory=after.digest(),
                    authority_count=len(previous.records),
                )

                def authorize(candidate: RuntimePublicationState) -> StructuredGrantRecoveryPlan:
                    nonlocal pending, plan
                    expected = StructuredGrantRecoveryPlan(
                        operation_id=operation_id, grant_kind=grant_kind, grant_id=grant_id,
                        predecessor=pending.payload.predecessor if pending is not None and isinstance(pending.payload, PendingRecoveryHead) else current.digest(),
                        before_authority=before.digest(), prior_publication=before.publication, publication=candidate,
                        revoked_at=revoked_at, effect=effect,
                    )
                    if plan is None:
                        contents = expected.model_dump_json().encode()
                        if len(contents) > _PLAN_LIMIT:
                            raise RecoveryAuthorityError("resource_exhausted: structured revoke plan exceeds its byte bound")
                        ensure_private_directory(operations)
                        write_private_file(path, contents, exclusive=True)
                        fsync_directory(owner._control)
                        plan = expected
                    elif plan != expected:
                        raise RecoveryAuthorityError("needs_reconciliation: exact structured revoke plan changed")
                    if pending is None:
                        pending = owner._sign(PendingRecoveryHead(
                            predecessor=plan.predecessor, prior_anchor=retained.anchor, operation="grant",
                            operation_digest=plan.digest(), participants=(effect.participant(),),
                        ))
                        custody._prepare_locked(pending)
                    return plan

                service._publish_structured_grant_revocation_in_fence(
                    prepared, memory_store=store, custody=custody, authorize_candidate=authorize,
                )
                applied = owner._maintenance_watermark(capability)
            assert plan is not None and pending is not None and isinstance(pending.payload, PendingRecoveryHead)
            require_exact_recovery_publication_suffix(owner, pending.payload, plan.prior_publication, plan.publication)
            if (
                applied.publication != plan.publication or applied.state != before.state
                or _inventory(applied.provider_authority).digest() != plan.effect.after_inventory
                or applied._replace(publication=before.publication, position=before.position, provider_authority=before.provider_authority) != before
            ):
                raise RecoveryAuthorityError("needs_reconciliation: committed structured denial differs from its plan")
            observed = pin_provider_authority_inventory(service, applied.publication)
            if plan.effect.revoked not in observed.records:
                raise RecoveryAuthorityError("needs_reconciliation: exact terminal structured row is unavailable")
            pinned = owner._pin_control(pins)
        anchor = owner._retain_bundle(workspace, pinned, applied, denials, receipt_issuer=retained.receipt_issuer)
        successor = owner._sign(SealedRecoveryHead(
            anchor=anchor, predecessor=plan.predecessor, pending_digest=pending.digest(),
            operation_digest=plan.digest(), outcome="applied",
        ))
        with service._publication_fence(), registry.recovery_lease():
            if owner._maintenance_watermark(capability) != applied or registry.recovery_snapshot() != denials:
                raise RecoveryAuthorityError("conflict: authority changed before structured revoke seal")
            pinned.require_current(service, applied.publication)
            custody._seal_locked(successor, effects={"provider-structured-grants": plan.effect.after_inventory})
        return successor

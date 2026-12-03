"""Independently seal native memory deployments and scoped recall grants."""

from __future__ import annotations

import hashlib
import tempfile
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.harness_state.native_memory_authority import (
    NativeMemoryAuthority,
    NativeMemoryDeployment,
    NativeMemoryDeploymentRequest,
    NativeMemoryGrant,
)
from memorii.core.harness_state.native_preference_authority import (
    NativePreferenceAuthority,
    NativePreferenceGrant,
    NativePreferenceGrantRequest,
)
from memorii.core.harness_state.native_processing_authority import NativeProcessingAuthority, NativeProcessingGrant
from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.persistence.contracts import RuntimePublicationState, canonical_json_digest
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.persistence.runtime_repository import RuntimeStateRepository
from memorii.core.semantic_ingestion.catalog_authority import (
    ThreePredicateSeedCatalogAuthorityRepository,
    structured_grant_state_record_id,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import native_bootstrap_package_digest
from memorii.core.storage_administration.active_authority import ActiveAuthorityCommitments, ActiveAuthorityTransition
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.operator_backup import backup_lifetime_guard, fsync_directory
from memorii.core.storage_administration.provider_authority_recovery import (
    ProviderAuthorityCoordinate,
    ProviderAuthorityInventory,
    pin_provider_authority_inventory,
    provider_authority_coordinate,
    require_exact_provider_grant_issuance,
)
from memorii.core.storage_administration.provider_serving_lease import provider_lifetime_lease
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner, RecoveryWatermark
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    InstallationRecoveryHead,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    RecoveryParticipantExpectation,
    SealedRecoveryHead,
    decode_recovery_json,
)
from memorii.core.storage_administration.replacement_restore import (
    HistoricalReplayConfiguration,
    load_replacement_activation_for_authority,
    require_replacement_live_writer_enrollment,
    verify_replacement_marker_semantics,
)
from memorii.core.storage_administration.revoked_identity_view import identities_from_suppression_records
from memorii.core.storage_administration.structured_grant_recovery import require_exact_recovery_publication_suffix
from memorii.stores.sqlite.private_storage import ensure_private_directory, read_private_file, write_private_file

_OWNER = "native-memory-authority"
_PLAN_LIMIT = 64 << 10
_DIGEST = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_DEPLOYMENT = "deployment.json"
_PROVIDER_GRANTS = "provider-structured-grants"
NATIVE_RECALL_GRANT_PUBLICATION_BINDING = "recovered_native_recall_grant_issuance"


class RecoveredNativeRecallGrantPublication(BaseModel):
    """Exact SQL and signed-file effects of stopped replacement configuration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    operation_id: str = Field(min_length=1, max_length=512)
    predecessor: _DIGEST
    before_watermark: _DIGEST
    prior_publication: RuntimePublicationState
    candidate: RuntimePublicationState
    deployment: NativeMemoryDeployment
    issued: tuple[ProviderAuthorityCoordinate, ProviderAuthorityCoordinate]
    selected_before: _DIGEST
    provider_before: _DIGEST
    provider_after: _DIGEST
    active_transition: ActiveAuthorityTransition

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    def participants(self) -> tuple[RecoveryParticipantExpectation, RecoveryParticipantExpectation]:
        return (
            RecoveryParticipantExpectation(
                participant_id=_OWNER, revision=1,
                pre_state_digest=self.active_transition.before.digest(),
                effect_digest=self.active_transition.after.digest(),
            ),
            RecoveryParticipantExpectation(
                participant_id=_PROVIDER_GRANTS, revision=self.prior_publication.vector.memory_write_revision,
                pre_state_digest=self.provider_before, effect_digest=self.provider_after,
            ),
        )


class _NativeGrantPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    operation_id: str = Field(min_length=1, max_length=512)
    predecessor: str = Field(pattern=r"^[0-9a-f]{64}$")
    watermark_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    grant: NativeMemoryGrant | NativePreferenceGrant | NativeProcessingGrant
    active_transition: ActiveAuthorityTransition

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    def participant(self) -> RecoveryParticipantExpectation:
        before = self.active_transition.before.native_memory
        after = self.active_transition.after.native_memory
        if after is None or before == after or (before is None and not isinstance(self.grant, NativePreferenceGrant)):
            raise RecoveryAuthorityError("integrity_error: native grant must change its exact authority inventory")
        if before is None:
            before = canonical_json_digest({"native_memory": None})
        return RecoveryParticipantExpectation(participant_id=_OWNER, revision=1, pre_state_digest=before, effect_digest=after)


def _require_catalog_read_grants(watermark: RecoveryWatermark, grant: NativeMemoryGrant) -> None:
    inventory = watermark.provider_authority
    if inventory is None:
        raise RecoveryAuthorityError("denied: sealed native recall lacks canonical provider authority")
    authority = grant.deployment.structured_read_authority()
    active = {
        item.record_id_digest: item.grant_scope_digest
        for item in inventory.records
        if item.source_kind == "semantic_ingestion_structured_grant_state" and item.terminally_revoked is False
    }
    for kind, scope in (("fact", authority.fact_grant), ("catalog_visibility", authority.catalog_visibility_grant)):
        identity = structured_grant_state_record_id(kind, scope.grant_id)
        if active.get(hashlib.sha256(identity.encode()).hexdigest()) != canonical_json_digest(scope.model_dump(mode="json")):
            raise RecoveryAuthorityError("denied: exact native recall fact or catalog grant is unavailable")


def _matches_seal(
    head: InstallationRecoveryHead, plan: _NativeGrantPlan | RecoveredNativeRecallGrantPublication,
) -> bool:
    return isinstance(head.payload, SealedRecoveryHead) and (
        head.payload.outcome == "applied" and head.payload.operation_digest == plan.digest()
        and head.payload.predecessor == plan.predecessor
    )


def record_native_recovery_receipt(path: Path, custody: IndependentRecoveryCustody, seal: InstallationRecoveryHead) -> None:
    """Durably record an exact signed native authority transition for retry."""
    try:
        observed = InstallationRecoveryHead.model_validate(decode_recovery_json(read_private_file(path, limit=_PLAN_LIMIT)))
    except FileNotFoundError:
        write_private_file(path, seal.model_dump_json().encode(), exclusive=True)
    else:
        custody._verify(observed)
        if observed != seal:
            raise RecoveryAuthorityError("integrity_error: native recall grant receipt differs from its seal")


def _deployment_effect_inventory(
    owner: ReadGrantRecoveryOwner, plan: RecoveredNativeRecallGrantPublication, retained: ProviderAuthorityInventory,
) -> ProviderAuthorityInventory:
    observed = pin_provider_authority_inventory(owner._service, plan.candidate)
    issued_ids = {row.record_id_digest for row in plan.issued}
    before = ProviderAuthorityInventory(records=tuple(
        row for row in observed.records if row.record_id_digest not in issued_ids
    ))
    successor = require_exact_provider_grant_issuance(retained, before, observed, plan.issued)
    if (before.digest(), retained.digest(), successor.digest()) != (
        plan.selected_before, plan.provider_before, plan.provider_after,
    ):
        raise RecoveryAuthorityError("needs_reconciliation: native deployment provider inventory changed")
    return successor


def configure_recovered_native_memory(
    owner: ReadGrantRecoveryOwner, request: NativeMemoryDeploymentRequest, *, operation_id: str,
    capability: OwnerCapability, historical_replay: HistoricalReplayConfiguration,
) -> NativeMemoryDeployment:
    """Configure exact recall-only provider authority on a stopped semantic replacement."""
    if not 0 < len(operation_id) <= 512:
        raise ValueError("native memory configuration requires a bounded operation id")
    service, custody, registry = owner._service, owner._custody, owner._registry
    require_owner_capability(service, capability)
    authority = NativeMemoryAuthority(service)
    package_digest = native_bootstrap_package_digest()
    catalog = ThreePredicateSeedCatalogAuthorityRepository().resolve_base()
    operations = owner._control / "native-memory-deployment-recovery"
    stem = hashlib.sha256(operation_id.encode()).hexdigest()
    path, receipt = operations / f"{stem}.json", operations / f"{stem}.receipt.json"
    with (
        provider_lifetime_lease(service.installation_root, exclusive=True),
        backup_lifetime_guard(service, exclusive=False),
        tempfile.TemporaryDirectory(prefix=".native-deployment-recovery-", dir=owner._control) as scratch,
        custody._writer_lease(), ExitStack() as pins,
    ):
        workspace = Path(scratch)
        current = custody._read()
        retained = owner._retained_grant_proof(workspace, current)
        provider, commitments = retained.provider_authority, retained.active_authority
        if provider is None or commitments is None or retained.replacement_activation is None:
            raise RecoveryAuthorityError("denied: native configuration requires independently retained replacement authority")
        try:
            plan = RecoveredNativeRecallGrantPublication.model_validate(
                decode_recovery_json(read_private_file(path, limit=_PLAN_LIMIT)),
            )
        except FileNotFoundError:
            plan = None
        if plan is not None and (
            plan.operation_id != operation_id
            or plan.deployment.model_dump(include=set(NativeMemoryDeploymentRequest.model_fields)) != request.model_dump()
            or (plan.deployment.package_digest, plan.deployment.catalog_digest) != (package_digest, catalog.catalog_digest)
        ):
            raise RecoveryAuthorityError("conflict: native memory configuration differs from the reviewed operation")
        pending_authority = current.payload if isinstance(current.payload, PendingRecoveryHead) else None
        pending = current if pending_authority is not None else None
        predecessor = current.digest() if pending_authority is None else pending_authority.predecessor
        with service._publication_fence(), registry.recovery_lease():
            state = service._require_operational()
            if state.mode != "read_only" or state.pending_epoch_increments:
                raise RecoveryAuthorityError("denied: native configuration requires stopped, settled read-only maintenance")
            registry.require_recovery_custody(custody._identity[0])
            denials = registry.recovery_snapshot()
            if denials.digest() != retained.denial_digest:
                raise RecoveryAuthorityError("needs_reconciliation: read denials changed before native configuration")
            if pending_authority is not None and (
                plan is None or pending_authority.operation != "grant" or pending_authority.operation_digest != plan.digest()
                or pending_authority.predecessor != plan.predecessor or pending_authority.participants != plan.participants()
                or pending_authority.prior_anchor != retained.anchor or retained.publication != plan.prior_publication
            ):
                raise RecoveryAuthorityError("needs_reconciliation: another independent operation owns the pending head")
            intent = service._control.read_pending_intent(service._repository_id())
            if intent is not None:
                if pending is None or plan is None or (
                    intent.intent_id != plan.digest() or intent.operation_binding != NATIVE_RECALL_GRANT_PUBLICATION_BINDING
                    or intent.candidate_state != plan.candidate
                    or intent.expected_old_discriminator != plan.prior_publication.payload_digest()
                ):
                    raise RecoveryAuthorityError("needs_reconciliation: another operation owns the pending publication")
                service.resolve_pending_publication()
            state, publication = service.current_publication_in_fence()
            marker = load_replacement_activation_for_authority(
                service, installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            if (
                marker is None or marker.semantic_proof is None or marker.activation_journal != retained.replacement_activation
                or marker.plan.custody_id != retained.anchor.custody_id or marker.receipt_issuer is None
                or marker.receipt_issuer != retained.receipt_issuer or retained.writer_witness is None
                or marker.semantic_writer_witness_digest != retained.writer_witness.digest()
            ):
                raise RecoveryAuthorityError("denied: native configuration requires the sealed semantic replacement")
            require_replacement_live_writer_enrollment(service, publication)
            previous = authority._load(_DEPLOYMENT)
            if pending_authority is None:
                before = owner._maintenance_watermark(capability)
                owner._require_retained_watermark(retained, before)
                if plan is not None and previous == plan.deployment:
                    if _matches_seal(current, plan):
                        record_native_recovery_receipt(receipt, custody, current)
                        return plan.deployment
                    try:
                        issued_seal = InstallationRecoveryHead.model_validate(
                            decode_recovery_json(read_private_file(receipt, limit=_PLAN_LIMIT)),
                        )
                    except FileNotFoundError:
                        pass
                    else:
                        custody._verify(issued_seal)
                        if not _matches_seal(issued_seal, plan):
                            raise RecoveryAuthorityError("integrity_error: native deployment receipt differs from its plan")
                        return plan.deployment
                if previous is not None:
                    raise RecoveryAuthorityError("conflict: replacement native memory is already configured")
            else:
                assert plan is not None
                require_exact_recovery_publication_suffix(owner, pending_authority, plan.prior_publication, plan.candidate)
                after_inventory = _deployment_effect_inventory(owner, plan, provider) if publication == plan.candidate else provider
                watermark = owner._watermark_in_fence(state, publication, verified_provider_authority=after_inventory)
                before = watermark._replace(
                    publication=plan.prior_publication, position=(retained.anchor.journal_ordinal + 1, retained.anchor.journal_tip),
                    provider_authority=provider,
                )
                owner._require_retained_watermark(retained, before, planned_active_change=True)
                if before.digest() != plan.before_watermark:
                    raise RecoveryAuthorityError("needs_reconciliation: native deployment predecessor changed")
                plan.active_transition.require_current_partial(service, publication, retained=commitments)
                if previous not in (None, plan.deployment):
                    raise RecoveryAuthorityError("needs_reconciliation: pending native deployment file changed")
            if pending is None or plan is None or publication != plan.candidate:
                if previous is not None:
                    raise RecoveryAuthorityError("needs_reconciliation: native deployment file predates its SQL effect")
                verified = verify_replacement_marker_semantics(
                    service, marker, historical_replay, owner._public_key, current_publication=publication,
                )
                if verified is None:
                    raise RecoveryAuthorityError("denied: native deployment lacks a verified semantic writer")
                issued_at = datetime.now(UTC) if plan is None else plan.deployment.issued_at
                deployment = authority._plan_deployment(
                    request, publication, package_digest=package_digest, catalog_digest=catalog.catalog_digest, issued_at=issued_at,
                )
                store = service.memory_plane_store()
                plane = MemoryPlaneService(record_store=PublishedMemoryPlaneStore(service, store))
                replay = {"typed_value_registry_history": historical_replay.registry_history,
                          "observation_activation_target": historical_replay.activation_target}
                writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest(), **replay)
                atomic = SemanticIngestionAtomicStore(plane, writers, **replay)
                atomic.bind_recovered_observation_runtime(
                    prefix=verified.prefix, governance=verified.governance, recovery_id=marker.plan.digest(), verification_only=True,
                )
                prepared = atomic.prepare_recovered_native_recall_grants(
                    deployment.structured_read_authority(), task_id=deployment.task_id,
                    deployment_digest=deployment.deployment_id, timestamp=issued_at,
                )
                fact, visibility = prepared.records
                issued = provider_authority_coordinate(fact), provider_authority_coordinate(visibility)
                selected = pin_provider_authority_inventory(service, publication)
                expected_selected = ProviderAuthorityInventory(records=tuple(
                    sorted((*selected.records, *issued), key=lambda row: row.record_id_digest)
                ))
                successor_provider = require_exact_provider_grant_issuance(provider, selected, expected_selected, issued)
                transition = ActiveAuthorityTransition(
                    before=commitments, after=ActiveAuthorityCommitments.capture(
                        service, publication, planned_files={f"{_OWNER}/{_DEPLOYMENT}": authority._signed_payload(deployment)},
                    ),
                )

                def authorize(candidate: RuntimePublicationState) -> RecoveredNativeRecallGrantPublication:
                    nonlocal plan, pending
                    expected = RecoveredNativeRecallGrantPublication(
                        operation_id=operation_id, predecessor=predecessor,
                        before_watermark=before.digest(), prior_publication=publication, candidate=candidate,
                        deployment=deployment, issued=issued, selected_before=selected.digest(),
                        provider_before=provider.digest(), provider_after=successor_provider.digest(), active_transition=transition,
                    )
                    if plan is None:
                        ensure_private_directory(operations)
                        write_private_file(path, expected.model_dump_json().encode(), exclusive=True)
                        fsync_directory(operations)
                        fsync_directory(owner._control)
                        plan = expected
                    elif plan != expected:
                        raise RecoveryAuthorityError("needs_reconciliation: exact native deployment plan changed")
                    if pending is None:
                        pending = owner._sign(PendingRecoveryHead(
                            predecessor=plan.predecessor, prior_anchor=retained.anchor, operation="grant",
                            operation_digest=plan.digest(), participants=plan.participants(),
                        ))
                        custody._prepare_locked(pending)
                    return plan

                with atomic.recovered_native_recall_publication(prepared):
                    service._publish_recovered_native_recall_grants_in_fence(
                        prepared, memory_store=store, custody=custody, authorize_candidate=authorize,
                    )
            assert plan is not None and pending is not None and isinstance(pending.payload, PendingRecoveryHead)
            require_exact_recovery_publication_suffix(owner, pending.payload, plan.prior_publication, plan.candidate)
            selected_provider = _deployment_effect_inventory(owner, plan, provider)
            applied = owner._watermark_in_fence(state, plan.candidate, verified_provider_authority=selected_provider)
            if applied._replace(publication=before.publication, position=before.position, provider_authority=provider) != before:
                raise RecoveryAuthorityError("needs_reconciliation: native configuration changed unrelated authority")
            if previous is None:
                authority._store(_DEPLOYMENT, plan.deployment, exclusive=True)
                fsync_directory(owner._control)
            plan.active_transition.after.require_current(service, plan.candidate)
            pinned = owner._pin_control(pins)
        anchor = owner._retain_bundle(workspace, pinned, applied, denials, receipt_issuer=retained.receipt_issuer)
        successor = owner._sign(SealedRecoveryHead(
            anchor=anchor, outcome="applied", predecessor=plan.predecessor,
            pending_digest=pending.digest(), operation_digest=plan.digest(),
        ))
        with service._publication_fence(), registry.recovery_lease():
            require_exact_recovery_publication_suffix(owner, pending.payload, plan.prior_publication, plan.candidate)
            latest = _deployment_effect_inventory(owner, plan, provider)
            state, publication = service.current_publication_in_fence()
            if (
                owner._watermark_in_fence(state, publication, verified_provider_authority=latest) != applied
                or registry.recovery_snapshot() != denials
            ):
                raise RecoveryAuthorityError("conflict: native deployment authority advanced before its seal")
            pinned.require_current(service, plan.candidate)
            # A later maintenance seal may supersede this head before the caller retries.
            record_native_recovery_receipt(receipt, custody, successor)
            custody._seal_locked(successor, effects={item.participant_id: item.effect_digest for item in plan.participants()})
        return plan.deployment


def issue_native_memory_recall_with_recovery(
    owner: ReadGrantRecoveryOwner, command_grant_id: str, *, operation_id: str, capability: OwnerCapability,
) -> NativeMemoryGrant:
    """Apply one exact recall-only grant on a sealed active deployment."""
    grant = _issue_native_grant_with_recovery(
        owner, command_grant_id, operation_id=operation_id, capability=capability,
    )
    assert isinstance(grant, NativeMemoryGrant)
    return grant


def issue_native_preference_recall_with_recovery(
    owner: ReadGrantRecoveryOwner, request: NativePreferenceGrantRequest, *,
    operation_id: str, capability: OwnerCapability,
) -> NativePreferenceGrant:
    """Seal recall of current confirmed preferences for one exact chat."""
    if request.permissions != ("preference_read",):
        raise RecoveryAuthorityError("denied: registered native preference grants support recall only")
    grant = _issue_native_grant_with_recovery(
        owner, request.command_grant_id, operation_id=operation_id, capability=capability, preference=request,
    )
    assert isinstance(grant, NativePreferenceGrant)
    return grant


def issue_native_preference_writer_with_recovery(
    owner: ReadGrantRecoveryOwner, request: NativePreferenceGrantRequest, *,
    operation_id: str, capability: OwnerCapability,
) -> NativePreferenceGrant:
    """Seal candidate or confirmation permission for one exact holder chat."""
    if not set(request.permissions) <= {"preference_candidate", "preference_confirm"}:
        raise RecoveryAuthorityError("denied: preference writer grants require exact write permissions")
    grant = _issue_native_grant_with_recovery(
        owner, request.command_grant_id, operation_id=operation_id, capability=capability, preference=request,
    )
    assert isinstance(grant, NativePreferenceGrant)
    return grant


def issue_native_processing_with_recovery(
    owner: ReadGrantRecoveryOwner, command_grant_id: str, *, operation_id: str, capability: OwnerCapability,
) -> NativeProcessingGrant:
    """Seal a separate local processing permission after its canonical source grant."""
    grant = _issue_native_grant_with_recovery(
        owner, command_grant_id, operation_id=operation_id, capability=capability, processing=True,
    )
    assert isinstance(grant, NativeProcessingGrant)
    return grant


def _issue_native_grant_with_recovery(
    owner: ReadGrantRecoveryOwner, command_grant_id: str, *, operation_id: str, capability: OwnerCapability,
    preference: NativePreferenceGrantRequest | None = None, processing: bool = False,
) -> NativeMemoryGrant | NativePreferenceGrant | NativeProcessingGrant:
    if not command_grant_id or not 0 < len(operation_id) <= 512:
        raise ValueError("command grant and bounded native memory operation id are required")
    service, custody, registry = owner._service, owner._custody, owner._registry
    require_owner_capability(service, capability)
    authority = NativeMemoryAuthority(service)
    operations = owner._control / "native-memory-recovery"
    stem = hashlib.sha256(operation_id.encode()).hexdigest()
    plan_path = operations / f"{stem}.json"
    receipt_path = operations / f"{stem}.receipt.json"

    with (
        backup_lifetime_guard(service, exclusive=False),
        tempfile.TemporaryDirectory(prefix=".native-memory-recovery-", dir=owner._control) as scratch,
        custody._writer_lease(), ExitStack() as pins,
    ):
        workspace = Path(scratch)
        current = custody._read()
        retained = owner._retained_grant_proof(workspace, current)
        if retained.active_authority is None:
            raise RecoveryAuthorityError("denied: native recall issuance requires an active custody seal")
        with service._publication_fence(), registry.recovery_lease():
            watermark = owner._settled_watermark(capability, read_only=False)
            if watermark.state.mode != "active" or watermark.state.pending_epoch_increments:
                raise RecoveryAuthorityError("denied: native recall issuance requires settled active authority")
            if retained.replacement_activation is not None:
                publication = watermark.publication
                marker = load_replacement_activation_for_authority(
                    service, installation_id=publication.installation_id, repository_id=publication.repository_id,
                )
                if marker is None or marker.semantic_proof is None or marker.activation_journal != retained.replacement_activation:
                    raise RecoveryAuthorityError("denied: native recall issuance requires its sealed semantic replacement")
                if processing and (
                    retained.writer_witness is None or retained.receipt_issuer is None
                    or marker.plan.custody_id != retained.anchor.custody_id
                    or marker.receipt_issuer != retained.receipt_issuer
                    or marker.semantic_writer_witness_digest != retained.writer_witness.digest()
                ):
                    raise RecoveryAuthorityError("denied: native processing requires the sealed replacement writer")
            elif processing and retained.writer_witness is None:
                raise RecoveryAuthorityError("denied: native processing requires a sealed primary writer")
            service._verified_snapshot_locked()
            if processing:
                require_replacement_live_writer_enrollment(service, watermark.publication)
            registry.require_recovery_custody(custody._identity[0])
            try:
                plan = _NativeGrantPlan.model_validate(decode_recovery_json(read_private_file(plan_path, limit=_PLAN_LIMIT)))
            except FileNotFoundError:
                plan = None
            if plan is not None and (
                plan.operation_id != operation_id or plan.grant.command_grant_id != command_grant_id
                or (isinstance(plan.grant, NativeProcessingGrant) != processing)
                or (isinstance(plan.grant, NativePreferenceGrant) != (preference is not None))
            ):
                raise RecoveryAuthorityError("conflict: operation id identifies another native grant purpose or scope")
            if processing:
                processing_authority = NativeProcessingAuthority(service)
                if isinstance(current.payload, PendingRecoveryHead) and plan is not None and isinstance(plan.grant, NativeProcessingGrant):
                    # The pending signature and pinned watermark are checked before any effect.
                    grant = plan.grant
                else:
                    grant = processing_authority._plan_grant(
                        command_grant_id, state=watermark.state, publication=watermark.publication,
                    )
                    task = RuntimeStateRepository(service.partition()).get_task(grant.deployment.task_id)
                    revoked = identities_from_suppression_records(record for group in watermark.suppressions for record in group)
                    if task is None or task.lifecycle != "active" or task.principal != grant.deployment.principal or task.task_id in revoked.tasks:
                        raise RecoveryAuthorityError("denied: native processing requires the exact active unsuppressed task")
                name = processing_authority._grant_file(grant.grant_id)
                previous = processing_authority._load(name)
                signed = processing_authority._signed_payload(grant)
            elif preference is None:
                grant = authority._plan_grant(
                    command_grant_id, ("recall",), state=watermark.state, publication=watermark.publication,
                )
                _require_catalog_read_grants(watermark, grant)
                name = authority._grant_file(grant.grant_id)
                previous = authority._load(name)
                signed = authority._signed_payload(grant)
            else:
                preference_authority = NativePreferenceAuthority(service)
                grant = preference_authority._plan_grant(preference, state=watermark.state, publication=watermark.publication)
                path = preference_authority._file(grant.grant_id)
                name = path.name
                previous = preference_authority._load(path)
                signed = preference_authority._signed_payload(grant)
            registry.require_current(f"read:{grant.credential_id}", 1)
            registry.require_current(grant.grant_id, 1)
            if isinstance(current.payload, SealedRecoveryHead):
                owner._require_ordinary_watermark(retained, watermark)
                if plan is not None and _matches_seal(current, plan):
                    if previous != plan.grant or grant != plan.grant:
                        raise RecoveryAuthorityError("needs_reconciliation: sealed native recall grant changed")
                    record_native_recovery_receipt(receipt_path, custody, current)
                    return grant
                if plan is not None and previous == grant == plan.grant:
                    try:
                        receipt = InstallationRecoveryHead.model_validate(
                            decode_recovery_json(read_private_file(receipt_path, limit=_PLAN_LIMIT)),
                        )
                    except FileNotFoundError:
                        receipt = None
                    if receipt is not None:
                        custody._verify(receipt)
                        if not _matches_seal(receipt, plan):
                            raise RecoveryAuthorityError("integrity_error: native recall grant receipt differs from its plan")
                        return grant
                if previous is not None:
                    raise RecoveryAuthorityError("conflict: native recall grant was already issued")
                expected = _NativeGrantPlan(
                    operation_id=operation_id, predecessor=current.digest(), watermark_digest=watermark.digest(),
                    grant=grant, active_transition=ActiveAuthorityTransition(
                        before=retained.active_authority,
                        after=ActiveAuthorityCommitments.capture(
                            service, watermark.publication,
                            planned_files={f"{_OWNER}/{name}": signed},
                        ),
                    ),
                )
                if plan is None:
                    ensure_private_directory(operations)
                    write_private_file(plan_path, expected.model_dump_json().encode(), exclusive=True)
                    plan = expected
                elif plan != expected:
                    raise RecoveryAuthorityError("conflict: exact native recall grant predecessor changed")
                fsync_directory(operations)
                fsync_directory(owner._control)
                pending = owner._sign(PendingRecoveryHead(
                    predecessor=plan.predecessor, prior_anchor=retained.anchor, operation="grant",
                    operation_digest=plan.digest(), participants=(plan.participant(),),
                ))
                custody._prepare_locked(pending)
            else:
                pending = current
                if plan is None:
                    raise RecoveryAuthorityError("needs_reconciliation: exact pending native recall grant is unavailable")
            payload = pending.payload
            if not isinstance(payload, PendingRecoveryHead) or (
                payload.operation != "grant" or payload.operation_digest != plan.digest()
                or payload.predecessor != plan.predecessor or payload.participants != (plan.participant(),)
                or plan.watermark_digest != watermark.digest() or plan.grant != grant or previous not in (None, grant)
            ):
                raise RecoveryAuthorityError("needs_reconciliation: pending operation differs from this native recall grant")
            plan.active_transition.require_current_partial(service, watermark.publication, retained=retained.active_authority)
            owner._require_ordinary_watermark(retained, watermark, planned_active_change=True)
            if previous is None:
                ensure_private_directory(authority._root)
                write_private_file(authority._root / name, signed, exclusive=True)
            else:
                fsync_directory(authority._root)
            plan.active_transition.after.require_current(service, watermark.publication)
            denials = registry.recovery_snapshot()
            pinned = owner._pin_control(pins)
        anchor = owner._retain_bundle(workspace, pinned, watermark, denials, receipt_issuer=retained.receipt_issuer)
        successor = owner._sign(SealedRecoveryHead(
            anchor=anchor, outcome="applied", predecessor=plan.predecessor,
            pending_digest=pending.digest(), operation_digest=plan.digest(),
        ))
        with service._publication_fence(), registry.recovery_lease():
            if owner._settled_watermark(capability, read_only=False) != watermark or registry.recovery_snapshot() != denials:
                raise RecoveryAuthorityError("conflict: native recall grant authority advanced before its seal")
            pinned.require_current(service, watermark.publication)
            record_native_recovery_receipt(receipt_path, custody, successor)
            custody._seal_locked(successor, effects={_OWNER: plan.participant().effect_digest})
        return grant

"""Seal one enrolled native source grant on a stopped semantic replacement."""

from __future__ import annotations

import hashlib
import tempfile
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.native_memory_authority import NativeMemoryAuthority, NativeMemoryDeployment
from memorii.core.harness_state.native_sources import native_source_ingress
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
    ResolvedStructuredSubmissionAuthority,
    SourceScopeGrant,
    StructuredGrantState,
    ThreePredicateSeedCatalogAuthorityRepository,
    structured_grant_state_record_id,
)
from memorii.core.storage_administration.native_memory_recovery import record_native_recovery_receipt
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.operator_backup import backup_lifetime_guard, fsync_directory
from memorii.core.storage_administration.provider_authority_recovery import (
    ProviderAuthorityCoordinate,
    ProviderAuthorityInventory,
    pin_provider_authority_inventory,
    provider_authority_coordinate,
    require_exact_native_processing_source_grant_issuance,
)
from memorii.core.storage_administration.provider_serving_lease import provider_lifetime_lease
from memorii.core.storage_administration.recovery_authority import (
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

if TYPE_CHECKING:
    from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner


NATIVE_PROCESSING_SOURCE_GRANT_PUBLICATION_BINDING = "recovered_native_processing_source_grant"
_PLAN_LIMIT = 64 << 10
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class RecoveredNativeProcessingSourceGrantPublication(BaseModel):
    """Bind the independently pending transition to the exact local candidate."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    operation_id: str = Field(min_length=1, max_length=512)
    command_grant_id: str = Field(min_length=1, max_length=512)
    deployment_id: _Digest
    issued_at: AwareDatetime
    predecessor: _Digest
    before_watermark: _Digest
    prior_publication: RuntimePublicationState
    candidate: RuntimePublicationState
    source: SourceScopeGrant
    issued: ProviderAuthorityCoordinate
    selected_before: _Digest
    provider_before: _Digest
    provider_after: _Digest

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    def participant(self) -> RecoveryParticipantExpectation:
        return RecoveryParticipantExpectation(
            participant_id="provider-structured-grants", revision=self.prior_publication.vector.memory_write_revision,
            pre_state_digest=self.provider_before, effect_digest=self.provider_after,
        )


def _read_plan(path: Path) -> RecoveredNativeProcessingSourceGrantPublication | None:
    try:
        raw = read_private_file(path, limit=_PLAN_LIMIT + 1)
    except FileNotFoundError:
        return None
    if len(raw) > _PLAN_LIMIT:
        raise RecoveryAuthorityError("resource_exhausted: native processing source plan exceeds its byte bound")
    return RecoveredNativeProcessingSourceGrantPublication.model_validate(decode_recovery_json(raw))


def _matches_seal(head: InstallationRecoveryHead, plan: RecoveredNativeProcessingSourceGrantPublication) -> bool:
    return isinstance(head.payload, SealedRecoveryHead) and (
        head.payload.outcome == "applied" and head.payload.operation_digest == plan.digest()
        and head.payload.predecessor == plan.predecessor
    )


def _planned_submission(
    deployment: NativeMemoryDeployment, source: SourceScopeGrant,
) -> ResolvedStructuredSubmissionAuthority:
    read = deployment.structured_read_authority()
    return ResolvedStructuredSubmissionAuthority(
        authenticated=read.authenticated, source_grant=source,
        fact_grant=read.fact_grant, catalog_visibility_grant=read.catalog_visibility_grant,
        catalog=ThreePredicateSeedCatalogAuthorityRepository().resolve_base(expected_catalog_digest=deployment.catalog_digest),
    )


def _effect_inventory(
    owner: ReadGrantRecoveryOwner, plan: RecoveredNativeProcessingSourceGrantPublication,
    retained: ProviderAuthorityInventory,
) -> ProviderAuthorityInventory:
    service = owner._service
    observed = pin_provider_authority_inventory(service, plan.candidate)
    issued = service.memory_plane_store().get_record(structured_grant_state_record_id("source", plan.source.grant_id))
    if issued is None or provider_authority_coordinate(issued) != plan.issued:
        raise RecoveryAuthorityError("needs_reconciliation: published native processing grant is missing or changed")
    before = ProviderAuthorityInventory(records=tuple(
        row for row in observed.records if row.record_id_digest != plan.issued.record_id_digest
    ))
    successor = require_exact_native_processing_source_grant_issuance(
        retained, before, observed, issued, deployment_digest=plan.deployment_id,
    )
    if (before.digest(), retained.digest(), successor.digest()) != (
        plan.selected_before, plan.provider_before, plan.provider_after,
    ):
        raise RecoveryAuthorityError("needs_reconciliation: native processing changed unrelated provider authority")
    return successor


def issue_recovered_native_processing_source_grant(
    owner: ReadGrantRecoveryOwner, command_grant_id: str, *, operation_id: str,
    capability: OwnerCapability, historical_replay: HistoricalReplayConfiguration,
) -> SourceScopeGrant:
    """Issue the SQL source prerequisite without authorizing the native worker."""
    if not 0 < len(operation_id) <= 512 or not 0 < len(command_grant_id) <= 512:
        raise ValueError("bounded native processing operation and command grant ids are required")
    service, custody, registry = owner._service, owner._custody, owner._registry
    require_owner_capability(service, capability)
    authority = NativeMemoryAuthority(service)
    operations = owner._control / "native-processing-source-recovery"
    stem = hashlib.sha256(operation_id.encode()).hexdigest()
    path, receipt = operations / f"{stem}.json", operations / f"{stem}.receipt.json"
    with (
        provider_lifetime_lease(service.installation_root, exclusive=True),
        backup_lifetime_guard(service, exclusive=False),
        tempfile.TemporaryDirectory(prefix=".native-processing-source-recovery-", dir=owner._control) as scratch,
        custody._writer_lease(), ExitStack() as pins,
    ):
        workspace = Path(scratch)
        current = custody._read()
        retained = owner._retained_grant_proof(workspace, current)
        provider, commitments = retained.provider_authority, retained.active_authority
        if provider is None or commitments is None or retained.replacement_activation is None:
            raise RecoveryAuthorityError("denied: native processing requires independently retained replacement authority")
        plan = _read_plan(path)
        if plan is not None and (plan.operation_id, plan.command_grant_id) != (operation_id, command_grant_id):
            raise RecoveryAuthorityError("conflict: operation id selects another native processing command grant")
        pending_authority = current.payload if isinstance(current.payload, PendingRecoveryHead) else None
        pending = current if pending_authority is not None else None
        predecessor = current.digest() if pending_authority is None else pending_authority.predecessor
        with service._publication_fence(), registry.recovery_lease():
            state = service._require_operational()
            if state.mode != "read_only" or state.pending_epoch_increments:
                raise RecoveryAuthorityError("denied: native processing grant requires stopped, settled read-only maintenance")
            registry.require_recovery_custody(custody._identity[0])
            denials = registry.recovery_snapshot()
            if denials.digest() != retained.denial_digest:
                raise RecoveryAuthorityError("needs_reconciliation: read denials changed before native processing grant")
            if pending_authority is not None and (
                plan is None or pending_authority.operation != "grant" or pending_authority.operation_digest != plan.digest()
                or pending_authority.predecessor != plan.predecessor or pending_authority.participants != (plan.participant(),)
                or pending_authority.prior_anchor != retained.anchor or retained.publication != plan.prior_publication
            ):
                raise RecoveryAuthorityError("needs_reconciliation: another independent operation owns the pending head")
            intent = service._control.read_pending_intent(service._repository_id())
            if intent is not None:
                if pending is None or plan is None or (
                    intent.intent_id != plan.digest() or intent.operation_binding != NATIVE_PROCESSING_SOURCE_GRANT_PUBLICATION_BINDING
                    or intent.candidate_state != plan.candidate
                    or intent.expected_old_discriminator != plan.prior_publication.payload_digest()
                ):
                    raise RecoveryAuthorityError("needs_reconciliation: another operation owns the pending publication")
                service.resolve_pending_publication()
            state, publication = service.current_publication_in_fence()
            commitments.require_current(service, publication)
            marker = load_replacement_activation_for_authority(
                service, installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            deployment = authority._load("deployment.json")
            if (
                marker is None or marker.semantic_proof is None or marker.activation_journal != retained.replacement_activation
                or marker.plan.custody_id != retained.anchor.custody_id or marker.receipt_issuer is None
                or marker.receipt_issuer != retained.receipt_issuer or retained.writer_witness is None
                or marker.semantic_writer_witness_digest != retained.writer_witness.digest()
                or not isinstance(deployment, NativeMemoryDeployment)
                or (deployment.installation_id, deployment.repository_id, deployment.generation_id)
                != (publication.installation_id, publication.repository_id, publication.data_generation_id)
                or (plan is not None and plan.deployment_id != deployment.deployment_id)
            ):
                raise RecoveryAuthorityError("denied: native processing grant requires the sealed semantic deployment")
            require_replacement_live_writer_enrollment(service, publication)
            if pending_authority is None:
                before = owner._maintenance_watermark(capability)
                owner._require_retained_watermark(retained, before)
                if plan is not None and _matches_seal(current, plan):
                    record_native_recovery_receipt(receipt, custody, current)
                    return plan.source
                if plan is not None:
                    try:
                        issued_seal = InstallationRecoveryHead.model_validate(
                            decode_recovery_json(read_private_file(receipt, limit=_PLAN_LIMIT)),
                        )
                    except FileNotFoundError:
                        pass
                    else:
                        custody._verify(issued_seal)
                        if not _matches_seal(issued_seal, plan):
                            raise RecoveryAuthorityError("integrity_error: native processing source receipt differs from its plan")
                        return plan.source
            else:
                assert plan is not None
                require_exact_recovery_publication_suffix(owner, pending_authority, plan.prior_publication, plan.candidate)
                observed = _effect_inventory(owner, plan, provider) if publication == plan.candidate else provider
                before = owner._watermark_in_fence(state, publication, verified_provider_authority=observed)._replace(
                    publication=plan.prior_publication, position=(retained.anchor.journal_ordinal + 1, retained.anchor.journal_tip),
                    provider_authority=provider,
                )
                owner._require_retained_watermark(retained, before)
                if before.digest() != plan.before_watermark:
                    raise RecoveryAuthorityError("needs_reconciliation: native processing source predecessor changed")
            if plan is None or pending is None or publication != plan.candidate:
                if pending is not None and plan is not None:
                    # A signed pending operation can settle after its command
                    # expires. The SQL grant alone grants no worker access.
                    submission = _planned_submission(deployment, plan.source)
                else:
                    task = RuntimeStateRepository(service.partition()).get_task(deployment.task_id)
                    revoked = identities_from_suppression_records(record for group in before.suppressions for record in group)
                    if (
                        task is None or task.lifecycle != "active" or task.principal != deployment.principal or task.task_id in revoked.tasks
                    ):
                        raise RecoveryAuthorityError("denied: native processing grant requires the exact active, unsuppressed task")
                    grant = authority._plan_grant(command_grant_id, ("process",), state=state, publication=publication)
                    registry.require_current(f"read:{grant.credential_id}", 1)
                    registry.require_current(grant.grant_id, 1)
                    command = authority._resolve_command(
                        IssuedCredential(principal=deployment.principal, credential_id=grant.credential_id),
                        deployment.task_id, state, publication,
                    )
                    profile = command.native_capture_profile
                    if (
                        profile is None or profile.local_producer is None or profile.local_producer.catalog_digest != deployment.catalog_digest
                    ):
                        raise RecoveryAuthorityError("denied: native processing grant requires the exact enrolled local producer")
                    submission = deployment.structured_submission_authority(native_source_ingress(command, deployment.task_id))
                verified = verify_replacement_marker_semantics(
                    service, marker, historical_replay, owner._public_key, current_publication=publication,
                )
                if verified is None:
                    raise RecoveryAuthorityError("denied: native processing lacks a verified semantic writer")
                store = service.memory_plane_store()
                plane = MemoryPlaneService(record_store=PublishedMemoryPlaneStore(service, store))
                writers = SemanticWriterAdmissionStore(
                    plane, bounded_preplanning_ownership_manifest(),
                    typed_value_registry_history=historical_replay.registry_history,
                    observation_activation_target=historical_replay.activation_target,
                )
                atomic = SemanticIngestionAtomicStore(
                    plane, writers, typed_value_registry_history=historical_replay.registry_history,
                    observation_activation_target=historical_replay.activation_target,
                )
                atomic.bind_recovered_observation_runtime(
                    prefix=verified.prefix, governance=verified.governance, recovery_id=marker.plan.digest(), verification_only=True,
                )
                issued_at = datetime.now(UTC) if plan is None else plan.issued_at
                prepared = atomic.prepare_recovered_native_processing_source_grant(
                    submission, task_id=deployment.task_id, deployment_digest=deployment.deployment_id, timestamp=issued_at,
                )
                source = StructuredGrantState.model_validate(prepared.record.content["state"]).grant
                if not isinstance(source, SourceScopeGrant):
                    raise RecoveryAuthorityError("integrity_error: canonical source publisher prepared another grant kind")
                issued = provider_authority_coordinate(prepared.record)
                selected = pin_provider_authority_inventory(service, publication)
                expected_selected = ProviderAuthorityInventory(records=tuple(sorted(
                    (*selected.records, issued), key=lambda row: row.record_id_digest,
                )))
                successor_provider = require_exact_native_processing_source_grant_issuance(
                    provider, selected, expected_selected, prepared.record, deployment_digest=deployment.deployment_id,
                )

                def authorize(candidate: RuntimePublicationState) -> RecoveredNativeProcessingSourceGrantPublication:
                    nonlocal plan, pending
                    expected = RecoveredNativeProcessingSourceGrantPublication(
                        operation_id=operation_id, command_grant_id=command_grant_id, deployment_id=deployment.deployment_id,
                        predecessor=predecessor, before_watermark=before.digest(), prior_publication=publication,
                        candidate=candidate, issued_at=issued_at, source=source, issued=issued,
                        selected_before=selected.digest(), provider_before=provider.digest(), provider_after=successor_provider.digest(),
                    )
                    if plan is None:
                        ensure_private_directory(operations)
                        write_private_file(path, expected.model_dump_json().encode(), exclusive=True)
                        fsync_directory(operations)
                        fsync_directory(owner._control)
                        plan = expected
                    elif plan != expected:
                        raise RecoveryAuthorityError("needs_reconciliation: exact native processing source plan changed")
                    if pending is None:
                        pending = owner._sign(PendingRecoveryHead(
                            predecessor=plan.predecessor, prior_anchor=retained.anchor, operation="grant",
                            operation_digest=plan.digest(), participants=(plan.participant(),),
                        ))
                        custody._prepare_locked(pending)
                    return plan

                with atomic.recovered_native_processing_source_grant_publication(prepared):
                    service._publish_recovered_native_processing_source_grant_in_fence(
                        prepared, memory_store=store, custody=custody, authorize_candidate=authorize,
                    )
            assert plan is not None and pending is not None and isinstance(pending.payload, PendingRecoveryHead)
            require_exact_recovery_publication_suffix(owner, pending.payload, plan.prior_publication, plan.candidate)
            successor_provider = _effect_inventory(owner, plan, provider)
            applied = owner._watermark_in_fence(state, plan.candidate, verified_provider_authority=successor_provider)
            if applied._replace(publication=before.publication, position=before.position, provider_authority=provider) != before:
                raise RecoveryAuthorityError("needs_reconciliation: native processing publication changed unrelated authority")
            pinned = owner._pin_control(pins)
        anchor = owner._retain_bundle(workspace, pinned, applied, denials, receipt_issuer=retained.receipt_issuer)
        successor = owner._sign(SealedRecoveryHead(
            anchor=anchor, outcome="applied", predecessor=plan.predecessor,
            pending_digest=pending.digest(), operation_digest=plan.digest(),
        ))
        with service._publication_fence(), registry.recovery_lease():
            require_exact_recovery_publication_suffix(owner, pending.payload, plan.prior_publication, plan.candidate)
            latest = _effect_inventory(owner, plan, provider)
            state, publication = service.current_publication_in_fence()
            if (
                owner._watermark_in_fence(state, publication, verified_provider_authority=latest) != applied
                or registry.recovery_snapshot() != denials
            ):
                raise RecoveryAuthorityError("conflict: native processing source authority advanced before its seal")
            pinned.require_current(service, plan.candidate)
            commitments.require_current(service, plan.candidate)
            record_native_recovery_receipt(receipt, custody, successor)
            participant = plan.participant()
            custody._seal_locked(successor, effects={participant.participant_id: participant.effect_digest})
        return plan.source

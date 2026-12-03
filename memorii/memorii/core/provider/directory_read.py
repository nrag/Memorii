"""Scoped source-only ownership reports; this does not rank owner claims."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, model_serializer, model_validator

from memorii.core.memory_evolution.admission import (
    ProtectedAdmissionIndex,
    is_protected_admission_record,
    matches_source_admission_profile_evidence,
    source_admission_index_record_id,
    source_admission_record_content_digest,
    source_admission_source_digest,
)
from memorii.core.memory_evolution.atomic_store import (
    DetachedSemanticObservationAuthority,
    SemanticIngestionAtomicStore,
    ownership_alias_evidence_from_detached,
    source_retention_seal_member_id,
)
from memorii.core.memory_evolution.bootstrap_profile import (
    GovernedSourceAdmissionFact,
    ProfileInputOutcome,
    ProfileSelectedPipelinePending,
    VerifiedBootstrapProfile,
)
from memorii.core.memory_evolution.directory_report import read_ownership_report
from memorii.core.memory_evolution.directory_source import (
    DirectoryInvocationBindingV1,
    HostObservedSourceV1,
    OwnershipSubjectV1,
    ownership_source_authority_class,
    read_ownership_source,
)
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedIngressContext
from memorii.core.memory_evolution.ownership_ranking import OwnershipRankCandidate, rank_authorized_ownership
from memorii.core.memory_evolution.query_text import normalize_query_text
from memorii.core.memory_evolution.record_projection import source_observation_from_record
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import record_digest
from memorii.core.provider.catalog_read_workflow import CatalogReadHostRequest, current_catalog_grant_states
from memorii.core.scoped_context.authority import ScopedHostReadAuthority, ScopedNamespaceGrantRow
from memorii.core.semantic_ingestion.catalog_authority import (
    AgentLocalCatalogAuthorityScope,
    CatalogAuthorityScope,
    structured_grant_state_record_id,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNativeFactEffectV3,
    ClaimAssertion,
    SourceSemanticTextProjection,
    TrustPolicySnapshot,
    VerbatimTextArtifactMappingProof,
)
from memorii.core.semantic_ingestion.structured_fact_read import verified_lifecycle_transitions
from memorii.core.storage_administration.revoked_identity_view import RevokedIdentityView
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility


class RankedOwnershipEvidenceRequestV1(BaseModel):
    subject: OwnershipSubjectV1
    reference_time: AwareDatetime
    purpose: Literal["answer", "belief"] = "answer"
    model_config = ConfigDict(extra="forbid", frozen=True)


class DirectoryReportEvidence(BaseModel):
    source_id: str
    content_digest: str
    observed_at: AwareDatetime
    quote: str
    owner_start: int
    owner_end: int
    proposition_start: int
    proposition_end: int
    speaker: Literal["unknown"] = "unknown"
    verification: Literal["unverified"] = "unverified"
    model_config = ConfigDict(extra="forbid", frozen=True)


class DirectoryReportReadResponse(BaseModel):
    status: Literal["reports", "empty", "denied", "unavailable"]
    reports: tuple[DirectoryReportEvidence, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True)


class OwnershipClaimEvidenceV1(BaseModel):
    claim_id: str
    source_id: str
    content_digest: str
    observed_at: AwareDatetime
    owner: str
    owner_start: int
    owner_end: int
    quote: str
    quote_start: int
    quote_end: int
    model_config = ConfigDict(extra="forbid", frozen=True)


class OwnershipReportContradictionV1(BaseModel):
    """A source-only statement conflicts with a particular authorized claim."""

    report_source_id: str
    claim_id: str
    model_config = ConfigDict(extra="forbid", frozen=True)


class OwnershipBeliefEvidenceV1(BaseModel):
    tiers: tuple[tuple[OwnershipClaimEvidenceV1, ...], ...]
    contradictions: tuple[OwnershipReportContradictionV1, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_tiers(self) -> OwnershipBeliefEvidenceV1:
        claims = [item.claim_id for tier in self.tiers for item in tier]
        if not self.tiers or any(not tier for tier in self.tiers) or len(claims) != len(set(claims)):
            raise ValueError("ownership belief evidence requires distinct claims in nonempty ranks")
        return self


class RankedOwnershipEvidenceResponseV1(BaseModel):
    status: Literal["selected", "empty", "denied", "unavailable"]
    selected: OwnershipClaimEvidenceV1 | None = None
    reports: tuple[DirectoryReportEvidence, ...] = ()
    belief: OwnershipBeliefEvidenceV1 | None = None
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_release(self) -> RankedOwnershipEvidenceResponseV1:
        if self.status == "selected":
            if self.selected is None:
                raise ValueError("selected ownership evidence requires a claim")
        elif self.selected is not None or self.reports or self.belief is not None:
            raise ValueError("non-selected ownership evidence must be content-free")
        if self.belief is not None:
            assert self.selected is not None
            if self.belief.tiers[0][0] != self.selected or self.belief.contradictions != tuple(
                OwnershipReportContradictionV1(report_source_id=report.source_id, claim_id=self.selected.claim_id)
                for report in self.reports
            ):
                raise ValueError("ownership beliefs must bind the selected claim and its released reports")
        return self

    @model_serializer(mode="wrap")
    def serialize_release(self, handler):  # type: ignore[no-untyped-def]
        payload = handler(self)
        if self.belief is None:
            payload.pop("belief", None)
        return payload


def _row_covers(row: ScopedNamespaceGrantRow, record: CanonicalMemoryRecord, *, required_ids: frozenset[str]) -> bool:
    fields = ("task_id", "session_id", "user_id", "agent_id", "execution_node_id", "solver_run_id")
    return (
        row.domain is MemoryDomain.SEMANTIC
        and all(getattr(row, field) == getattr(record, field) for field in fields)
        and (row.allowed_record_ids is None or required_ids.issubset(row.allowed_record_ids))
    )


@dataclass(frozen=True)
class VerifiedProjectOwnerClaimProvenance:
    """Internal verification receipt, not an authorized disclosure or ranking."""

    claim_id: str
    source_id: str
    projection_id: str
    required_record_ids: frozenset[str]


def _owner_citation(
    detached: DetachedSemanticObservationAuthority,
    projection: CanonicalMemoryRecord,
    claim: ClaimAssertion,
) -> OwnershipClaimEvidenceV1 | None:
    """Recover the object mention through the verified group's typed effect."""
    identity = claim.claim_identity
    if identity is None or identity.object_assertion_ref is None:
        return None
    source_id = projection.content.get("source_id")
    source = next((row for row in detached.records if row.memory_id == source_id), None)
    if source is None:
        return None
    observation = source_observation_from_record(source)
    if not isinstance(observation.semantic_text_projection, SourceSemanticTextProjection):
        return None
    matches: list[OwnershipClaimEvidenceV1] = []
    for group in detached.group_requests:
        if (
            group.transaction_group_id != projection.content.get("transaction_group_id")
            or group.operation_fence_binding.source_id != source_id
        ):
            continue
        for item in group.ordered_operation_inputs:
            material = item.reduction.effect_materialization
            effect = material.accepted_effect
            if (
                not isinstance(effect, BootstrapNativeFactEffectV3)
                or effect.fact.predicate_id != "project_owner"
                or effect.fact.object.kind != "entity"
            ):
                continue
            if (
                item.operation_id != claim.operation_id
                or material.terminal_status != "accepted"
                or not any(
                    intent.record_kind == "claim_assertion" and intent.record_id == claim.claim_assertion_id
                    for intent in material.record_intents
                )
            ):
                continue
            bindings = tuple(
                binding
                for binding in effect.observation_mention_bindings
                if binding.mention_digest == effect.fact.object.mention_digest
                and binding.target_candidate.logical_entity_id
                == identity.object_assertion_ref.logical_entity_id_at_assertion
                and binding.target_candidate.entity_revision_id == identity.object_assertion_ref.entity_revision_id
            )
            if len(bindings) != 1:
                continue
            span = bindings[0].mention_span
            mapping = span.text_mapping_proof
            if (
                not isinstance(mapping, VerbatimTextArtifactMappingProof)
                or span.source_id != source_id
                or span.retained_text_artifact != observation.semantic_text_projection.retained_text_artifact
                or mapping.retained_span.artifact != observation.semantic_text_projection.retained_text_artifact
            ):
                continue
            start = mapping.retained_span.start + span.segment_local_span.start - mapping.segment_span.start
            end = start + span.segment_local_span.end - span.segment_local_span.start
            if not 0 <= start < end <= len(source.text):
                continue
            owner = source.text[start:end]
            if sha256(owner.encode("utf-8")).hexdigest() != span.segment_local_span.substring_digest:
                continue
            proof = read_ownership_source(source)
            if proof is None:
                continue
            matches.append(
                OwnershipClaimEvidenceV1(
                    claim_id=claim.claim_assertion_id,
                    source_id=source.memory_id,
                    content_digest=proof.content_digest,
                    observed_at=proof.source_time,
                    owner=owner,
                    owner_start=start,
                    owner_end=end,
                    quote=source.text,
                    quote_start=0,
                    quote_end=len(source.text),
                )
            )
    return matches[0] if len(matches) == 1 else None


def verify_project_owner_claim_provenance(
    *,
    detached: DetachedSemanticObservationAuthority,
    projection: CanonicalMemoryRecord,
    subject: OwnershipSubjectV1,
    ingress: AuthenticatedIngressContext,
    atomic_store: SemanticIngestionAtomicStore,
    verified_profile: VerifiedBootstrapProfile,
    trust_policy: TrustPolicySnapshot,
    server_time: datetime,
    reference_time: datetime,
) -> VerifiedProjectOwnerClaimProvenance | None:
    """Verify one claim's immutable provenance; caller must authorize release.

    This does not resolve lifecycle, choose a winner, or establish an owner
    display-name citation. Call only inside the protected snapshot callback.
    """
    if server_time.utcoffset() is None or reference_time.utcoffset() is None or not trust_policy.active_at(server_time):
        return None
    records = detached.records
    by_id = {record.memory_id: record for record in records}
    if len(by_id) != len(records) or by_id.get(projection.memory_id) != projection:
        return None
    alias = ownership_alias_evidence_from_detached(detached, subject=subject)
    if alias is None:
        return None
    claim_id, source_id = projection.content.get("claim_assertion_id"), projection.content.get("source_id")
    if not isinstance(claim_id, str) or not isinstance(source_id, str):
        return None
    claims = tuple(
        item.record
        for item in detached.semantic_state.materialized_records
        if item.record_kind == "claim_assertion" and item.record_id == claim_id
    )
    if len(claims) != 1 or not isinstance(claims[0], ClaimAssertion):
        return None
    claim = claims[0]
    identity, authority = claim.claim_identity, claim.source_authority_evidence
    if identity is None or authority is None or claim.predicate_trust_rule is None:
        return None
    slot = identity.assertion_key_at_recording.slot
    interval = claim.valid_interval
    if (
        slot.predicate_id != "project_owner"
        or slot.subject_logical_entity_id != alias.logical_entity_id
        or slot.scope_identity != ingress.delivery_principal_binding.binding_digest
        or projection.content.get("claim_assertion_record_digest") != claim.record_digest
        or authority.source_id != source_id
        or authority.authority.authority_class not in claim.predicate_trust_rule.eligible_authority_classes
        or claim.predicate_trust_rule != trust_policy.rule_for("project_owner")
        or interval is None
        or interval.start > reference_time
        or (interval.end is not None and reference_time >= interval.end)
    ):
        return None
    source = by_id.get(source_id)
    if source is None or not is_protected_admission_record(
        source, record_id=source_id, source_kind="semantic_ingestion_source"
    ):
        return None
    proof = read_ownership_source(source)
    if (
        proof is None
        or proof.kind == "anonymous_report"
        or proof.subject.subject != subject
        or source.task_id != subject.task_id
        or projection.task_id != source.task_id
        or ownership_source_authority_class(proof) != authority.authority.authority_class
    ):
        return None
    index_id = source_admission_index_record_id(proof.delivery_identity.delivery_key_digest)
    index = by_id.get(index_id)
    if index is None or not is_protected_admission_record(
        index, record_id=index_id, source_kind="semantic_ingestion_admission_index"
    ):
        return None
    binding = ProtectedAdmissionIndex.model_validate(index.content)
    required = binding.authorize(delivery=proof.delivery_identity, ingress=ingress)
    fence = binding.operation_fence_binding
    if (
        required is None
        or required != ingress.required_outcome_scopes
        or proof.required_scope_set_digest != required.required_scope_set_digest
        or fence.source_id != source_id
        or fence.source_digest != source_admission_source_digest(source)
        or authority.source_digest != fence.source_digest
    ):
        return None
    outcome_id = index_id + ":outcome"
    outcome_record = by_id.get(outcome_id)
    if outcome_record is None or not is_protected_admission_record(
        outcome_record, record_id=outcome_id, source_kind="semantic_ingestion_profile_outcome"
    ):
        return None
    outcome = ProfileSelectedPipelinePending.model_validate(outcome_record.content)
    fact = GovernedSourceAdmissionFact(
        source_id=fence.source_id,
        source_digest=fence.source_digest,
        delivery_principal_binding_digest=fence.delivery_principal_binding_digest,
        delivery_key_digest=fence.delivery_key_digest,
        required_scope_set_digest=required.required_scope_set_digest,
        admission_index_digest=source_admission_record_content_digest(index),
    )
    if outcome.source_admission != fact or not matches_source_admission_profile_evidence(
        index_id=index_id, profile=outcome, verified=verified_profile, lookup=by_id.get
    ):
        return None
    terminal = atomic_store.reload_admitted_source_terminal_v3(
        operation_fence=fence,
        source=source,
        required_scopes=required,
        snapshot=by_id,
        verified_profile=verified_profile,
    )
    if (
        terminal is None
        or terminal.terminal_member_schema_version != 3
        or terminal.canonical_source_result.canonical_source_result.final_status != "fully_committed"
    ):
        return None
    endpoints = [
        (
            identity.subject_assertion_ref.entity_revision_id,
            identity.subject_assertion_ref.logical_entity_id_at_assertion,
        )
    ]
    if identity.object_assertion_ref is not None:
        endpoints.append(
            (
                identity.object_assertion_ref.entity_revision_id,
                identity.object_assertion_ref.logical_entity_id_at_assertion,
            )
        )
    required_ids = {
        source_id,
        index_id,
        outcome_id,
        index_id + ":selection",
        index_id + ":verification",
        source_retention_seal_member_id(fence.delivery_key_digest),
        projection.memory_id,
        alias.alias_revision.memory_id,
        alias.target_revision.memory_id,
        alias.lineage_head.memory_id,
    }
    invocation = DirectoryInvocationBindingV1.from_source(source, fence)
    if invocation is not None:
        expected = invocation.record(timestamp=source.timestamp)
        if by_id.get(expected.memory_id) != expected:
            return None
        required_ids.add(expected.memory_id)
    if not atomic_store.verify_catalog_bound_bootstrap_v3_runtime_projection(
        projection, records=records, endpoints=tuple(endpoints), required_ids=required_ids
    ):
        return None
    if any(item not in by_id for item in required_ids):
        return None
    return VerifiedProjectOwnerClaimProvenance(
        claim_id=claim_id,
        source_id=source_id,
        projection_id=projection.memory_id,
        required_record_ids=frozenset(required_ids),
    )


def read_directory_reports(
    request: RankedOwnershipEvidenceRequestV1,
    *,
    ingress: AuthenticatedIngressContext | None,
    resolve_current_ingress: Callable[[], AuthenticatedIngressContext | None],
    host_request: CatalogReadHostRequest | None,
    host_authority: ScopedHostReadAuthority | None,
    memory_plane: MemoryPlaneService,
    atomic_store: SemanticIngestionAtomicStore,
    verified_profile: VerifiedBootstrapProfile,
    report_policy_digest: str,
    suppression_view: Callable[[tuple[CanonicalMemoryRecord, ...]], RevokedIdentityView] | None,
    now_provider: Callable[[], datetime],
    _trust_policy: TrustPolicySnapshot | None = None,
) -> DirectoryReportReadResponse | RankedOwnershipEvidenceResponseV1:
    """Return only reports, after current scoped grant and sealed snapshot checks."""
    response_type = DirectoryReportReadResponse if _trust_policy is None else RankedOwnershipEvidenceResponseV1
    denied = response_type(status="denied")
    unavailable = response_type(status="unavailable")
    if (
        host_authority is None
        or suppression_view is None
        or len(report_policy_digest) != 64
        or not verified_profile.enabled
    ):
        return unavailable
    if ingress is None or host_request is None:
        return denied
    principal, authenticated = ingress.delivery_principal_binding, host_request.authenticated
    if (
        principal.principal_subject_id != authenticated.principal_id
        or principal.tenant_partition_id != host_request.installation_partition_id
        or request.subject.tenant_partition_id != principal.tenant_partition_id
        or request.subject.fact_scope != host_request.fact_scope
        or (request.subject.task_id is not None and request.subject.task_id != host_request.task_id)
        or ingress.authenticated_agent_id != authenticated.agent_id
        or host_request.fact_scope not in ingress.current_authorized_scopes.scopes
        or f"session:{host_request.session_id}" not in ingress.required_outcome_scopes.scopes
        or f"task:{host_request.task_id}" not in ingress.required_outcome_scopes.scopes
        or not host_request.binding_is_current()
    ):
        return denied
    grant = host_authority.resolve(host_request.handle, task_id=host_request.task_id, state_id=host_request.state_id)
    if (
        grant is None
        or not grant.rows
        or any(
            row.domain is not MemoryDomain.SEMANTIC
            or row.user_id != authenticated.principal_id
            or row.task_id not in (None, host_request.task_id)
            or row.agent_id not in (None, authenticated.agent_id)
            or row.session_id not in (None, host_request.session_id)
            for row in grant.rows
        )
    ):
        return denied

    def released() -> bool:
        return (
            resolve_current_ingress() == ingress
            and host_request.binding_is_current()
            and host_authority.authorize_release(grant) is not None
        )

    def read(
        revision: int, records: tuple[CanonicalMemoryRecord, ...]
    ) -> DirectoryReportReadResponse | RankedOwnershipEvidenceResponseV1:
        by_id = {record.memory_id: record for record in records}
        if len(by_id) != len(records):
            return unavailable
        child = AgentLocalCatalogAuthorityScope(
            principal_id=authenticated.principal_id, agent_id=authenticated.agent_id
        )
        base = CatalogAuthorityScope(schema_version=1, kind="base")
        authorities = tuple(
            value
            for value in grant.structured_fact_read_authorities
            if value.authenticated == authenticated
            and value.fact_grant.fact_scope == host_request.fact_scope
            and value.catalog_visibility_grant.catalog_scope in (base, child)
            and value.paired_evaluation_authority is None
        )
        states = current_catalog_grant_states(by_id, authorities)
        current = tuple(
            value
            for value in authorities
            if (fact := states.get(("fact", value.fact_grant.grant_id))) is not None
            and fact.grant == value.fact_grant
            and (catalog := states.get(("catalog_visibility", value.catalog_visibility_grant.grant_id))) is not None
            and catalog.grant == value.catalog_visibility_grant
        )
        if not current:
            return denied
        detached = atomic_store.read_detached_observation_authority(
            write_revision=revision, records=records, snapshot_created_at=now_provider()
        )
        alias = ownership_alias_evidence_from_detached(detached, subject=request.subject)
        if alias is None:
            return response_type(status="empty") if released() else denied
        reports: list[DirectoryReportEvidence] = []
        protected_ids: set[str] = {
            alias.alias_revision.memory_id,
            alias.target_revision.memory_id,
            alias.lineage_head.memory_id,
        }
        protected_ids.update(
            structured_grant_state_record_id(kind, value)
            for authority in current
            for kind, value in (
                ("fact", authority.fact_grant.grant_id),
                ("catalog_visibility", authority.catalog_visibility_grant.grant_id),
            )
        )
        initial_view = suppression_view(records)
        if initial_view.is_revoked_entity(alias.logical_entity_id) or any(
            item not in by_id or not initial_view.keeps_record(by_id[item]) for item in protected_ids
        ):
            return unavailable
        for source in records:
            if (
                source.source_kind != "semantic_ingestion_source"
                or not initial_view.keeps_record(source)
                or (source.task_id is not None and initial_view.is_revoked_task(source.task_id))
            ):
                continue
            report = read_ownership_report(source)
            if report is None or report.alias.subject != request.subject or report.observed_at > request.reference_time:
                continue
            if not any(_row_covers(row, source, required_ids=frozenset({source.memory_id})) for row in grant.rows):
                return denied
            proof = read_ownership_source(source)
            observation = source_observation_from_record(source)
            if (
                not isinstance(proof, HostObservedSourceV1)
                or source.task_id != request.subject.task_id
                or not isinstance(observation.semantic_text_projection, SourceSemanticTextProjection)
                or report.proposition_span.artifact != observation.semantic_text_projection.retained_text_artifact
                or report.alias.logical_entity_id != alias.logical_entity_id
                or report.alias.alias_revision != alias.alias_revision
                or report.alias.target_revision != alias.target_revision
                or report.policy_digest != report_policy_digest
            ):
                return unavailable
            index_id = source_admission_index_record_id(proof.delivery_identity.delivery_key_digest)
            index = by_id.get(index_id)
            if (
                index is None
                or not is_protected_admission_record(
                    index, record_id=index_id, source_kind="semantic_ingestion_admission_index"
                )
                or not is_protected_admission_record(
                    source, record_id=source.memory_id, source_kind="semantic_ingestion_source"
                )
            ):
                return unavailable
            binding = ProtectedAdmissionIndex.model_validate(index.content)
            required = binding.authorize(delivery=proof.delivery_identity, ingress=ingress)
            fence = binding.operation_fence_binding
            if (
                required is None
                or required != ingress.required_outcome_scopes
                or proof.required_scope_set_digest != required.required_scope_set_digest
                or fence.source_id != source.memory_id
                or source.memory_id != f"semantic_ingestion:source:{proof.delivery_identity.delivery_key_digest}"
                or fence.source_digest != source_admission_source_digest(source)
            ):
                return unavailable
            outcome_id = index_id + ":outcome"
            outcome_record = by_id.get(outcome_id)
            if outcome_record is None or not is_protected_admission_record(
                outcome_record, record_id=outcome_id, source_kind="semantic_ingestion_profile_outcome"
            ):
                return unavailable
            if outcome_record != index.model_copy(
                update={
                    "memory_id": outcome_id,
                    "source_kind": "semantic_ingestion_profile_outcome",
                    "content": outcome_record.content,
                }
            ):
                return unavailable
            outcome = ProfileInputOutcome.model_validate(outcome_record.content)
            fact = GovernedSourceAdmissionFact(
                source_id=fence.source_id,
                source_digest=fence.source_digest,
                delivery_principal_binding_digest=fence.delivery_principal_binding_digest,
                delivery_key_digest=fence.delivery_key_digest,
                required_scope_set_digest=required.required_scope_set_digest,
                admission_index_digest=source_admission_record_content_digest(index),
            )
            if (
                outcome.kind != "unsupported_input"
                or outcome.reason != "unsupported_grammar"
                or outcome.coordinate != verified_profile.coordinate
                or outcome.source_admission != fact
            ):
                return unavailable
            selection_id, verification_id = index_id + ":selection", index_id + ":verification"
            selection, verification = by_id.get(selection_id), by_id.get(verification_id)
            if (
                selection is None
                or verification is None
                or not is_protected_admission_record(
                    selection, record_id=selection_id, source_kind="semantic_ingestion_profile_selection"
                )
                or not is_protected_admission_record(
                    verification, record_id=verification_id, source_kind="semantic_ingestion_profile_verification"
                )
                or selection.content not in ({"status": "selected"}, {"status": "unavailable"}, {"status": "disabled"})
                or verification.content not in ({"status": "verified"}, {"status": "unavailable"})
                or selection
                != index.model_copy(
                    update={
                        "memory_id": selection_id,
                        "source_kind": "semantic_ingestion_profile_selection",
                        "content": selection.content,
                    }
                )
                or verification
                != index.model_copy(
                    update={
                        "memory_id": verification_id,
                        "source_kind": "semantic_ingestion_profile_verification",
                        "content": verification.content,
                    }
                )
            ):
                return unavailable
            seal_id = source_retention_seal_member_id(fence.delivery_key_digest)
            if (
                atomic_store._verified_retention_seal_member_digest(by_id.get(seal_id), retained=source, fence=fence)
                is None
            ):
                return unavailable
            for pin in (report.alias.alias_revision, report.alias.target_revision):
                record = by_id.get(pin.memory_id)
                if record is None or record_digest(record) != pin.expected_digest:
                    return unavailable
            report_ids = {source.memory_id, index_id, outcome_id, selection_id, verification_id, seal_id}
            if any(not initial_view.keeps_record(by_id[item]) for item in report_ids):
                continue
            protected_ids.update(report_ids)
            reports.append(
                DirectoryReportEvidence(
                    source_id=source.memory_id,
                    content_digest=proof.content_digest,
                    observed_at=report.observed_at,
                    quote=source.text,
                    owner_start=report.owner_span.start,
                    owner_end=report.owner_span.end,
                    proposition_start=report.proposition_span.start,
                    proposition_end=report.proposition_span.end,
                )
            )
        selected = None
        belief_tiers: tuple[tuple[OwnershipClaimEvidenceV1, ...], ...] = ()
        if _trust_policy is not None:
            rule = _trust_policy.rule_for("project_owner")
            if not _trust_policy.active_at(now_provider()) or rule.decay_schedule_by_class:
                return unavailable
            transitions = verified_lifecycle_transitions(records)
            if transitions is None:
                return unavailable
            retired: set[str] = set()
            for transition in transitions:
                if transition.recorded_at > now_provider():
                    return unavailable
                retired.update(transition.compared_claim_ids)
                retired.difference_update(transition.next_claim_ids)
            candidates: list[OwnershipRankCandidate] = []
            evidence_by_id: dict[str, tuple[OwnershipClaimEvidenceV1, VerifiedProjectOwnerClaimProvenance]] = {}
            for item in detached.semantic_state.materialized_records:
                claim = item.record
                if not isinstance(claim, ClaimAssertion) or claim.claim_identity is None:
                    continue
                slot = claim.claim_identity.assertion_key_at_recording.slot
                if (
                    slot.predicate_id != "project_owner"
                    or slot.subject_logical_entity_id != alias.logical_entity_id
                    or slot.scope_identity != principal.binding_digest
                    or claim.claim_assertion_id in retired
                ):
                    continue
                interval = claim.valid_interval
                if (
                    interval is None
                    or interval.start > request.reference_time
                    or (interval.end is not None and request.reference_time >= interval.end)
                ):
                    continue
                source_authority = claim.source_authority_evidence
                if (
                    source_authority is None
                    or source_authority.authority.authority_class not in rule.eligible_authority_classes
                ):
                    continue
                projections = tuple(
                    row
                    for row in records
                    if row.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
                    and row.content.get("claim_assertion_id") == claim.claim_assertion_id
                )
                if len(projections) != 1:
                    return unavailable
                projection = projections[0]
                if (
                    projection.domain is not MemoryDomain.SEMANTIC
                    or projection.status is not CommitStatus.COMMITTED
                    or projection.visibility is not MemoryRecordVisibility.RUNTIME_CONTEXT
                ):
                    return unavailable
                candidate_source = by_id.get(source_authority.source_id)
                if candidate_source is None:
                    return unavailable
                if (
                    not initial_view.keeps_record(projection)
                    or not initial_view.keeps_record(candidate_source)
                    or (candidate_source.task_id is not None and initial_view.is_revoked_task(candidate_source.task_id))
                ):
                    continue
                if not any(
                    _row_covers(
                        row, projection, required_ids=frozenset({candidate_source.memory_id, projection.memory_id})
                    )
                    for row in grant.rows
                ):
                    return denied
                provenance = verify_project_owner_claim_provenance(
                    detached=detached,
                    projection=projection,
                    subject=request.subject,
                    ingress=ingress,
                    atomic_store=atomic_store,
                    verified_profile=verified_profile,
                    trust_policy=_trust_policy,
                    server_time=now_provider(),
                    reference_time=request.reference_time,
                )
                if provenance is None:
                    return unavailable
                if any(
                    item not in by_id or not initial_view.keeps_record(by_id[item])
                    for item in provenance.required_record_ids
                ):
                    continue
                citation = _owner_citation(detached, projection, claim)
                if citation is None:
                    return unavailable
                candidates.append(OwnershipRankCandidate(
                    claim.claim_assertion_id, citation.owner, source_authority.authority.authority_class,
                    citation.observed_at,
                ))
                evidence_by_id[claim.claim_assertion_id] = citation, provenance
            if candidates:
                tiers = rank_authorized_ownership(candidates, rule=rule)
                if not tiers:
                    return unavailable
                selected, selected_provenance = evidence_by_id[tiers[0][0]]
                if request.purpose == "belief":
                    belief_tiers = tuple(tuple(evidence_by_id[claim_id][0] for claim_id in tier) for tier in tiers)
                    for _, provenance in evidence_by_id.values():
                        protected_ids.update(provenance.required_record_ids)
                else:
                    protected_ids.update(selected_provenance.required_record_ids)
                reports = [
                    report
                    for report in reports
                    if normalize_query_text(report.quote[report.owner_start : report.owner_end])
                    != normalize_query_text(selected.owner)
                ]
        view = suppression_view(records)
        if (
            any(item not in by_id or not view.keeps_record(by_id[item]) for item in protected_ids)
            or any(view.is_revoked_source(item.source_id) or view.is_revoked_record(item.source_id) for item in reports)
            or any(
                view.is_revoked_task(task_id)
                for item in protected_ids
                if item in by_id and (task_id := by_id[item].task_id) is not None
            )
            or view.is_revoked_entity(alias.logical_entity_id)
        ):
            return unavailable
        if not released():
            return denied
        ordered = tuple(sorted(reports, key=lambda item: (item.observed_at, item.source_id)))
        if _trust_policy is not None:
            if selected is None:
                ordered = ()
            belief = (
                OwnershipBeliefEvidenceV1(
                    tiers=belief_tiers,
                    contradictions=tuple(
                        OwnershipReportContradictionV1(report_source_id=item.source_id, claim_id=selected.claim_id)
                        for item in ordered
                    ),
                ) if belief_tiers and selected is not None else None
            )
            return RankedOwnershipEvidenceResponseV1(
                status="selected" if selected is not None else "empty", selected=selected, reports=ordered, belief=belief,
            )
        return DirectoryReportReadResponse(status="reports" if reports else "empty", reports=ordered)

    try:
        result = memory_plane.read_verified_write_snapshot_linearized(read)
    except (OSError, ValueError, RuntimeError):
        return unavailable
    return result if isinstance(result, response_type) else unavailable


def read_ranked_ownership_evidence(
    request: RankedOwnershipEvidenceRequestV1,
    *,
    ingress: AuthenticatedIngressContext | None,
    resolve_current_ingress: Callable[[], AuthenticatedIngressContext | None],
    host_request: CatalogReadHostRequest | None,
    host_authority: ScopedHostReadAuthority | None,
    memory_plane: MemoryPlaneService,
    atomic_store: SemanticIngestionAtomicStore,
    verified_profile: VerifiedBootstrapProfile,
    report_policy_digest: str,
    suppression_view: Callable[[tuple[CanonicalMemoryRecord, ...]], RevokedIdentityView] | None,
    now_provider: Callable[[], datetime],
    trust_policy: TrustPolicySnapshot,
) -> RankedOwnershipEvidenceResponseV1:
    result = read_directory_reports(
        request,
        ingress=ingress,
        resolve_current_ingress=resolve_current_ingress,
        host_request=host_request,
        host_authority=host_authority,
        memory_plane=memory_plane,
        atomic_store=atomic_store,
        verified_profile=verified_profile,
        report_policy_digest=report_policy_digest,
        suppression_view=suppression_view,
        now_provider=now_provider,
        _trust_policy=trust_policy,
    )
    return (
        result
        if isinstance(result, RankedOwnershipEvidenceResponseV1)
        else RankedOwnershipEvidenceResponseV1(status="unavailable")
    )

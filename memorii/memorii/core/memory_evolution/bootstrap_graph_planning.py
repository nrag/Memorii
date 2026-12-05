"""Pure native target selection used by Bootstrap graph planning V3.

This module deliberately has no store, clock, provider, or fixture dependency.
Pending planning records are authoritative over an identically keyed snapshot
record; callers must use the returned discriminated authority rather than
reconstructing a target later in the reducer.
"""

from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
from typing import TYPE_CHECKING

from memorii.core.memory_evolution.directory_source import (
    HostObservedSourceV1,
    OwnershipSourceProof,
    OwnershipSubjectMentionV1,
    OwnershipSubjectV1,
    VerifiedOwnershipSource,
)
from memorii.core.memory_evolution.governed_entity_statements import governed_entity_statements
from memorii.core.memory_evolution.graph_planning import (
    AbsentPlanningPrecondition,
    DurablePlanningStateRecord,
    GraphPlanningDelta,
    GraphPlanningState,
    PendingPlanningStateRecord,
    PlanningAliasRevision,
    PlanningGraphRecordMutation,
    PlanningSnapshotGraphRecord,
    PlanningTypeEvidence,
    canonical_planning_payload_from_record,
)
from memorii.core.memory_evolution.graph_records import (
    AliasRevision,
    CanonicalEntityRevisionRef,
    CitationRecord,
    ClaimProjection,
    EntityRevision,
    GraphReadSet,
    GraphReadSetExtension,
    GraphRecordKind,
    GraphStateSnapshot,
    GraphWriteIntent,
    PlannedEntityIdentity,
    PlannedIdentityReservation,
    ProvenanceRecord,
    RelationRevision,
    SnapshotGraphRecord,
    SourceGroundedAliasPayload,
    TypeEvidence,
    graph_record_id,
)
from memorii.core.memory_evolution.query_text import normalize_query_text
from memorii.core.memory_evolution.scoped_alias_reservation import (
    SCOPED_EXTERNAL_OWNERSHIP_ALIAS_NAMESPACE,
    ScopedExternalAliasReservationV1,
    scoped_ownership_alias_revision_id,
    scoped_ownership_allocation_key,
)
from memorii.core.memory_evolution.semantic_state import (
    AcceptedClaimIdentity,
    ImmutableAssertionEntityRef,
    LineageEvidenceReference,
    SemanticAssertionKey,
    SemanticClaimSlotKey,
    SemanticClaimValueKey,
)
from memorii.core.memory_evolution.source_attributed_open_policy import is_source_attributed_open_predicate
from memorii.core.memory_evolution.transaction_coordinator import SealedGraphStateSnapshot
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAbsentCanonicalIdentityDecisionV3,
    BootstrapCanonicalClusterReferenceOccurrenceV3,
    BootstrapCanonicalFirstUseConsumerV3,
    BootstrapCanonicalFirstUseDependencyV3,
    BootstrapCanonicalIdentityBindingAllocationAuthorityV3,
    BootstrapCanonicalIdentityBindingAllocationReloadV3,
    BootstrapCanonicalIdentityDecisionProofV3,
    BootstrapCanonicalPlanningPrefixProofV3,
    BootstrapExistingCanonicalIdentityDecisionV3,
    BootstrapGraphTargetMaterializationPlanV3,
    BootstrapGraphTargetReferenceV3,
    BootstrapNativeCorrectionPlanningSeedV3,
    BootstrapNativeEntitySeedV3,
    BootstrapNativeEvidenceProjectionV3,
    BootstrapNativeFactPlanningSeedV3,
    BootstrapNativeMentionTargetCandidateV3,
    BootstrapNativeObservationMentionBindingV3,
    BootstrapNativeOperationReductionInputV3,
    BootstrapNativePlanningConstructionAuthorityV3,
    BootstrapNativePlanningRecordV3,
    BootstrapNativePlanningUnavailableV3,
    BootstrapNativeRetractionPlanningSeedV3,
    BootstrapNativeSelectorTargetV3,
    BootstrapNativeTargetAuthorityV3,
    BootstrapNativeTargetBindingV3,
    BootstrapNativeTargetPlanningRequestV3,
    BootstrapNativeTargetResolutionAuthorityV3,
    BootstrapNativeTemporalTerminalBindingV3,
    BootstrapNewCanonicalIdentityAllocationV3,
    BootstrapNewFirstUseTargetAuthorityV3,
    BootstrapPendingTargetAuthorityV3,
    BootstrapProposalCorrectionV3,
    BootstrapProposalFactV3,
    BootstrapProposalMentionV3,
    BootstrapProposalOperationMemberV3,
    BootstrapProposalRetractionV3,
    BootstrapSnapshotTargetAuthorityV3,
    BootstrapSourceLocalIdentityResolutionV3,
    BootstrapSourceOperationMembershipV3,
    ClaimAssertion,
    IdentityLineageRecord,
    TemporalTransitionRecord,
    VerbatimTextArtifactMappingProof,
    contract_digest,
)

if TYPE_CHECKING:
    from memorii.core.memory_evolution.graph_records import CanonicalGraphRecord


def scoped_alias_reservation_for_decision(
    *, decision: BootstrapNewCanonicalIdentityAllocationV3,
    source: OwnershipSourceProof | None, transaction_group_id: str,
) -> ScopedExternalAliasReservationV1 | None:
    if source is None or decision.allocation_key != scoped_ownership_allocation_key(source.subject.subject):
        return None
    receipt_digest = source.receipt_digest()
    if receipt_digest not in decision.proof.alias_proof_digests:
        raise ValueError("scoped alias decision is not bound to source proof")
    mention = source.subject
    return ScopedExternalAliasReservationV1.create(
        transaction_group_id=transaction_group_id,
        operation_execution_id=decision.seed_producer_operation_execution_id,
        subject=mention.subject,
        source_evidence=LineageEvidenceReference(
            source_id=decision.proof.source_id, start=mention.start, end=mention.end, evidence_digest=receipt_digest,
        ),
        alias_revision_id=scoped_ownership_alias_revision_id(mention.subject),
        logical_entity_id=decision.logical_entity_id, entity_revision_id=decision.entity_revision_id,
    )


def resolve_scoped_ownership_alias(
    *, subject: OwnershipSubjectV1, snapshot: GraphStateSnapshot,
) -> tuple[SnapshotGraphRecord, SnapshotGraphRecord] | None:
    """Find an exact external alias and its active target in one sealed graph view."""
    expected_key = subject.binding_digest()
    expected_id = scoped_ownership_alias_revision_id(subject)
    aliases = _scoped_ownership_alias_records(subject, snapshot)
    if len(aliases) != 1 or aliases[0].record_id != expected_id:
        return None
    alias_record = aliases[0]
    alias = alias_record.payload
    assert isinstance(alias, AliasRevision)
    if alias.alias_namespace != SCOPED_EXTERNAL_OWNERSHIP_ALIAS_NAMESPACE or alias.normalized_alias_key != expected_key:
        return None
    targets = tuple(
        record for record in snapshot.records
        if isinstance(record.payload, EntityRevision)
        and record.payload.lifecycle == "active"
        and record.payload.entity_revision_id == alias.entity_revision_id
        and record.payload.logical_entity_id == alias.logical_entity_id
    )
    if len(targets) != 1 or not {
        f"alias_revision:{alias_record.record_id}", f"entity_revision:{targets[0].record_id}",
    }.issubset(snapshot.read_set.record_keys):
        return None
    if any(
        isinstance(record.payload, IdentityLineageRecord)
        and any(
            predecessor.logical_entity_id == alias.logical_entity_id
            for predecessor in record.payload.transition.predecessors
        )
        for record in snapshot.records
    ):
        return None
    return alias_record, targets[0]


def _scoped_ownership_alias_records(
    subject: OwnershipSubjectV1, snapshot: GraphStateSnapshot,
) -> tuple[SnapshotGraphRecord, ...]:
    expected_key = subject.binding_digest()
    expected_id = scoped_ownership_alias_revision_id(subject)
    return tuple(
        record for record in snapshot.records
        if isinstance(record.payload, AliasRevision) and (
            record.record_id == expected_id or (
                record.payload.alias_namespace == SCOPED_EXTERNAL_OWNERSHIP_ALIAS_NAMESPACE
                and record.payload.normalized_alias_key == expected_key
            )
        )
    )


def scoped_ownership_subject_cluster(
    operation_inputs: tuple[BootstrapNativeOperationReductionInputV3, ...], proof: OwnershipSourceProof,
    source_text: str | None = None,
) -> str | None:
    clusters = _scoped_subject_clusters(operation_inputs, proof, source_text)
    primary = tuple(key for key, subject in clusters.items() if subject == proof.subject.subject)
    return primary[0] if len(primary) == 1 else None


def _scoped_subject_clusters(
    operations: tuple[BootstrapNativeOperationReductionInputV3, ...],
    proof: OwnershipSourceProof,
    source_text: str | None,
) -> dict[str, OwnershipSubjectV1]:
    if proof.kind == "anonymous_report":
        return {}
    statements = () if source_text is None else governed_entity_statements(VerifiedOwnershipSource(proof, source_text))
    observed: dict[str, OwnershipSubjectV1] = {}
    for operation in operations:
        fact = operation.operation_member
        if not isinstance(fact, BootstrapProposalFactV3) or fact.polarity != "positive" or fact.commitment != "asserted":
            return {}
        if not statements:
            if len(operations) != 1 or fact.predicate_id != "project_owner" or fact.object.kind != "entity":
                return {}
            statement = None
        else:
            statement = next((item for item in statements if item.predicate_id == fact.predicate_id), None)
            if statement is None or fact.assertion.quote != statement.assertion or fact.predicate_anchor.quote != statement.anchor:
                return {}
            if statement.predicate_id == "entity_type":
                if fact.object.kind != "literal" or fact.object.value.canonical_value != statement.object_text:
                    return {}
            elif fact.object.kind != "entity" or not any(
                mention.mention_digest == fact.object.mention_digest and mention.mention_quote == statement.object_text
                for mention in operation.normalized_proposal.mentions
            ):
                return {}
        primary = _scoped_mention_cluster(operation, proof, proof.subject, fact.subject_mention_digest)
        if primary is None or (primary in observed and observed[primary] != proof.subject.subject):
            return {}
        if fact.object.kind == "entity" and any(
            cluster.cluster_id == primary and fact.object.mention_digest in cluster.mention_digests
            for cluster in operation.source_local_identity.clusters
        ):
            return {}
        observed[primary] = proof.subject.subject
        if statement is not None and statement.object_mention is not None:
            assert fact.object.kind == "entity"
            related = _scoped_mention_cluster(operation, proof, statement.object_mention, fact.object.mention_digest)
            if related is None or (related in observed and observed[related] != statement.object_mention.subject):
                return {}
            observed[related] = statement.object_mention.subject
    if sum(subject == proof.subject.subject for subject in observed.values()) > 1:
        return {}
    return observed


def _scoped_mention_cluster(
    operation: BootstrapNativeOperationReductionInputV3, proof: OwnershipSourceProof,
    expected: OwnershipSubjectMentionV1, mention_digest: str,
) -> str | None:
    matches = tuple(
        mention for mention in operation.normalized_proposal.mentions
        if mention.mention_digest == mention_digest
    )
    if len(matches) != 1:
        return None
    mention = matches[0]
    reference = mention.mention_span
    construction = operation.planning_construction_authority
    if (
        construction is None
        or len(construction.message_admission_identities) != 1
        or not isinstance(reference.text_mapping_proof, VerbatimTextArtifactMappingProof)
        or reference.source_id != operation.source_id
        or reference.retained_text_artifact.content_digest != proof.content_digest
        or mention.mention_quote != expected.quote
        or reference.segment_local_span.substring_digest != sha256(expected.quote.encode("utf-8")).hexdigest()
        or (reference.segment_local_span.start, reference.segment_local_span.end) != (expected.start, expected.end)
    ):
        return None
    message = construction.message_admission_identities[0]
    if (
        message.authenticated_source_reference != proof.retained_message_reference
        or message.message_bytes_digest != proof.content_digest
        or message.delivery_principal_binding_digest != proof.delivery_identity.delivery_principal_binding_digest
    ):
        return None
    cluster_ids = tuple(
        cluster.cluster_id for cluster in operation.source_local_identity.clusters
        if mention_digest in cluster.mention_digests
    )
    return cluster_ids[0] if len(cluster_ids) == 1 else None


def resolve_pending_precedence_target_v3(
    *,
    record_kind: GraphRecordKind,
    record_id: str,
    planning_state: GraphPlanningState,
    sealed_snapshot_digest: str,
    effective_read_set_digest: str,
    source_local_cluster_id: str | None = None,
    source_coordinate_digest: str | None = None,
    producer_operation_execution_id: str | None = None,
    producer_membership_digest: str | None = None,
    canonical_prefix_proof: BootstrapCanonicalPlanningPrefixProofV3 | None = None,
) -> BootstrapNativeTargetAuthorityV3 | None:
    """Return the single current authority, preferring same-key pending state."""

    matches = [
        item
        for item in planning_state.records
        if (
            (item.record.payload.record_kind, item.record.record_id)
            if isinstance(item, PendingPlanningStateRecord)
            else (item.record.payload_record_kind, item.record.record_id)
        )
        == (record_kind, record_id)
    ]
    if len(matches) > 1:
        raise ValueError("native target planning state has duplicate target keys")
    if not matches:
        return None
    state_record = matches[0]
    if isinstance(state_record, PendingPlanningStateRecord):
        if None in (
            source_local_cluster_id,
            source_coordinate_digest,
            producer_operation_execution_id,
            producer_membership_digest,
            canonical_prefix_proof,
        ):
            raise ValueError("pending target requires complete first-use authority")
        target = BootstrapGraphTargetReferenceV3.create(
            record_kind=record_kind,
            record_id=record_id,
            record_digest=state_record.record.planning_record_digest,
        )
        return BootstrapPendingTargetAuthorityV3.create(
            kind="pending",
            target=target,
            source_local_cluster_id=source_local_cluster_id,
            source_coordinate_digest=source_coordinate_digest,
            producing_transaction_group_id=state_record.producing_transaction_group_id,
            producer_operation_execution_id=producer_operation_execution_id,
            producer_membership_digest=producer_membership_digest,
            canonical_prefix_proof=canonical_prefix_proof,
            planning_record_digest=state_record.record.planning_record_digest,
        )
    assert isinstance(state_record, DurablePlanningStateRecord)
    target = BootstrapGraphTargetReferenceV3.create(
        record_kind=record_kind,
        record_id=record_id,
        record_digest=state_record.record.record_digest,
    )
    return BootstrapSnapshotTargetAuthorityV3.create(
        kind="snapshot",
        target=target,
        sealed_snapshot_digest=sealed_snapshot_digest,
        effective_read_set_digest=effective_read_set_digest,
        snapshot_record_digest=state_record.record.record_digest,
    )


class BuiltInBootstrapGraphTargetMaterializationPlannerV3:
    """Pure native target/materialization owner.

    The planner consumes the sealed source construction and target authority;
    it has no store or host-policy access.  Every unsupported or incomplete
    arm remains the established zero-effect unresolved result.
    """

    def __init__(
        self, ownership_source: OwnershipSourceProof | None = None, *, ownership_source_text: str | None = None,
    ) -> None:
        self._ownership_source = ownership_source
        self._ownership_source_text = ownership_source_text

    def plan(
        self, *, request: BootstrapNativeTargetPlanningRequestV3
    ) -> BootstrapGraphTargetMaterializationPlanV3 | BootstrapNativePlanningUnavailableV3:
        operation = request.operation_input
        if operation.operation_member.kind == "fact" and operation.planning_construction_authority is not None:
            return self._plan_fact(request=request)
        if operation.operation_member.kind in {"correction", "retraction"} and operation.planning_construction_authority is not None:
            return self._plan_lifecycle(request=request)
        if operation.operation_member.kind == "action_state" and operation.planning_construction_authority is not None:
            from memorii.core.memory_evolution.bootstrap_action_planning import plan_action

            return plan_action(request=request)
        return BootstrapNativePlanningUnavailableV3.create(
            request_digest=request.request_digest,
            transaction_group_id=request.transaction_group_id,
            operation_execution_id=operation.operation_execution_id,
            operation_id=operation.operation_id,
            proposal_digest=operation.normalized_proposal.proposal_digest,
            status="unresolved",
            reason_codes=("graph_target_missing",),
            sealed_snapshot_digest=request.sealed_snapshot.snapshot_digest,
            effective_read_set_digest=request.effective_read_set.read_set_digest,
            planning_state_before_digest=request.current_planning_state.state_digest,
        )

    def _plan_lifecycle(
        self, *, request: BootstrapNativeTargetPlanningRequestV3,
    ) -> BootstrapGraphTargetMaterializationPlanV3 | BootstrapNativePlanningUnavailableV3:
        """Materialize an immutable lifecycle transition from an exact claim target.

        The selector is resolved against the sealed durable graph and the
        preceding pending plan state.  It deliberately refuses zero or multiple
        matches instead of treating a matching statement digest as a broad
        update query.
        """
        operation = request.operation_input
        member = operation.operation_member
        if isinstance(member, BootstrapProposalCorrectionV3):
            selector_fact = member.corrected_fact
        elif isinstance(member, BootstrapProposalRetractionV3):
            selector_fact = member.retracted_fact
        else:
            return self._unavailable(request=request, reason="graph_target_missing")
        authority = operation.planning_construction_authority
        assert authority is not None
        selector_identity = _resolved_fact_identity(
            request=request, fact=selector_fact, authority=authority,
        )
        if selector_identity is None:
            return self._unavailable(request=request, reason="graph_target_missing")
        selectors = _claim_selector_targets(
            request=request, fact=selector_fact, claim_identity=selector_identity,
        )
        if len(selectors) != 1:
            return self._unavailable(
                request=request,
                reason="graph_target_missing" if not selectors else "graph_target_ambiguous",
            )
        selector = selectors[0]
        role = "corrected_target" if member.kind == "correction" else "retracted_target"
        selector_binding = BootstrapNativeTargetBindingV3.create(
            role=role,
            source_coordinate_digest=_lifecycle_coordinate(operation=operation, fact_digest=selector_fact.fact_digest),
            authority=selector.target_authority,
        )
        transition_temporal = _one_transition_temporal(authority)

        if isinstance(member, BootstrapProposalCorrectionV3):
            replacement_operation = operation.model_copy(
                update={"operation_member": member.replacement_fact}
            )
            replacement = self._plan_fact(
                request=request.model_copy(update={"operation_input": replacement_operation})
            )
            if isinstance(replacement, BootstrapNativePlanningUnavailableV3):
                return self._unavailable(request=request, reason=replacement.reason_codes[0])
            assert isinstance(replacement.operation_seed, BootstrapNativeFactPlanningSeedV3)
            transition, transition_records, transition_evidence = _lifecycle_transition_records(
                request=request,
                transition_kind="correction",
                statement_digest=member.correction_digest,
                temporal=transition_temporal,
            )
            records = tuple(sorted(
                (*replacement.planning_records, *transition_records),
                key=lambda item: (item.record_kind, item.record_id, item.record_digest),
            ))
            terminal = BootstrapNativeTemporalTerminalBindingV3.create(
                operation_execution_id=operation.operation_execution_id,
                operation_id=operation.operation_id,
                temporal_role="transition",
                temporal_consensus_digest=transition_temporal.temporal_consensus_digest,
                planning_record_digest=transition.record_digest,
            )
            seed = BootstrapNativeCorrectionPlanningSeedV3.create(
                kind="correction", selector_targets=(selector,),
                transitions=(transition_records[0].planning_payload,),
                replacement_fact=replacement.operation_seed,
            )
            bindings = (selector_binding, *replacement.target_bindings)
            evidence = (*replacement.evidence_projections, *transition_evidence)
            terminal_bindings = (*replacement.terminal_bindings, terminal)
        else:
            transition, transition_records, transition_evidence = _lifecycle_transition_records(
                request=request,
                transition_kind="retraction",
                statement_digest=member.retraction_digest,
                temporal=transition_temporal,
            )
            records = tuple(sorted(
                transition_records,
                key=lambda item: (item.record_kind, item.record_id, item.record_digest),
            ))
            terminal = BootstrapNativeTemporalTerminalBindingV3.create(
                operation_execution_id=operation.operation_execution_id,
                operation_id=operation.operation_id,
                temporal_role="transition",
                temporal_consensus_digest=transition_temporal.temporal_consensus_digest,
                planning_record_digest=transition.record_digest,
            )
            seed = BootstrapNativeRetractionPlanningSeedV3.create(
                kind="retraction", selector_targets=(selector,),
                transitions=(transition_records[0].planning_payload,),
                citations=tuple(item.citation_record.planning_payload for item in transition_evidence),
                provenances=tuple(item.provenance_record.planning_payload for item in transition_evidence),
            )
            bindings = (selector_binding,)
            evidence = transition_evidence
            terminal_bindings = (terminal,)

        after = fold_native_planning_state(
            state=request.current_planning_state,
            group_id=request.transaction_group_id,
            records=records,
            authority=authority,
        )
        return BootstrapGraphTargetMaterializationPlanV3.create(
            request_digest=request.request_digest,
            transaction_group_id=request.transaction_group_id,
            operation_execution_id=operation.operation_execution_id,
            operation_id=operation.operation_id,
            proposal_digest=operation.normalized_proposal.proposal_digest,
            operation_kind=member.kind,
            sealed_snapshot_digest=request.sealed_snapshot.snapshot_digest,
            effective_read_set_digest=request.effective_read_set.read_set_digest,
            planning_state_before_digest=request.current_planning_state.state_digest,
            target_bindings=tuple(bindings),
            operation_seed=seed,
            planning_records=records,
            terminal_bindings=tuple(terminal_bindings),
            evidence_projections=tuple(evidence),
            identity_materialization=None,
            planning_state_after=after,
        )

    def _plan_fact(
        self, *, request: BootstrapNativeTargetPlanningRequestV3,
    ) -> BootstrapGraphTargetMaterializationPlanV3 | BootstrapNativePlanningUnavailableV3:
        operation = request.operation_input
        fact = operation.operation_member
        assert fact.kind == "fact"
        authority = operation.planning_construction_authority
        assert authority is not None
        candidates = {item.mention_digest: item for item in request.target_resolution_authority.mention_candidates}
        subject_candidate = candidates.get(fact.subject_mention_digest)
        object_candidate = (
            candidates.get(fact.object.mention_digest)
            if fact.object.kind == "entity"
            else None
        )
        if subject_candidate is None or (fact.object.kind == "entity" and object_candidate is None):
            return self._unavailable(request=request, reason="graph_target_missing")
        if len(candidates) != len(request.target_resolution_authority.mention_candidates):
            return self._unavailable(request=request, reason="graph_target_ambiguous")
        mentions = {item.mention_digest: item for item in operation.normalized_proposal.mentions}
        selected_candidates = {fact.subject_mention_digest: subject_candidate}
        if fact.object.kind == "entity":
            assert object_candidate is not None
            selected_candidates[fact.object.mention_digest] = object_candidate
        selected_mentions = tuple(selected_candidates.items())
        if any(mention_digest not in mentions for mention_digest, _ in selected_mentions):
            return self._unavailable(request=request, reason="reference_closure_incomplete")
        governance = authority.segment_governance
        if len(governance.segment_governance_bindings) != 1:
            return self._unavailable(request=request, reason="reference_closure_incomplete")
        observation_bindings = tuple(sorted(
            (BootstrapNativeObservationMentionBindingV3.create(
                    operation_id=operation.operation_id,
                    operation_execution_id=operation.operation_execution_id,
                    mention_digest=mention_digest,
                    mention_span=mentions[mention_digest].mention_span,
                    target_candidate=candidate,
                    segment_governance=governance.segment_governance_bindings[0],
                    message_admission_identities=governance.message_admission_identities,
                )
                for mention_digest, candidate in selected_mentions
            ),
            key=lambda item: item.binding_digest,
        ))
        subject = BootstrapNativeTargetBindingV3.create(
            role="fact_subject", source_coordinate_digest=_mention_coordinate(
                operation=operation, path="fact.subject", mention=fact.subject_mention_digest
            ), authority=subject_candidate.target_authority,
        )
        object_target = (
            BootstrapNativeTargetBindingV3.create(
                role="fact_object", source_coordinate_digest=_mention_coordinate(
                    operation=operation, path="fact.object", mention=fact.object.mention_digest
                ), authority=object_candidate.target_authority,
            )
            if fact.object.kind == "entity" and object_candidate is not None
            else None
        )
        temporal = _one_fact_temporal(authority)
        records: list[BootstrapNativePlanningRecordV3] = []
        definition_records: tuple[BootstrapNativePlanningRecordV3, ...] = ()
        proof = self._ownership_source
        if fact.predicate_id == "entity_type" and proof is not None:
            if scoped_ownership_subject_cluster((operation,), proof, self._ownership_source_text) is None:
                return self._unavailable(request=request, reason="reference_closure_incomplete")
            additions = self._entity_definition_records(
                operation=operation, request=request, candidate=subject_candidate, fact=fact,
            )
            if additions is None:
                return self._unavailable(request=request, reason="reference_closure_incomplete")
            definition_records = additions
            records.extend(definition_records)
        created: list[BootstrapNativeEntitySeedV3] = []
        for candidate in selected_candidates.values():
            if candidate.target_authority.kind != "new_first_use":
                continue
            if any(
                isinstance(item, PendingPlanningStateRecord)
                and item.record.payload.record_kind == "entity_revision"
                and item.record.record_id == candidate.entity_revision_id
                for item in request.current_planning_state.records
            ):
                continue
            decision = next(
                item for item in request.target_resolution_authority.canonical_identity_authority.authority.cluster_decisions
                if item.decision_digest == candidate.canonical_identity_decision_digest
            )
            if decision.kind != "new":
                return self._unavailable(request=request, reason="reference_closure_incomplete")
            scoped_alias = scoped_alias_reservation_for_decision(
                decision=decision, source=self._ownership_source, transaction_group_id=request.transaction_group_id,
            )
            alias_evidence = () if scoped_alias is None else (scoped_alias.source_evidence,)
            entity = EntityRevision.create(
                operation_id=operation.operation_id,
                record_version=1,
                codec_fingerprint=construction_record_codec(authority, "entity_revision"),
                entity_revision_id=candidate.entity_revision_id,
                logical_entity_id=candidate.logical_entity_id,
                lifecycle="active",
                source_evidence=(
                    *alias_evidence,
                    *(LineageEvidenceReference(
                        source_id=item.source_span.source_id,
                        start=item.source_span.projection_span.start,
                        end=item.source_span.projection_span.end,
                        evidence_digest=item.evidence_digest,
                    )
                    for item in authority.evidence_constructions
                    if item.evidence_item_digest in decision.proof.alias_proof_digests),
                ),
            )
            entity_record = build_native_planning_record(
                operation=operation, group_id=request.transaction_group_id, record=entity,
            )
            records.append(entity_record)
            aliases = ()
            if scoped_alias is not None:
                alias_record = build_native_planning_record(
                    operation=operation, group_id=request.transaction_group_id,
                    record=AliasRevision.create(
                        operation_id=operation.operation_id, record_version=1,
                        codec_fingerprint=construction_record_codec(authority, "alias_revision"),
                        alias_revision_id=scoped_alias.alias_revision_id,
                        entity_revision_id=scoped_alias.entity_revision_id,
                        logical_entity_id=scoped_alias.logical_entity_id,
                        alias_namespace=SCOPED_EXTERNAL_OWNERSHIP_ALIAS_NAMESPACE,
                        normalized_alias_key=scoped_alias.subject.binding_digest(),
                        source_evidence=alias_evidence,
                    ),
                )
                records.append(alias_record)
                aliases = (alias_record.planning_payload,)
            type_evidence = ()
            if candidate == subject_candidate:
                aliases = (*aliases, *(record.planning_payload for record in definition_records
                                       if isinstance(record.planning_payload, PlanningAliasRevision)))
                type_evidence = tuple(record.planning_payload for record in definition_records
                                      if isinstance(record.planning_payload, PlanningTypeEvidence))
            created.append(BootstrapNativeEntitySeedV3.create(
                kind="entity", source_local_cluster_id=candidate.source_local_cluster_id,
                mention_digests=decision.proof.mention_digests,
                canonical_identity_decision_digest=decision.decision_digest,
                canonical_identity_proof_digest=decision.proof.proof_digest,
                seed_producer_operation_execution_id=decision.seed_producer_operation_execution_id,
                seed_producer_source_coordinate_digest=decision.seed_producer_source_coordinate_digest,
                logical_entity_id=candidate.logical_entity_id,
                entity_revision_id=candidate.entity_revision_id,
                entity_revision=entity_record.planning_payload,
                aliases=aliases, type_evidence=type_evidence,
                alias_type_proof_digest=contract_digest(
                    b"memorii.bootstrap-graph.native-entity-alias-type-proof.v3",
                    decision.decision_digest,
                ),
            ))
        claim_id = contract_digest(
            b"memorii.bootstrap-graph.native-fact-claim.v3",
            (operation.operation_execution_id, fact.fact_digest),
        )
        claim = _claim_assertion(
            operation=operation, fact=fact, claim_id=claim_id, authority=authority,
            temporal=temporal, subject=subject_candidate, object_target=object_candidate,
            target_resolution_authority=request.target_resolution_authority,
        )
        claim_record = build_native_planning_record(operation=operation, group_id=request.transaction_group_id, record=claim)
        projection = ClaimProjection.create(
            operation_id=operation.operation_id, codec_fingerprint=construction_record_codec(authority, "claim_projection"),
            claim_projection_id=contract_digest(b"memorii.bootstrap-graph.native-fact-projection.v3", claim_id),
            claim_assertion_id=claim_id,
            subject_entity_revision_id=subject_candidate.entity_revision_id,
            subject_logical_entity_id=subject_candidate.logical_entity_id,
            object_entity_revision_id=(
                object_candidate.entity_revision_id if object_candidate is not None else None
            ),
            object_logical_entity_id=(
                object_candidate.logical_entity_id if object_candidate is not None else None
            ),
        )
        projection_record = build_native_planning_record(operation=operation, group_id=request.transaction_group_id, record=projection)
        relation_record = None
        if object_candidate is not None:
            relation = RelationRevision.create(
                operation_id=operation.operation_id, codec_fingerprint=construction_record_codec(authority, "relation_revision"),
                relation_revision_id=contract_digest(b"memorii.bootstrap-graph.native-fact-relation.v3", claim_id),
                subject_entity_revision_id=subject_candidate.entity_revision_id,
                subject_logical_entity_id=subject_candidate.logical_entity_id,
                object_entity_revision_id=object_candidate.entity_revision_id,
                object_logical_entity_id=object_candidate.logical_entity_id,
                predicate_id=fact.predicate_id,
            )
            relation_record = build_native_planning_record(
                operation=operation, group_id=request.transaction_group_id, record=relation
            )
        records.extend(
            (claim_record, projection_record)
            if relation_record is None
            else (claim_record, projection_record, relation_record)
        )
        citations = []
        provenances = []
        evidence_projections = []
        for evidence in authority.evidence_constructions:
            citation = CitationRecord.create(
                operation_id=operation.operation_id, codec_fingerprint=construction_record_codec(authority, "citation"),
                citation_id=evidence.citation_id, cited_record_id=claim_id,
            )
            provenance = ProvenanceRecord.create(
                operation_id=operation.operation_id, codec_fingerprint=construction_record_codec(authority, "provenance"),
                provenance_id=evidence.provenance_id, source_id=operation.source_id,
            )
            citation_record = build_native_planning_record(operation=operation, group_id=request.transaction_group_id, record=citation)
            provenance_record = build_native_planning_record(operation=operation, group_id=request.transaction_group_id, record=provenance)
            records.extend((citation_record, provenance_record))
            citations.append(citation_record.planning_payload)
            provenances.append(provenance_record.planning_payload)
            evidence_projections.append(BootstrapNativeEvidenceProjectionV3.create(
                operation_execution_id=operation.operation_execution_id,
                evidence_item_digest=evidence.evidence_item_digest,
                citation_record=citation_record, provenance_record=provenance_record,
            ))
        terminal = BootstrapNativeTemporalTerminalBindingV3.create(
            operation_execution_id=operation.operation_execution_id, operation_id=operation.operation_id,
            temporal_role=temporal.temporal_role, temporal_consensus_digest=temporal.temporal_consensus_digest,
            planning_record_digest=claim_record.record_digest,
        )
        records = sorted(records, key=lambda item: (item.record_kind, item.record_id, item.record_digest))
        after = fold_native_planning_state(
            state=request.current_planning_state, group_id=request.transaction_group_id,
            records=tuple(records), authority=authority,
        )
        seed = BootstrapNativeFactPlanningSeedV3.create(
            kind="fact", fact=fact, subject_target=subject, object_target=object_target,
            created_entities=tuple(sorted(created, key=lambda item: item.entity_revision_id)),
            claim_assertion=claim_record.planning_payload,
            claim_projection=projection_record.planning_payload,
            relation_revision=(
                relation_record.planning_payload if relation_record is not None else None
            ),
            citations=tuple(citations), provenances=tuple(provenances), terminal_bindings=(terminal,),
        )
        return BootstrapGraphTargetMaterializationPlanV3.create(
            request_digest=request.request_digest, transaction_group_id=request.transaction_group_id,
            operation_execution_id=operation.operation_execution_id, operation_id=operation.operation_id,
            proposal_digest=operation.normalized_proposal.proposal_digest, operation_kind="fact",
            sealed_snapshot_digest=request.sealed_snapshot.snapshot_digest,
            effective_read_set_digest=request.effective_read_set.read_set_digest,
            planning_state_before_digest=request.current_planning_state.state_digest,
            target_bindings=(subject,) if object_target is None else (subject, object_target),
            operation_seed=seed,
            planning_records=tuple(records), terminal_bindings=(terminal,),
            evidence_projections=tuple(evidence_projections), identity_materialization=None,
            planning_state_after=after, observation_mention_bindings=observation_bindings,
        )

    def _entity_definition_records(
        self, *, operation: BootstrapNativeOperationReductionInputV3,
        request: BootstrapNativeTargetPlanningRequestV3, candidate: BootstrapNativeMentionTargetCandidateV3,
        fact: BootstrapProposalFactV3,
    ) -> tuple[BootstrapNativePlanningRecordV3, ...] | None:
        proof = self._ownership_source
        text = self._ownership_source_text
        authority = operation.planning_construction_authority
        if not isinstance(proof, HostObservedSourceV1) or text is None or authority is None:
            return None
        verified = VerifiedOwnershipSource(proof, text)
        definition = next((
            item for item in governed_entity_statements(verified)
            if item.predicate_id == "entity_type" and item.assertion == fact.assertion.quote
        ), None)
        if definition is None:
            return None
        kind = proof.subject.subject.kind
        source_span = fact.assertion.span.segment_local_span
        evidence = LineageEvidenceReference(
            source_id=operation.source_id, start=source_span.start, end=source_span.end,
            evidence_digest=fact.assertion.item_digest,
        )
        typed = TypeEvidence.create(
            operation_id=operation.operation_id, record_version=1,
            codec_fingerprint=construction_record_codec(authority, "type_evidence"),
            evidence_id=contract_digest(b"memorii.source-backed-entity-type.v1", (candidate.entity_revision_id, fact.fact_digest)),
            entity_reference=CanonicalEntityRevisionRef(
                entity_revision_id=candidate.entity_revision_id, logical_entity_id=candidate.logical_entity_id,
            ),
            asserted_type="ProjectId" if kind == "project" else "ServiceId",
            origin="certified_source_assertion", source_evidence=(evidence,),
            authority=authority.source_authority_evidence.authority,
            recorded_at=request.sealed_snapshot.system_as_of,
            proof_policy_fingerprint=authority.predicate_state_rule.policy_fingerprint,
        )
        records = [build_native_planning_record(operation=operation, group_id=request.transaction_group_id, record=typed)]
        if definition.alias is None:
            return tuple(records)
        alias, start, end = definition.alias
        scoped = proof.subject.subject
        namespace_digest = contract_digest(
            b'memorii.semantic-ingestion.governed-entity-alias-scope.v1',
            (scoped.connector_namespace, scoped.tenant_partition_id, scoped.fact_scope),
        )
        namespace = f"memorii.governed-entity-alias.v1:{namespace_digest}"
        normalized = normalize_query_text(alias)
        alias_id = contract_digest(b"memorii.source-backed-entity-alias.v1", (namespace, normalized))
        if any(
            isinstance(row.payload, AliasRevision) and (
                row.record_id == alias_id or (row.payload.alias_namespace, row.payload.normalized_alias_key) == (namespace, normalized)
            )
            for row in request.sealed_snapshot.canonical_graph.records
        ):
            return None
        payload = SourceGroundedAliasPayload.create(
            alias_namespace=namespace, normalized_alias_key=normalized,
            entity_revision_id=candidate.entity_revision_id, logical_entity_id=candidate.logical_entity_id,
            source_evidence=(LineageEvidenceReference(
                source_id=operation.source_id, start=start, end=end, evidence_digest=proof.receipt_digest(),
            ),),
        )
        records.append(build_native_planning_record(
            operation=operation, group_id=request.transaction_group_id,
            record=AliasRevision.create(
                operation_id=operation.operation_id, record_version=1,
                codec_fingerprint=construction_record_codec(authority, "alias_revision"), alias_revision_id=alias_id,
                alias_namespace=payload.alias_namespace, normalized_alias_key=payload.normalized_alias_key,
                entity_revision_id=payload.entity_revision_id, logical_entity_id=payload.logical_entity_id,
                source_evidence=payload.source_evidence,
            ),
        ))
        return tuple(records)

    @staticmethod
    def _unavailable(*, request: BootstrapNativeTargetPlanningRequestV3, reason: str) -> BootstrapNativePlanningUnavailableV3:
        operation = request.operation_input
        return BootstrapNativePlanningUnavailableV3.create(
            request_digest=request.request_digest, transaction_group_id=request.transaction_group_id,
            operation_execution_id=operation.operation_execution_id, operation_id=operation.operation_id,
            proposal_digest=operation.normalized_proposal.proposal_digest, status="unresolved",
            reason_codes=(reason,), sealed_snapshot_digest=request.sealed_snapshot.snapshot_digest,
            effective_read_set_digest=request.effective_read_set.read_set_digest,
            planning_state_before_digest=request.current_planning_state.state_digest,
        )


def _lifecycle_coordinate(*, operation: BootstrapNativeOperationReductionInputV3, fact_digest: str) -> str:
    return contract_digest(
        b"memorii.bootstrap-graph.lifecycle-claim-selector-coordinate.v3",
        {
            "operation_member_digest": operation.operation_subject.member_digest,
            "fact_digest": fact_digest,
        },
    )


def _resolved_fact_identity(
    *, request: BootstrapNativeTargetPlanningRequestV3, fact,
    authority: BootstrapNativePlanningConstructionAuthorityV3,
) -> AcceptedClaimIdentity | None:
    candidates = {
        item.mention_digest: item
        for item in request.target_resolution_authority.mention_candidates
    }
    subject = candidates.get(fact.subject_mention_digest)
    object_target = (
        candidates.get(fact.object.mention_digest)
        if fact.object.kind == "entity"
        else None
    )
    if subject is None or (fact.object.kind == "entity" and object_target is None):
        return None
    return _claim_identity_for_resolved_fact(
        fact=fact,
        authority=authority,
        subject=subject,
        object_target=object_target,
        target_resolution_authority=request.target_resolution_authority,
    )


def _claim_selector_targets(
    *, request: BootstrapNativeTargetPlanningRequestV3, fact, claim_identity: AcceptedClaimIdentity,
) -> tuple[BootstrapNativeSelectorTargetV3, ...]:
    """Resolve an exact immutable assertion key from pending state or sealed graph."""
    operation = request.operation_input
    coordinate = _lifecycle_coordinate(operation=operation, fact_digest=fact.fact_digest)
    selector_digest = contract_digest(
        b"memorii.bootstrap-graph.lifecycle-claim-selector.v3",
        {
            "operation_member_digest": operation.operation_subject.member_digest,
            "assertion_key": claim_identity.assertion_key_at_recording,
        },
    )
    matches: list[tuple[str, str, BootstrapNativeTargetAuthorityV3]] = []
    for item in request.current_planning_state.records:
        if not isinstance(item, PendingPlanningStateRecord):
            continue
        payload = item.record.payload
        if payload.record_kind != "claim_assertion":
            continue
        values = payload.planning_record
        stored_identity = values.get("claim_identity")
        if not isinstance(stored_identity, dict):
            continue
        try:
            stored_key = SemanticAssertionKey.model_validate(
                stored_identity["assertion_key_at_recording"]
            )
        except (KeyError, ValueError, TypeError):
            continue
        if stored_key != claim_identity.assertion_key_at_recording:
            continue
        membership = next(
            (
                row
                for row in request.target_resolution_authority.canonical_identity_authority.authority.source_operation_memberships
                if row.operation_id == values.get("operation_id")
            ),
            None,
        )
        if membership is None:
            continue
        target = BootstrapGraphTargetReferenceV3.create(
            record_kind="claim_assertion",
            record_id=item.record.record_id,
            record_digest=item.record.planning_record_digest,
        )
        authority = BootstrapPendingTargetAuthorityV3.create(
            kind="pending",
            target=target,
            source_local_cluster_id=contract_digest(
                b"memorii.bootstrap-graph.lifecycle-pending-selector-cluster.v3",
                (selector_digest, item.record.record_id),
            ),
            source_coordinate_digest=coordinate,
            producing_transaction_group_id=item.producing_transaction_group_id,
            producer_operation_execution_id=membership.operation_execution_id,
            producer_membership_digest=membership.membership_digest,
            canonical_prefix_proof=request.target_resolution_authority.canonical_prefix_proof,
            planning_record_digest=item.record.planning_record_digest,
        )
        matches.append((item.record.record_id, item.record.planning_record_digest, authority))
    pending_ids = {record_id for record_id, _, _ in matches}
    for item in request.sealed_snapshot.canonical_graph.records:
        if item.payload_record_kind != "claim_assertion":
            continue
        claim = item.payload
        if not isinstance(claim, ClaimAssertion) or claim.claim_identity is None or (
            claim.claim_identity.assertion_key_at_recording
            != claim_identity.assertion_key_at_recording
        ):
            continue
        if item.record_id in pending_ids:
            continue
        target = BootstrapGraphTargetReferenceV3.create(
            record_kind="claim_assertion", record_id=item.record_id, record_digest=item.record_digest,
        )
        authority = BootstrapSnapshotTargetAuthorityV3.create(
            kind="snapshot", target=target,
            sealed_snapshot_digest=request.sealed_snapshot.snapshot_digest,
            effective_read_set_digest=request.effective_read_set.read_set_digest,
            snapshot_record_digest=item.record_digest,
        )
        matches.append((item.record_id, item.record_digest, authority))
    return tuple(
        BootstrapNativeSelectorTargetV3.create(
            selector_digest=selector_digest,
            selector_kind="claim",
            target_authority=authority,
            target_record_kind="claim_assertion",
            target_record_id=record_id,
            target_record_planning_or_snapshot_digest=record_digest,
        )
        for record_id, record_digest, authority in sorted(matches)
    )


def _one_transition_temporal(authority: BootstrapNativePlanningConstructionAuthorityV3):
    rows = tuple(item for item in authority.temporal_constructions if item.temporal_role == "transition")
    if len(rows) != 1:
        raise ValueError("native lifecycle planning temporal construction is incomplete")
    return rows[0]


def _lifecycle_transition_records(
    *, request: BootstrapNativeTargetPlanningRequestV3, transition_kind: str,
    statement_digest: str, temporal,
) -> tuple[TemporalTransitionRecord, tuple[BootstrapNativePlanningRecordV3, ...], tuple[BootstrapNativeEvidenceProjectionV3, ...]]:
    operation = request.operation_input
    authority = operation.planning_construction_authority
    assert authority is not None
    transition_id = contract_digest(
        b"memorii.bootstrap-graph.native-lifecycle-transition.v3",
        (operation.operation_execution_id, transition_kind, statement_digest),
    )
    body = {
        "record_kind": "temporal_transition",
        "operation_id": operation.operation_id,
        "record_version": 1,
        "codec_fingerprint": construction_record_codec(authority, "temporal_transition"),
        "transition_kind": transition_kind,
        "transition_id": transition_id,
        "statement_digest": statement_digest,
        "valid_interval": temporal.accepted_temporal_evidence.valid_interval,
        "temporal_evidence": temporal.accepted_temporal_evidence,
        "temporal_decision_binding": temporal.temporal_decision_binding,
        "system_interval": None,
    }
    provisional = TemporalTransitionRecord.model_construct(**body, record_digest="0" * 64)
    transition = TemporalTransitionRecord.model_validate(body | {
        "record_digest": contract_digest(
            b"memorii.semantic-ingestion.temporal-carrier.v1",
            provisional.model_dump(mode="python", exclude={"record_digest"}),
        )
    })
    records: list[BootstrapNativePlanningRecordV3] = [
        build_native_planning_record(operation=operation, group_id=request.transaction_group_id, record=transition)
    ]
    projections = []
    for evidence in authority.evidence_constructions:
        citation = CitationRecord.create(
            operation_id=operation.operation_id,
            codec_fingerprint=construction_record_codec(authority, "citation"),
            citation_id=contract_digest(
                b"memorii.bootstrap-graph.native-lifecycle-citation-id.v3",
                (operation.operation_execution_id, transition_id, evidence.evidence_item_digest),
            ),
            cited_record_id=transition_id,
        )
        provenance = ProvenanceRecord.create(
            operation_id=operation.operation_id,
            codec_fingerprint=construction_record_codec(authority, "provenance"),
            provenance_id=contract_digest(
                b"memorii.bootstrap-graph.native-lifecycle-provenance-id.v3",
                (operation.operation_execution_id, transition_id, evidence.evidence_item_digest),
            ),
            source_id=operation.source_id,
        )
        citation_record = build_native_planning_record(operation=operation, group_id=request.transaction_group_id, record=citation)
        provenance_record = build_native_planning_record(operation=operation, group_id=request.transaction_group_id, record=provenance)
        records.extend((citation_record, provenance_record))
        projections.append(BootstrapNativeEvidenceProjectionV3.create(
            operation_execution_id=operation.operation_execution_id,
            evidence_item_digest=evidence.evidence_item_digest,
            citation_record=citation_record,
            provenance_record=provenance_record,
        ))
    return transition, tuple(records), tuple(projections)


def construction_record_codec(authority: BootstrapNativePlanningConstructionAuthorityV3, kind: GraphRecordKind) -> str:
    """Resolve the published codec for a durable record kind."""
    entries = tuple(item for item in authority.planning_codec_entries if item.record_kind == kind)
    if len(entries) != 1:
        raise ValueError("native planning codec authority is incomplete")
    return entries[0].codec_fingerprint


def _planning_codec(authority: BootstrapNativePlanningConstructionAuthorityV3, kind: GraphRecordKind) -> str:
    entries = tuple(item for item in authority.planning_codec_entries if item.record_kind == kind)
    if len(entries) != 1:
        raise ValueError("native fact planning codec authority is incomplete")
    return entries[0].planning_projection_codec_fingerprint


def _planning_schema(authority: BootstrapNativePlanningConstructionAuthorityV3, kind: GraphRecordKind) -> str:
    entries = tuple(item for item in authority.planning_codec_entries if item.record_kind == kind)
    if len(entries) != 1:
        raise ValueError("native fact planning codec authority is incomplete")
    return entries[0].planning_projection_schema_fingerprint


def _mention_coordinate(*, operation: BootstrapNativeOperationReductionInputV3, path: str, mention: str) -> str:
    member = operation.operation_member
    member_digest = operation.operation_subject.member_digest
    if isinstance(member, BootstrapProposalFactV3) and member.predicate_id in {"entity_type", "service_owner", "split_from"}:
        # The historic subject digest can repeat when a service is the
        # subject of several statements. The new governed predicates use
        # their full assertion digest to distinguish each occurrence.
        member_digest = member.fact_digest
    return contract_digest(
        b"memorii.bootstrap-graph.cluster-reference-coordinate.v3",
        {"operation_member_digest": member_digest, "path": path, "mention_digest": mention},
    )


def _one_fact_temporal(authority: BootstrapNativePlanningConstructionAuthorityV3):
    rows = tuple(
        item
        for item in authority.temporal_constructions
        if item.temporal_role in {"assertion", "replacement"}
    )
    if len(rows) != 1:
        raise ValueError("native fact planning temporal construction is incomplete")
    return rows[0]


def _claim_identity_for_resolved_fact(
    *, fact, authority: BootstrapNativePlanningConstructionAuthorityV3,
    subject: BootstrapNativeMentionTargetCandidateV3,
    object_target: BootstrapNativeMentionTargetCandidateV3 | None,
    target_resolution_authority: BootstrapNativeTargetResolutionAuthorityV3,
) -> AcceptedClaimIdentity:
    """Build the canonical selector identity from resolved graph targets only."""
    canonical = target_resolution_authority.canonical_identity_authority.authority
    decision_digests = {subject.canonical_identity_decision_digest}
    if object_target is not None:
        decision_digests.add(object_target.canonical_identity_decision_digest)
    decisions = tuple(
        item for item in canonical.cluster_decisions
        if item.decision_digest in decision_digests
    )
    if (
        len(decisions) != len(decision_digests)
        or any(
            item.proof.required_scope_set_digest != authority.required_scope_set_digest
            or item.proof.authorized_scope_identity != canonical.authorized_scope_identity
            or item.proof.sealed_snapshot_digest != canonical.sealed_snapshot_digest
            for item in decisions
        )
    ):
        raise ValueError("native fact claim identity authority is incomplete")
    object_assertion_ref = (
        ImmutableAssertionEntityRef(
            entity_revision_id=object_target.entity_revision_id,
            logical_entity_id_at_assertion=object_target.logical_entity_id,
        )
        if object_target is not None
        else None
    )
    claim_value = (
        SemanticClaimValueKey(
            object_kind="entity",
            object_logical_entity_id=object_target.logical_entity_id,
            value_policy_fingerprint=authority.predicate_state_rule.policy_fingerprint,
        )
        if object_target is not None
        else SemanticClaimValueKey(
            object_kind="literal",
            literal_type=fact.object.value.literal_type.value,
            canonical_literal_value=fact.object.value.canonical_value,
            value_policy_fingerprint=authority.predicate_state_rule.policy_fingerprint,
        )
    )
    return AcceptedClaimIdentity(
        subject_assertion_ref=ImmutableAssertionEntityRef(
            entity_revision_id=subject.entity_revision_id,
            logical_entity_id_at_assertion=subject.logical_entity_id,
        ),
        object_assertion_ref=object_assertion_ref,
        assertion_key_at_recording=SemanticAssertionKey(
            slot=SemanticClaimSlotKey(
                subject_logical_entity_id=subject.logical_entity_id,
                predicate_id=fact.predicate_id,
                scope_identity=canonical.authorized_scope_identity,
                qualifier_partition=(
                    (("source_id", authority.source_id),)
                    if is_source_attributed_open_predicate(authority.predicate_state_rule)
                    else ()
                ),
            ),
            value=claim_value,
        ),
        predicate_state_rule=authority.predicate_state_rule,
        identity_lineage_snapshot_digest=canonical.sealed_snapshot_digest,
    )
def _claim_assertion(*, operation, fact, claim_id: str, authority, temporal, subject, object_target, target_resolution_authority):
    claim_identity = _claim_identity_for_resolved_fact(
        fact=fact,
        authority=authority,
        subject=subject,
        object_target=object_target,
        target_resolution_authority=target_resolution_authority,
    )
    body = {
        "record_kind": "claim_assertion", "operation_id": operation.operation_id,
        "record_version": 1,
        "codec_fingerprint": construction_record_codec(authority, "claim_assertion"), "claim_assertion_id": claim_id,
        "statement_digest": _fact_statement_selector_digest(
            fact=fact,
            mentions={item.mention_digest: item for item in operation.normalized_proposal.mentions},
        ),
        "valid_interval": temporal.accepted_temporal_evidence.valid_interval,
        "temporal_evidence": temporal.accepted_temporal_evidence,
        "temporal_decision_binding": temporal.temporal_decision_binding,
        "claim_identity": claim_identity,
        "source_authority_evidence": authority.source_authority_evidence,
        "predicate_trust_rule": authority.predicate_trust_rule,
    }
    provisional = ClaimAssertion.model_construct(**body, record_digest="0" * 64)
    digest_body = provisional.model_dump(mode="python", exclude={"record_digest"})
    return ClaimAssertion.model_validate(body | {
        "record_digest": contract_digest(b"memorii.semantic-ingestion.temporal-carrier.v1", digest_body)
    })


def _fact_statement_selector_digest(
    *, fact: BootstrapProposalFactV3,
    mentions: Mapping[str, BootstrapProposalMentionV3],
) -> str:
    """Bind a lifecycle selector to grounded source content, never local IDs."""
    def mention_substring(mention_digest: str) -> str:
        mention = mentions.get(mention_digest)
        if mention is None:
            raise ValueError("claim statement selector mention is absent")
        return contract_digest(
            b"memorii.bootstrap-graph.grounded-substring.v3", mention.mention_quote
        )

    object_value: dict[str, object]
    if fact.object.kind == "entity":
        object_value = {
            "kind": "entity",
            "grounded_substring_digest": mention_substring(fact.object.mention_digest),
        }
    else:
        object_value = {
            "kind": "literal",
            "literal_type": fact.object.value.literal_type.value,
            "canonical_value": fact.object.value.canonical_value,
            "unit": fact.object.value.unit,
        }
    return contract_digest(
        b"memorii.bootstrap-graph.claim-statement-selector.v3",
        {
            "predicate_id": fact.predicate_id,
            "assertion_substring_digest": contract_digest(
                b"memorii.bootstrap-graph.grounded-substring.v3", fact.assertion.quote
            ),
            "subject_grounded_substring_digest": mention_substring(fact.subject_mention_digest),
            "object": object_value,
            "polarity": fact.polarity,
            "commitment": str(fact.commitment),
            "attribution_grounded_substring_digest": (
                None
                if fact.attributed_to_mention_digest is None
                else mention_substring(fact.attributed_to_mention_digest)
            ),
            "temporal_qualifier_substring_digests": tuple(
                sorted(
                    contract_digest(
                        b"memorii.bootstrap-graph.grounded-substring.v3", item.quote
                    )
                    for item in fact.temporal_qualifiers
                )
            ),
        },
    )


def _lifecycle_existing_identity_targets(
    *,
    operation_inputs: tuple[BootstrapNativeOperationReductionInputV3, ...],
    clusters: BootstrapSourceLocalIdentityResolutionV3,
    memberships: tuple[BootstrapSourceOperationMembershipV3, ...],
    sealed_snapshot: SealedGraphStateSnapshot,
    effective_read_set: GraphReadSet,
    planning_state: GraphPlanningState,
    authorized_scope_identity: str,
) -> tuple[
    dict[str, tuple[BootstrapGraphTargetReferenceV3, BootstrapNativeTargetAuthorityV3]],
    set[str],
]:
    """Resolve lifecycle selector roles to one scoped immutable prior claim."""
    cluster_by_mention = {
        mention: cluster.cluster_id
        for cluster in clusters.clusters
        for mention in cluster.mention_digests
    }
    member_by_operation_id = {item.operation_id: item for item in memberships}

    def pending_claims():
        for item in planning_state.records:
            if not isinstance(item, PendingPlanningStateRecord):
                continue
            payload = item.record.payload
            if payload.record_kind != "claim_assertion":
                continue
            values = payload.planning_record
            identity = values.get("claim_identity")
            if not isinstance(identity, dict):
                continue
            try:
                yield (
                    item.record.record_id,
                    item.record.planning_record_digest,
                    values["statement_digest"],
                    AcceptedClaimIdentity.model_validate(identity),
                )
            except (KeyError, TypeError, ValueError):
                continue

    def snapshot_claims():
        for item in sealed_snapshot.canonical_graph.records:
            claim = item.payload
            if isinstance(claim, ClaimAssertion) and claim.claim_identity is not None:
                yield item.record_id, item.record_digest, claim.statement_digest, claim.claim_identity

    claim_rows = (*pending_claims(), *snapshot_claims())

    def entity_target(ref: ImmutableAssertionEntityRef, cluster_id: str):
        pending_rows = []
        for item in planning_state.records:
            if not isinstance(item, PendingPlanningStateRecord):
                continue
            payload = item.record.payload
            if payload.record_kind != "entity_revision" or item.record.record_id != ref.entity_revision_id:
                continue
            values = payload.planning_record
            if values.get("logical_entity_id") != ref.logical_entity_id_at_assertion:
                continue
            operation_id = values.get("operation_id")
            membership = (
                member_by_operation_id.get(operation_id)
                if isinstance(operation_id, str)
                else None
            )
            if membership is None:
                continue
            target = BootstrapGraphTargetReferenceV3.create(
                record_kind="entity_revision",
                record_id=item.record.record_id,
                record_digest=item.record.planning_record_digest,
            )
            prefix = BootstrapCanonicalPlanningPrefixProofV3.create(
                authority_base_planning_state_digest=planning_state.state_digest,
                membership=membership,
                preceding_memberships=(),
                prefix_planning_state_digest=planning_state.state_digest,
                required_producer_record_digests=(),
            )
            pending_rows.append((
                target,
                BootstrapPendingTargetAuthorityV3.create(
                    kind="pending",
                    target=target,
                    source_local_cluster_id=cluster_id,
                    source_coordinate_digest=contract_digest(
                        b"memorii.bootstrap-graph.lifecycle-existing-entity-coordinate.v3",
                        (cluster_id, item.record.record_id),
                    ),
                    producing_transaction_group_id=item.producing_transaction_group_id,
                    producer_operation_execution_id=membership.operation_execution_id,
                    producer_membership_digest=membership.membership_digest,
                    canonical_prefix_proof=prefix,
                    planning_record_digest=item.record.planning_record_digest,
                ),
            ))
        pending_ids = {target.record_id for target, _ in pending_rows}
        snapshot_rows = []
        for item in sealed_snapshot.canonical_graph.records:
            entity = item.payload
            if (
                item.payload_record_kind != "entity_revision"
                or not isinstance(entity, EntityRevision)
                or entity.entity_revision_id != ref.entity_revision_id
                or entity.logical_entity_id != ref.logical_entity_id_at_assertion
                or item.record_id in pending_ids
            ):
                continue
            target = BootstrapGraphTargetReferenceV3.create(
                record_kind="entity_revision", record_id=item.record_id, record_digest=item.record_digest,
            )
            snapshot_rows.append((
                target,
                BootstrapSnapshotTargetAuthorityV3.create(
                    kind="snapshot",
                    target=target,
                    sealed_snapshot_digest=sealed_snapshot.snapshot_digest,
                    effective_read_set_digest=effective_read_set.read_set_digest,
                    snapshot_record_digest=item.record_digest,
                ),
            ))
        rows = (*pending_rows, *snapshot_rows)
        return rows[0] if len(rows) == 1 else None

    resolved: dict[str, tuple[BootstrapGraphTargetReferenceV3, BootstrapNativeTargetAuthorityV3]] = {}
    denied: set[str] = set()
    for operation in operation_inputs:
        member = operation.operation_member
        if not isinstance(
            member, (BootstrapProposalCorrectionV3, BootstrapProposalRetractionV3)
        ):
            continue
        selector_fact = (
            member.corrected_fact
            if isinstance(member, BootstrapProposalCorrectionV3)
            else member.retracted_fact
        )
        selector_mentions = {item.mention_digest: item for item in operation.normalized_proposal.mentions}
        selector_digest = _fact_statement_selector_digest(fact=selector_fact, mentions=selector_mentions)
        matches = {
            record_id: identity
            for record_id, _digest, statement_digest, identity in claim_rows
            if (
                statement_digest == selector_digest
                and identity.assertion_key_at_recording.slot.scope_identity == authorized_scope_identity
            )
        }
        if len(matches) != 1:
            denied.update(
                cluster_by_mention[mention]
                for mention in (
                    selector_fact.subject_mention_digest,
                    *(
                        (selector_fact.object.mention_digest,)
                        if selector_fact.object.kind == "entity"
                        else ()
                    ),
                )
                if mention in cluster_by_mention
            )
            continue
        matched_identity = next(iter(matches.values()))
        selector_roles: list[tuple[str, ImmutableAssertionEntityRef | None]] = [
            (selector_fact.subject_mention_digest, matched_identity.subject_assertion_ref)
        ]
        if selector_fact.object.kind == "entity":
            selector_roles.append((
                selector_fact.object.mention_digest,
                matched_identity.object_assertion_ref,
            ))
        if any(ref is None for _, ref in selector_roles):
            denied.update(cluster_by_mention[mention] for mention, _ in selector_roles if mention in cluster_by_mention)
            continue
        for mention, ref in selector_roles:
            assert ref is not None
            cluster_id = cluster_by_mention.get(mention)
            if cluster_id is None:
                continue
            target = entity_target(ref, cluster_id)
            if target is None:
                denied.add(cluster_id)
                continue
            previous = resolved.get(cluster_id)
            if previous is not None and previous[0] != target[0]:
                denied.add(cluster_id)
                continue
            resolved[cluster_id] = target
    return resolved, denied


def build_native_planning_record(
    *, operation: BootstrapNativeOperationReductionInputV3, group_id: str, record: CanonicalGraphRecord,
) -> BootstrapNativePlanningRecordV3:
    """Bind a newly planned canonical record to its exact operation member."""
    payload = canonical_planning_payload_from_record(record, transaction_group_id=group_id)
    return BootstrapNativePlanningRecordV3.create(
        operation_execution_id=operation.operation_execution_id, record_kind=record.record_kind,
        record_id=graph_record_id(record), precondition=AbsentPlanningPrecondition(), planning_payload=payload,
        source_member_digest=operation.operation_subject.member_digest,
    )


def fold_native_planning_state(
    *, state: GraphPlanningState, group_id: str, records: tuple[BootstrapNativePlanningRecordV3, ...],
    authority: BootstrapNativePlanningConstructionAuthorityV3,
) -> GraphPlanningState:
    """Fold deterministic pending creates against the sealed planning prefix."""
    mutations = tuple(sorted((
            PlanningGraphRecordMutation.create(
            mutation_kind="create", record_kind=record.record_kind, record_id=record.record_id,
            before=record.precondition,
            after_planning_record=PlanningSnapshotGraphRecord.create(
                record_id=record.record_id, record_version=record.planning_payload.planning_record["record_version"],
                payload=record.planning_payload,
                planning_projection_codec_fingerprint=_planning_codec(authority, record.record_kind),
                planning_projection_schema_fingerprint=_planning_schema(authority, record.record_kind),
            ),
        ) for record in records
    ), key=lambda item: (item.record_kind, item.record_id)))
    return state.apply(GraphPlanningDelta.create(
        sequence=len(state.applied_planned_delta_digests) + 1,
        base_state_digest=state.state_digest, producing_transaction_group_id=group_id,
        mutations=mutations,
    ))


class BootstrapCanonicalIdentityBindingAllocationProjectorV3:
    """Pure v69-v74 source-wide canonical allocation authority projector.

    All authority inputs are explicit.  A caller persists the returned object
    through its dedicated repository before any per-operation target plan may
    use it; this class performs no lookup and cannot allocate from a clock.
    """

    def project(
        self,
        *,
        operation_inputs: tuple[BootstrapNativeOperationReductionInputV3, ...],
        recovery_key_digest: str,
        sealed_snapshot: SealedGraphStateSnapshot,
        effective_read_set: GraphReadSet,
        current_planning_state: GraphPlanningState,
        required_scope_set_digest: str,
        authorized_scope_identity: str,
        allocation_namespace_id: str,
        allocation_policy_fingerprint: str,
        allow_new_allocation: bool,
        source_plan_checkpoint_digest: str,
        publication_generation_digest: str,
        ownership_source: OwnershipSourceProof | None = None,
        ownership_source_text: str | None = None,
    ) -> BootstrapCanonicalIdentityBindingAllocationReloadV3:
        if not operation_inputs:
            raise ValueError("canonical identity authority requires source operations")
        first = operation_inputs[0]
        if (
            any(
                (item.source_id, item.source_digest, item.preparation_fingerprint)
                != (first.source_id, first.source_digest, first.preparation_fingerprint)
                for item in operation_inputs
            )
            or effective_read_set.read_set_digest != sealed_snapshot.canonical_graph.read_set.read_set_digest
            or current_planning_state.base_snapshot_digest != sealed_snapshot.snapshot_digest
        ):
            raise ValueError("canonical identity authority source/state is substituted")
        referenced = _referenced_clusters(first.source_local_identity, operation_inputs)
        ownership_clusters = {} if ownership_source is None else _scoped_subject_clusters(
            operation_inputs, ownership_source, ownership_source_text,
        )
        proofs = {
            cluster.cluster_id: BootstrapCanonicalIdentityDecisionProofV3.create(
                source_id=first.source_id,
                source_digest=first.source_digest,
                preparation_fingerprint=first.preparation_fingerprint,
                source_local_cluster_id=cluster.cluster_id,
                mention_digests=cluster.mention_digests,
                required_scope_set_digest=required_scope_set_digest,
                authorized_scope_identity=authorized_scope_identity,
                sealed_snapshot_digest=sealed_snapshot.snapshot_digest,
                effective_read_set_digest=effective_read_set.read_set_digest,
                authority_base_planning_state_digest=current_planning_state.state_digest,
                identity_partition_evidence_digest=first.identity_partition_evidence.evidence_digest,
                source_local_resolution_digest=first.source_local_identity.resolution_digest,
                alias_proof_digests=(
                    *(item.item_digest for item in cluster.source_evidence),
                    *((ownership_source.receipt_digest(),) if ownership_source is not None and cluster.cluster_id in ownership_clusters else ()),
                ),
                type_proof_digests=(),
            )
            for cluster in referenced
        }
        memberships, dependencies = derive_source_memberships_and_dependencies_v3(
            operation_inputs=operation_inputs,
            proof_digest_by_cluster={key: value.proof_digest for key, value in proofs.items()},
        )
        dependency_by_cluster = {item.source_local_cluster_id: item for item in dependencies}
        lifecycle_existing, lifecycle_denied = _lifecycle_existing_identity_targets(
            operation_inputs=operation_inputs,
            clusters=first.source_local_identity,
            memberships=memberships,
            sealed_snapshot=sealed_snapshot,
            effective_read_set=effective_read_set,
            planning_state=current_planning_state,
            authorized_scope_identity=authorized_scope_identity,
        )
        decisions = []
        for cluster in referenced:
            proof = proofs[cluster.cluster_id]
            dependency = dependency_by_cluster[cluster.cluster_id]
            scoped_subject = ownership_clusters.get(cluster.cluster_id)
            if ownership_source is not None and not ownership_clusters:
                decisions.append(BootstrapAbsentCanonicalIdentityDecisionV3.create(
                    kind="absent", proof=proof, reason="no_binding_proof",
                ))
                continue
            if scoped_subject is not None:
                subject = scoped_subject
                graph = sealed_snapshot.canonical_graph
                resolved = resolve_scoped_ownership_alias(subject=subject, snapshot=graph)
                if resolved is not None:
                    alias, entity = resolved
                    target = BootstrapGraphTargetReferenceV3.create(
                        record_kind="entity_revision", record_id=entity.record_id, record_digest=entity.record_digest,
                    )
                    decisions.append(BootstrapExistingCanonicalIdentityDecisionV3.create(
                        kind="existing", proof=proof, target=target,
                        snapshot_or_pending_authority=BootstrapSnapshotTargetAuthorityV3.create(
                            kind="snapshot", target=target, sealed_snapshot_digest=sealed_snapshot.snapshot_digest,
                            effective_read_set_digest=effective_read_set.read_set_digest,
                            snapshot_record_digest=entity.record_digest,
                        ),
                        alias_record_ids=(alias.record_id,), type_evidence_record_ids=(),
                    ))
                    continue
                if _scoped_ownership_alias_records(subject, graph):
                    decisions.append(BootstrapAbsentCanonicalIdentityDecisionV3.create(
                        kind="absent", proof=proof, reason="ambiguous_existing",
                    ))
                    continue
                if ownership_source is not None and subject != ownership_source.subject.subject:
                    decisions.append(BootstrapAbsentCanonicalIdentityDecisionV3.create(
                        kind="absent", proof=proof, reason="no_binding_proof",
                    ))
                    continue
            existing = lifecycle_existing.get(cluster.cluster_id)
            if existing is not None and cluster.cluster_id not in lifecycle_denied:
                target, target_authority = existing
                decisions.append(BootstrapExistingCanonicalIdentityDecisionV3.create(
                    kind="existing",
                    proof=proof,
                    target=target,
                    snapshot_or_pending_authority=target_authority,
                    alias_record_ids=(),
                    type_evidence_record_ids=(),
                ))
                continue
            if cluster.cluster_id in lifecycle_denied:
                decisions.append(BootstrapAbsentCanonicalIdentityDecisionV3.create(
                    kind="absent", proof=proof, reason="ambiguous_existing",
                ))
                continue
            if (cluster.decision == "unresolved" and scoped_subject is None) or not allow_new_allocation:
                decisions.append(BootstrapAbsentCanonicalIdentityDecisionV3.create(
                    kind="absent", proof=proof,
                    reason="no_binding_proof" if cluster.decision == "unresolved" else "allocation_forbidden",
                ))
                continue
            producer = dependency.producer_membership
            producer_coordinate = dependency.producer_occurrences[0].source_coordinate_digest
            alias_proofs = (
                cluster.source_evidence
                if cluster.proof_kind in {"explicit_alias", "explicit_apposition", "authenticated_external_id"}
                else ()
            )
            allocation_key = contract_digest(
                b"memorii.bootstrap-graph.canonical-cluster-allocation.v3",
                {
                    "source_id": first.source_id,
                    "source_digest": first.source_digest,
                    "preparation_fingerprint": first.preparation_fingerprint,
                    "recovery_key_digest": recovery_key_digest,
                    "allocation_namespace_id": allocation_namespace_id,
                    "authorized_scope_identity": authorized_scope_identity,
                    "cluster_id": cluster.cluster_id,
                    "mention_digests": cluster.mention_digests,
                    "alias_proof_digests": tuple(item.item_digest for item in alias_proofs),
                    "type_proof_digests": (),
                },
            )
            if scoped_subject is not None:
                allocation_key = scoped_ownership_allocation_key(scoped_subject)
            logical_id = contract_digest(b"memorii.bootstrap-graph.canonical-logical-entity.v3", allocation_key)
            entity_id = contract_digest(b"memorii.bootstrap-graph.canonical-entity-revision.v3", allocation_key)
            identity = PlannedEntityIdentity(
                allocation_key=allocation_key,
                entity_revision_id=entity_id,
                logical_entity_id=logical_id,
                allocation_namespace_id=allocation_namespace_id,
                allocation_policy_fingerprint=allocation_policy_fingerprint,
            )
            record_keys = tuple(sorted((f"entity_revision:{entity_id}", f"logical_entity:{logical_id}")))
            extension = GraphReadSetExtension.create(
                snapshot_token=sealed_snapshot.canonical_graph.snapshot_token,
                graph_revision=sealed_snapshot.graph_state.graph_revision,
                segment_governance_binding_digests=tuple(sorted({
                    binding.binding_digest
                    for operation in operation_inputs
                    if operation.planning_construction_authority is not None
                    for binding in operation.planning_construction_authority.segment_governance.segment_governance_bindings
                })),
                operation_fence_id=first.graph_free_identity_input.operation_fence_binding_digest if first.graph_free_identity_input else first.operation_execution_id,
                issuer_repository_id=sealed_snapshot.graph_state.repository_id,
                issuer_contract_fingerprint=allocation_policy_fingerprint,
                dependency_kind="identity_allocation",
                record_keys=record_keys,
                partition_versions=sealed_snapshot.canonical_graph.read_set.partition_versions,
                manifest_fingerprints=(allocation_policy_fingerprint,),
            )
            reservation = PlannedIdentityReservation.create(
                planned_identity=identity,
                collision_read_set_extension=extension,
                expected_absent_write_intents=tuple(GraphWriteIntent(record_key=key) for key in record_keys),
            )
            decisions.append(BootstrapNewCanonicalIdentityAllocationV3.create(
                kind="new", proof=proof, allocation_namespace_id=allocation_namespace_id,
                allocation_policy_fingerprint=allocation_policy_fingerprint,
                allocation_key=allocation_key, logical_entity_id=logical_id,
                entity_revision_id=entity_id, alias_proofs=alias_proofs, type_proofs=(),
                planned_identity_reservation=reservation,
                seed_producer_operation_execution_id=producer.operation_execution_id,
                seed_producer_source_coordinate_digest=producer_coordinate,
                allocation_proof_digest=contract_digest(
                    b"memorii.bootstrap-graph.canonical-allocation-proof.v3", proof
                ),
            ))
        authority = BootstrapCanonicalIdentityBindingAllocationAuthorityV3.create(
            source_id=first.source_id, source_digest=first.source_digest,
            preparation_fingerprint=first.preparation_fingerprint,
            recovery_key_digest=recovery_key_digest,
            sealed_snapshot_digest=sealed_snapshot.snapshot_digest,
            effective_read_set_digest=effective_read_set.read_set_digest,
            authority_base_planning_state_digest=current_planning_state.state_digest,
            required_scope_set_digest=required_scope_set_digest,
            authorized_scope_identity=authorized_scope_identity,
            allocation_namespace_id=allocation_namespace_id,
            source_operation_memberships=memberships,
            referenced_cluster_ids=tuple(cluster.cluster_id for cluster in referenced),
            cluster_decisions=tuple(decisions),
            first_use_dependencies=dependencies,
        )
        return BootstrapCanonicalIdentityBindingAllocationReloadV3.create(
            authority=authority,
            source_plan_checkpoint_digest=source_plan_checkpoint_digest,
            publication_generation_digest=publication_generation_digest,
        )


class BootstrapNativeTargetResolutionProjectorV3:
    """Project one operation's mention targets from the sealed canonical reload."""

    def project(
        self,
        *,
        operation_input: BootstrapNativeOperationReductionInputV3,
        transaction_group_id: str,
        sealed_snapshot: SealedGraphStateSnapshot,
        effective_read_set: GraphReadSet,
        current_planning_state: GraphPlanningState,
        canonical_identity_authority: BootstrapCanonicalIdentityBindingAllocationReloadV3,
    ) -> BootstrapNativeTargetResolutionAuthorityV3:
        authority = canonical_identity_authority.authority
        membership = next(
            (
                item for item in authority.source_operation_memberships
                if item.operation_execution_id == operation_input.operation_execution_id
            ),
            None,
        )
        if membership is None or membership.transaction_group_id != transaction_group_id:
            raise ValueError("target projection operation membership is absent")
        prefix = BootstrapCanonicalPlanningPrefixProofV3.create(
            authority_base_planning_state_digest=authority.authority_base_planning_state_digest,
            membership=membership,
            preceding_memberships=tuple(
                item for item in authority.source_operation_memberships
                if item.operation_ordinal < membership.operation_ordinal
            ),
            prefix_planning_state_digest=current_planning_state.state_digest,
            required_producer_record_digests=(),
        )
        cluster_by_mention = {
            mention: cluster.cluster_id
            for cluster in operation_input.source_local_identity.clusters
            for mention in cluster.mention_digests
        }
        decision_by_cluster = {
            item.proof.source_local_cluster_id: item
            for item in authority.cluster_decisions
        }
        dependency_by_cluster = {
            item.source_local_cluster_id: item for item in authority.first_use_dependencies
        }
        candidates = []
        for path, mention in _operation_mention_occurrences(operation_input.operation_member):
            cluster_id = cluster_by_mention.get(mention)
            if cluster_id is None:
                continue
            decision = decision_by_cluster.get(cluster_id)
            dependency = dependency_by_cluster.get(cluster_id)
            if decision is None or dependency is None:
                raise ValueError("target projection canonical decision is absent")
            if decision.kind == "absent":
                continue
            coordinate = _mention_coordinate(operation=operation_input, path=path, mention=mention)
            target_authority, logical_id, entity_id = self._target_for_decision(
                decision=decision, dependency=dependency, membership=membership,
                coordinate=coordinate, prefix=prefix, planning_state=current_planning_state,
                sealed_snapshot=sealed_snapshot,
                effective_read_set_digest=effective_read_set.read_set_digest,
            )
            candidates.append(BootstrapNativeMentionTargetCandidateV3.create(
                mention_digest=mention, source_local_cluster_id=cluster_id,
                canonical_identity_decision_digest=decision.decision_digest,
                canonical_identity_proof_digest=decision.proof.proof_digest,
                target_authority=target_authority, logical_entity_id=logical_id,
                entity_revision_id=entity_id,
                alias_record_ids=decision.alias_record_ids if decision.kind == "existing" else (),
                type_evidence_record_ids=(),
            ))
        candidates_by_mention: dict[str, BootstrapNativeMentionTargetCandidateV3] = {}
        for candidate in candidates:
            prior = candidates_by_mention.get(candidate.mention_digest)
            if prior is not None and prior.candidate_digest != candidate.candidate_digest:
                raise ValueError("target projection mention candidates are ambiguous")
            candidates_by_mention[candidate.mention_digest] = candidate
        return BootstrapNativeTargetResolutionAuthorityV3.create(
            source_id=operation_input.source_id, source_digest=operation_input.source_digest,
            preparation_fingerprint=operation_input.preparation_fingerprint,
            operation_execution_id=operation_input.operation_execution_id,
            sealed_snapshot_digest=sealed_snapshot.snapshot_digest,
            effective_read_set_digest=effective_read_set.read_set_digest,
            canonical_prefix_proof=prefix,
            canonical_identity_authority=canonical_identity_authority,
            mention_candidates=tuple(sorted(candidates_by_mention.values(), key=lambda item: (item.mention_digest, item.candidate_digest))),
            selector_targets=(),
        )

    @staticmethod
    def _target_for_decision(
        *,
        decision: BootstrapExistingCanonicalIdentityDecisionV3 | BootstrapNewCanonicalIdentityAllocationV3,
        dependency: BootstrapCanonicalFirstUseDependencyV3,
        membership: BootstrapSourceOperationMembershipV3,
        coordinate: str,
        prefix: BootstrapCanonicalPlanningPrefixProofV3, planning_state: GraphPlanningState,
        sealed_snapshot: SealedGraphStateSnapshot, effective_read_set_digest: str,
    ) -> tuple[BootstrapNativeTargetAuthorityV3, str, str]:
        if decision.kind == "existing":
            entity = _authenticated_existing_entity(
                target=decision.target,
                planning_state=planning_state,
                sealed_snapshot=sealed_snapshot,
            )
            if entity is None:
                raise ValueError("existing canonical identity target is unavailable")
            return decision.snapshot_or_pending_authority, entity[0], entity[1]
        assert decision.kind == "new"
        target = BootstrapGraphTargetReferenceV3.create(
            record_kind="entity_revision", record_id=decision.entity_revision_id,
            record_digest=decision.decision_digest,
        )
        if membership.operation_execution_id == decision.seed_producer_operation_execution_id:
            return (
                BootstrapNewFirstUseTargetAuthorityV3.create(
                    kind="new_first_use", target=target,
                    source_local_cluster_id=decision.proof.source_local_cluster_id,
                    source_coordinate_digest=coordinate,
                    canonical_identity_decision_digest=decision.decision_digest,
                    planned_identity_reservation_digest=decision.planned_identity_reservation.reservation_digest,
                    seed_producer_operation_execution_id=decision.seed_producer_operation_execution_id,
                    seed_producer_source_coordinate_digest=decision.seed_producer_source_coordinate_digest,
                    seed_producer_transaction_group_id=membership.transaction_group_id,
                    seed_producer_membership_digest=membership.membership_digest,
                    canonical_prefix_proof=prefix,
                ), decision.logical_entity_id, decision.entity_revision_id,
            )
        # Consumers must find the producer's pending entity record in the
        # caller-supplied planning state; there is no synthetic pending arm.
        pending = resolve_pending_precedence_target_v3(
            record_kind="entity_revision", record_id=decision.entity_revision_id,
            planning_state=planning_state, sealed_snapshot_digest=sealed_snapshot.snapshot_digest,
            effective_read_set_digest=effective_read_set_digest,
            source_local_cluster_id=decision.proof.source_local_cluster_id,
            source_coordinate_digest=coordinate,
            producer_operation_execution_id=decision.seed_producer_operation_execution_id,
            producer_membership_digest=dependency.producer_membership.membership_digest,
            canonical_prefix_proof=prefix,
        )
        if not isinstance(pending, BootstrapPendingTargetAuthorityV3):
            raise ValueError("new identity consumer has no pending producer target")
        return pending, decision.logical_entity_id, decision.entity_revision_id


def _authenticated_existing_entity(
    *,
    target: BootstrapGraphTargetReferenceV3,
    planning_state: GraphPlanningState,
    sealed_snapshot: SealedGraphStateSnapshot,
) -> tuple[str, str] | None:
    """Read an existing identity only from its authenticated target payload."""
    if target.record_kind != "entity_revision":
        return None
    rows: list[tuple[str, str]] = []
    for item in planning_state.records:
        if not isinstance(item, PendingPlanningStateRecord) or item.record.record_id != target.record_id:
            continue
        if item.record.planning_record_digest != target.record_digest:
            continue
        values = item.record.payload.planning_record
        if values.get("record_kind") != "entity_revision":
            continue
        entity_revision_id = values.get("entity_revision_id")
        logical_entity_id = values.get("logical_entity_id")
        if not isinstance(entity_revision_id, str) or not isinstance(logical_entity_id, str):
            return None
        rows.append((logical_entity_id, entity_revision_id))
    pending_ids = {item.record.record_id for item in planning_state.records if isinstance(item, PendingPlanningStateRecord)}
    for item in sealed_snapshot.canonical_graph.records:
        if item.record_id != target.record_id or item.record_digest != target.record_digest:
            continue
        if item.record_id in pending_ids or not isinstance(item.payload, EntityRevision):
            continue
        rows.append((item.payload.logical_entity_id, item.payload.entity_revision_id))
    if len(rows) != 1:
        return None
    return rows[0]


def _unavailable_reason(operation: BootstrapNativeOperationReductionInputV3) -> str:
    # Keep the check intentionally structural: a later planner must not infer
    # missing coverage or consensus through a provider call.
    coverage = operation.coverage_bindings
    if not coverage or any(item.disposition.kind == "unresolved" for item in coverage):
        return "coverage_unresolved"
    if operation.parser_consensus.status != "stable":
        return "parser_disagreement"
    if operation.scope_consensus.status != "stable":
        return "scope_disagreement"
    if not operation.temporal_consensus_set.role_consensus_digests:
        return "temporal_disagreement"
    return "graph_target_missing"


__all__ = [
    "BuiltInBootstrapGraphTargetMaterializationPlannerV3",
    "BootstrapCanonicalIdentityBindingAllocationProjectorV3",
    "BootstrapNativeTargetResolutionProjectorV3",
    "derive_source_memberships_and_dependencies_v3",
    "resolve_pending_precedence_target_v3",
]


def derive_source_memberships_and_dependencies_v3(
    *,
    operation_inputs: tuple[BootstrapNativeOperationReductionInputV3, ...],
    proof_digest_by_cluster: dict[str, str] | None = None,
) -> tuple[
    tuple[BootstrapSourceOperationMembershipV3, ...],
    tuple[BootstrapCanonicalFirstUseDependencyV3, ...],
]:
    """Derive the v72-v74 source order and first-use graph from retained bytes.

    No graph target, allocation, or plan artifact participates in this pass.
    That keeps the first-use order acyclic and makes repeated occurrences of a
    mention visible before canonical identity decisions are made.
    """

    if not operation_inputs:
        raise ValueError("source membership derivation requires native operations")
    ordered = tuple(
        sorted(
            operation_inputs,
            key=lambda item: (
                item.dependency_group.group_id,
                item.operation_id,
            ),
        )
    )
    if ordered != operation_inputs:
        raise ValueError("native operation inputs are not in canonical source order")
    group_ordinals = {
        group_id: ordinal
        for ordinal, group_id in enumerate(
            sorted({item.dependency_group.group_id for item in ordered})
        )
    }
    memberships = tuple(
        BootstrapSourceOperationMembershipV3.create(
            source_id=item.source_id,
            source_digest=item.source_digest,
            preparation_fingerprint=item.preparation_fingerprint,
            source_dependency_group_id=item.dependency_group.group_id,
            dependency_group_ordinal=group_ordinals[item.dependency_group.group_id],
            transaction_group_id=item.dependency_group.group_id,
            operation_id=item.operation_id,
            operation_execution_id=item.operation_execution_id,
            operation_ordinal=index,
            operation_member_digest=item.operation_subject.member_digest,
        )
        for index, item in enumerate(ordered)
    )
    cluster_by_mention = {
        mention: cluster.cluster_id
        for cluster in ordered[0].source_local_identity.clusters
        for mention in cluster.mention_digests
        if cluster.decision != "unresolved"
    }
    occurrences: dict[str, list[BootstrapCanonicalClusterReferenceOccurrenceV3]] = {}
    for item, membership in zip(ordered, memberships, strict=True):
        for path, mention_digest in _operation_mention_occurrences(item.operation_member):
            cluster_id = cluster_by_mention.get(mention_digest)
            if cluster_id is None:
                continue
            coordinate = _mention_coordinate(operation=item, path=path, mention=mention_digest)
            occurrences.setdefault(cluster_id, []).append(
                BootstrapCanonicalClusterReferenceOccurrenceV3.create(
                    membership=membership,
                    source_local_cluster_id=cluster_id,
                    source_coordinate_digest=coordinate,
                )
            )
    dependencies: list[BootstrapCanonicalFirstUseDependencyV3] = []
    for cluster_id, rows in sorted(occurrences.items()):
        canonical_rows = tuple(
            sorted(rows, key=lambda item: (item.membership.operation_ordinal, item.source_coordinate_digest))
        )
        producer_ordinal = canonical_rows[0].membership.operation_ordinal
        producer = tuple(
            item for item in canonical_rows if item.membership.operation_ordinal == producer_ordinal
        )
        consumers = tuple(
            BootstrapCanonicalFirstUseConsumerV3.create(occurrence=item)
            for item in canonical_rows
            if item.membership.operation_ordinal > producer_ordinal
        )
        proof_digest = (proof_digest_by_cluster or {}).get(cluster_id) or contract_digest(
            b"memorii.bootstrap-graph.canonical-identity-cluster-proof-projection.v3",
            {
                "cluster_id": cluster_id,
                "source_local_resolution_digest": ordered[0].source_local_identity.resolution_digest,
                "identity_partition_evidence_digest": ordered[0].identity_partition_evidence.evidence_digest,
            },
        )
        dependencies.append(BootstrapCanonicalFirstUseDependencyV3.create(
            source_local_cluster_id=cluster_id,
            canonical_identity_proof_digest=proof_digest,
            producer_membership=producer[0].membership,
            producer_occurrences=tuple(sorted(producer, key=lambda item: item.source_coordinate_digest)),
            consumers=consumers,
        ))
    return memberships, tuple(dependencies)


def _operation_mention_occurrences(
    member: BootstrapProposalOperationMemberV3,
) -> tuple[tuple[str, str], ...]:
    """Return retained mention sites without collapsing equal mentions."""

    if member.kind == "fact":
        rows = [("fact.subject", member.subject_mention_digest)]
        if member.object.kind == "entity":
            rows.append(("fact.object", member.object.mention_digest))
        if member.attributed_to_mention_digest is not None:
            rows.append(("fact.attribution", member.attributed_to_mention_digest))
        return tuple(rows)
    if member.kind == "correction" or member.kind == "retraction":
        if member.kind == "correction":
            facts = (member.corrected_fact, member.replacement_fact)
        else:
            facts = (member.retracted_fact,)
        rows: list[tuple[str, str]] = []
        for index, fact in enumerate(facts):
            prefix = "correction" if member.kind == "correction" else "retraction"
            rows.append((f"{prefix}.{index}.subject", fact.subject_mention_digest))
            if fact.object.kind == "entity":
                rows.append((f"{prefix}.{index}.object", fact.object.mention_digest))
        return tuple(rows)
    if member.kind == "action_state":
        return tuple(
            (f"action.{binding.role_id}.{index}", participant.mention_digest)
            for binding in member.role_bindings
            for index, participant in enumerate(binding.participants)
        )
    if member.kind == "identity":
        return tuple(
            [("identity.predecessor", item) for item in member.predecessor_mention_digests]
            + [("identity.successor", item) for item in member.successor_mention_digests]
        )
    raise ValueError("unknown native operation member")


def _referenced_clusters(
    resolution: BootstrapSourceLocalIdentityResolutionV3,
    operation_inputs: tuple[BootstrapNativeOperationReductionInputV3, ...],
):
    mentions = {
        mention_digest
        for item in operation_inputs
        for _, mention_digest in _operation_mention_occurrences(item.operation_member)
    }
    clusters = tuple(
        sorted(
            (item for item in resolution.clusters if set(item.mention_digests) & mentions),
            key=lambda item: item.cluster_id,
        )
    )
    if not clusters:
        from memorii.core.memory_evolution.action_policy import verify_scoped_action_transition

        if not mentions and all(
            item.operation_member.kind == "action_state"
            and item.planning_construction_authority is not None
            and verify_scoped_action_transition(item.planning_construction_authority, item.operation_member) is not None
            for item in operation_inputs
        ):
            # The action policy supplies an independent scoped branch identity.
            return ()
        raise ValueError("canonical identity authority has no referenced clusters")
    return clusters

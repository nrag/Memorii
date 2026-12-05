"""Assembly and publication of one graph-free source-normalization closure."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import nullcontext
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING

from memorii.core.memory_evolution.action_policy import (
    BRANCH_ACTION_POLICY_FINGERPRINT,
    BRANCH_STATE_PREDICATE,
    authorize_branch_source,
)
from memorii.core.memory_evolution.atomic_store import (
    AtomicGenerationMember,
    OperationLeaseBinding,
)
from memorii.core.memory_evolution.graph_records import canonical_graph_codec_manifest
from memorii.core.memory_evolution.ingestion_contracts import (
    OperationFenceBinding,
    SemanticWriterCommitBinding,
    encode_typed_value,
)
from memorii.core.semantic_ingestion.bootstrap_v3_member_identity import (
    bootstrap_v3_legacy_member_ordering_digest,
    bootstrap_v3_operation_member_digest,
)
from memorii.core.semantic_ingestion.catalog_capture_pin import CatalogRuntimeCoordinate
from memorii.core.semantic_ingestion.contracts import (
    AcceptedOperationGovernanceCarrier,
    AcceptedTemporalEvidence,
    AuthenticatedSourceIntervalEvidence,
    BootstrapAnalysisLaneResultV3,
    BootstrapFreeformSegmentLanguageRoute,
    BootstrapGraphFreeIdentityPlanningInputV3,
    BootstrapGraphFreeInterpretationBundleV3,
    BootstrapGraphNormalizationAuthorityMemberV3,
    BootstrapNativeEvidenceConstructionV3,
    BootstrapNativeOperationReductionInputV3,
    BootstrapNativePlanningConstructionAuthorityV3,
    BootstrapNativeTemporalConstructionV3,
    BootstrapNormalizationRequestCoreV3,
    BootstrapOperationCoverageBindingV3,
    BootstrapProposalActionStateV3,
    BootstrapProposalFactV3,
    BootstrapProposalOperationMemberV3,
    BootstrapProposalRunPayloadV3,
    BootstrapRecoveryClaimV3,
    BootstrapRecoveryKeyV3,
    BootstrapSemanticProposalRunV3,
    BootstrapSemanticReductionAuthorityMemberV3,
    BootstrapSourceNormalizationAtomicWriteRequestV3,
    BootstrapSourceNormalizationEvidenceManifestV3,
    BootstrapSourceNormalizationRequestV3,
    BootstrapSourceNormalizationResultV3,
    BootstrapSourceProposalAlignmentV3,
    BootstrapTemporalAttachmentConsensusV3,
    BootstrapV3PayloadLimitAuthority,
    OperationTemporalAttachmentBinding,
    OperationTemporalDecisionBinding,
    PreparedSource,
    SemanticArbitrationPolicyBundle,
    SourceAuthorityEvidence,
    SourceSpan,
    SourceSpanReference,
    SystemRecordedEffectiveTime,
    TemporalEvidenceCandidate,
    TemporalRole,
    bootstrap_v3_atomic_request_digest,
    canonical_contract_value,
    contract_digest,
    encode_semantic_contract,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.source_normalization_authority import (
    BootstrapPlanningPolicyAuthority,
    CapabilityRegistrySnapshot,
    GraphDependentExecutionPolicy,
)
from memorii.core.semantic_ingestion.source_normalization_repository import SourceNormalizationStage
from memorii.core.semantic_ingestion.temporal_evidence_resolution import TemporalEvidenceResolver
from memorii.domain.enums import SourceModality

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.source_event_capability import EnrolledSourceEventCapability
    from memorii.core.semantic_ingestion.source_event_fact_context import SourceEventFactContextV1
    from memorii.core.semantic_ingestion.source_nominal_date_capability import (
        EnrolledSourceNominalDateCapability,
        SourceNominalDateContextV1,
    )

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
    from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
        LunaRecoveryDispatchBatchV3,
        LunaRecoveryDispatchProgressV3,
    )
    from memorii.core.semantic_ingestion.nominal_enrollment import EnrolledNominalCapability
    from memorii.core.semantic_ingestion.nominal_normalization_overlay import NominalNormalizationOverlayV1
    from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext
    from memorii.core.semantic_ingestion.nominal_role_profile import NominalCapabilitySelectionV1
    from memorii.core.semantic_ingestion.nominal_role_records import NominalRoleEvidenceRecordV1
    from memorii.core.semantic_ingestion.relational_noun_records import RelationalNounRecordV1
    from memorii.core.semantic_ingestion.source_clause_capability import (
        EnrolledSourceClauseCapability,
        SourceClauseContextV1,
    )
    from memorii.core.semantic_ingestion.source_event_capability import (
        EnrolledSourceEventCapability,
        SelectedSourceEventProposal,
    )
    from memorii.core.semantic_ingestion.source_literal_date_overlay import SourceLiteralDateSelectionV1
    from memorii.core.semantic_ingestion.source_literal_date_role_capability import (
        EnrolledSourceLiteralDateRoleCapability,
        SourceDateRoleContextV2,
    )
    from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
    from memorii.core.semantic_ingestion.source_mention_capability import EnrolledSourceMentionCapability
    from memorii.core.semantic_ingestion.source_syntax_capability import EnrolledSourceSyntaxCapability


def _source_span_from_reference(reference: SourceSpanReference) -> SourceSpan:
    """Project the exact retained projection coordinate for native planning.

    The source reference has already proved projection/local offset and text
    identity.  This owner deliberately exposes only the source coordinate used
    by the temporal binding contracts; no text, span, or authority is guessed.
    """
    projected = reference.projection_span
    if (
        projected.end <= projected.start
        or reference.segment_local_span.end - reference.segment_local_span.start
        != projected.end - projected.start
        or reference.projection_digest != projected.artifact.artifact_digest
    ):
        raise ValueError("bootstrap native planning source-span reference is invalid")
    return SourceSpan(
        source_id=reference.source_id,
        start=projected.start,
        end=projected.end,
    )


def _lifecycle_temporal_consensus_by_construction_role(
    *, core: BootstrapNormalizationRequestCoreV3, operation_id: str, kind: str,
) -> tuple[tuple[TemporalRole, BootstrapTemporalAttachmentConsensusV3], ...]:
    """Bind native construction roles to the analyzer's operation-local roles."""
    requested: tuple[tuple[str, TemporalRole], ...] = (
        (("replacement", "replacement"), ("corrected", "transition"))
        if kind == "correction"
        else (("retracted", "transition"),)
        if kind == "retraction"
        else (("action_state", "assertion"),)
        if kind == "action_state"
        else (("assertion", "assertion"),)
    )
    selected = []
    for consensus_role, construction_role in requested:
        matches = tuple(
            item
            for item in core.source_alignment.temporal_attachment_consensus
            if item.operation_id == operation_id and item.temporal_role == consensus_role
        )
        if len(matches) != 1:
            raise ValueError("bootstrap native planning temporal consensus is unavailable")
        selected.append((construction_role, matches[0]))
    return tuple(selected)


def _planning_construction_authority_for_operation(
    *, core: BootstrapNormalizationRequestCoreV3, operation_id: str,
    operation_execution_id: str, member: BootstrapProposalOperationMemberV3, segment_id: str,
    dependency_group_id: str, prepared_source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    source_authority_evidence: SourceAuthorityEvidence,
    source_interval_evidence: AuthenticatedSourceIntervalEvidence | None,
    policy_bundle: SemanticArbitrationPolicyBundle,
    planning_policy_authority: BootstrapPlanningPolicyAuthority,
    selected_nominal_contexts: Mapping[str, NominalQualificationContext] | None = None,
    selected_literal_date_records: Mapping[tuple[str, str], object] | None = None,
    selected_date_role_contexts: Mapping[str, SourceDateRoleContextV2] | None = None,
    selected_clause_records: Mapping[tuple[str, str], object] | None = None,
    selected_clause_contexts: Mapping[str, SourceClauseContextV1] | None = None,
    selected_event_fact_records: Mapping[tuple[str, str], object] | None = None,
    selected_event_fact_contexts: Mapping[str, SourceEventFactContextV1] | None = None,
    selected_nominal_date_records: Mapping[tuple[str, str], object] | None = None,
    selected_nominal_date_contexts: Mapping[str, SourceNominalDateContextV1] | None = None,
) -> BootstrapNativePlanningConstructionAuthorityV3 | None:
    """Seal the fact-path construction inputs while all host authority is live."""
    route = next(item for item in prepared_source.segment_language_routes.routes if item.segment_id == segment_id)
    binding = next(
        item for item in prepared_source.segment_governance_carriers.bindings
        if item.segment_id == route.parent_projection_segment_id
    )
    admissions = tuple(item for item in prepared_source.message_admission_carriers.identities if item.segment_governance_binding_digest == binding.binding_digest)
    artifact = prepared_source.governance_carrier_artifact
    routes = (route.route_digest,)
    kind = member.kind
    action = member if isinstance(member, BootstrapProposalActionStateV3) else None
    fact: BootstrapProposalFactV3 | None = (
        member
        if member.kind == "fact"
        else member.replacement_fact
        if member.kind == "correction"
        else member.retracted_fact
        if member.kind == "retraction"
        else None
    )
    if (
        not admissions or not routes or (fact is None and action is None)
        or binding not in artifact.segment_governance.bindings
        or any(item not in artifact.message_admissions.identities for item in admissions)
    ):
        raise ValueError("bootstrap native planning construction input is unavailable")
    action_transition = None
    if action is not None:
        if (
            planning_policy_authority.action_policy_fingerprint != BRANCH_ACTION_POLICY_FINGERPRINT
            or source_interval_evidence is None
            or source_authority_evidence.authority.authority_class != "authenticated_participant"
            or binding.modality is not SourceModality.ASSERTION
        ):
            return None
        action_transition = authorize_branch_source(action, prepared_source.semantic_text, artifact.required_outcome_scopes)
        if action_transition is None:
            return None
        predicate_id = BRANCH_STATE_PREDICATE
        mention_digests: set[str] = set()
        primary_evidence = (action.assertion,)
    else:
        assert fact is not None
        predicate_id = fact.predicate_id
        mention_digests = {fact.subject_mention_digest}
        if fact.object.kind == "entity":
            mention_digests.add(fact.object.mention_digest)
        primary_evidence = (fact.assertion, fact.predicate_anchor, *fact.temporal_qualifiers)
    from memorii.core.memory_evolution.source_attributed_open_policy import source_attributed_open_predicate_template

    if planning_policy_authority.predicate_state_rules == (source_attributed_open_predicate_template(),):
        from memorii.core.semantic_ingestion.source_literal_qualification import qualifies_open_source_literal_fact

        # The initial open capability qualifies only direct, source-literal
        # facts with matching real analyzer evidence. Inferred predicates and
        # lifecycle operations need a separate semantic qualification path.
        proposals = tuple(
            proposal for proposal in core.proposal_payload.normalized_proposals
            if proposal.segment_id == segment_id and member in proposal.operation_members
        )
        if not isinstance(member, BootstrapProposalFactV3) or len(proposals) != 1:
            return None
        if not qualifies_open_source_literal_fact(
            fact=member, proposal=proposals[0], lane_results=core.lane_results, source=prepared_source,
        ):
            context = selected_nominal_contexts.get(segment_id) if selected_nominal_contexts is not None else None
            nominal_ok = (context is not None and context.qualify(fact=member, proposal=proposals[0],
                lane_results=core.lane_results, source=prepared_source) is not None)
            date_ok = False
            if selected_literal_date_records is not None:
                from memorii.core.semantic_ingestion.source_literal_date_evidence import (
                    SourceLiteralDateEvidenceV1,
                    verify_source_literal_date,
                )

                date_record = selected_literal_date_records.get((proposals[0].proposal_digest, member.fact_digest))
                date_ok = isinstance(date_record, SourceLiteralDateEvidenceV1) and verify_source_literal_date(
                    evidence=date_record, fact=member, proposal=proposals[0], lane_results=core.lane_results,
                    source=prepared_source)
                if not date_ok and selected_date_role_contexts is not None:
                    from memorii.core.semantic_ingestion.source_literal_date_role import SourceLiteralDateRoleEvidenceV2

                    role_context = selected_date_role_contexts.get(segment_id)
                    date_ok = (isinstance(date_record, SourceLiteralDateRoleEvidenceV2) and role_context is not None
                        and role_context.qualify(fact=member, proposal=proposals[0], lane_results=core.lane_results,
                                                 source=prepared_source) == date_record)
            clause_ok = False
            if selected_clause_records is not None and selected_clause_contexts is not None:
                from memorii.core.semantic_ingestion.source_clause_evidence import SourceClauseEvidenceV1

                clause_record = selected_clause_records.get((proposals[0].proposal_digest, member.fact_digest))
                clause_context = selected_clause_contexts.get(segment_id)
                clause_ok = (isinstance(clause_record, SourceClauseEvidenceV1) and clause_context is not None
                    and clause_context.qualify(fact=member, proposal=proposals[0], lane_results=core.lane_results,
                                               source=prepared_source) == clause_record)
            event_ok = False
            if selected_event_fact_records is not None and selected_event_fact_contexts is not None:
                from memorii.core.semantic_ingestion.source_event_records import SourceEventFactRecordV1

                event_record = selected_event_fact_records.get((proposals[0].proposal_digest, member.fact_digest))
                event_context = selected_event_fact_contexts.get(segment_id)
                event_ok = (isinstance(event_record, SourceEventFactRecordV1) and event_context is not None
                    and event_context.qualify(fact=member, proposal=proposals[0], lane_results=core.lane_results,
                                              source=prepared_source) == event_record)
            nominal_date_ok = False
            if selected_nominal_date_records is not None and selected_nominal_date_contexts is not None:
                from memorii.core.semantic_ingestion.source_nominal_date_observation import NominalDateEvidenceV1

                record = selected_nominal_date_records.get((proposals[0].proposal_digest, member.fact_digest))
                date_context = selected_nominal_date_contexts.get(segment_id)
                nominal_date_ok = (isinstance(record, NominalDateEvidenceV1) and date_context is not None
                    and date_context.qualify(fact=member, proposal=proposals[0], lane_results=core.lane_results,
                                             source=prepared_source) == record)
            if not nominal_ok and not date_ok and not clause_ok and not event_ok and not nominal_date_ok:
                return None
    try:
        rule = policy_bundle.trust_policy.rule_for(predicate_id)
    except ValueError as exc:
        raise ValueError(
            f"predicate {predicate_id!r} has no trust rule; available predicates are "
            f"{tuple(item.predicate_id for item in policy_bundle.trust_policy.rules)!r}"
        ) from exc
    candidates = () if source_interval_evidence is None else (TemporalEvidenceCandidate.create(
        candidate_id=contract_digest(
            b"memorii.bootstrap-graph.native-source-interval-candidate.v3",
            (operation_id, source_interval_evidence.evidence_digest),
        ), kind="authenticated_source_interval",
        interval=source_interval_evidence.interval, source_authority=source_authority_evidence.authority,
        authenticated_source_interval_evidence=source_interval_evidence,
    ),)
    role_consensuses = _lifecycle_temporal_consensus_by_construction_role(
        core=core, operation_id=operation_id, kind=kind,
    )
    scope = next(item for item in core.source_alignment.scope_consensus if item.operation_id == operation_id)
    parser = next(item for item in core.source_alignment.parser_consensus if item.operation_id == operation_id)
    temporal = tuple(
        BootstrapNativeTemporalConstructionV3.create(
            temporal_role=construction_role,
            temporal_consensus_digest=consensus.consensus_digest,
            effective_time=SystemRecordedEffectiveTime(
                kind="system_recorded_only",
                temporal_policy_fingerprint=policy_bundle.temporal_policy.fingerprint,
                temporal_policy_snapshot_digest=policy_bundle.temporal_policy.snapshot_digest,
            ),
            accepted_temporal_evidence=AcceptedTemporalEvidence(decision_closure=closure),
            temporal_decision_binding=OperationTemporalDecisionBinding.create(
                operation_id=operation_id,
                temporal_role=construction_role,
                scope_assessment_digest=scope.consensus_digest,
                semantic_assessment_digest=parser.assessment_digest,
                temporal_attachment=OperationTemporalAttachmentBinding.create(
                    operation_id=operation_id,
                    temporal_role=construction_role,
                    stable_attachment_consensus_digest=consensus.consensus_digest,
                    candidate_ids=tuple(item.candidate_id for item in candidates),
                    candidate_spans=(),
                ),
                decision_closure=closure,
            ),
            temporal_policy_fingerprint=policy_bundle.temporal_policy.fingerprint,
        )
        for construction_role, consensus in role_consensuses
        for closure in (
            TemporalEvidenceResolver().resolve(
                predicate_id=predicate_id,
                candidates=candidates,
                trust_policy=policy_bundle.trust_policy,
                temporal_policy=policy_bundle.temporal_policy,
                arbitration_as_of=policy_bundle.arbitration_as_of,
                source_present_attachment=bool(consensus.stable_candidate_ids),
            ),
        )
        if consensus.status == "stable" and closure.outcome == "pass"
    )
    if len(temporal) != len(role_consensuses):
        raise ValueError("bootstrap native planning temporal authority is unavailable")
    cluster_evidence = tuple(
        item for cluster in core.source_alignment.source_local_identity.clusters
        if mention_digests.intersection(cluster.mention_digests)
        for item in cluster.source_evidence
    )
    evidence_items = tuple(sorted(
        {item.item_digest: item for item in (*primary_evidence, *cluster_evidence)}.values(),
        key=lambda item: item.item_digest,
    ))
    evidence = tuple(BootstrapNativeEvidenceConstructionV3.create(evidence_item_digest=item.item_digest, source_span=item.span,
        source_authority=source_authority_evidence.authority,
        citation_id=contract_digest(b"memorii.bootstrap-graph.native-citation-id.v3", (operation_execution_id, item.item_digest)),
        provenance_id=contract_digest(b"memorii.bootstrap-graph.native-provenance-id.v3", (operation_execution_id, item.item_digest)))
        for item in evidence_items)
    return BootstrapNativePlanningConstructionAuthorityV3.create(source_id=core.recovery_key.source_id, source_digest=core.recovery_key.source_digest,
        preparation_fingerprint=core.recovery_key.preparation_fingerprint, operation_id=operation_id, operation_execution_id=operation_execution_id,
        source_dependency_group_id=dependency_group_id, segment_governance=AcceptedOperationGovernanceCarrier.create(operation_id=operation_id,
            segment_language_route_digests=routes,
            segment_governance_bindings=(binding,), message_admission_identities=admissions,
            governance_carrier_artifact=prepared_source.governance_carrier_artifact), message_admission_identities=admissions,
        required_scope_set_digest=prepared_source.governance_carrier_artifact.required_outcome_scopes.required_scope_set_digest,
        predicate_registry_fingerprint=planning_policy_authority.predicate_registry_fingerprint, predicate_trust_rule=rule,
        arbitration_policy_bundle=policy_bundle,
        predicate_state_rule=planning_policy_authority.rule_for(predicate_id),
        source_authority_evidence=source_authority_evidence,
        action_policy_fingerprint=planning_policy_authority.action_policy_fingerprint, action_transition=action_transition,
        planning_codec_entries=canonical_graph_codec_manifest().entries, temporal_constructions=temporal, evidence_constructions=evidence,
        identity_construction=None)


def _native_reduction_inputs(
    *, core: BootstrapNormalizationRequestCoreV3, operation_fence_binding: OperationFenceBinding,
    prepared_source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4, source_authority_evidence: SourceAuthorityEvidence,
    source_interval_evidence: AuthenticatedSourceIntervalEvidence | None,
    policy_bundle: SemanticArbitrationPolicyBundle,
    planning_policy_authority: BootstrapPlanningPolicyAuthority,
    selected_nominal_contexts: Mapping[str, NominalQualificationContext] | None = None,
    selected_literal_date_records: Mapping[tuple[str, str], object] | None = None,
    selected_date_role_contexts: Mapping[str, SourceDateRoleContextV2] | None = None,
    selected_clause_records: Mapping[tuple[str, str], object] | None = None,
    selected_clause_contexts: Mapping[str, SourceClauseContextV1] | None = None,
    selected_event_fact_records: Mapping[tuple[str, str], object] | None = None,
    selected_event_fact_contexts: Mapping[str, SourceEventFactContextV1] | None = None,
    selected_nominal_date_records: Mapping[tuple[str, str], object] | None = None,
    selected_nominal_date_contexts: Mapping[str, SourceNominalDateContextV1] | None = None,
) -> tuple[BootstrapNativeOperationReductionInputV3, ...]:
    """Project V3-native operation inputs from the sealed normalization core."""
    payload = core.proposal_payload
    alignment = core.source_alignment
    if (
        (prepared_source.source_id, prepared_source.source_digest, prepared_source.preparation_fingerprint)
        != (core.recovery_key.source_id, core.recovery_key.source_digest, core.recovery_key.preparation_fingerprint)
        or (source_authority_evidence.source_id, source_authority_evidence.source_digest)
        != (core.recovery_key.source_id, core.recovery_key.source_digest)
        or (
            source_interval_evidence is not None
            and (
                source_interval_evidence.source_id,
                source_interval_evidence.source_digest,
                source_interval_evidence.source_authority_evidence_digest,
            )
            != (
                core.recovery_key.source_id,
                core.recovery_key.source_digest,
                source_authority_evidence.evidence_digest,
            )
        )
    ):
        raise ValueError("bootstrap native planning construction authority is substituted")
    from memorii.core.memory_evolution.source_attributed_open_policy import source_attributed_open_predicate_template

    if planning_policy_authority.predicate_state_rules == (source_attributed_open_predicate_template(),):
        from memorii.core.semantic_ingestion.source_attributed_open_arbitration import (
            bind_open_source_arbitration,
            validate_open_source_arbitration,
        )

        predicates = set()
        for proposal in payload.normalized_proposals:
            for member in proposal.operation_members:
                if member.kind == "fact":
                    predicates.add(member.predicate_id)
                elif member.kind == "correction":
                    predicates.update((member.corrected_fact.predicate_id, member.replacement_fact.predicate_id))
                elif member.kind == "retraction":
                    predicates.add(member.retracted_fact.predicate_id)
        if predicates:
            policy_bundle = bind_open_source_arbitration(
                template_bundle=policy_bundle, planning_authority=planning_policy_authority,
                source_id=core.recovery_key.source_id, source_digest=core.recovery_key.source_digest,
                predicate_ids=predicates,
            )
            validate_open_source_arbitration(
                bundle=policy_bundle, planning_authority=planning_policy_authority,
                source_id=core.recovery_key.source_id, source_digest=core.recovery_key.source_digest,
            )
    subjects = {
        item.operation_id: item
        for subject_set in core.interpretation_bundle.subject_sets
        for item in subject_set.subjects
    }
    parser = {item.operation_id: item for item in alignment.parser_consensus}
    scope = {item.operation_id: item for item in alignment.scope_consensus}
    temporal = {item.operation_id: item for item in alignment.temporal_attachment_consensus_sets}
    alignments = {item.operation_id: item for item in alignment.operation_alignments}
    groups = {
        operation_id: group
        for group in alignment.source_dependency_groups
        if group.status == "complete"
        for operation_id in group.operation_ids
    }
    proposals = {item.proposal_digest: item for item in payload.normalized_proposals}
    lane_by_segment = {
        item.segment_id: tuple(row for row in core.lane_results if row.segment_id == item.segment_id)
        for item in payload.bootstrap_analysis_provenances
    }
    inputs: list[BootstrapNativeOperationReductionInputV3] = []
    for group in alignment.source_dependency_groups:
        if group.status != "complete":
            continue
        for operation_id in group.operation_ids:
            subject = subjects[operation_id]
            proposal = proposals[subject.proposal_digest]
            member = _operation_member_for_subject(proposal, subject)
            operation_alignment = alignments[operation_id]
            execution_id = contract_digest(
                b"memorii.bootstrap-graph.operation-execution-id.v3",
                {
                    "source_id": core.recovery_key.source_id,
                    "source_digest": core.recovery_key.source_digest,
                    "preparation_fingerprint": core.recovery_key.preparation_fingerprint,
                    "operation_id": operation_id,
                    "proposal_digest": subject.proposal_digest,
                    "member_digest": subject.member_digest,
                    "segment_id": subject.segment_id,
                    "provenance_digest": subject.bootstrap_analysis_provenance.provenance_digest,
                    "dependency_group_id": group.group_id,
                },
            )
            bindings = tuple(
                BootstrapOperationCoverageBindingV3.create(
                    operation_execution_id=execution_id,
                    operation_id=operation_id,
                    predicate_event_id=disposition.event_id,
                    proposal_digest=subject.proposal_digest,
                    member_digest=subject.member_digest,
                    bootstrap_analysis_provenance=subject.bootstrap_analysis_provenance,
                    operation_alignment_digest=operation_alignment.alignment_digest,
                    disposition=disposition,
                )
                for disposition in alignment.proposal_coverage.dispositions
                if (
                    operation_id in disposition.operation_ids
                    if disposition.kind == "covered"
                    else subject.proposal_digest in disposition.related_proposal_digests
                )
            )
            identity_input = None
            if member.kind == "identity":
                identity_input = BootstrapGraphFreeIdentityPlanningInputV3.create(
                    source_id=core.recovery_key.source_id,
                    source_digest=core.recovery_key.source_digest,
                    preparation_fingerprint=core.recovery_key.preparation_fingerprint,
                    operation_id=operation_id,
                    proposal_digest=subject.proposal_digest,
                    identity_member=member,
                    operation_subject=subject,
                    bootstrap_analysis_provenance=subject.bootstrap_analysis_provenance,
                    identity_partition_evidence=core.interpretation_bundle.identity_partition_evidence,
                    source_local_identity=alignment.source_local_identity,
                    operation_alignment=operation_alignment,
                    dependency_group_id=group.group_id,
                    operation_fence_binding_digest=operation_fence_binding.binding_digest,
                )
            planning_authority = (
                _planning_construction_authority_for_operation(
                    core=core, operation_id=operation_id,
                    operation_execution_id=execution_id, member=member,
                    segment_id=subject.segment_id, dependency_group_id=group.group_id,
                    prepared_source=prepared_source,
                    source_authority_evidence=source_authority_evidence,
                    source_interval_evidence=source_interval_evidence,
                    policy_bundle=policy_bundle,
                    planning_policy_authority=planning_policy_authority,
                    selected_nominal_contexts=selected_nominal_contexts,
                    selected_literal_date_records=selected_literal_date_records,
                    selected_date_role_contexts=selected_date_role_contexts,
                    selected_clause_records=selected_clause_records,
                    selected_clause_contexts=selected_clause_contexts,
                    selected_event_fact_records=selected_event_fact_records,
                    selected_event_fact_contexts=selected_event_fact_contexts,
                    selected_nominal_date_records=selected_nominal_date_records,
                    selected_nominal_date_contexts=selected_nominal_date_contexts,
                )
                if member.kind in {"fact", "correction", "retraction", "action_state"}
                else None
            )
            inputs.append(BootstrapNativeOperationReductionInputV3.create(
                source_id=core.recovery_key.source_id,
                source_digest=core.recovery_key.source_digest,
                preparation_fingerprint=core.recovery_key.preparation_fingerprint,
                operation_id=operation_id,
                normalized_proposal=proposal,
                operation_member=member,
                operation_subject=subject,
                lane_results=lane_by_segment[subject.segment_id],
                parser_consensus=parser[operation_id],
                scope_consensus=scope[operation_id],
                temporal_consensus_set=temporal[operation_id],
                operation_alignment=operation_alignment,
                identity_partition_evidence=core.interpretation_bundle.identity_partition_evidence,
                source_local_identity=alignment.source_local_identity,
                dependency_group=groups[operation_id],
                operation_execution_id=execution_id,
                coverage_bindings=bindings,
                graph_free_identity_input=identity_input,
                planning_construction_authority=planning_authority,
            ))
    return tuple(sorted(inputs, key=lambda item: (item.dependency_group.group_id, item.operation_id)))


def _operation_member_digest(member: BootstrapProposalOperationMemberV3) -> str:
    return bootstrap_v3_operation_member_digest(member)


def _operation_member_for_subject(proposal, subject) -> BootstrapProposalOperationMemberV3:
    """Resolve the retained ordinal, accepting the historical V3 digest for replay."""
    if not 0 <= subject.member_ordinal < len(proposal.operation_members):
        raise ValueError("bootstrap operation subject ordinal is outside its proposal")
    member = proposal.operation_members[subject.member_ordinal]
    if (member.kind != subject.kind or subject.member_digest not in {
            _operation_member_digest(member), bootstrap_v3_legacy_member_ordering_digest(member)}):
        raise ValueError("bootstrap operation subject does not match its retained member")
    return member


@dataclass(frozen=True)
class BootstrapV3SourceNormalizationInputs:
    """The standalone V3 publication closure, with no generic V2 members."""

    proposal_payload: BootstrapProposalRunPayloadV3
    lane_results: tuple[BootstrapAnalysisLaneResultV3, ...]
    interpretation_bundle: BootstrapGraphFreeInterpretationBundleV3
    source_alignment: BootstrapSourceProposalAlignmentV3
    payload_limit_authority: BootstrapV3PayloadLimitAuthority
    capability_registry: CapabilityRegistrySnapshot
    graph_dependent_execution_policy: GraphDependentExecutionPolicy
    bootstrap_recovery_key: BootstrapRecoveryKeyV3
    bootstrap_recovery_claim: BootstrapRecoveryClaimV3
    prepared_source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4
    source_authority_evidence: SourceAuthorityEvidence
    source_interval_evidence: AuthenticatedSourceIntervalEvidence | None
    policy_bundle: SemanticArbitrationPolicyBundle
    planning_policy_authority: BootstrapPlanningPolicyAuthority
    operation_fence_binding: OperationFenceBinding
    operation_lease_binding: OperationLeaseBinding
    writer_commit_binding: SemanticWriterCommitBinding
    expected_operation_generation: int
    expected_artifact_generation: int


@dataclass(frozen=True)
class GraphFreeSourceNormalizationInvocation:
    """Provider-owned inputs available before graph or terminal work.

    The invocation is intentionally narrower than the sealed write inputs.  A
    producer must supply the remaining graph-free analysis authorities through
    ``GraphFreeSourceNormalizationInputsProvider``; the provider coordinator
    cannot reconstruct them from a terminal-shaped result.
    """

    operation_id: str
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4
    source_authority_evidence: SourceAuthorityEvidence
    source_interval_evidence: AuthenticatedSourceIntervalEvidence | None
    policy_bundle: SemanticArbitrationPolicyBundle
    authorization_read_set_provider: object
    operation_fence_binding: OperationFenceBinding
    catalog_runtime_coordinate: CatalogRuntimeCoordinate | None = None


def validate_reloaded_bootstrap_v3_source_normalization_result(
    *, result: object, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4
) -> BootstrapSourceNormalizationResultV3 | None:
    """Accept only the exact native V3 closure for this prepared source."""
    if type(result) is not BootstrapSourceNormalizationResultV3:
        return None
    try:
        validated = BootstrapSourceNormalizationResultV3.model_validate(
            result.model_dump(mode="python")
        )
    except (AttributeError, TypeError, ValueError):
        return None
    from memorii.core.semantic_ingestion.contracts import SegmentLanguageRoute
    from memorii.core.semantic_ingestion.detected_source_contracts import PreparedSourceV2

    expected_segments = {
        (route.segment_id, route.route_digest)
        for route in source.segment_language_routes.routes
        if isinstance(route, BootstrapFreeformSegmentLanguageRoute)
        or isinstance(source, PreparedSourceV2 | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4) and isinstance(route, SegmentLanguageRoute)
    }
    actual_segments = {
        (item.segment_id, item.bootstrap_route_digest)
        for item in validated.bootstrap_analysis_provenance
        if (
            item.source_id,
            item.source_digest,
            item.preparation_fingerprint,
        )
        == (source.source_id, source.source_digest, source.preparation_fingerprint)
    }
    if (
        validated != result
        or not expected_segments
        or actual_segments != expected_segments
        or len(actual_segments) != len(validated.bootstrap_analysis_provenance)
    ):
        return None
    return validated


def _capture_stage_selected_sources(*, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
    material: CurrentBootstrapV3Materialization, mention_capability: EnrolledSourceMentionCapability,
    syntax_capability: EnrolledSourceSyntaxCapability,
):
    from memorii.core.semantic_ingestion.source_selected_capture import capture_selected_source

    proposals = {item.segment_id: item for item in request.normalization_request_core.proposal_payload.normalized_proposals}
    captures = {}
    for current in material.runtime_authority.proposal_requests:
        proposal = proposals.get(current.segment.segment_id)
        if proposal is None:
            raise ValueError("selected source phase lacks a proposal segment")
        if not proposal.mentions:
            continue
        capture = capture_selected_source(request=current, material=material, mentions=mention_capability,
                                          syntax=syntax_capability)
        if capture is None or current.segment.segment_id in captures:
            raise ValueError("selected source phase capture is unavailable")
        captures[current.segment.segment_id] = capture
    return captures


class BootstrapV3SourceNormalizationStage:
    """Publish the V3 closure without translating it through V2 contracts."""

    def __init__(self, *, publisher: SourceNormalizationStage) -> None:
        self._publisher = publisher

    def normalize(
        self, inputs: BootstrapV3SourceNormalizationInputs, *,
        nominal_capability: EnrolledNominalCapability | None = None,
        nominal_contexts: Mapping[str, NominalQualificationContext] | None = None,
        event_state_capability: EnrolledSourceEventCapability | None = None,
        event_state_candidates: tuple[SelectedSourceEventProposal, ...] | None = None,
        mention_capability: EnrolledSourceMentionCapability | None = None,
        mention_material: CurrentBootstrapV3Materialization | None = None,
        mention_journal: LunaRecoveryDispatchProgressV3 | LunaRecoveryDispatchBatchV3 | None = None,
        syntax_capability: EnrolledSourceSyntaxCapability | None = None,
        literal_date_lanes: SourceLiteralV3LaneSet | None = None,
        literal_date_selection: SourceLiteralDateSelectionV1 | None = None,
        date_role_capability: EnrolledSourceLiteralDateRoleCapability | None = None,
        date_role_contexts: Mapping[str, SourceDateRoleContextV2] | None = None,
        clause_capability: EnrolledSourceClauseCapability | None = None,
        clause_contexts: Mapping[str, SourceClauseContextV1] | None = None,
        event_fact_capability: EnrolledSourceEventCapability | None = None,
        event_fact_contexts: Mapping[str, SourceEventFactContextV1] | None = None,
        nominal_date_capability: EnrolledSourceNominalDateCapability | None = None,
        nominal_date_contexts: Mapping[str, SourceNominalDateContextV1] | None = None,
        finish_claim: Callable[[], BootstrapRecoveryClaimV3 | None] | None = None,
    ) -> BootstrapSourceNormalizationResultV3:
        if (nominal_capability is None) != (nominal_contexts is None):
            raise ValueError("nominal publication requires selected capability and complete raw contexts")
        if (event_state_capability is None) != (event_state_candidates is None):
            raise ValueError("event state publication requires selected capability and source candidates")
        if len({value is None for value in (mention_capability, mention_material, mention_journal)}) != 1:
            raise ValueError("mention publication requires selected capability, source and dispatch journal")
        if syntax_capability is not None and (mention_capability is None or syntax_capability.mentions is not mention_capability):
            raise ValueError("source syntax requires its selected source-mention capability")
        if (literal_date_lanes is None) != (literal_date_selection is None):
            raise ValueError("source date publication requires selected lanes and capability")
        if (date_role_capability is None) != (date_role_contexts is None):
            raise ValueError("source date role publication requires selected capability and raw contexts")
        if date_role_capability is not None and literal_date_selection is not None:
            raise ValueError("source date publication requires exactly one selected evidence version")
        if (clause_capability is None) != (clause_contexts is None):
            raise ValueError("source clause publication requires selected capability and raw contexts")
        if (event_fact_capability is None) != (event_fact_contexts is None):
            raise ValueError("source event fact publication requires selected capability and raw contexts")
        if (nominal_date_capability is None) != (nominal_date_contexts is None):
            raise ValueError("source nominal date publication requires selected capability and raw contexts")
        expected_profile_digest = None
        if mention_capability is not None:
            from memorii.core.semantic_ingestion.detected_luna_stanza_recovery import detected_recovery_profile_digest

            expected_profile_digest = detected_recovery_profile_digest(
                base=mention_capability.base_lanes.selection.selection_digest,
                mention=mention_capability.selection.selection_digest,
                nominal=nominal_capability.selection.selection_digest if nominal_capability is not None else None,
                syntax=syntax_capability.selection.selection_digest if syntax_capability is not None else None,
                literal_date=(date_role_capability.selection.selection_digest if date_role_capability is not None else
                              literal_date_selection.selection_digest if literal_date_selection is not None else None),
                source_clause=clause_capability.selection.selection_digest if clause_capability is not None else None,
                event_fact=event_fact_capability.selection.selection_digest if event_fact_capability is not None else None,
                nominal_date=nominal_date_capability.selection.selection_digest if nominal_date_capability is not None else None)
        nominal_publication = None
        if nominal_capability is None:
            request = self.build_request(inputs)
        else:
            from memorii.core.semantic_ingestion.nominal_overlay_atomic import NominalNormalizationPublicationV1

            assert nominal_contexts is not None
            request, overlay = build_selected_nominal_overlay(
                inputs, selected_lanes=nominal_capability.base_lanes,
                capability=nominal_capability.selection, contexts=nominal_contexts,
            )
            nominal_publication = NominalNormalizationPublicationV1.for_request(request=request, overlay=overlay)
        literal_date_publication = None
        if date_role_capability is not None:
            from memorii.core.semantic_ingestion.source_literal_date_overlay_v2 import SourceLiteralDatePublicationV2

            assert date_role_contexts is not None
            date_request, date_overlay_v2 = build_selected_literal_date_role_overlay(inputs,
                capability=date_role_capability, contexts=date_role_contexts, nominal_contexts=nominal_contexts)
            if date_request != request:
                raise ValueError("source date role overlay differs from the selected normalization request")
            if date_overlay_v2 is not None:
                literal_date_publication = SourceLiteralDatePublicationV2.for_request(request=request, overlay=date_overlay_v2)
        elif literal_date_selection is not None:
            from memorii.core.semantic_ingestion.source_literal_date_overlay import SourceLiteralDatePublicationV1

            assert literal_date_lanes is not None
            date_request, date_overlay = build_selected_literal_date_overlay(inputs, selected_lanes=literal_date_lanes,
                selection=literal_date_selection, nominal_contexts=nominal_contexts)
            if date_request != request:
                raise ValueError("source date overlay differs from the selected normalization request")
            if date_overlay is not None:
                literal_date_publication = SourceLiteralDatePublicationV1.for_request(request=request, overlay=date_overlay)
        clause_publication = None
        if clause_capability is not None:
            from memorii.core.semantic_ingestion.source_clause_overlay import SourceClausePublicationV1

            assert clause_contexts is not None
            clause_request, clause_overlay = build_selected_source_clause_overlay(inputs, capability=clause_capability,
                contexts=clause_contexts, nominal_contexts=nominal_contexts)
            if clause_request != request:
                raise ValueError("source clause overlay differs from the selected normalization request")
            if clause_overlay is not None:
                clause_publication = SourceClausePublicationV1.for_request(request=request, overlay=clause_overlay)
        event_fact_publication = None
        if event_fact_capability is not None:
            from memorii.core.semantic_ingestion.source_event_fact_publication import SourceEventFactPublicationV1

            assert event_fact_contexts is not None
            event_fact_request, event_fact_overlay = build_selected_source_event_fact_overlay(
                inputs, capability=event_fact_capability, contexts=event_fact_contexts)
            if event_fact_request != request:
                raise ValueError("source event graph request differs from selected normalization")
            if event_fact_overlay is not None:
                event_fact_publication = SourceEventFactPublicationV1.for_request(request=request, overlay=event_fact_overlay)
        nominal_date_publication = None
        if nominal_date_capability is not None:
            from memorii.core.semantic_ingestion.source_nominal_date_publication import SourceNominalDatePublicationV1

            assert nominal_date_contexts is not None
            nominal_date_request, nominal_date_overlay = build_selected_source_nominal_date_overlay(
                inputs, capability=nominal_date_capability, contexts=nominal_date_contexts, nominal_contexts=nominal_contexts)
            if nominal_date_request != request:
                raise ValueError("source nominal date request differs from selected normalization")
            if nominal_date_overlay is not None:
                nominal_date_publication = SourceNominalDatePublicationV1.for_request(request=request, overlay=nominal_date_overlay)
        event_publication = None
        if event_state_capability is not None:
            from memorii.core.semantic_ingestion.source_event_state_publication import SourceEventStatePublicationV1
            from memorii.core.semantic_ingestion.source_event_state_rederivation import (
                build_selected_event_state_overlay,
            )

            assert event_state_candidates is not None
            if mention_journal is not None:
                assert expected_profile_digest is not None
                from memorii.core.semantic_ingestion.source_event_state_publication_v2 import (
                    SourceEventStatePublicationV2,
                )
                from memorii.core.semantic_ingestion.source_event_state_rederivation_v2 import (
                    build_selected_event_state_overlay_v2,
                )

                event_overlay_v2 = build_selected_event_state_overlay_v2(request=request, source=inputs.prepared_source,
                    capability=event_state_capability, candidates=event_state_candidates, journal=mention_journal,
                    expected_profile_digest=expected_profile_digest)
                if event_overlay_v2 is not None:
                    event_publication = SourceEventStatePublicationV2.for_request(request=request, overlay=event_overlay_v2)
            else:
                event_overlay = build_selected_event_state_overlay(request=request, source=inputs.prepared_source,
                    capability=event_state_capability, candidates=event_state_candidates)
                if event_overlay is not None:
                    event_publication = SourceEventStatePublicationV1.for_request(request=request, overlay=event_overlay)
        phase_captures = None
        if syntax_capability is not None:
            assert mention_capability is not None and mention_material is not None
            phase_captures = _capture_stage_selected_sources(request=request, material=mention_material,
                mention_capability=mention_capability, syntax_capability=syntax_capability)
        mention_publication = None
        if mention_capability is not None:
            from memorii.core.semantic_ingestion.source_mention_publication import SourceMentionPublicationV1
            from memorii.core.semantic_ingestion.source_mention_rederivation import build_selected_mention_overlay

            assert mention_material is not None and mention_journal is not None
            mention_overlay = build_selected_mention_overlay(request=request, materialization=mention_material,
                capability=mention_capability, journal=mention_journal, expected_profile_digest=expected_profile_digest,
                phase_captures=phase_captures, syntax_capability=syntax_capability)
            if mention_overlay is not None:
                mention_publication = SourceMentionPublicationV1.for_request(request=request, overlay=mention_overlay)
        syntax_publication = None
        if syntax_capability is not None:
            from memorii.core.semantic_ingestion.source_syntax_publication import SourceSyntaxPublicationV1
            from memorii.core.semantic_ingestion.source_syntax_rederivation import build_selected_syntax_overlay

            assert mention_material is not None and mention_journal is not None
            syntax_overlay = build_selected_syntax_overlay(request=request, materialization=mention_material,
                capability=syntax_capability, journal=mention_journal, expected_profile_digest=expected_profile_digest,
                phase_captures=phase_captures)
            if syntax_overlay is not None:
                syntax_publication = SourceSyntaxPublicationV1.for_request(request=request, overlay=syntax_overlay)
        # Reanalysis may take longer than a claim lease. The proof is minted
        # before the final renewal and remains scoped to this publication.
        publications = (nominal_publication, event_publication, mention_publication, syntax_publication, literal_date_publication,
                        clause_publication, event_fact_publication, nominal_date_publication)
        preflight = nullcontext()
        if finish_claim is not None and any(item is not None for item in publications):
            if nominal_date_publication is not None:
                preflight = self._publisher.selected_sidecar_preflight(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication,
                    syntax_publication=syntax_publication, literal_date_publication=literal_date_publication,
                    source_clause_publication=clause_publication, source_event_fact_publication=event_fact_publication,
                    source_nominal_date_publication=nominal_date_publication)
            elif event_fact_publication is not None:
                preflight = self._publisher.selected_sidecar_preflight(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication,
                    syntax_publication=syntax_publication, literal_date_publication=literal_date_publication,
                    source_clause_publication=clause_publication, source_event_fact_publication=event_fact_publication)
            elif clause_publication is not None:
                preflight = self._publisher.selected_sidecar_preflight(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication,
                    syntax_publication=syntax_publication, literal_date_publication=literal_date_publication,
                    source_clause_publication=clause_publication)
            elif literal_date_publication is not None:
                preflight = self._publisher.selected_sidecar_preflight(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication,
                    syntax_publication=syntax_publication, literal_date_publication=literal_date_publication)
            else:
                preflight = self._publisher.selected_sidecar_preflight(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication,
                    syntax_publication=syntax_publication)
        with preflight:
            if finish_claim is not None:
                final_claim = finish_claim()
                if final_claim is None:
                    raise ValueError("selected source analysis lost its recovery claim")
                base = {name: getattr(request, name) for name in type(request).model_fields if name != "request_digest"}
                base["bootstrap_recovery_claim"] = final_claim
                base["operation_lease_binding"] = final_claim.control_snapshot.control_record.operation_lease_binding
                request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(
                    base | {"request_digest": bootstrap_v3_atomic_request_digest(base)}
                )
                if nominal_publication is not None:
                    nominal_publication = type(nominal_publication).for_request(request=request, overlay=nominal_publication.overlay)
                if event_publication is not None:
                    from memorii.core.semantic_ingestion.source_event_state_publication import (
                        SourceEventStatePublicationV1,
                    )
                    from memorii.core.semantic_ingestion.source_event_state_publication_v2 import (
                        SourceEventStatePublicationV2,
                    )

                    if isinstance(event_publication, SourceEventStatePublicationV2):
                        event_publication = SourceEventStatePublicationV2.for_request(request=request, overlay=event_publication.overlay)
                    else:
                        event_publication = SourceEventStatePublicationV1.for_request(request=request, overlay=event_publication.overlay)
                if mention_publication is not None:
                    mention_publication = type(mention_publication).for_request(request=request, overlay=mention_publication.overlay)
                if syntax_publication is not None:
                    syntax_publication = type(syntax_publication).for_request(request=request, overlay=syntax_publication.overlay)
                if literal_date_publication is not None:
                    from memorii.core.semantic_ingestion.source_literal_date_overlay import (
                        SourceLiteralDatePublicationV1,
                    )
                    from memorii.core.semantic_ingestion.source_literal_date_overlay_v2 import (
                        SourceLiteralDatePublicationV2,
                    )

                    if isinstance(literal_date_publication, SourceLiteralDatePublicationV2):
                        literal_date_publication = SourceLiteralDatePublicationV2.for_request(
                            request=request, overlay=literal_date_publication.overlay)
                    else:
                        literal_date_publication = SourceLiteralDatePublicationV1.for_request(
                            request=request, overlay=literal_date_publication.overlay)
                if clause_publication is not None:
                    clause_publication = type(clause_publication).for_request(request=request, overlay=clause_publication.overlay)
                if event_fact_publication is not None:
                    event_fact_publication = type(event_fact_publication).for_request(request=request, overlay=event_fact_publication.overlay)
                if nominal_date_publication is not None:
                    nominal_date_publication = type(nominal_date_publication).for_request(request=request, overlay=nominal_date_publication.overlay)
            if nominal_date_publication is not None:
                result = self._publisher.normalize(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication,
                    syntax_publication=syntax_publication, literal_date_publication=literal_date_publication,
                    source_clause_publication=clause_publication, source_event_fact_publication=event_fact_publication,
                    source_nominal_date_publication=nominal_date_publication)
            elif event_fact_publication is not None:
                result = self._publisher.normalize(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication,
                    syntax_publication=syntax_publication, literal_date_publication=literal_date_publication,
                    source_clause_publication=clause_publication, source_event_fact_publication=event_fact_publication)
            elif clause_publication is not None:
                result = self._publisher.normalize(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication,
                    syntax_publication=syntax_publication, literal_date_publication=literal_date_publication,
                    source_clause_publication=clause_publication)
            elif literal_date_publication is not None:
                result = self._publisher.normalize(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication,
                    syntax_publication=syntax_publication, literal_date_publication=literal_date_publication)
            elif syntax_publication is not None:
                result = self._publisher.normalize(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication,
                    syntax_publication=syntax_publication)
            elif mention_publication is not None:
                result = self._publisher.normalize(request, nominal_publication=nominal_publication,
                    event_state_publication=event_publication, mention_publication=mention_publication)
            elif nominal_publication is not None and event_publication is not None:
                result = self._publisher.normalize(request, nominal_publication=nominal_publication,
                                                    event_state_publication=event_publication)
            elif nominal_publication is not None:
                result = self._publisher.normalize(request, nominal_publication=nominal_publication)
            elif event_publication is not None:
                result = self._publisher.normalize(request, event_state_publication=event_publication)
            else:
                result = self._publisher.normalize(request)
        if type(result) is not BootstrapSourceNormalizationResultV3:
            raise ValueError("bootstrap V3 publisher returned a foreign result")
        return result

    @staticmethod
    def build_request(inputs: BootstrapV3SourceNormalizationInputs) -> BootstrapSourceNormalizationAtomicWriteRequestV3:
        authority = inputs.payload_limit_authority
        payload = inputs.proposal_payload
        provenance = payload.bootstrap_analysis_provenances
        lane_order = ("stanza", "spacy", "predicate_event_detection", "temporal_resolution")
        if (
            not provenance
            or payload.payload_limit_authority_digest != authority.authority_digest
            or inputs.interpretation_bundle.proposal_payload_digest != payload.payload_digest
            or inputs.source_alignment.interpretation_bundle_digest != inputs.interpretation_bundle.bundle_digest
            or tuple((row.segment_id, row.lane) for row in inputs.lane_results)
            != tuple((item.segment_id, lane) for item in provenance for lane in lane_order)
        ):
            raise ValueError("bootstrap V3 stage input closure is incomplete")
        # This is the only graph-free preimage shared by both downstream
        # authorities.  It is formed before either authority exists so replay
        # can authenticate retained source bytes without reconstructing them.
        core = BootstrapNormalizationRequestCoreV3.create(
            proposal_payload=payload,
            lane_results=inputs.lane_results,
            interpretation_bundle=inputs.interpretation_bundle,
            source_alignment=inputs.source_alignment,
            payload_limit_authority=authority,
            recovery_key=inputs.bootstrap_recovery_key,
        )
        proposal_run = BootstrapSemanticProposalRunV3.create(
            schema_version=3, source_id=payload.source_id, source_digest=payload.source_digest,
            preparation_fingerprint=payload.preparation_fingerprint, proposal_payload=payload,
            bootstrap_analysis_provenance=provenance,
        )
        normalization_request = BootstrapSourceNormalizationRequestV3.create(
            schema_version=3, source_id=payload.source_id, source_digest=payload.source_digest,
            preparation_fingerprint=payload.preparation_fingerprint, proposal_run=proposal_run,
            lane_results=inputs.lane_results, interpretation_bundle=inputs.interpretation_bundle,
            source_alignment=inputs.source_alignment, bootstrap_analysis_provenance=provenance,
            payload_limit_authority=authority,
        )
        manifest = BootstrapSourceNormalizationEvidenceManifestV3.create(
            schema_version=3, source_normalization_request_digest=normalization_request.request_digest,
            interpretation_bundle_digest=inputs.interpretation_bundle.bundle_digest,
            source_alignment_digest=inputs.source_alignment.alignment_digest,
            bootstrap_analysis_provenance=provenance,
            lane_result_digests=tuple(sorted(row.result_digest for row in inputs.lane_results)),
            payload_limit_policy_digest=authority.policy.policy_digest,
            payload_limit_authority_digest=authority.authority_digest,
        )
        result = BootstrapSourceNormalizationResultV3.create(
            schema_version=3, source_normalization_request_digest=normalization_request.request_digest,
            evidence_manifest=manifest, interpretation_bundle_digest=inputs.interpretation_bundle.bundle_digest,
            source_alignment_digest=inputs.source_alignment.alignment_digest,
            bootstrap_analysis_provenance=provenance,
            payload_limit_policy_digest=authority.policy.policy_digest,
            payload_limit_authority_digest=authority.authority_digest,
        )
        normalization_authority = BootstrapGraphNormalizationAuthorityMemberV3.create(
            recovery_key_digest=inputs.bootstrap_recovery_key.recovery_key_digest,
            normalization_request_digest=normalization_request.request_digest,
            normalization_result_digest=result.result_digest,
            execution_policy=inputs.graph_dependent_execution_policy,
            execution_policy_canonical_bytes=encode_typed_value(
                canonical_contract_value(inputs.graph_dependent_execution_policy)
            ),
            capability_registry=inputs.capability_registry,
            capability_registry_canonical_bytes=encode_typed_value(
                canonical_contract_value(inputs.capability_registry)
            ),
        )
        semantic_reduction_authority = BootstrapSemanticReductionAuthorityMemberV3.create(
            normalization_request_core=core,
            normalization_request_core_canonical_bytes=encode_typed_value(
                canonical_contract_value(core)
            ),
            operation_inputs=_native_reduction_inputs(
                core=core, operation_fence_binding=inputs.operation_fence_binding,
                prepared_source=inputs.prepared_source,
                source_authority_evidence=inputs.source_authority_evidence,
                source_interval_evidence=inputs.source_interval_evidence,
                policy_bundle=inputs.policy_bundle,
                planning_policy_authority=inputs.planning_policy_authority,
            ),
            execution_policy=inputs.graph_dependent_execution_policy,
            execution_policy_canonical_bytes=encode_typed_value(
                canonical_contract_value(inputs.graph_dependent_execution_policy)
            ),
            capability_registry=inputs.capability_registry,
            capability_registry_canonical_bytes=encode_typed_value(
                canonical_contract_value(inputs.capability_registry)
            ),
        )
        artifacts: tuple[tuple[str, object], ...] = (
            ("bootstrap_proposal_run_payload", payload),
            *(("bootstrap_analysis_lane_result", row) for row in inputs.lane_results),
            *(("bootstrap_pre_alignment_operation_subject_set", row) for row in inputs.interpretation_bundle.subject_sets),
            *(("bootstrap_analyzer_scope_observation", row) for row in inputs.interpretation_bundle.scope_observations),
            *(("bootstrap_analyzer_temporal_attachment_observation", row) for row in inputs.interpretation_bundle.temporal_attachment_observations),
            *(("bootstrap_parser_consensus_assessment", row) for row in inputs.source_alignment.parser_consensus),
            *(("bootstrap_semantic_scope_consensus", row) for row in inputs.source_alignment.scope_consensus),
            *(("bootstrap_temporal_attachment_consensus", row) for row in inputs.source_alignment.temporal_attachment_consensus),
            *(("bootstrap_operation_temporal_attachment_consensus_set", row) for row in inputs.source_alignment.temporal_attachment_consensus_sets),
            ("bootstrap_source_local_identity_partition_evidence", inputs.interpretation_bundle.identity_partition_evidence),
            ("bootstrap_source_local_identity_resolution", inputs.source_alignment.source_local_identity),
            ("bootstrap_proposal_coverage_audit", inputs.source_alignment.proposal_coverage),
            *(("bootstrap_operation_alignment", row) for row in inputs.source_alignment.operation_alignments),
            *(("bootstrap_source_dependency_group", row) for row in inputs.source_alignment.source_dependency_groups),
            ("bootstrap_graph_free_interpretation_bundle", inputs.interpretation_bundle),
            ("bootstrap_source_proposal_alignment", inputs.source_alignment),
            # Recovery reuses this sealed native result; it must never derive
            # a replacement from the retained lane payloads after a lost ack.
            ("bootstrap_source_normalization_request", normalization_request),
            ("bootstrap_source_normalization_evidence_manifest", manifest),
            ("bootstrap_source_normalization_result", result),
            ("bootstrap_normalization_request_core", core),
            ("bootstrap_semantic_reduction_authority", semantic_reduction_authority),
            ("bootstrap_graph_normalization_authority", normalization_authority),
        )
        members = tuple(
            AtomicGenerationMember(
                member_id=f"{index:02d}-{kind}",
                kind=kind,
                canonical_payload=encode_semantic_contract(value),
                payload_digest=sha256(encode_semantic_contract(value)).hexdigest(),
            )
            for index, (kind, value) in enumerate(artifacts)
        )
        base = {
            "schema_version": 3, "kind": "bootstrap_source_normalization_checkpoint", "progress_state": "preplanning",
            "publication_generation": inputs.expected_artifact_generation + 1,
            "operation_fence_binding": inputs.operation_fence_binding, "operation_lease_binding": inputs.operation_lease_binding,
            "writer_commit_binding": inputs.writer_commit_binding, "expected_operation_generation": inputs.expected_operation_generation,
            "expected_artifact_generation": inputs.expected_artifact_generation, "members": members,
            "required_artifact_digests": tuple(row.payload_digest for row in members),
            "source_normalization_request": normalization_request, "source_normalization_result": result,
            "evidence_manifest": manifest, "bootstrap_v3_payload_limit_authority": authority,
            "normalization_request_core": core,
            "semantic_reduction_authority": semantic_reduction_authority,
            "bootstrap_graph_normalization_authority": normalization_authority,
            "bootstrap_proposal_run_payload": payload, "bootstrap_analysis_lane_results": inputs.lane_results,
            "bootstrap_recovery_key": inputs.bootstrap_recovery_key, "bootstrap_recovery_claim": inputs.bootstrap_recovery_claim,
        }
        return BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(
            base | {"request_digest": bootstrap_v3_atomic_request_digest(base)}
        )


def qualify_selected_nominal_stage(
    *, core: BootstrapNormalizationRequestCoreV3,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    contexts: Mapping[str, NominalQualificationContext],
) -> tuple[NominalRoleEvidenceRecordV1 | RelationalNounRecordV1, ...]:
    """Independently prequalify exact stage facts; this does not publish them."""
    from memorii.core.semantic_ingestion.contracts import BootstrapProposalFactV3
    from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext
    from memorii.core.semantic_ingestion.source_literal_qualification import qualifies_open_source_literal_fact

    expected = tuple(item.segment_id for item in core.proposal_payload.bootstrap_analysis_provenances)
    if set(contexts) != set(expected) or any(not isinstance(value, NominalQualificationContext) for value in contexts.values()):
        raise ValueError("nominal stage requires one selected raw context per source segment")
    for segment_id in expected:
        if not contexts[segment_id].is_available(lane_results=core.lane_results, source=source, segment_id=segment_id):
            raise ValueError("nominal stage raw source evidence is unavailable")
    records = []
    for proposal in core.proposal_payload.normalized_proposals:
        context = contexts[proposal.segment_id]
        for fact in proposal.operation_members:
            if isinstance(fact, BootstrapProposalFactV3):
                if qualifies_open_source_literal_fact(fact=fact, proposal=proposal,
                                                       lane_results=core.lane_results, source=source):
                    continue
                record = context.qualify(fact=fact, proposal=proposal, lane_results=core.lane_results, source=source)
                if record is not None:
                    records.append(record)
    return tuple(records)


def build_selected_literal_date_overlay(
    inputs: BootstrapV3SourceNormalizationInputs, *, selected_lanes: SourceLiteralV3LaneSet,
    selection: object, nominal_contexts: Mapping[str, NominalQualificationContext] | None = None,
):
    """Build selected date inputs separately; this does not publish or authorize them."""
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from memorii.core.semantic_ingestion.source_literal_date_evidence import select_source_literal_date
    from memorii.core.semantic_ingestion.source_literal_date_overlay import (
        SourceLiteralDateOverlayV1,
        SourceLiteralDateSelectionV1,
    )
    from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet

    if not isinstance(selection, SourceLiteralDateSelectionV1) or not isinstance(selected_lanes, SourceLiteralV3LaneSet):
        raise ValueError("source date overlay requires a selected base and typed capability")
    selection.verify_base(selected_lanes.selection.selection_digest)
    request = BootstrapV3SourceNormalizationStage.build_request(inputs)
    core = request.normalization_request_core
    records = []
    for proposal in core.proposal_payload.normalized_proposals:
        for fact in proposal.operation_members:
            if isinstance(fact, BootstrapProposalFactV3) and fact.object.kind == "literal":
                evidence = select_source_literal_date(fact=fact, proposal=proposal, lane_results=core.lane_results,
                                                      source=inputs.prepared_source)
                if evidence is not None:
                    records.append(evidence)
    if not records:
        return request, None
    selected = _native_reduction_inputs(core=core, operation_fence_binding=inputs.operation_fence_binding,
        prepared_source=inputs.prepared_source, source_authority_evidence=inputs.source_authority_evidence,
        source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
        planning_policy_authority=inputs.planning_policy_authority, selected_nominal_contexts=nominal_contexts,
        selected_literal_date_records={(item.proposal_digest, item.fact_digest): item for item in records})
    keys = {(item.proposal_digest, item.fact_digest) for item in records}
    selected = tuple(item for item in selected if isinstance(item.operation_member, BootstrapProposalFactV3)
        and item.planning_construction_authority is not None
        and (item.normalized_proposal.proposal_digest, item.operation_member.fact_digest) in keys)
    used = {(item.normalized_proposal.proposal_digest, item.operation_member.fact_digest) for item in selected
            if isinstance(item.operation_member, BootstrapProposalFactV3)}
    records = sorted((item for item in records if (item.proposal_digest, item.fact_digest) in used),
                     key=lambda item: (item.proposal_digest, item.fact_digest))
    if not records:
        return request, None
    overlay = SourceLiteralDateOverlayV1.create(selection=selection, core=core,
        planning_context=NominalPlanningContextV1.create(source_id=inputs.prepared_source.source_id,
            source_digest=inputs.prepared_source.source_digest,
            preparation_fingerprint=inputs.prepared_source.preparation_fingerprint,
            operation_fence_digest=inputs.operation_fence_binding.binding_digest,
            source_authority_evidence=inputs.source_authority_evidence,
            source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
            planning_policy_authority=inputs.planning_policy_authority),
        selected_operation_inputs=selected, records=tuple(records))
    return request, overlay


def build_selected_literal_date_role_overlay(
    inputs: BootstrapV3SourceNormalizationInputs, *, capability: EnrolledSourceLiteralDateRoleCapability,
    contexts: Mapping[str, SourceDateRoleContextV2], nominal_contexts: Mapping[str, NominalQualificationContext] | None = None,
):
    """Build V2 retained raw date evidence without changing the V3 core."""
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from memorii.core.semantic_ingestion.source_literal_date_overlay_v2 import SourceLiteralDateOverlayV2
    from memorii.core.semantic_ingestion.source_literal_date_role_capability import (
        EnrolledSourceLiteralDateRoleCapability,
        SourceDateRoleContextV2,
    )

    if (not isinstance(capability, EnrolledSourceLiteralDateRoleCapability) or not capability.is_current()
            or any(not isinstance(context, SourceDateRoleContextV2)
                   or context.selection.capability_digest != capability.selection.selection_digest
                   for context in contexts.values())):
        raise ValueError("source date role overlay requires current selected raw evidence")
    request = BootstrapV3SourceNormalizationStage.build_request(inputs)
    core = request.normalization_request_core
    records = []
    for proposal in core.proposal_payload.normalized_proposals:
        context = contexts.get(proposal.segment_id)
        if context is None:
            continue
        for fact in proposal.operation_members:
            if isinstance(fact, BootstrapProposalFactV3) and fact.object.kind == "literal":
                evidence = context.qualify(fact=fact, proposal=proposal, lane_results=core.lane_results,
                                           source=inputs.prepared_source)
                if evidence is not None:
                    records.append(evidence)
    if not records:
        return request, None
    selected = _native_reduction_inputs(core=core, operation_fence_binding=inputs.operation_fence_binding,
        prepared_source=inputs.prepared_source, source_authority_evidence=inputs.source_authority_evidence,
        source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
        planning_policy_authority=inputs.planning_policy_authority, selected_nominal_contexts=nominal_contexts,
        selected_literal_date_records={(item.proposal_digest, item.fact_digest): item for item in records},
        selected_date_role_contexts=contexts)
    keys = {(item.proposal_digest, item.fact_digest) for item in records}
    selected = tuple(item for item in selected if isinstance(item.operation_member, BootstrapProposalFactV3)
        and item.planning_construction_authority is not None
        and (item.normalized_proposal.proposal_digest, item.operation_member.fact_digest) in keys)
    used = {(item.normalized_proposal.proposal_digest, item.operation_member.fact_digest) for item in selected
            if isinstance(item.operation_member, BootstrapProposalFactV3)}
    records = sorted((item for item in records if (item.proposal_digest, item.fact_digest) in used),
                     key=lambda item: (item.proposal_digest, item.fact_digest))
    if not records:
        return request, None
    segments = tuple(sorted({item.segment_id for item in records}))
    overlay = SourceLiteralDateOverlayV2.create(selection=capability.selection, core=core,
        planning_context=NominalPlanningContextV1.create(source_id=inputs.prepared_source.source_id,
            source_digest=inputs.prepared_source.source_digest,
            preparation_fingerprint=inputs.prepared_source.preparation_fingerprint,
            operation_fence_digest=inputs.operation_fence_binding.binding_digest,
            source_authority_evidence=inputs.source_authority_evidence,
            source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
            planning_policy_authority=inputs.planning_policy_authority),
        selected_operation_inputs=selected, raw_bundles=tuple(contexts[item].bundle for item in segments),
        role_selections=tuple(contexts[item].selection for item in segments), records=tuple(records))
    if not capability.is_current():
        raise ValueError("source date role capability changed during selection")
    return request, overlay


def build_selected_source_nominal_date_overlay(
    inputs: BootstrapV3SourceNormalizationInputs, *, capability: EnrolledSourceNominalDateCapability,
    contexts: Mapping[str, SourceNominalDateContextV1], nominal_contexts: Mapping[str, NominalQualificationContext] | None = None,
):
    """Build nominal-date evidence without changing the retained V3 core."""
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from memorii.core.semantic_ingestion.source_nominal_date_capability import (
        EnrolledSourceNominalDateCapability,
        SourceNominalDateContextV1,
    )
    from memorii.core.semantic_ingestion.source_nominal_date_publication import SourceNominalDateOverlayV1

    if (not isinstance(capability, EnrolledSourceNominalDateCapability) or not capability.is_current()
            or any(not isinstance(context, SourceNominalDateContextV1)
                   or context.selection.capability_digest != capability.selection.selection_digest
                   for context in contexts.values())):
        raise ValueError("source nominal date overlay requires current selected raw evidence")
    request = BootstrapV3SourceNormalizationStage.build_request(inputs)
    core = request.normalization_request_core
    records = []
    for proposal in core.proposal_payload.normalized_proposals:
        context = contexts.get(proposal.segment_id)
        if context is None:
            continue
        for fact in proposal.operation_members:
            if isinstance(fact, BootstrapProposalFactV3) and fact.object.kind == "literal":
                evidence = context.qualify(fact=fact, proposal=proposal, lane_results=core.lane_results,
                                           source=inputs.prepared_source)
                if evidence is not None:
                    records.append(evidence)
    if not records:
        return request, None
    selected = _native_reduction_inputs(core=core, operation_fence_binding=inputs.operation_fence_binding,
        prepared_source=inputs.prepared_source, source_authority_evidence=inputs.source_authority_evidence,
        source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
        planning_policy_authority=inputs.planning_policy_authority, selected_nominal_contexts=nominal_contexts,
        selected_nominal_date_records={(item.proposal_digest, item.fact_digest): item for item in records},
        selected_nominal_date_contexts=contexts)
    keys = {(item.proposal_digest, item.fact_digest) for item in records}
    selected = tuple(item for item in selected if isinstance(item.operation_member, BootstrapProposalFactV3)
        and item.planning_construction_authority is not None
        and (item.normalized_proposal.proposal_digest, item.operation_member.fact_digest) in keys)
    used = {(item.normalized_proposal.proposal_digest, item.operation_member.fact_digest) for item in selected
            if isinstance(item.operation_member, BootstrapProposalFactV3)}
    records = sorted((item for item in records if (item.proposal_digest, item.fact_digest) in used),
                     key=lambda item: (item.proposal_digest, item.fact_digest))
    if not records:
        return request, None
    segments = tuple(sorted({item.observation.segment_id for item in records}))
    overlay = SourceNominalDateOverlayV1.create(selection=capability.selection, core=core,
        planning_context=NominalPlanningContextV1.create(source_id=inputs.prepared_source.source_id,
            source_digest=inputs.prepared_source.source_digest,
            preparation_fingerprint=inputs.prepared_source.preparation_fingerprint,
            operation_fence_digest=inputs.operation_fence_binding.binding_digest,
            source_authority_evidence=inputs.source_authority_evidence,
            source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
            planning_policy_authority=inputs.planning_policy_authority),
        selected_operation_inputs=selected, raw_bundles=tuple(contexts[item].bundle for item in segments),
        role_selections=tuple(contexts[item].selection for item in segments), records=tuple(records))
    if not capability.is_current():
        raise ValueError("source nominal date capability changed during selection")
    return request, overlay


def build_selected_source_event_fact_overlay(
    inputs: BootstrapV3SourceNormalizationInputs, *, capability: EnrolledSourceEventCapability,
    contexts: Mapping[str, SourceEventFactContextV1],
):
    """Prepare source-observed event-role graph evidence; do not publish it."""
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from memorii.core.semantic_ingestion.source_event_capability import EnrolledSourceEventCapability
    from memorii.core.semantic_ingestion.source_event_fact_context import SourceEventFactContextV1
    from memorii.core.semantic_ingestion.source_event_fact_publication import SourceEventFactOverlayV1
    from memorii.core.semantic_ingestion.source_event_normalization_overlay import SourceEventNormalizationOverlayV1

    if (not isinstance(capability, EnrolledSourceEventCapability) or not capability.is_current()
            or any(not isinstance(context, SourceEventFactContextV1) or context.capability is not capability
                   or context.selection.segment_id != segment for segment, context in contexts.items())):
        raise ValueError("source event graph overlay requires current selected raw evidence")
    request = BootstrapV3SourceNormalizationStage.build_request(inputs)
    core = request.normalization_request_core
    records = []
    for proposal in core.proposal_payload.normalized_proposals:
        context = contexts.get(proposal.segment_id)
        if context is None:
            continue
        for fact in proposal.operation_members:
            if isinstance(fact, BootstrapProposalFactV3) and fact.object.kind == "entity":
                record = context.qualify(fact=fact, proposal=proposal, lane_results=core.lane_results,
                                         source=inputs.prepared_source)
                if record is not None:
                    records.append(record)
    if not records:
        return request, None
    selected = _native_reduction_inputs(core=core, operation_fence_binding=inputs.operation_fence_binding,
        prepared_source=inputs.prepared_source, source_authority_evidence=inputs.source_authority_evidence,
        source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
        planning_policy_authority=inputs.planning_policy_authority,
        selected_event_fact_records={(item.proposal_digest, item.fact_digest): item for item in records},
        selected_event_fact_contexts=contexts)
    keys = {(item.proposal_digest, item.fact_digest) for item in records}
    selected = tuple(item for item in selected if isinstance(item.operation_member, BootstrapProposalFactV3)
        and item.planning_construction_authority is not None
        and (item.normalized_proposal.proposal_digest, item.operation_member.fact_digest) in keys)
    used = {(item.normalized_proposal.proposal_digest, item.operation_member.fact_digest) for item in selected
            if isinstance(item.operation_member, BootstrapProposalFactV3)}
    records = sorted((item for item in records if (item.proposal_digest, item.fact_digest) in used),
                     key=lambda item: (item.proposal_digest, item.fact_digest))
    if not records:
        return request, None
    evidence = SourceEventNormalizationOverlayV1.create(capability_digest=capability.selection.selection_digest,
                                                       core=core, records=tuple(records))
    overlay = SourceEventFactOverlayV1.create(selection=capability.selection, evidence=evidence,
        planning_context=NominalPlanningContextV1.create(source_id=inputs.prepared_source.source_id,
            source_digest=inputs.prepared_source.source_digest,
            preparation_fingerprint=inputs.prepared_source.preparation_fingerprint,
            operation_fence_digest=inputs.operation_fence_binding.binding_digest,
            source_authority_evidence=inputs.source_authority_evidence,
            source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
            planning_policy_authority=inputs.planning_policy_authority), selected_operation_inputs=selected)
    if not capability.is_current():
        raise ValueError("source event capability changed during selection")
    return request, overlay


def build_selected_source_clause_overlay(
    inputs: BootstrapV3SourceNormalizationInputs, *, capability: EnrolledSourceClauseCapability,
    contexts: Mapping[str, SourceClauseContextV1], nominal_contexts: Mapping[str, NominalQualificationContext] | None = None,
):
    """Build retained source-clause evidence without changing the V3 core."""
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from memorii.core.semantic_ingestion.source_clause_capability import (
        EnrolledSourceClauseCapability,
        SourceClauseContextV1,
    )
    from memorii.core.semantic_ingestion.source_clause_overlay import SourceClauseOverlayV1

    if (not isinstance(capability, EnrolledSourceClauseCapability) or not capability.is_current()
            or any(not isinstance(context, SourceClauseContextV1)
                   or context.selection.capability_digest != capability.selection.selection_digest
                   for context in contexts.values())):
        raise ValueError("source clause overlay requires current selected raw evidence")
    request = BootstrapV3SourceNormalizationStage.build_request(inputs)
    core = request.normalization_request_core
    records = []
    for proposal in core.proposal_payload.normalized_proposals:
        context = contexts.get(proposal.segment_id)
        if context is None:
            continue
        for fact in proposal.operation_members:
            if isinstance(fact, BootstrapProposalFactV3) and fact.object.kind == "entity":
                evidence = context.qualify(fact=fact, proposal=proposal, lane_results=core.lane_results,
                                           source=inputs.prepared_source)
                if evidence is not None:
                    records.append(evidence)
    if not records:
        return request, None
    selected = _native_reduction_inputs(core=core, operation_fence_binding=inputs.operation_fence_binding,
        prepared_source=inputs.prepared_source, source_authority_evidence=inputs.source_authority_evidence,
        source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
        planning_policy_authority=inputs.planning_policy_authority, selected_nominal_contexts=nominal_contexts,
        selected_clause_records={(item.proposal_digest, item.fact_digest): item for item in records},
        selected_clause_contexts=contexts)
    keys = {(item.proposal_digest, item.fact_digest) for item in records}
    selected = tuple(item for item in selected if isinstance(item.operation_member, BootstrapProposalFactV3)
        and item.planning_construction_authority is not None
        and (item.normalized_proposal.proposal_digest, item.operation_member.fact_digest) in keys)
    used = {(item.normalized_proposal.proposal_digest, item.operation_member.fact_digest) for item in selected
            if isinstance(item.operation_member, BootstrapProposalFactV3)}
    records = sorted((item for item in records if (item.proposal_digest, item.fact_digest) in used),
                     key=lambda item: (item.proposal_digest, item.fact_digest))
    if not records:
        return request, None
    segments = tuple(sorted({item.segment_id for item in records}))
    overlay = SourceClauseOverlayV1.create(selection=capability.selection, core=core,
        planning_context=NominalPlanningContextV1.create(source_id=inputs.prepared_source.source_id,
            source_digest=inputs.prepared_source.source_digest,
            preparation_fingerprint=inputs.prepared_source.preparation_fingerprint,
            operation_fence_digest=inputs.operation_fence_binding.binding_digest,
            source_authority_evidence=inputs.source_authority_evidence,
            source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
            planning_policy_authority=inputs.planning_policy_authority),
        selected_operation_inputs=selected, raw_bundles=tuple(contexts[item].bundle for item in segments),
        role_selections=tuple(contexts[item].selection for item in segments), records=tuple(records))
    if not capability.is_current():
        raise ValueError("source clause capability changed during selection")
    return request, overlay


def build_selected_nominal_overlay(
    inputs: BootstrapV3SourceNormalizationInputs, *, selected_lanes: SourceLiteralV3LaneSet,
    capability: NominalCapabilitySelectionV1, contexts: Mapping[str, NominalQualificationContext],
) -> tuple[BootstrapSourceNormalizationAtomicWriteRequestV3, NominalNormalizationOverlayV1]:
    """Prepare, but do not publish, an opt-in selected nominal sidecar.

    The selected lane set has already authenticated its installed V2 profile.
    A separate writer enrollment and atomic grammar are still required before
    this overlay may authorize or accompany a committed graph write.
    """
    from memorii.core.semantic_ingestion.nominal_normalization_overlay import NominalNormalizationOverlayV1
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext
    from memorii.core.semantic_ingestion.nominal_role_profile import NominalCapabilitySelectionV1
    from memorii.core.semantic_ingestion.nominal_role_records import NominalRoleEvidenceRecordV1
    from memorii.core.semantic_ingestion.relational_noun_records import RelationalNounRecordV1
    from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet

    if (not isinstance(selected_lanes, SourceLiteralV3LaneSet)
            or not isinstance(capability, NominalCapabilitySelectionV1)
            or any(not isinstance(context, NominalQualificationContext) for context in contexts.values())):
        raise ValueError("nominal overlay requires selected lanes and typed source evidence")
    capability.verify_inputs(base_profile=selected_lanes.selection, asset_root=selected_lanes.asset_root)
    selection_digest = selected_lanes.selection.selection_digest
    proofs = getattr(inputs.prepared_source, "detected_proofs", ())
    expected = tuple(item.segment_id for item in inputs.proposal_payload.bootstrap_analysis_provenances)
    selected = tuple(proof.route.segment_id for proof in proofs
                     if proof.route.profile_selection_digest == selection_digest)
    if (len(expected) != len(selected) or len(set(selected)) != len(selected) or set(expected) != set(selected)
            or set(contexts) != set(expected)
            or any(context.enrollment.selection != capability for context in contexts.values())):
        raise ValueError("nominal overlay does not bind the source-detected selected profile")
    request = BootstrapV3SourceNormalizationStage.build_request(inputs)
    records = qualify_selected_nominal_stage(core=request.normalization_request_core, source=inputs.prepared_source,
                                              contexts=contexts)
    selected_inputs = _native_reduction_inputs(
        core=request.normalization_request_core, operation_fence_binding=inputs.operation_fence_binding,
        prepared_source=inputs.prepared_source, source_authority_evidence=inputs.source_authority_evidence,
        source_interval_evidence=inputs.source_interval_evidence, policy_bundle=inputs.policy_bundle,
        planning_policy_authority=inputs.planning_policy_authority, selected_nominal_contexts=contexts,
    )
    from memorii.core.semantic_ingestion.source_literal_qualification import qualifies_open_source_literal_fact

    record_keys = {(item.proposal_digest, item.fact_digest) for item in records}
    for selected_input in selected_inputs:
        member = selected_input.operation_member
        if (selected_input.planning_construction_authority is not None and isinstance(member, BootstrapProposalFactV3)
                and not qualifies_open_source_literal_fact(fact=member, proposal=selected_input.normalized_proposal,
                    lane_results=request.normalization_request_core.lane_results, source=inputs.prepared_source)
                and (selected_input.normalized_proposal.proposal_digest, member.fact_digest) not in record_keys):
            raise ValueError("selected native planning requires its exact independently qualified nominal record")
    overlay = NominalNormalizationOverlayV1.create(
        selection_digest=capability.selection_digest, core=request.normalization_request_core,
        planning_context=NominalPlanningContextV1.create(
            source_id=inputs.prepared_source.source_id, source_digest=inputs.prepared_source.source_digest,
            preparation_fingerprint=inputs.prepared_source.preparation_fingerprint,
            operation_fence_digest=inputs.operation_fence_binding.binding_digest,
            source_authority_evidence=inputs.source_authority_evidence,
            source_interval_evidence=inputs.source_interval_evidence,
            policy_bundle=inputs.policy_bundle, planning_policy_authority=inputs.planning_policy_authority,
        ),
        selected_operation_inputs=selected_inputs,
        raw_bundles=tuple(contexts[segment_id].bundle for segment_id in expected),
        nominal_records=tuple(item for item in records if isinstance(item, NominalRoleEvidenceRecordV1)),
        relational_records=tuple(item for item in records if isinstance(item, RelationalNounRecordV1)),
    )
    return request, overlay


__all__ = [
    "BootstrapV3SourceNormalizationInputs",
    "build_selected_nominal_overlay",
    "qualify_selected_nominal_stage",
    "BootstrapV3SourceNormalizationStage",
    "GraphFreeSourceNormalizationInvocation",
    "validate_reloaded_bootstrap_v3_source_normalization_result",
]

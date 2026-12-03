"""Native plan for published execution branch observations."""

from __future__ import annotations

from memorii.core.memory_evolution.action_policy import (
    action_policy_states,
    required_action_predecessor,
    verify_scoped_action_transition,
)
from memorii.core.memory_evolution.bootstrap_graph_planning import (
    build_native_planning_record,
    construction_record_codec,
    fold_native_planning_state,
)
from memorii.core.memory_evolution.graph_planning import PendingPlanningStateRecord, PlanningActionRevision
from memorii.core.memory_evolution.graph_records import CitationRecord, ProvenanceRecord
from memorii.core.semantic_ingestion.contracts import (
    ActionRevision,
    BootstrapGraphTargetMaterializationPlanV3,
    BootstrapNativeActionPlanningSeedV3,
    BootstrapNativeEvidenceProjectionV3,
    BootstrapNativePlanningUnavailableV3,
    BootstrapNativeTargetPlanningRequestV3,
    BootstrapNativeTemporalTerminalBindingV3,
    contract_digest,
)


def plan_action(
    *, request: BootstrapNativeTargetPlanningRequestV3,
) -> BootstrapGraphTargetMaterializationPlanV3 | BootstrapNativePlanningUnavailableV3:
    operation = request.operation_input
    member, authority = operation.operation_member, operation.planning_construction_authority
    if member.kind != "action_state" or authority is None:
        raise ValueError("native action planner requires an action state and retained construction")
    authorized = verify_scoped_action_transition(authority, member)
    if authorized is None:
        return _unavailable(request)
    coordinates, state = authorized
    states_by_id = {coordinates.revision_id(item): item for item in action_policy_states()}
    durable = tuple(
        record.payload for record in request.sealed_snapshot.canonical_graph.records
        if isinstance(record.payload, ActionRevision) and record.record_id in states_by_id
    )
    if any(
        isinstance(record, PendingPlanningStateRecord)
        and isinstance(record.record.payload, PlanningActionRevision)
        and record.record.record_id in states_by_id
        for record in request.current_planning_state.records
    ):
        return _unavailable(request)
    predecessors = durable
    previous = required_action_predecessor(state)
    if previous is None:
        if predecessors:
            return _unavailable(request)
    elif (
        len(predecessors) != 1
        or predecessors[0].action_revision_id != coordinates.revision_id(previous)
        or predecessors[0].temporal_decision_binding.temporal_role != "assertion"
    ):
        return _unavailable(request)
    temporal_arms = tuple(item for item in authority.temporal_constructions if item.temporal_role == "assertion")
    if len(temporal_arms) != 1 or len(authority.evidence_constructions) != 1:
        return _unavailable(request)
    temporal = temporal_arms[0]
    interval = temporal.accepted_temporal_evidence.valid_interval
    if interval is None or (
        predecessors
        and (
            predecessors[0].valid_interval is None
            or predecessors[0].valid_interval.start >= interval.start
        )
    ):
        return _unavailable(request)
    if authority.evidence_constructions[0].source_span != member.assertion.span:
        return _unavailable(request)

    body = {
        "record_kind": "action_revision",
        "action_revision_id": coordinates.revision_id(state),
        "statement_digest": member.action_state_digest,
        "operation_id": operation.operation_id,
        "valid_interval": interval,
        "temporal_evidence": temporal.accepted_temporal_evidence,
        "temporal_decision_binding": temporal.temporal_decision_binding,
        "record_version": 1,
        "codec_fingerprint": construction_record_codec(authority, "action_revision"),
    }
    action = ActionRevision.model_validate(body | {
        "record_digest": contract_digest(b"memorii.semantic-ingestion.temporal-carrier.v1", body),
    })
    group_id = request.transaction_group_id
    action_record = build_native_planning_record(operation=operation, group_id=group_id, record=action)
    evidence = authority.evidence_constructions[0]
    citation = CitationRecord.create(
        operation_id=operation.operation_id, codec_fingerprint=construction_record_codec(authority, "citation"),
        citation_id=evidence.citation_id, cited_record_id=action.action_revision_id,
    )
    provenance = ProvenanceRecord.create(
        operation_id=operation.operation_id, codec_fingerprint=construction_record_codec(authority, "provenance"),
        provenance_id=evidence.provenance_id, source_id=operation.source_id,
    )
    citation_record = build_native_planning_record(operation=operation, group_id=group_id, record=citation)
    provenance_record = build_native_planning_record(operation=operation, group_id=group_id, record=provenance)
    projection = BootstrapNativeEvidenceProjectionV3.create(
        operation_execution_id=operation.operation_execution_id, evidence_item_digest=evidence.evidence_item_digest,
        citation_record=citation_record, provenance_record=provenance_record,
    )
    terminal = BootstrapNativeTemporalTerminalBindingV3.create(
        operation_execution_id=operation.operation_execution_id, operation_id=operation.operation_id,
        temporal_role="assertion", temporal_consensus_digest=temporal.temporal_consensus_digest,
        planning_record_digest=action_record.record_digest,
    )
    seed = BootstrapNativeActionPlanningSeedV3.create(
        kind="action_state", participant_targets=(), created_entities=(), action_revision=action_record.planning_payload,
        citations=(citation_record.planning_payload,), provenances=(provenance_record.planning_payload,),
        terminal_bindings=(terminal,),
    )
    records = (action_record, citation_record, provenance_record)
    return BootstrapGraphTargetMaterializationPlanV3.create(
        request_digest=request.request_digest, transaction_group_id=group_id,
        operation_execution_id=operation.operation_execution_id, operation_id=operation.operation_id,
        proposal_digest=operation.normalized_proposal.proposal_digest, operation_kind="action_state",
        sealed_snapshot_digest=request.sealed_snapshot.snapshot_digest,
        effective_read_set_digest=request.effective_read_set.read_set_digest,
        planning_state_before_digest=request.current_planning_state.state_digest,
        target_bindings=(), operation_seed=seed, planning_records=records, terminal_bindings=(terminal,),
        evidence_projections=(projection,), identity_materialization=None,
        planning_state_after=fold_native_planning_state(
            state=request.current_planning_state, group_id=group_id, records=records, authority=authority,
        ),
    )


def _unavailable(request: BootstrapNativeTargetPlanningRequestV3) -> BootstrapNativePlanningUnavailableV3:
    operation = request.operation_input
    return BootstrapNativePlanningUnavailableV3.create(
        request_digest=request.request_digest, transaction_group_id=request.transaction_group_id,
        operation_execution_id=operation.operation_execution_id, operation_id=operation.operation_id,
        proposal_digest=operation.normalized_proposal.proposal_digest, status="unresolved",
        reason_codes=("graph_target_missing",),
        sealed_snapshot_digest=request.sealed_snapshot.snapshot_digest,
        effective_read_set_digest=request.effective_read_set.read_set_digest,
        planning_state_before_digest=request.current_planning_state.state_digest,
    )

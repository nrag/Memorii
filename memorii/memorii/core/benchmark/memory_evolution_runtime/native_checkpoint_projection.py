"""Project an authorized structural decision into the unchanged judge channels."""

from __future__ import annotations

from memorii.core.benchmark.calibration.alignment import RuntimeGraphAlignmentVerdict
from memorii.core.benchmark.memory_evolution_runtime.governed_ownership import GovernedOwnershipRead
from memorii.core.benchmark.memory_evolution_runtime.governed_ownership_projection import align_ownership_report_context
from memorii.core.benchmark.memory_evolution_runtime.models import RuntimeProjection
from memorii.core.benchmark.memory_evolution_runtime.native_checkpoint import NativeCheckpointSelection
from memorii.core.benchmark.memory_evolution_runtime.semantic_comparison import (
    ReleasedReportContext,
    SemanticComparisonResult,
    compare_checkpoint_semantics,
)
from memorii.core.benchmark.memory_evolution_runtime.utils import ordered_unique
from memorii.core.benchmark.memory_evolution_sim import LatentGraphScenario, OracleCheckpoint, SimSystemOutput
from memorii.core.memory_evolution import ProductionRetrievalDecision
from memorii.core.memory_evolution.query_analysis.lexical import resolve_query_temporal_frame
from memorii.core.memory_evolution.retrieval_contracts import SemanticFrameStatus


def project_native_structural_checkpoint(
    *,
    scenario: LatentGraphScenario,
    checkpoint: OracleCheckpoint,
    projection: RuntimeProjection,
    selection: NativeCheckpointSelection,
    source_only_ids: set[str],
) -> SimSystemOutput | None:
    """Add only explicitly released relation, rejection, and report channels."""
    if projection.retrieval_decision != selection.decision:
        return None
    items = {(alignment.item_type, alignment.runtime_item_id): alignment.oracle_item_id
             for alignment in projection.alignments if alignment.verdict == RuntimeGraphAlignmentVerdict.ALIGNED}
    relations = [items.get(("relation", edge_id)) for edge_id in selection.selected_relation_ids]
    entities = [items.get(("entity", entity_id)) for entity_id in selection.rejected_entity_ids]
    if any(item is None for item in (*relations, *entities)):
        return None

    output = projection.output
    context_claims, context_relations, context_citations = (
        output.context_claim_ids, output.context_relation_ids, output.context_citation_event_ids,
    )
    released_reports = None
    if selection.reports:
        if any(report.source_id not in source_only_ids for report in selection.reports):
            return None
        winners = [
            claim for claim in scenario.claims
            if claim.claim_id in {*output.selected_claim_ids, *output.context_claim_ids}
            and claim.predicate.predicate_id == "owner" and claim.subject.entity_type == "project"
        ]
        if len(winners) != 1:
            return None
        reports = align_ownership_report_context(
            scenario, winners[0], selection.reports, projection.source_id_to_event_id, checkpoint.timestamp,
        )
        if reports is None:
            return None
        released_reports = ReleasedReportContext(tuple(reports[0]), tuple(reports[1]))
        context_claims = ordered_unique([*context_claims, *reports[0]])
        context_relations = ordered_unique([*context_relations, *reports[1]])
        context_citations = ordered_unique([*context_citations, *reports[2]])

    projection.semantic_comparison = compare_checkpoint_semantics(
        scenario=scenario, checkpoint=checkpoint, graph_items=projection.graph_items,
        decision=selection.decision, source_id_to_event_id=projection.source_id_to_event_id,
        selected_relation_ids=selection.selected_relation_ids, released_reports=released_reports,
    )
    selected_relations = [item for item in relations if item is not None]
    return SimSystemOutput.model_validate({
        **output.model_dump(),
        "operation": selection.operation,
        "answer": selection.answer,
        "next_action": selection.next_action,
        "selected_relation_ids": selected_relations,
        "supporting_relation_ids": selected_relations,
        "rejected_entity_ids": ordered_unique([*output.rejected_entity_ids, *(item for item in entities if item is not None)]),
        "context_claim_ids": context_claims,
        "context_relation_ids": context_relations,
        "context_citation_event_ids": context_citations,
    })


def compare_native_ownership_checkpoint(
    *,
    scenario: LatentGraphScenario,
    checkpoint: OracleCheckpoint,
    projection: RuntimeProjection,
    read: GovernedOwnershipRead,
    output: SimSystemOutput,
) -> SemanticComparisonResult:
    """Compare protected ranking evidence against the independently normalized graph."""
    selected = read.response.selected
    assert selected is not None
    temporal_frame = resolve_query_temporal_frame(
        checkpoint.query_or_task, reference_time=checkpoint.timestamp, language=checkpoint.query_language,
    ).frame
    decision = ProductionRetrievalDecision(
        query=checkpoint.query_or_task, semantic_frame_status=SemanticFrameStatus.MATCHED,
        temporal_frame=temporal_frame.model_copy(update={"evaluation_time": read.request.reference_time}),
        selected_record_ids=[selected.claim_id], supporting_record_ids=[selected.claim_id],
        rejected_record_ids=[candidate.claim_id for candidate in read.excluded],
    )
    return compare_checkpoint_semantics(
        scenario=scenario, checkpoint=checkpoint, graph_items=projection.graph_items,
        decision=decision, source_id_to_event_id=projection.source_id_to_event_id,
        selected_relation_ids=(),
        released_reports=ReleasedReportContext(tuple(output.context_claim_ids), tuple(output.context_relation_ids)),
    )

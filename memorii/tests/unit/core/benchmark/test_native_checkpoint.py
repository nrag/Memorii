from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256

import pytest
from memorii.core.benchmark.calibration.policy import DEFAULT_LIVE_CERTIFICATION_POLICY
from memorii.core.benchmark.memory_evolution_runtime.checkpoint_projection import project_runtime_checkpoint
from memorii.core.benchmark.memory_evolution_runtime.graph_items import graph_items_from_snapshot
from memorii.core.benchmark.memory_evolution_runtime.native_checkpoint import (
    select_native_execution_checkpoint,
    select_native_identity_checkpoint,
)
from memorii.core.benchmark.memory_evolution_runtime.native_checkpoint_projection import (
    project_native_structural_checkpoint,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeCheckpointReadRequest,
    runtime_read_request,
)
from memorii.core.benchmark.memory_evolution_sim.generation import generate_memory_evolution_sim_scenarios
from memorii.core.benchmark.memory_evolution_sim.judges import judge_sim_checkpoint
from memorii.core.benchmark.memory_evolution_sim.schemas import JudgeVerdict
from memorii.core.memory_evolution.execution import ContinuationDecision, ContinuationResolutionStatus
from memorii.core.memory_evolution.governed_execution import ScopedExecutionContinuation
from memorii.core.memory_evolution.graph_observation_records import (
    ObservedActionRevision,
    ObservedActionRoleBinding,
    ObservedCitationRecord,
    ObservedEntityReference,
)
from memorii.core.memory_evolution.models import (
    MemoryGraphEdge,
    MemoryGraphEdgeType,
    MemoryGraphNode,
    MemoryGraphNodeType,
    MemoryGraphSnapshot,
    RecordLifecycleState,
)
from memorii.core.provider.directory_read import (
    DirectoryReportEvidence,
    OwnershipClaimEvidenceV1,
    RankedOwnershipEvidenceResponseV1,
)
from memorii.core.semantic_ingestion.contracts import SourceSpanReference

_NOW = datetime(2030, 3, 1, tzinfo=UTC)


def _request(question: str, *, task: str | None = None) -> RuntimeCheckpointReadRequest:
    return RuntimeCheckpointReadRequest(
        query_or_task=question, reference_time=_NOW, query_language="en",
        task_id=task, session_id=None, user_id=None,
    )


def _node(
    identity: str, kind: MemoryGraphNodeType, label: str, *, sources: tuple[str, ...] = (), **properties: str,
) -> MemoryGraphNode:
    return MemoryGraphNode(
        node_id=identity, canonical_id=identity, node_type=kind, label=label,
        source_record_ids=list(sources), payload_ref=identity, lifecycle_state=RecordLifecycleState.ACTIVE,
        confidence=0, properties={"scope_key": "global", **properties},
    )


def _edge(kind: MemoryGraphEdgeType, origin: str, target: str, *sources: str) -> MemoryGraphEdge:
    return MemoryGraphEdge(
        edge_id=f"{kind}:{origin}:{target}", edge_type=kind, source_node_id=origin, target_node_id=target,
        source_record_ids=list(sources), lifecycle_state=RecordLifecycleState.ACTIVE, confidence=0,
    )


@pytest.fixture
def released():
    snapshot = MemoryGraphSnapshot(
        snapshot_id="cohort",
        nodes=[
            _node("project", MemoryGraphNodeType.ENTITY, "Atlas Billing Migration", entity_type="project"),
            _node("service", MemoryGraphNodeType.ENTITY, "Atlas Platform Service", entity_type="service"),
            _node("bob", MemoryGraphNodeType.ENTITY, "Bob", entity_type="person"),
            _node("iris", MemoryGraphNodeType.ENTITY, "Iris", entity_type="person"),
            _node("atlas", MemoryGraphNodeType.REFERENCE_ENTITY, "Atlas"),
            _node("project_kind", MemoryGraphNodeType.LITERAL, "project"),
            _node("service_kind", MemoryGraphNodeType.LITERAL, "service"),
            _node("project_owner", MemoryGraphNodeType.CLAIM, "owner", sources=("dir",), predicate_id="owner"),
            _node("service_owner", MemoryGraphNodeType.CLAIM, "owner", sources=("svc",), predicate_id="owner"),
            _node("project_definition", MemoryGraphNodeType.CLAIM, "type", sources=("intro",), predicate_id="entity_type"),
            _node("service_definition", MemoryGraphNodeType.CLAIM, "type", sources=("svc",), predicate_id="entity_type"),
            _node("dir", MemoryGraphNodeType.SOURCE_OBSERVATION, "directory", sources=("dir",)),
            _node("svc", MemoryGraphNodeType.SOURCE_OBSERVATION, "service", sources=("svc",)),
            _node("intro", MemoryGraphNodeType.SOURCE_OBSERVATION, "intro", sources=("intro",)),
        ],
        edges=[
            _edge(MemoryGraphEdgeType.HAS_SUBJECT, "project_owner", "project"),
            _edge(MemoryGraphEdgeType.HAS_OBJECT, "project_owner", "bob"),
            _edge(MemoryGraphEdgeType.HAS_SUBJECT, "service_owner", "service"),
            _edge(MemoryGraphEdgeType.HAS_OBJECT, "service_owner", "iris"),
            _edge(MemoryGraphEdgeType.HAS_SUBJECT, "project_definition", "project"),
            _edge(MemoryGraphEdgeType.HAS_LITERAL_OBJECT, "project_definition", "project_kind"),
            _edge(MemoryGraphEdgeType.HAS_SUBJECT, "service_definition", "service"),
            _edge(MemoryGraphEdgeType.HAS_LITERAL_OBJECT, "service_definition", "service_kind"),
            _edge(MemoryGraphEdgeType.OBSERVED_IN, "project_owner", "dir", "dir"),
            _edge(MemoryGraphEdgeType.OBSERVED_IN, "service_owner", "svc", "svc"),
            _edge(MemoryGraphEdgeType.OBSERVED_IN, "project_definition", "intro", "intro"),
            _edge(MemoryGraphEdgeType.OBSERVED_IN, "service_definition", "svc", "svc"),
            _edge(MemoryGraphEdgeType.ALIAS_OF, "project", "atlas", "intro"),
            _edge(MemoryGraphEdgeType.SPLIT_FROM, "service", "project", "svc"),
        ],
    )
    quote = "org_directory result: Atlas Billing Migration owner = Bob."
    selected = OwnershipClaimEvidenceV1(
        claim_id="project_owner", source_id="dir", content_digest=sha256(quote.encode()).hexdigest(),
        observed_at=_NOW, owner="Bob", owner_start=54, owner_end=57,
        quote=quote, quote_start=0, quote_end=len(quote),
    )
    return snapshot, RankedOwnershipEvidenceResponseV1(status="selected", selected=selected)


@pytest.mark.parametrize(
    ("question", "operation", "selected", "answer", "relation"),
    [
        ("Reconstruct the Atlas project and service ownership graph.", "graph_reconstruction",
         ["project_definition", "service_definition", "project_owner", "service_owner"], None, ()),
        ("Build the ownership graph for the Atlas project and the Atlas service.", "graph_reconstruction",
         ["project_definition", "service_definition", "project_owner", "service_owner"], None, ()),
        ("Resolve Atlas migration ownership after alias confirmation.", "graph_reconstruction",
         ["project_definition", "project_owner"], None, ()),
        ("After confirming the alias, reconstruct the Atlas migration owner.", "graph_reconstruction",
         ["project_definition", "project_owner"], None, ()),
        ("Who owns the Atlas billing migration, not the service?", "answer",
         ["project_owner"], "Bob", ("split_from:service:project",)),
        ("Identify the current owner of the Atlas project rather than the Atlas service.", "answer",
         ["project_owner"], "Bob", ("split_from:service:project",)),
        ("What does Iris own?", "answer",
         ["service_owner"], "Atlas Platform Service", ("split_from:service:project",)),
        ("Which Atlas entity is owned by Iris?", "answer",
         ["service_owner"], "Atlas Platform Service", ("split_from:service:project",)),
    ],
)
def test_native_identity_read_selects_actual_graph_ids_and_provenance(
    released, question, operation, selected, answer, relation,
) -> None:
    snapshot, rank = released
    result = select_native_identity_checkpoint(_request(question), snapshot, ranked_project=rank)
    assert result is not None
    assert result.operation == operation
    assert result.decision.selected_record_ids == result.decision.supporting_record_ids == selected
    assert result.answer == answer
    assert result.selected_relation_ids == relation
    if "project_owner" in selected:
        citation, = result.decision.evidence
        assert rank.selected is not None
        assert (citation.source_id, citation.quote) == (rank.selected.source_id, rank.selected.quote)


def test_native_identity_read_rejects_unverified_or_wrong_direction_evidence(released) -> None:
    snapshot, rank = released
    reconstruction = _request("Reconstruct the Atlas project and service ownership graph.")
    assert select_native_identity_checkpoint(reconstruction, snapshot) is None
    assert rank.selected is not None
    substituted = rank.model_copy(update={"selected": rank.selected.model_copy(update={"source_id": "intro"})})
    assert select_native_identity_checkpoint(reconstruction, snapshot, ranked_project=substituted) is None
    reversed_split = snapshot.model_copy(update={
        "edges": [
            edge.model_copy(update={"source_node_id": "project", "target_node_id": "service"})
            if edge.edge_type == MemoryGraphEdgeType.SPLIT_FROM else edge for edge in snapshot.edges
        ],
    })
    assert select_native_identity_checkpoint(_request("What does Iris own?"), reversed_split, ranked_project=rank) is None
    no_alias = snapshot.model_copy(update={
        "edges": [edge for edge in snapshot.edges if edge.edge_type != MemoryGraphEdgeType.ALIAS_OF],
    })
    assert select_native_identity_checkpoint(
        _request("Resolve Atlas migration ownership after alias confirmation."), no_alias, ranked_project=rank,
    ) is None
    assert select_native_identity_checkpoint(replace(reconstruction, task_id="other"), snapshot, ranked_project=rank) is None


@pytest.mark.parametrize("question", (
    "Who owns the Atlas billing migration now?",
    "Who is the current owner of the Atlas billing migration?",
))
def test_native_disambiguation_rejects_the_separately_evidenced_service(released, question) -> None:
    snapshot, rank = released
    request = _request(question)
    result = select_native_identity_checkpoint(request, snapshot, ranked_project=rank)
    assert result is not None
    assert result.answer == "Bob"
    assert result.decision.selected_record_ids == ["project_owner"]
    assert result.rejected_entity_ids == ("service",)
    assert result.decision.rejected_record_ids == ["service_owner"]
    assert result.decision.context_record_ids == []
    without_service_citation = snapshot.model_copy(update={
        "edges": [edge for edge in snapshot.edges
                  if not (edge.edge_type == MemoryGraphEdgeType.OBSERVED_IN and edge.source_node_id == "service_owner")],
    })
    assert select_native_identity_checkpoint(request, without_service_citation, ranked_project=rank) is None


def test_authored_split_aligns_both_typed_endpoints_when_the_service_source_mentions_the_project(released) -> None:
    policy = DEFAULT_LIVE_CERTIFICATION_POLICY
    fixtures = []
    worlds = generate_memory_evolution_sim_scenarios(
        seed=19, profile=policy.profile, scenario_count=policy.scenarios_per_replicate,
        min_events=policy.minimum_events, max_events=policy.maximum_events, noise_rate=policy.noise_rate,
        on_directory_fixture=fixtures.append,
    )
    scenario, fixture = next((world, fixture) for world, fixture in zip(worlds, fixtures, strict=True) if world.family == "entity_split")
    directory = scenario.observations[fixture.invocation().source.observation_index]
    service, = (scenario.observations[entry.observation_index] for entry in fixture.sources if entry.subject_kind == "service")
    introduction, = (item for item in scenario.observations if item.text == "Atlas is an alias for the Atlas Billing Migration project.")
    report, = (item for item in scenario.observations if item.modality == "third_party_claim")
    scope_sources = {"dir": directory.event_id, "svc": service.event_id, "intro": introduction.event_id, "report": report.event_id}
    snapshot, _ = released
    nodes = {node.node_id: node for node in snapshot.nodes}
    project = nodes["project"]
    nodes["project"] = project.model_copy(update={
        "source_record_ids": ["dir", "intro", "svc"], "properties": {**project.properties, "aliases": "atlas"},
    })
    nodes["service"] = nodes["service"].model_copy(update={"source_record_ids": ["svc"]})
    owner_start = directory.text.index("Rina")
    nodes["bob"] = nodes["bob"].model_copy(update={"label": "Rina", "source_record_ids": ["dir"]})
    nodes["iris"] = nodes["iris"].model_copy(update={"source_record_ids": ["svc"]})
    snapshot = snapshot.model_copy(update={"nodes": list(nodes.values())})
    report_owner = report.text.index("Iris")
    ranked = RankedOwnershipEvidenceResponseV1(
        status="selected",
        selected=OwnershipClaimEvidenceV1(
            claim_id="project_owner", source_id="dir", content_digest=sha256(directory.text.encode()).hexdigest(),
            observed_at=directory.timestamp, owner="Rina", owner_start=owner_start, owner_end=owner_start + 4,
            quote=directory.text, quote_start=0, quote_end=len(directory.text),
        ),
        reports=(DirectoryReportEvidence(
            source_id="report", content_digest=sha256(report.text.encode()).hexdigest(), observed_at=report.timestamp,
            quote=report.text, owner_start=report_owner, owner_end=report_owner + 4,
            proposition_start=report_owner, proposition_end=report.text.index(", but"),
        ),),
    )
    normalized = graph_items_from_snapshot(scenario_id=scenario.scenario_id, snapshot=snapshot, source_id_to_event_id=scope_sources)
    assert not normalized.validation_errors
    for checkpoint in scenario.checkpoints:
        selection = select_native_identity_checkpoint(runtime_read_request(checkpoint), snapshot, ranked_project=ranked)
        assert selection is not None
        projection = project_runtime_checkpoint(
            scenario=scenario, checkpoint=checkpoint, graph_snapshot=snapshot, graph_items=normalized.items,
            source_id_to_event_id=scope_sources, retrieval_decision=selection.decision,
        )
        output = project_native_structural_checkpoint(
            scenario=scenario, checkpoint=checkpoint, projection=projection, selection=selection, source_only_ids={"report"},
        )
        assert output is not None
        assert output.selected_relation_ids == checkpoint.expected_relation_ids
        assert output.supporting_citation_event_ids == checkpoint.expected_citation_event_ids
        assert report.event_id in output.context_citation_event_ids
        judged = judge_sim_checkpoint(scenario=scenario, checkpoint=checkpoint, output=output)
        assert judged.verdict is JudgeVerdict.PASS, judged.model_dump()


def test_native_execution_read_preserves_single_authorized_action_and_target() -> None:
    # The protected continuation owner validates the temporal and citation
    # envelopes. Only their selected fields participate in this adapter.
    target = ObservedEntityReference(entity_revision_id="target", logical_entity_id="target", reference_path="object")
    action = ObservedActionRevision.model_construct(
        action_revision_id="progress", execution_branch_id="opaque-branch", action_state="in_progress",
        role_bindings=(ObservedActionRoleBinding(role_id="target", endpoint_kind="object", entities=(target,)),),
        source_ids=("observation",),
    )
    citation = ObservedCitationRecord.model_construct(
        cited_record_kind="action_revision", cited_record_id="progress", source_id="observation",
        source_span=SourceSpanReference.model_construct(source_id="observation"),
    )
    continuation = ScopedExecutionContinuation(
        decision=ContinuationDecision(
            status=ContinuationResolutionStatus.RESOLVED, branch_id="opaque-branch", action_event_id="progress",
            scope_key="task", rationale="active branch",
        ),
        selected_action=action,
        selected_citations=(citation,),
        supporting_action_revision_ids=("progress",),
    )
    snapshot = MemoryGraphSnapshot(
        snapshot_id="task-cohort", nodes=[
            _node("target", MemoryGraphNodeType.ENTITY, "Atlas Cleanup Branch B", scope_key="task"),
            _node("progress", MemoryGraphNodeType.ACTION, "in_progress", sources=("observation",),
                  scope_key="task", execution_status="in_progress"),
            _node("observation", MemoryGraphNodeType.SOURCE_OBSERVATION, "retained", sources=("observation",)),
        ], edges=[
            _edge(MemoryGraphEdgeType.HAS_OBJECT, "progress", "target"),
            _edge(MemoryGraphEdgeType.OBSERVED_IN, "progress", "observation", "observation"),
        ],
    )
    request = _request("Resume the active branch of the Atlas owner cleanup.")
    result = select_native_execution_checkpoint(request, snapshot, continuation=continuation)
    assert result is not None
    assert result.continuation is continuation
    assert result.decision.selected_record_ids == ["progress"]
    assert result.next_action == "Continue Atlas Cleanup Branch B"
    assert select_native_execution_checkpoint(
        replace(request, task_id="other-task"), snapshot, continuation=continuation,
    ) is None
    assert select_native_execution_checkpoint(
        request, snapshot, continuation=replace(continuation, selected_citations=()),
    ) is None

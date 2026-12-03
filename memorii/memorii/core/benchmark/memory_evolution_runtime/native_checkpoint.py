"""Select checkpoint records from native protected read results."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from typing import Literal, TypeVar

from memorii.core.benchmark.memory_evolution_runtime.runtime_session import RuntimeCheckpointReadRequest
from memorii.core.memory_evolution.execution import ContinuationResolutionStatus
from memorii.core.memory_evolution.governed_execution import ScopedExecutionContinuation
from memorii.core.memory_evolution.models import (
    MemoryGraphEdge,
    MemoryGraphEdgeType,
    MemoryGraphNode,
    MemoryGraphNodeType,
    MemoryGraphSnapshot,
    MemoryScope,
    RecordLifecycleState,
)
from memorii.core.memory_evolution.query_text import contains_query_phrase, normalize_query_text
from memorii.core.memory_evolution.retrieval_contracts import (
    ProductionRetrievalDecision,
    RetrievalEvidence,
    ScopedExecutionView,
    SemanticFrameStatus,
)
from memorii.core.memory_evolution.temporal_contracts import QueryTemporalFrame, QueryTemporalKind
from memorii.core.provider.directory_read import (
    DirectoryReportEvidence,
    OwnershipClaimEvidenceV1,
    RankedOwnershipEvidenceResponseV1,
)

_Item = TypeVar("_Item")


@dataclass(frozen=True)
class NativeCheckpointSelection:
    """Decision IDs and additional disclosure from authorized native readers."""

    decision: ProductionRetrievalDecision
    operation: Literal["answer", "graph_reconstruction", "next_action"]
    selected_relation_ids: tuple[str, ...] = ()
    rejected_entity_ids: tuple[str, ...] = ()
    reports: tuple[DirectoryReportEvidence, ...] = ()
    continuation: ScopedExecutionContinuation | None = None
    answer: str | None = None
    next_action: str | None = None


def select_native_identity_checkpoint(
    request: RuntimeCheckpointReadRequest,
    snapshot: MemoryGraphSnapshot,
    *,
    ranked_project: RankedOwnershipEvidenceResponseV1 | None = None,
) -> NativeCheckpointSelection | None:
    """Resolve a visible ownership and identity question over a released graph."""
    if not _supported(request, snapshot):
        return None
    question = _question(request.query_or_task)
    graph = _ReleasedGraph(snapshot, request)
    project = _ranked_project(graph, ranked_project)
    reverse = re.fullmatch(r"what does (?P<person>.+) own", question)
    reverse = reverse or re.fullmatch(r"which (?P<label>.+) entity is owned by (?P<person>.+)", question)
    if reverse is not None:
        return _reverse_split_read(graph, reverse, project)
    if project is None:
        return None

    reconstruction = re.fullmatch(r"reconstruct the (?P<label>.+) project and service ownership graph", question)
    reconstruction = reconstruction or re.fullmatch(
        r"build the ownership graph for the (?P<label>.+) project and the (?P<service>.+) service", question,
    )
    if reconstruction is not None:
        label = reconstruction["label"]
        service_label = reconstruction.groupdict().get("service") or label
        if not _named(project.subject, label):
            return None
        service = _one([entity for entity in graph.entities("service") if _named(entity, service_label)])
        return _reconstruction(graph, project, service) if service is not None else None

    alias_request = re.fullmatch(r"resolve (?P<label>.+) ownership after alias confirmation", question)
    alias_request = alias_request or re.fullmatch(r"after confirming the alias reconstruct the (?P<label>.+) owner", question)
    if alias_request is not None:
        return _alias_read(graph, project, alias_request["label"])

    split_request = re.fullmatch(r"who owns the (?P<label>.+) not the service", question)
    split_request = split_request or re.fullmatch(
        r"identify the current owner of the (?P<label>.+) project rather than the .+ service", question,
    )
    if split_request is not None and _named(project.subject, split_request["label"]):
        return _project_split_read(graph, project)
    current = re.fullmatch(r"who owns the (?P<label>.+) now", question)
    current = current or re.fullmatch(r"who is the current owner of the (?P<label>.+)", question)
    if current is not None:
        return _disambiguation_read(graph, project, current["label"])
    return None


def select_native_execution_checkpoint(
    request: RuntimeCheckpointReadRequest,
    snapshot: MemoryGraphSnapshot,
    *,
    continuation: ScopedExecutionContinuation,
    ranked_project: RankedOwnershipEvidenceResponseV1 | None = None,
) -> NativeCheckpointSelection | None:
    """Transport the protected continuation decision and exact selected IDs."""
    question = _question(request.query_or_task)
    if (
        not _supported(request, snapshot) or not re.match(r"(continue|resume)\s", question)
        or not contains_query_phrase(question, "cleanup")
    ):
        return None
    decision = continuation.decision
    action = continuation.selected_action
    requested_scope = MemoryScope(
        task_id=request.task_id, session_id=request.session_id, user_id=request.user_id,
    )
    if (
        decision.status != ContinuationResolutionStatus.RESOLVED
        or action is None or not decision.branch_id or decision.branch_id != action.execution_branch_id
        or decision.action_event_id != action.action_revision_id
        or not decision.scope_key
        or (not requested_scope.is_global and decision.scope_key != requested_scope.scope_key)
    ):
        return None
    graph = _ReleasedGraph(snapshot, request)
    action_row = graph.nodes.get(action.action_revision_id)
    if (
        action_row is None or action_row.node_type != MemoryGraphNodeType.ACTION
        or action_row.lifecycle_state != RecordLifecycleState.ACTIVE
        or action_row.properties.get("scope_key") != decision.scope_key
        or action_row.properties.get("execution_status") != action.action_state
        or not graph.has_provenance(action_row)
        or set(action.source_ids) != set(action_row.source_record_ids)
        or not continuation.selected_citations
        or {citation.source_id for citation in continuation.selected_citations} != set(action.source_ids)
        or any(
            citation.cited_record_kind != "action_revision"
            or citation.cited_record_id != action_row.node_id
            or citation.source_span.source_id != citation.source_id
            for citation in continuation.selected_citations
        )
    ):
        return None
    target = _one(graph.targets(action_row, MemoryGraphEdgeType.HAS_OBJECT))
    if (
        target is None or target.node_type != MemoryGraphNodeType.ENTITY
        or target.properties.get("scope_key") != decision.scope_key
    ):
        return None
    if action.role_bindings:
        authorized_targets = {
            entity.entity_revision_id: entity.logical_entity_id for binding in action.role_bindings
            if binding.endpoint_kind == "object" for entity in binding.entities
        }
        if authorized_targets.get(target.node_id) != target.canonical_id:
            return None
    elif (
        target.node_id != action.execution_branch_id or target.canonical_id != action.execution_branch_id
        or target.properties.get("entity_type") != "task" or not target.label
        or target.properties.get("native_reference") != "execution_branch_id"
        or action_row.properties.get("execution_branch_id") != action.execution_branch_id
        or action_row.properties.get("execution_branch_label") != target.label
        or graph.edges[(action_row.node_id, MemoryGraphEdgeType.HAS_OBJECT)][0].properties.get("native_reference")
        != "execution_branch_id"
    ):
        return None
    retrieval = graph.decision(selected=(action_row,), temporal_kind=QueryTemporalKind.EXECUTION)
    work_state = continuation.work_state
    if work_state is not None:
        readable = {event_id for state in work_state.states for event_id in state.evidence_event_ids}
        suppressed = {
            state.last_event_id for state in work_state.states if state.branch_id in work_state.suppressed_branch_ids
        }
        if (
            any(state.scope_key != decision.scope_key for state in work_state.states)
            or decision.branch_id not in work_state.active_branch_ids
            or action.action_revision_id not in readable
            or not readable.issubset(graph.nodes)
            or not suppressed.issubset(readable) or action.action_revision_id in suppressed
        ):
            return None
        retrieval = ProductionRetrievalDecision.model_validate({
            **retrieval.model_dump(),
            "rejected_record_ids": sorted(suppressed),
            "execution_state": ScopedExecutionView(
                work_state=work_state, continuation=decision, readable_action_event_ids=sorted(readable),
            ),
        })
    project = _ranked_project(graph, ranked_project)
    next_action = f"Continue {project.authorization.owner} owner cleanup" if project else f"Continue {target.label}"
    return NativeCheckpointSelection(
        decision=retrieval, operation="next_action", continuation=continuation, next_action=next_action,
    )


@dataclass(frozen=True)
class _ProjectSelection:
    claim: MemoryGraphNode
    subject: MemoryGraphNode
    authorization: OwnershipClaimEvidenceV1
    reports: tuple[DirectoryReportEvidence, ...]


class _ReleasedGraph:
    def __init__(self, snapshot: MemoryGraphSnapshot, request: RuntimeCheckpointReadRequest) -> None:
        self.request = request
        self.nodes = {node.node_id: node for node in snapshot.nodes}
        self.edges: dict[tuple[str, MemoryGraphEdgeType], list[MemoryGraphEdge]] = defaultdict(list)
        for edge in snapshot.edges:
            if edge.lifecycle_state == RecordLifecycleState.ACTIVE:
                self.edges[(edge.source_node_id, edge.edge_type)].append(edge)
        self._scope_key = MemoryScope(
            task_id=request.task_id, session_id=request.session_id, user_id=request.user_id,
        ).scope_key

    def targets(self, source: MemoryGraphNode, edge_type: MemoryGraphEdgeType) -> list[MemoryGraphNode]:
        return [
            self.nodes[edge.target_node_id] for edge in self.edges[(source.node_id, edge_type)]
            if edge.target_node_id in self.nodes
        ]

    def in_scope(self, node: MemoryGraphNode) -> bool:
        return node.lifecycle_state == RecordLifecycleState.ACTIVE and node.properties.get("scope_key") == self._scope_key

    def has_provenance(self, node: MemoryGraphNode) -> bool:
        sources = self.targets(node, MemoryGraphEdgeType.OBSERVED_IN)
        return bool(node.source_record_ids) and {
            source.canonical_id for source in sources if source.node_type == MemoryGraphNodeType.SOURCE_OBSERVATION
        } == set(node.source_record_ids)

    def entities(self, entity_type: str) -> list[MemoryGraphNode]:
        return [
            node for node in self.nodes.values()
            if node.node_type == MemoryGraphNodeType.ENTITY and self.in_scope(node)
            and node.properties.get("entity_type") == entity_type
        ]

    def claims(self, predicate: str, subject: MemoryGraphNode | None = None) -> list[MemoryGraphNode]:
        return [
            node for node in self.nodes.values()
            if node.node_type == MemoryGraphNodeType.CLAIM and self.in_scope(node)
            and node.properties.get("predicate_id") == predicate and self.has_provenance(node)
            and (subject is None or self.targets(node, MemoryGraphEdgeType.HAS_SUBJECT) == [subject])
        ]

    def definition(self, subject: MemoryGraphNode) -> MemoryGraphNode | None:
        return _one([
            claim for claim in self.claims("entity_type", subject)
            if [target.label for target in self.targets(claim, MemoryGraphEdgeType.HAS_LITERAL_OBJECT)]
            == [subject.properties.get("entity_type")]
        ])

    def splits(
        self, *, service: MemoryGraphNode | None = None, project: MemoryGraphNode | None = None,
    ) -> list[MemoryGraphEdge]:
        projects = {node.node_id for node in self.entities("project")}
        services = {node.node_id for node in self.entities("service")}
        return [
            edge for (source, edge_type), values in self.edges.items()
            if edge_type == MemoryGraphEdgeType.SPLIT_FROM and source in services
            and (service is None or source == service.node_id)
            for edge in values
            if edge.directed and edge.source_record_ids and edge.target_node_id in projects
            and (project is None or edge.target_node_id == project.node_id)
        ]

    def decision(
        self, *, selected: tuple[MemoryGraphNode, ...], context: tuple[MemoryGraphNode, ...] = (),
        rejected: tuple[MemoryGraphNode, ...] = (),
        owner: OwnershipClaimEvidenceV1 | None = None, temporal_kind: QueryTemporalKind = QueryTemporalKind.CURRENT,
    ) -> ProductionRetrievalDecision:
        ids = [node.node_id for node in selected]
        evidence = [RetrievalEvidence(claim_id=owner.claim_id, source_id=owner.source_id, quote=owner.quote)] if owner else []
        return ProductionRetrievalDecision(
            query=self.request.query_or_task, semantic_frame_status=SemanticFrameStatus.MATCHED,
            temporal_frame=QueryTemporalFrame(temporal_kind=temporal_kind, evaluation_time=self.request.reference_time),
            selected_record_ids=ids, supporting_record_ids=ids, context_record_ids=[item.node_id for item in context],
            rejected_record_ids=[item.node_id for item in rejected],
            evidence=evidence, decision_source="protected_native_checkpoint",
        )


def _ranked_project(
    graph: _ReleasedGraph, ranked: RankedOwnershipEvidenceResponseV1 | None,
) -> _ProjectSelection | None:
    if ranked is None or ranked.status != "selected" or ranked.selected is None:
        return None
    released = ranked.selected
    if (
        released.observed_at > graph.request.reference_time
        or released.quote_start != 0 or released.quote_end != len(released.quote)
        or not 0 <= released.owner_start < released.owner_end <= len(released.quote)
        or released.quote[released.owner_start:released.owner_end] != released.owner
        or sha256(released.quote.encode("utf-8")).hexdigest() != released.content_digest
    ):
        return None
    claim = _one([row for row in graph.claims("owner") if row.node_id == released.claim_id])
    if claim is None or claim.source_record_ids != [released.source_id]:
        return None
    subject = _one(graph.targets(claim, MemoryGraphEdgeType.HAS_SUBJECT))
    owner = _one(graph.targets(claim, MemoryGraphEdgeType.HAS_OBJECT))
    if (
        subject is None or subject not in graph.entities("project") or owner is None
        or normalize_query_text(owner.label) != normalize_query_text(released.owner)
    ):
        return None
    return _ProjectSelection(claim, subject, released, ranked.reports)


def _reconstruction(
    graph: _ReleasedGraph, project: _ProjectSelection, service: MemoryGraphNode,
) -> NativeCheckpointSelection | None:
    service_owner = _one(graph.claims("owner", service))
    project_definition = graph.definition(project.subject)
    service_definition = graph.definition(service)
    if service_owner is None or project_definition is None or service_definition is None:
        return None
    return NativeCheckpointSelection(
        decision=graph.decision(
            selected=(project_definition, service_definition, project.claim, service_owner),
            owner=project.authorization,
        ),
        operation="graph_reconstruction", reports=project.reports,
    )


def _alias_read(
    graph: _ReleasedGraph, project: _ProjectSelection, label: str,
) -> NativeCheckpointSelection | None:
    alias = _one([
        edge for edge in graph.edges[(project.subject.node_id, MemoryGraphEdgeType.ALIAS_OF)]
        if edge.source_record_ids and (target := graph.nodes.get(edge.target_node_id)) is not None
        and contains_query_phrase(label, target.label)
    ])
    definition = graph.definition(project.subject)
    if alias is None or definition is None or not _named(project.subject, label):
        return None
    return NativeCheckpointSelection(
        decision=graph.decision(selected=(definition, project.claim), owner=project.authorization),
        operation="graph_reconstruction", reports=project.reports,
    )


def _project_split_read(graph: _ReleasedGraph, project: _ProjectSelection) -> NativeCheckpointSelection | None:
    split = _one(graph.splits(project=project.subject))
    if split is None:
        return None
    service = graph.nodes[split.source_node_id]
    service_owner = _one(graph.claims("owner", service))
    if service_owner is None:
        return None
    return NativeCheckpointSelection(
        decision=graph.decision(selected=(project.claim,), context=(service_owner,), owner=project.authorization),
        operation="answer", selected_relation_ids=(split.edge_id,),
        reports=project.reports, answer=project.authorization.owner,
    )


def _disambiguation_read(
    graph: _ReleasedGraph, project: _ProjectSelection, label: str,
) -> NativeCheckpointSelection | None:
    if not _named(project.subject, label):
        return None
    aliases = [
        target.label for edge in graph.edges[(project.subject.node_id, MemoryGraphEdgeType.ALIAS_OF)]
        if edge.source_record_ids and (target := graph.nodes.get(edge.target_node_id)) is not None
        and target.node_type == MemoryGraphNodeType.REFERENCE_ENTITY and contains_query_phrase(label, target.label)
    ]
    service = _one([
        candidate for candidate in graph.entities("service")
        if any(contains_query_phrase(_question(candidate.label), alias) for alias in aliases)
    ])
    if service is None:
        return None
    service_owner = _one(graph.claims("owner", service))
    if service_owner is None:
        return None
    return NativeCheckpointSelection(
        decision=graph.decision(selected=(project.claim,), rejected=(service_owner,), owner=project.authorization),
        operation="answer", rejected_entity_ids=(service.node_id,),
        reports=project.reports, answer=project.authorization.owner,
    )


def _reverse_split_read(
    graph: _ReleasedGraph, match: re.Match[str], project: _ProjectSelection | None,
) -> NativeCheckpointSelection | None:
    label = match.groupdict().get("label")
    matches: list[tuple[MemoryGraphNode, MemoryGraphNode, MemoryGraphEdge]] = []
    matching_owner = [
        claim for claim in graph.claims("owner")
        if [normalize_query_text(node.label) for node in graph.targets(claim, MemoryGraphEdgeType.HAS_OBJECT)]
        == [match["person"]]
    ]
    for claim in matching_owner:
        service = _one(graph.targets(claim, MemoryGraphEdgeType.HAS_SUBJECT))
        if service is None or service not in graph.entities("service") or (label is not None and not _named(service, label)):
            continue
        split = _one(graph.splits(service=service))
        if split is not None:
            matches.append((claim, service, split))
    result = _one(matches)
    if result is None:
        return None
    claim, service, split = result
    context = (project.claim,) if project is not None and project.subject.node_id == split.target_node_id else ()
    return NativeCheckpointSelection(
        decision=graph.decision(selected=(claim,), context=context),
        operation="answer", selected_relation_ids=(split.edge_id,),
        reports=project.reports if project is not None and context else (), answer=service.label,
    )


def _question(value: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", normalize_query_text(value)).split())


def _named(node: MemoryGraphNode, label: str) -> bool:
    name_words = set(_question(node.label).split())
    return bool(label) and set(label.split()).issubset(name_words)


def _one(items: list[_Item]) -> _Item | None:
    return items[0] if len(items) == 1 else None


def _supported(request: RuntimeCheckpointReadRequest, snapshot: MemoryGraphSnapshot) -> bool:
    node_ids = {node.node_id for node in snapshot.nodes}
    return (
        request.query_language == "en"
        and request.reference_time.utcoffset() is not None
        and not snapshot.validation_errors and len(node_ids) == len(snapshot.nodes)
        and len({edge.edge_id for edge in snapshot.edges}) == len(snapshot.edges)
        and all(edge.source_node_id in node_ids and edge.target_node_id in node_ids for edge in snapshot.edges)
    )

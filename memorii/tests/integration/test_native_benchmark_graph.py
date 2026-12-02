from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from memorii.core.benchmark.memory_evolution_runtime.graph_items import graph_items_from_snapshot
from memorii.core.benchmark.memory_evolution_runtime.native_graph import (
    _handoff_conflict_sources,
    native_graph_snapshot,
)
from memorii.core.memory_evolution.graph_observation_public_contracts import GraphObservationPage
from memorii.core.memory_evolution.graph_observation_streams import ClaimAssertionStreamRecord
from memorii.core.memory_evolution.models import (
    MemoryGraphEdgeType,
    MemoryGraphNode,
    MemoryGraphNodeType,
    RecordLifecycleState,
)
from memorii.core.memory_evolution.semantic_state import (
    ProjectionEvidenceRecord,
    SemanticAssertionKey,
    SemanticClaimSlotKey,
    SemanticClaimValueKey,
    TemporalProjectionRecord,
)
from memorii.core.memory_evolution.time_contracts import TimeInterval
from tests.integration.test_composed_graph_observation_service import _host_ingress
from tests.integration.test_composed_graph_observation_service import backend as backend


def test_native_benchmark_graph_preserves_authorized_claim_and_source_topology(backend) -> None:
    runtime = backend.service._graph_observation_runtime
    assert runtime is not None
    request = backend.graph_request
    pages = []
    cursor = None
    while True:
        page = backend.service.observe_graph(
            host_ingress=_host_ingress(), request=request.model_copy(update={"cursor": cursor}),
        )
        assert isinstance(page, GraphObservationPage)
        pages.append(page)
        cursor = page.next_cursor
        if cursor is None:
            break
        assert len(pages) < 20
    assert len(pages) > 1

    write_revision, records = backend.plane.read_write_snapshot()
    authority = runtime._cohort_provider._atomic_store.read_detached_observation_authority(
        write_revision=write_revision, records=records, snapshot_created_at=request.system_as_of,
    )
    snapshot = native_graph_snapshot(pages=pages, authority=authority, reference_time=request.system_as_of)
    claim, = [node for node in snapshot.nodes if node.node_type == MemoryGraphNodeType.CLAIM]
    assert claim.properties["predicate_id"] == "owner_is"
    assert claim.properties["scope_key"] == "task:one"
    endpoints = {
        edge.edge_type: next(node for node in snapshot.nodes if node.node_id == edge.target_node_id)
        for edge in snapshot.edges if edge.source_node_id == claim.node_id
    }
    assert endpoints[MemoryGraphEdgeType.HAS_SUBJECT].label == "Atlas"
    assert endpoints[MemoryGraphEdgeType.HAS_OBJECT].label == "Bob"
    assert endpoints[MemoryGraphEdgeType.HAS_SCOPE].label == "task:one"
    source_id, = claim.source_record_ids
    assert endpoints[MemoryGraphEdgeType.OBSERVED_IN].canonical_id == source_id
    normalized = graph_items_from_snapshot(
        scenario_id="sample", snapshot=snapshot, source_id_to_event_id={source_id: "visible-event"},
    )
    assert not normalized.validation_errors
    item, = [value for value in normalized.items if value.item_type == "claim"]
    assert item.claim_id == claim.canonical_id
    assert item.evidence_event_ids == ["visible-event"]

    with pytest.raises(ValueError, match="authorized stream"):
        native_graph_snapshot(pages=pages[:-1], authority=authority, reference_time=request.system_as_of)
    with pytest.raises(ValueError, match="different write snapshot"):
        native_graph_snapshot(
            pages=pages, authority=replace(authority, write_revision=write_revision + 1),
            reference_time=request.system_as_of,
        )
    changed = [
        page.model_copy(update={"records": tuple(
            row.model_copy(update={"payload": row.payload.model_copy(update={"predicate_id": "fabricated"})})
            if isinstance(row, ClaimAssertionStreamRecord) else row for row in page.records
        )}) for page in pages
    ]
    with pytest.raises(ValueError, match="retained assertion"):
        native_graph_snapshot(pages=changed, authority=authority, reference_time=request.system_as_of)
    substituted = tuple(
        record.model_copy(update={"text": record.text.replace("Bob", "Eve")})
        if record.memory_id == source_id else record for record in records
    )
    with pytest.raises(ValueError, match="source provenance"):
        native_graph_snapshot(
            pages=pages, authority=replace(authority, records=substituted), reference_time=request.system_as_of,
        )


def test_handoff_conflict_uses_overlapping_native_assertions() -> None:
    handoff = datetime(2037, 3, 8, tzinfo=UTC)
    earlier = handoff - timedelta(days=2)
    digest = "a" * 64
    slot = SemanticClaimSlotKey(subject_logical_entity_id="atlas", predicate_id="project_owner", scope_identity="project-scope")

    def claim(candidate_id, relation, owner, start, end=None):
        return ProjectionEvidenceRecord(
            candidate_id=candidate_id, candidate_digest=digest, authority_relation=relation,
            assertion_key=SemanticAssertionKey(slot=slot, value=SemanticClaimValueKey(
                object_kind="entity", object_logical_entity_id=owner, value_policy_fingerprint=digest,
            )),
            source_id=f"{owner}-source", source_authority_class="authenticated_participant",
            source_authority_evidence_digest=digest, source_event_id=f"{owner}-event", source_event_digest=digest,
            transaction_group_id=f"{owner}-group", valid_interval=TimeInterval(start=start, end=end), system_valid_from=start,
        )

    def projection(older):
        return TemporalProjectionRecord.create(
            projection_id="current", repository_id="owner-repo", source_record_kind="claim_assertion",
            source_record_id="slot", source_record_version=1, source_record_digest=digest,
            temporal_policy_fingerprint=digest, claim_slot_key=slot, predicate_state_policy_fingerprint=digest,
            selected_assertion_ids=("newer",), contested_assertion_ids=(), retained_assertion_ids=("older",),
            system_valid_from=handoff, valid_interval=TimeInterval(start=handoff), outcome="pass",
            evidence=(claim("newer", "winner", "bob", handoff), older),
        )

    def node(candidate_id, owner):
        return MemoryGraphNode(
            node_id=candidate_id, canonical_id=candidate_id, label="owner", node_type=MemoryGraphNodeType.CLAIM,
            lifecycle_state=RecordLifecycleState.ACTIVE, source_record_ids=[f"{owner}-source"],
            confidence=0.0, payload_ref=candidate_id, created_at=handoff, updated_at=handoff,
        )

    newer, older = node("newer", "bob"), node("older", "alice")
    overlapping = projection(claim("older", "retained_noncurrent", "alice", earlier))
    expired = projection(claim("older", "retained_noncurrent", "alice", earlier, handoff))
    assert _handoff_conflict_sources(overlapping, newer, older, handoff) == ("alice-source", "bob-source")
    assert _handoff_conflict_sources(expired, newer, older, handoff) is None
    assert _handoff_conflict_sources(overlapping, newer, node("older", "unrelated"), handoff) is None

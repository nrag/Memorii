"""Archive target resolution for the sealed recovery governance append."""

import pytest
from memorii.core.memory_evolution.models import EntityLinkState
from memorii.core.memory_evolution.record_projection import record_from_entity_link
from memorii.core.memory_evolution.recovery_suppression_coverage import archived_suppression_coverage
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.event_replay import SemanticReplayState
from memorii.core.storage_administration.suppression_journal import SuppressionCoordinate, SuppressionRecord
from memorii.domain.enums import CommitStatus, MemoryDomain


def _suppression(*coordinates: SuppressionCoordinate) -> SuppressionRecord:
    return SuppressionRecord(
        suppression_id="a" * 64, plan_digest="b" * 64, closure_digest="c" * 64,
        suppressed=coordinates, scope_note="recovery test", applied_at_unix=1,
    )


def test_known_archive_target_uses_exact_typed_rows() -> None:
    target = "entity:project-north"
    scope = _suppression(SuppressionCoordinate(coordinate_kind="entity", coordinate_id=target))
    state = SemanticReplayState.genesis("semantic_ingestion")
    other = record_from_entity_link(EntityLinkState(
        link_id="link-south", mention_text="South", canonical_entity_id="entity:project-south",
        normalized_name="south", confidence=0.9,
    ))
    present = record_from_entity_link(EntityLinkState(
        link_id="link-north", mention_text="North", canonical_entity_id=target,
        normalized_name="north", confidence=0.9,
    ))
    assert archived_suppression_coverage(suppression=scope, graph_state=state, records=(other,)) == "absent"
    assert archived_suppression_coverage(suppression=scope, graph_state=state, records=(present,)) == "present"


@pytest.mark.parametrize("unowned", ["source", "task", "justification"])
def test_other_authority_coordinates_cannot_prove_semantic_absence(unowned) -> None:
    scope = _suppression(
        SuppressionCoordinate(coordinate_kind="claim", coordinate_id="claim:later"),
        SuppressionCoordinate(coordinate_kind=unowned, coordinate_id="missing"),
    )
    assert archived_suppression_coverage(
        suppression=scope, graph_state=SemanticReplayState.genesis("semantic_ingestion"), records=(),
    ) == "unresolved"


def test_malformed_legacy_inventory_cannot_prove_semantic_absence() -> None:
    scope = _suppression(SuppressionCoordinate(coordinate_kind="claim", coordinate_id="claim:later"))
    malformed = CanonicalMemoryRecord(
        memory_id="unknown", domain=MemoryDomain.SEMANTIC, text="", status=CommitStatus.COMMITTED,
        content={"memory_evolution_kind": "claim_state", "claim_state": {"claim_id": "other"}},
    )
    assert archived_suppression_coverage(
        suppression=scope, graph_state=SemanticReplayState.genesis("semantic_ingestion"), records=(malformed,),
    ) == "unresolved"

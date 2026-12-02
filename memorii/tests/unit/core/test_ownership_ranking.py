from datetime import UTC, datetime, timedelta

import pytest
from memorii.core.memory_evolution.ownership_ranking import OwnershipRankCandidate, rank_authorized_ownership
from memorii.core.semantic_ingestion.contracts import PredicateTrustRule


def test_authorized_ranks_keep_competing_claims_below_the_winner() -> None:
    now = datetime(2026, 1, 2, tzinfo=UTC)
    rule = PredicateTrustRule(
        predicate_id="project_owner",
        eligible_authority_classes=frozenset({"directory", "participant"}),
        authority_rank_by_class={"directory": 2, "participant": 1},
    )
    candidates = (
        OwnershipRankCandidate("participant", "Bob", "participant", now),
        OwnershipRankCandidate("older-directory", "Alice", "directory", now - timedelta(days=2)),
        OwnershipRankCandidate("directory", "Alice", "directory", now - timedelta(days=1)),
    )
    assert rank_authorized_ownership(candidates, rule=rule) == (("directory", "older-directory"), ("participant",))
    assert rank_authorized_ownership(
        candidates, rule=rule.model_copy(update={"incomparable_class_pairs": (("directory", "participant"),)}),
    ) is None
    with pytest.raises(ValueError, match="distinct, eligible"):
        rank_authorized_ownership((*candidates, candidates[0]), rule=rule)
    with pytest.raises(ValueError, match="distinct, eligible"):
        rank_authorized_ownership((OwnershipRankCandidate("report", "Chris", "unverified", now),), rule=rule)

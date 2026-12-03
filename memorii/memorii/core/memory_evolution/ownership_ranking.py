"""Rank authorized ownership assertions under the installed trust policy."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from memorii.core.memory_evolution.query_text import normalize_query_text
from memorii.core.semantic_ingestion.contracts import PredicateTrustRule


@dataclass(frozen=True)
class OwnershipRankCandidate:
    claim_id: str
    owner: str
    authority_class: str
    observed_at: datetime


def rank_authorized_ownership(
    candidates: Sequence[OwnershipRankCandidate], *, rule: PredicateTrustRule,
) -> tuple[tuple[str, ...], ...] | None:
    """Return ordered dominance tiers if the highest tier agrees on ownership."""
    if not candidates:
        return ()
    if (
        len({candidate.claim_id for candidate in candidates}) != len(candidates)
        or any(candidate.authority_class not in rule.eligible_authority_classes for candidate in candidates)
        or rule.decay_schedule_by_class
    ):
        raise ValueError("ownership ranking requires distinct, eligible claims under a supported policy")

    def dominates(left: OwnershipRankCandidate, right: OwnershipRankCandidate) -> bool:
        a, b = left.authority_class, right.authority_class
        return (
            tuple(sorted((a, b))) not in rule.incomparable_class_pairs
            and rule.authority_rank_by_class[a] > rule.authority_rank_by_class[b]
        )

    remaining = list(candidates)
    tiers: list[tuple[str, ...]] = []
    while remaining:
        maximal = [candidate for candidate in remaining if not any(dominates(other, candidate) for other in remaining)]
        if not tiers and len({normalize_query_text(candidate.owner) for candidate in maximal}) != 1:
            return None
        tiers.append(tuple(
            candidate.claim_id for candidate in sorted(maximal, key=lambda item: (item.observed_at, item.claim_id), reverse=True)
        ))
        released = set(tiers[-1])
        remaining = [candidate for candidate in remaining if candidate.claim_id not in released]
    return tuple(tiers)

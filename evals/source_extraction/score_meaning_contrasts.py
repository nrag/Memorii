"""Post-run feasibility check on an independently annotated comparison cohort."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal, get_args

from memorii.core.semantic_ingestion.belief_entity_meaning import MeaningReview

Family = Literal["meaning", "participants", "scope", "time", "authority", "coverage"]


@dataclass(frozen=True)
class ContrastTarget:
    """A producer member designated before any model readings are opened."""

    case: str
    member: str
    source_digest: str


@dataclass(frozen=True)
class ContrastPair:
    language: str
    family: Family
    positive: ContrastTarget
    negative: ContrastTarget


def assess_contrasts(pairs: Iterable[ContrastPair], reviews: Mapping[str, MeaningReview], *,
                     fingerprint: str) -> dict[str, dict]:
    """Grade complete pairs per language. Missing or ambiguous positives are always misses."""
    material = tuple(pairs)
    targets = [target for pair in material for target in (pair.positive, pair.negative)]
    if (not material or not fingerprint or len({target.case for target in targets}) != len(targets)
            or any(not target.case or not target.member or not target.source_digest for target in targets)
            or set(reviews).difference(target.case for target in targets)):
        raise ValueError("Invalid comparison cohort")

    def vote(target: ContrastTarget) -> str:
        review = reviews.get(target.case)
        if review is None:
            return "unavailable"
        if review.source.digest != target.source_digest or review.fingerprint != fingerprint:
            raise ValueError("Mismatched comparison receipt")
        if not review.comparison_available:
            return "unavailable"
        rows = [item for item in review.decisions if item.member_id == target.member]
        if len(rows) != 1:
            return "unresolved"
        return rows[0].outcome

    report = {}
    for language in sorted({pair.language for pair in material}):
        subset = [pair for pair in material if pair.language == language]
        expected = {family: 4 for family in get_args(Family)}
        if not language or Counter(pair.family for pair in subset) != expected:
            raise ValueError("Require four independently labeled pairs per family and language")
        positives = Counter()
        negatives = Counter()
        hits = Counter({family: 0 for family in expected})
        for pair in subset:
            positive, negative = vote(pair.positive), vote(pair.negative)
            positives[positive] += 1
            negatives[negative] += 1
            hits[pair.family] += int(positive == "aligned_for_review")
        report[language] = {
            "pairs": len(subset), "positive": dict(positives), "negative": dict(negatives),
            "correct_by_family": dict(hits),
            "passed": hits.total() >= 18 and min(hits.values()) >= 2 and not negatives["aligned_for_review"],
        }
    return report

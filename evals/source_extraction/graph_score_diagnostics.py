"""Diagnose differences between the graphs supplied to the exact scorer."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from stanza_runtime_class_evals import ScoredGraph


_Edge = tuple[str, int, int, int, int, str, str, int | None, int | None, int, int]
_EdgeBase = tuple[str, int, int, int, int, str]
_EDGE_COUNTERS = (
    "expected_edges",
    "proposed_edges",
    "matched_directed_edges",
    "matched_exact_citations",
    "covering_only_citations",
    "non_covering_citations",
    "edges_without_directed_match",
    "edges_with_commitment_mismatch",
    "edges_with_attribution_mismatch",
    "edges_with_commitment_or_attribution_mismatch",
    "extra_exact_edges",
)


def graph_score_diagnostics(
    expected: ScoredGraph,
    actual: ScoredGraph,
) -> dict[str, int | dict[str, dict[str, int]]]:
    """Count shadow differences without changing exact graph acceptance.

    Each expected edge gets one citation outcome: exact, covering-only,
    non-covering, or missing directed match. A directed identity includes the
    predicate, ordered endpoints, polarity, commitment, and attribution spans.
    `matched_directed_edges` counts distinct identities as in the exact scorer.
    Commitment and attribution counters overlap when candidates differ on both
    fields and apply only when the directed match is missing. Entity span and
    type errors count expected entity members that lack an exact match in the
    scored typed entity set.
    `extra_exact_edges` counts predicted edge tuples absent from the reference.
    """
    actual_by_base: dict[_EdgeBase, set[_Edge]] = defaultdict(set)
    by_predicate: dict[str, Counter[str]] = defaultdict(Counter)
    for prediction in actual.edges:
        actual_by_base[prediction[:6]].add(prediction)
        by_predicate[prediction[0]]["proposed_edges"] += 1
    for prediction in actual.edges - expected.edges:
        by_predicate[prediction[0]]["extra_exact_edges"] += 1

    expected_directed = {edge[:9] for edge in expected.edges}
    actual_directed = {edge[:9] for edge in actual.edges}
    for identity in expected_directed & actual_directed:
        by_predicate[identity[0]]["matched_directed_edges"] += 1

    for reference in expected.edges:
        counts = by_predicate[reference[0]]
        counts["expected_edges"] += 1
        if reference in actual.edges:
            counts["matched_exact_citations"] += 1
            continue

        same_base = actual_by_base.get(reference[:6], ())
        if reference[:9] in actual_directed:
            covers = any(
                prediction[:9] == reference[:9] and prediction[9] <= reference[9] and prediction[10] >= reference[10]
                for prediction in same_base
            )
            counts["covering_only_citations" if covers else "non_covering_citations"] += 1
            continue

        counts["edges_without_directed_match"] += 1
        if same_base:
            counts["edges_with_commitment_or_attribution_mismatch"] += 1
            counts["edges_with_commitment_mismatch"] += any(prediction[6] != reference[6] for prediction in same_base)
            counts["edges_with_attribution_mismatch"] += any(
                prediction[7:9] != reference[7:9] for prediction in same_base
            )

    missing_entities = expected.entities - actual.entities
    actual_spans = {(start, end) for _, start, end in actual.entities}
    missing_entity_spans = sum((start, end) not in actual_spans for _, start, end in missing_entities)
    return {
        **{key: sum(counts[key] for counts in by_predicate.values()) for key in _EDGE_COUNTERS},
        "expected_entities": len(expected.entities),
        "proposed_entities": len(actual.entities),
        "matched_entities": len(expected.entities & actual.entities),
        "entities_with_wrong_type": len(missing_entities) - missing_entity_spans,
        "entities_with_missing_span": missing_entity_spans,
        "expected_event_states": len(expected.states),
        "proposed_event_states": len(actual.states),
        "matched_event_states": len(expected.states & actual.states),
        "missing_event_states": len(expected.states - actual.states),
        "extra_event_states": len(actual.states - expected.states),
        "unscored_members": actual.unscored_members,
        "by_predicate": {
            predicate: {key: counts[key] for key in _EDGE_COUNTERS}
            for predicate, counts in sorted(by_predicate.items())
        },
    }

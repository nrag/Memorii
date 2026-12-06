"""Shadow metrics use the exact scorer's graph contract and preserve its acceptance."""

import json

from graph_score_diagnostics import graph_score_diagnostics
from stanza_runtime_class_evals import ScoredGraph, score_graphs, scored_graph_exact


def test_citation_outcomes_keep_directed_identity_and_prefer_exact():
    assert_edge = ("assigns", 0, 4, 10, 16, "positive", "asserted", None, None)
    other_edge = ("reviews", 0, 4, 18, 21, "positive", "asserted", None, None)
    expected = ScoredGraph(
        set(),
        {(*assert_edge, 0, 16), (*assert_edge, 1, 15), (*assert_edge, 0, 17), (*other_edge, 0, 21)},
        set(),
    )
    actual = ScoredGraph(
        set(),
        {(*assert_edge, 0, 16), (*assert_edge, 0, 15), ("reviews", 18, 21, *other_edge[1:3], *other_edge[5:], 0, 21)},
        set(),
    )

    diagnostics = graph_score_diagnostics(expected, actual)
    legacy = score_graphs(expected, actual)

    assert diagnostics["matched_exact_citations"] == legacy["matched_exact_citations"] == 1
    assert diagnostics["matched_directed_edges"] == legacy["matched_directed_edges"] == 1
    assert diagnostics["covering_only_citations"] == 1
    assert diagnostics["non_covering_citations"] == 1
    assert diagnostics["edges_without_directed_match"] == 1
    assert diagnostics["extra_exact_edges"] == 2
    assert legacy["matched_covering_citations"] == 2
    assert not scored_graph_exact(legacy)
    by_predicate = diagnostics["by_predicate"]
    assert isinstance(by_predicate, dict)
    assert by_predicate["assigns"]["expected_edges"] == 3
    assert by_predicate["assigns"]["matched_directed_edges"] == 1
    assert by_predicate["assigns"]["matched_exact_citations"] == 1
    assert by_predicate["assigns"]["covering_only_citations"] == 1
    assert by_predicate["reviews"]["edges_without_directed_match"] == 1


def test_commitment_and_attribution_require_same_predicate_order_and_polarity():
    expected = ScoredGraph(
        set(),
        {
            ("assigns", 0, 4, 10, 16, "positive", "asserted", None, None, 0, 16),
            ("assigns", 0, 4, 20, 24, "positive", "asserted", None, None, 0, 24),
            ("reviews", 0, 4, 10, 16, "positive", "asserted", None, None, 0, 16),
            ("reviews", 0, 4, 20, 24, "positive", "asserted", None, None, 0, 24),
        },
        set(),
    )
    actual = ScoredGraph(
        set(),
        {
            ("assigns", 0, 4, 10, 16, "positive", "reported", 17, 19, 0, 16),
            ("assigns", 0, 4, 20, 24, "positive", "reported", None, None, 0, 24),
            ("assigns", 0, 4, 20, 24, "negative", "reported", 17, 19, 0, 24),
            ("reviews", 0, 4, 10, 16, "negative", "reported", 17, 19, 0, 16),
            ("reviews", 0, 4, 20, 24, "positive", "reported", 17, 19, 0, 24),
            ("reviews", 0, 4, 20, 24, "positive", "asserted", None, None, 0, 23),
        },
        set(),
    )

    diagnostics = graph_score_diagnostics(expected, actual)

    assert diagnostics["edges_without_directed_match"] == 3
    assert diagnostics["edges_with_commitment_or_attribution_mismatch"] == 2
    assert diagnostics["edges_with_commitment_mismatch"] == 2
    assert diagnostics["edges_with_attribution_mismatch"] == 1
    assert diagnostics["non_covering_citations"] == 1
    by_predicate = diagnostics["by_predicate"]
    assert isinstance(by_predicate, dict)
    assert by_predicate["reviews"]["edges_with_commitment_or_attribution_mismatch"] == 0


def test_entity_and_state_diagnostics_show_both_missed_and_extra_members():
    expected = ScoredGraph(
        {("person", 0, 5), ("team", 8, 13), ("event", 19, 25)},
        {("assigns", 0, 5, 8, 13, "positive", "asserted", None, None, 0, 13)},
        {(19, 25, "planned"), (30, 36, "completed")},
    )
    actual = ScoredGraph(
        {("person", 0, 5), ("organization", 8, 13), ("event", 19, 26)},
        {("manages", 0, 5, 8, 13, "positive", "asserted", None, None, 0, 13)},
        {(19, 25, "completed"), (30, 36, "completed")},
        unscored_members=2,
    )

    diagnostics = graph_score_diagnostics(expected, actual)

    assert diagnostics["matched_entities"] == 1
    assert diagnostics["entities_with_wrong_type"] == 1
    assert diagnostics["entities_with_missing_span"] == 1
    assert diagnostics["matched_event_states"] == 1
    assert diagnostics["missing_event_states"] == diagnostics["extra_event_states"] == 1
    assert diagnostics["unscored_members"] == 2
    assert diagnostics["edges_with_commitment_or_attribution_mismatch"] == 0
    by_predicate = diagnostics["by_predicate"]
    assert isinstance(by_predicate, dict)
    assert by_predicate["manages"]["expected_edges"] == 0
    assert by_predicate["manages"]["proposed_edges"] == by_predicate["manages"]["extra_exact_edges"] == 1
    assert json.loads(json.dumps(diagnostics)) == diagnostics


def test_empty_graph_has_all_zero_counters():
    empty = ScoredGraph(set(), set(), set())

    diagnostics = graph_score_diagnostics(empty, empty)

    assert diagnostics.pop("by_predicate") == {}
    assert diagnostics and all(isinstance(value, int) and value == 0 for value in diagnostics.values())

"""Mention span scoring does not certify the suggested entity type."""

from run_extraction_evals import _summary


def test_source_mention_metrics_score_spans_and_keep_type_suggestions_unverified():
    row = {"language": "en", "origin": "stanza", "expected_edges": 0, "proposed_edges": [],
           "expected_entities": 3, "proposed_entities": [], "matched_entities": 0,
           "new_committed_claims": 0, "provider_attempts": 0, "matched_directed_edges": 0,
           "matched_exact_citations": 0, "expected_source_mention_spans": 3,
           "matched_source_mention_spans": 1,
           "validated_source_mentions": [{"quote": "Lina", "start": 0, "end": 4,
                                          "proposed_types": ["unverified invented label"],
                                          "type_status": "unverified"}]}
    summary = _summary([row])
    for group in (summary["all"], summary["by_language"]["en"]):
        assert group["matched_source_mention_spans"] == 1
        assert group["source_mention_span_precision"] == 1
        assert group["source_mention_span_recall"] == 1 / 3
        assert group["source_mention_type_status"] == "unverified_suggestions"
        assert group["matched_entities"] == 0

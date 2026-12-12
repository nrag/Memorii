"""Source-bound contextual projections never change the assessed result."""

import pytest
from belief_extractor_eval_fixture import message
from belief_extractor_eval_notes import NOTES
from memorii.core.semantic_ingestion.context_prompts import Normalization, Verification
from memorii.core.semantic_ingestion.context_review import prepare_review
from test_meaning_probe import _run_probe


def _batch(monkeypatch):
    original, _, _, _ = _run_probe(monkeypatch)
    return prepare_review(message(NOTES[0]), original, ())


def _normalization(*, reverse=False, label: str | None = "led by"):
    return Normalization.model_validate({"entities": [{"index": 1, "label": "person"},
                                                        {"index": 2, "label": None}],
                                         "relationships": [{"index": 1, "label": label, "reverse": reverse}]})


def _verification(evidence, *, verdict="supported", **changes):
    row = {"index": 1, "verdict": verdict, "evidence": evidence, "grounding": True, "direction": True,
           "meaning": True, "force": True, "attribution": True, "identity": True, "temporal": True,
           "conflict": False}
    row.update(changes)
    return Verification.model_validate({"decisions": [row]})


def test_inverse_projection_preserves_source_and_verifies(monkeypatch):
    batch = _batch(monkeypatch)
    original = batch.original
    review = batch.normalize(_normalization(reverse=True))
    before = original.relationships[0]
    after = review.normalized.relationships[0]
    assert (after.subject, after.object) == (before.object, before.subject)
    assert review.typed.relationships == original.relationships
    assert original.relationships[0] == before
    assert after.evidence == before.evidence and after.assessment == before.assessment
    assert after.qualification == "unverified" and after.disposition == "review"
    wire = review.observation()
    assert set(wire) == {"source_text", "relationships"}
    rows = wire["relationships"]
    assert isinstance(rows, list) and rows[0]["subject"] == original.entities[1].span.quote
    result = review.verify(_verification(after.span.quote))
    assert result.supported.relationships == (after,)
    assert result.decisions[0].verdict == "supported"


def test_negative_ungrounded_and_invalid_support_fail_closed(monkeypatch):
    batch = _batch(monkeypatch)
    review = batch.unchanged()
    evidence = batch.original.relationships[0].span.quote
    for verdict in ("unsupported", "contradicted", "insufficient"):
        result = review.verify(_verification(evidence, verdict=verdict))
        assert not result.supported.relationships
        assert result.decisions[0].verdict == verdict
    with pytest.raises(ValueError, match="evidence"):
        review.verify(_verification("invented evidence"))
    with pytest.raises(ValueError, match="inconsistent"):
        review.verify(_verification(evidence, grounding=False))
    with pytest.raises(ValueError, match="inconsistent"):
        review.verify(_verification(evidence, conflict=True))
    with pytest.raises(ValueError, match="indices"):
        review.verify(Verification.model_validate({"decisions": []}))


def test_malformed_binding_and_labels_are_rejected(monkeypatch):
    batch = _batch(monkeypatch)
    for value in ("", "   ", "bad\nlabel"):
        with pytest.raises(ValueError, match="label"):
            batch.normalize(_normalization(label=value))
    with pytest.raises(ValueError, match="reversal"):
        batch.normalize(_normalization(reverse=True, label=None))
    with pytest.raises(ValueError, match="indices"):
        batch.normalize(Normalization.model_validate({"entities": [{"index": 1, "label": None},
                                                                      {"index": 1, "label": None}],
                                                       "relationships": [{"index": 1, "label": None,
                                                                          "reverse": False}]}))


def test_unreviewable_links_are_excluded_and_other_facts_preserved(monkeypatch):
    batch = _batch(monkeypatch)
    row = batch.original.relationships[0]
    unreviewable = row.model_copy(update={"member_id": "other", "compared": ( ),
                                          "span": row.span.model_copy(update={"quote": "x" * len(row.span.quote)})})
    authoritative = row.model_copy(update={"member_id": "authority", "qualification": "qualified"})
    original = batch.original.model_copy(update={"relationships": (row, unreviewable, authoritative)})
    detached = prepare_review(batch.message, original, ()).unchanged()
    result = detached.verify(_verification(row.span.quote))
    assert [item.member_id for item in result.supported.relationships] == [row.member_id, "authority"]

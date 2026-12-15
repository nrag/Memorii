"""Offline verification routing on synthetic, same-citation music claims."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256

import pytest
from belief_worlds.population_verification import (
    ReviewResponse,
    ReviewUnit,
    prepare,
    screen,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import SourceMessage
from memorii.core.semantic_ingestion.relationship_candidates import Discovery
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    FieldReference,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

_CLAIM = "Pax reports Wren did not compose Vale."
_TEXT = f"{_CLAIM} At rehearsal, {_CLAIM} A correction may follow."
_SUPPORT = {
    "index": 1, "verdict": "supported", "evidence": _CLAIM, "grounding": True, "direction": True,
    "meaning": True, "force": True, "attribution": True, "identity": True, "temporal": True, "conflict": False,
}


def _discovery(*, source_id="notice", scope="studio", revision="draft", slots=(1, 2)) -> Discovery:
    message = SourceMessage(
        source_id=source_id, scope=scope, revision=revision, text=_TEXT,
        digest=sha256(_TEXT.encode()).hexdigest(), observed_at=datetime(2025, 1, 1, tzinfo=UTC),
    )
    schema = BusinessSchema.parse("""{"objects":{
        "artist":{"references":{"arranged":["piece"],"composed":["piece"],"directed":["piece"]},"values":{}},
        "piece":{"references":{},"values":{}}
    }}""")
    mentions = tuple(CatalogueMention(quote=q, label=t, occurrence=2)
                     for q, t in (("Pax", "artist"), ("Wren", "artist"), ("Vale", "piece")))
    trial = SchemaPopulation.prepare(message, mentions, schema)
    link = FieldReference(owner=2, slot=1, target=3, attribution=1, evidence=_CLAIM, occurrence=2,
                          modality="reported", polarity="negative")
    rejected = link.model_copy(update={"evidence": "Vale"})
    references = [rejected, *(link.model_copy(update={"slot": slot}) for slot in slots)]
    return trial.bind(PopulationReply(references=references, values=[]).model_dump_json()).discovery


def _answer(unit: ReviewUnit, **changes) -> ReviewResponse:
    return ReviewResponse(unit.member_id, unit.digest, json.dumps({"decisions": [{**_SUPPORT, **changes}]}))


def test_only_one_rebound_claim_and_unchanged_source_reach_each_prompt():
    discovery = _discovery()
    units = prepare(discovery)
    assert units == prepare(_discovery())
    assert len(discovery.receipts) == 3 and len(units) == 2
    assert units[0].digest != units[1].digest
    rows = discovery.observation()["relationships"]
    assert isinstance(rows, list)
    for unit, link, row in zip(units, discovery.new_links, rows, strict=True):
        assert unit.member_id == link.member_id
        assert unit.observation == {"source_text": _TEXT, "relationships": [{**row, "index": 1}]}
        assert row["subject_occurrence"] == row["object_occurrence"] == 2
        assert (row["attribution"], row["modality"], row["polarity"]) == ("Pax", "reported", "negative")
        unit.observation.clear()
        assert unit.observation["source_text"] == _TEXT


@pytest.mark.parametrize("verdict", ["unsupported", "contradicted", "insufficient"])
def test_screen_preserves_negative_diagnostics_and_only_projects_unverified_support(verdict):
    discovery = _discovery()
    first, second = prepare(discovery)
    reject = _answer(first, verdict=verdict, meaning=False, evidence=None, conflict=verdict == "contradicted")
    result = screen(discovery, (reject, _answer(second)))
    assert [(d.index, d.verdict) for d in result.decisions] == [(1, verdict), (2, "supported")]
    assert not result.decisions[0].meaning and result.decisions[0].conflict == (verdict == "contradicted")
    assert result.screened.relationships == (discovery.new_links[1],)
    kept, = result.screened.relationships
    assert (kept.member_id, kept.qualification, kept.disposition) == (second.member_id, "unverified", "review")
    assert discovery.combined.relationships == discovery.new_links


def test_no_bound_relationships_require_no_decisions():
    discovery = _discovery(slots=())
    assert not prepare(discovery)
    assert screen(discovery, ()).screened == discovery.combined


def test_missing_extra_duplicate_or_swapped_responses_never_produce_a_partial_view():
    discovery = _discovery()
    a, b = map(_answer, prepare(discovery))
    for responses in ((a,), (a, b, b), (a, a), (b, a), (a, replace(b, digest=a.digest))):
        with pytest.raises(ValueError, match="response"):
            screen(discovery, responses)


@pytest.mark.parametrize("change", [
    {"source_id": "copy"}, {"scope": "second"}, {"revision": "next"}, {"slots": (1,)}, {"slots": (1, 3)},
])
def test_identical_isolated_input_cannot_inherit_a_verdict_from_a_different_batch(change):
    original = prepare(_discovery())[0]
    changed = _discovery(**change)
    first, *rest = prepare(changed)
    assert (first.member_id, first.observation) == (original.member_id, original.observation)
    with pytest.raises(ValueError, match="bound input"):
        screen(changed, (_answer(original), *map(_answer, rest)))


@pytest.mark.parametrize("text", [
    '{"decisions":[],"decisions":[]}', '{"decisions":[]}', json.dumps({"decisions": [_SUPPORT, _SUPPORT]}),
    *(json.dumps({"decisions": [{**_SUPPORT, **changes}]}) for changes in (
        {"index": 2}, {"index": True}, {"unexpected": 1}, {"evidence": "Vale"}, {"evidence": None},
        {"force": False}, {"conflict": True}, {"verdict": "insufficient", "evidence": "invented"},
    )),
])
def test_local_schema_index_citation_and_support_rules_are_enforced_before_reassembly(text):
    discovery = _discovery()
    a, b = map(_answer, prepare(discovery))
    with pytest.raises(ValueError):
        screen(discovery, (a, replace(b, text=text)))


def test_rebinding_rejects_unrelated_source_and_shifted_receipt():
    discovery = _discovery()
    other = _discovery(scope="another")
    with pytest.raises(ValueError, match="source mismatch"):
        prepare(replace(discovery, combined=other.combined))
    with pytest.raises(ValueError, match="detached population"):
        prepare(replace(discovery, combined=_discovery(slots=(1,)).combined))
    bad = replace(discovery.receipts[-1], review_index=1)
    with pytest.raises(ValueError, match="lost its binding"):
        prepare(replace(discovery, receipts=(*discovery.receipts[:-1], bad)))

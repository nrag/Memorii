"""Exercise both views of a single typed reply on an unrelated astronomy schema."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256

import pytest
from belief_worlds import population_binding
from belief_worlds.discovery_session import _digest
from belief_worlds.population_binding import bind_pair
from belief_worlds.population_trial import _request
from memorii.core.semantic_ingestion.belief_entity_contracts import SourceMessage
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    FieldReference,
    FieldValue,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import BusinessSchema

_CLAIM = "Iris doubts Cedar orbits Rhea"
_NOTE = f"{_CLAIM} in one day."
_LINK = FieldReference(owner=2, target=3, slot=2, attribution=1, modality="reported", polarity="negative",
                       evidence="orbits", occurrence=3)
_VALUE = FieldValue(owner=2, slot=1, value="one", value_occurrence=2, normalized=1, attribution=1,
                    modality="questioned", polarity="positive", evidence="one", occurrence=2)


def _trial():
    text = f"Other orbits. {_NOTE} {_NOTE}"
    message = SourceMessage(
        source_id="nightly", revision="original", scope="observatory", text=text,
        digest=sha256(text.encode()).hexdigest(), observed_at=datetime(2025, 1, 1, tzinfo=UTC),
    )
    schema = BusinessSchema.parse("""{"objects":{
        "orbiter":{"references":{"orbits":["body"]},"values":{"days":"integer"}},
        "body":{"references":{},"values":{}},
        "observer":{"references":{},"values":{}}
    }}""")
    mentions = tuple(CatalogueMention(quote=q, label=label, occurrence=2)
                     for q, label in (("Iris", "observer"), ("Cedar", "orbiter"), ("Rhea", "body")))
    return _request(message, mentions, schema), schema


def test_one_reply_preserves_original_text_and_unfiltered_proposal_ordinals():
    request, schema = _trial()
    invalid = _LINK.model_copy(update={"target": 1})
    intact = _LINK.model_copy(update={"evidence": _NOTE, "occurrence": 2})
    nonliteral = _VALUE.model_copy(update={"evidence": "never stated"})
    reply = PopulationReply(references=[invalid, _LINK, intact], values=[nonliteral, _VALUE])
    text = reply.model_dump_json(indent=2)
    calls = []

    def bind(answer):
        calls.append(answer)
        return request.bind(answer)

    original, repaired, audit = bind_pair(replace(request, bind=bind), schema, text)
    expanded = PopulationReply(
        references=[invalid, _LINK.model_copy(update={"evidence": _CLAIM, "occurrence": 2}), intact],
        values=[nonliteral, _VALUE.model_copy(update={"evidence": f"{_CLAIM} in one"})],
    )
    assert calls == [text, expanded.model_dump_json()]
    assert original == request.bind(text)
    assert repaired == request.bind(expanded.model_dump_json())
    assert original.details["properties"] == []
    assert [r.span.quote for r in original.view.relationships] == [_NOTE]
    assert [r.span.quote for r in repaired.view.relationships] == [_CLAIM, _NOTE]
    assert repaired.details["rejections"] == ["reference/1/invalid_field_or_target", "value/1/unbound_value"]
    assert repaired.details["properties"][0]["normalized"] == 1
    assert audit == {
        "reply": json.loads(text), "reply_sha256": _digest(json.loads(text)), "conflicts": [],
        "edits": [
            {"kind": "reference", "ordinal": 2, "evidence": _CLAIM, "occurrence": 2},
            {"kind": "value", "ordinal": 2, "evidence": f"{_CLAIM} in one", "occurrence": 2},
        ],
    }


def test_earlier_duplicates_cannot_replace_later_accepted_citations_or_normalization():
    request, schema = _trial()
    link = _LINK.model_copy(update={"evidence": _CLAIM, "occurrence": 2})
    value = _VALUE.model_copy(update={"evidence": _NOTE})
    reply = PopulationReply(
        references=[_LINK.model_copy(update={"slot": 1}), _LINK, link, link],
        values=[_VALUE.model_copy(update={"normalized": 9}), _VALUE, value, value],
    )
    original, repaired, audit = bind_pair(request, schema, reply.model_dump_json())
    assert repaired == original == request.bind(reply.model_dump_json())
    assert original.details["properties"][0]["normalized"] == 1
    assert original.details["properties"][0]["evidence"]["quote"] == _NOTE
    assert original.details["rejections"][-1] == "value/4/duplicate_value"
    assert original.discovery is not None
    assert original.discovery.receipts[-1].reasons == ("duplicate_link",)
    assert audit["edits"] == []
    assert audit["conflicts"] == [
        {"kind": "reference", "ordinal": 2},
        {"kind": "value", "ordinal": 1},
        {"kind": "value", "ordinal": 2},
    ]


def test_ambiguous_and_nonliteral_seeds_remain_rejected_and_new_duplicates_use_the_binder():
    request, schema = _trial()
    reply = PopulationReply(
        references=[_LINK.model_copy(update={"evidence": "Cedar orbits", "occurrence": 1}),
                    _LINK.model_copy(update={"evidence": "not in message"}), _LINK, _LINK],
        values=[_VALUE.model_copy(update={"normalized": True}), _VALUE, _VALUE],
    )
    original, repaired, audit = bind_pair(request, schema, reply.model_dump_json())
    assert not original.view.relationships and not original.details["properties"]
    assert len(repaired.view.relationships) == len(repaired.details["properties"]) == 1
    assert repaired.discovery is not None
    assert repaired.discovery.receipts[-1].reasons == ("duplicate_link",)
    assert repaired.details["rejections"] == ["value/1/invalid_scalar", "value/3/duplicate_value"]
    assert [(e["kind"], e["ordinal"]) for e in audit["edits"]] == [
        ("reference", 3), ("reference", 4), ("value", 2), ("value", 3),
    ]
    assert audit["conflicts"] == []


def test_invalid_json_and_malformed_rows_cannot_be_salvaged_as_partial_answers():
    request, schema = _trial()
    with pytest.raises(ValueError, match="duplicate JSON key"):
        bind_pair(request, schema, '{"references":[],"values":[],"values":[]}')
    mixed = {"references": [_LINK.model_dump()], "values": [{**_VALUE.model_dump(), "slot": "1"}]}
    with pytest.raises(ValueError, match="values.0.slot"):
        bind_pair(request, schema, json.dumps(mixed))


def test_observation_drift_and_cross_source_bindings_fail_closed():
    request, schema = _trial()
    text = PopulationReply(references=[_LINK], values=[]).model_dump_json()
    changed = replace(request, observation={**request.observation, "fields": []})
    with pytest.raises(ValueError, match="observation"):
        bind_pair(changed, schema, text)

    def wrong_source(answer):
        result = request.bind(answer)
        if not result.view.relationships:
            return result
        source = result.view.source.model_copy(update={"source_id": "another"})
        return replace(result, view=result.view.model_copy(update={"source": source}))

    with pytest.raises(ValueError, match="Candidate source mismatch"):
        bind_pair(replace(request, bind=wrong_source), schema, text)


def test_semantic_changes_on_a_detached_copy_are_detected_even_for_equal_python_values(monkeypatch):
    request, schema = _trial()
    text = PopulationReply(references=[], values=[_VALUE]).model_dump_json()

    def change_type(compiler, reply):
        reply.values[0] = reply.values[0].model_copy(update={"normalized": True})
        return reply

    monkeypatch.setattr(population_binding, "repair", change_type)
    with pytest.raises(ValueError, match="proposal semantics"):
        bind_pair(request, schema, text)

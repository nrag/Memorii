"""Check full mention restoration with repeated names and detached specialist proposals."""
from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from belief_worlds import object_comparison
from belief_worlds.contextual_population import _verification_key
from belief_worlds.discovery_session import _digest
from belief_worlds.object_archive import Control
from belief_worlds.occurrence_archive import _receipt
from belief_worlds.occurrence_population import _bind, _restore, _supplement
from belief_worlds.population_trial import _request
from memorii.core.semantic_ingestion.proposition_mapping import Proposition
from memorii.core.semantic_ingestion.relationship_evidence import literal_span
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    FieldValue,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)
from test_mention_grouping import _mention, _message


@pytest.fixture
def population():
    source = _message("Rio. Luz. Sol. Sol dice que Rio presenta Luz y tiene 31 temas.")
    schema = BusinessSchema.parse(json.dumps({"objects": {
        "autor": {"references": {}, "values": {}},
        "obra": {"references": {}, "values": {}},
        "ciclo": {"references": {"presenta": ["obra"]}, "values": {"temas": "integer"}},
    }}))
    mentions = (_mention("Rio", 1, "ciclo"), _mention("Luz", 1, "obra"), _mention("Sol", 1, "autor"),
                _mention("Sol", 2, "autor"), _mention("Rio", 2, "ciclo"), _mention("Luz", 2, "obra"))
    full = SchemaPopulation.prepare(source, mentions, schema)
    reduced = SchemaPopulation.prepare(source, mentions[3:], schema)
    cited = {"owner": 2, "evidence": source.text.split(". ")[-1], "occurrence": 1,
             "polarity": "positive", "modality": "asserted", "attribution": 1}
    link = FieldReference.model_validate({**cited, "slot": 1, "target": 3})
    scalar = FieldValue.model_validate({**cited, "slot": 2, "value": "31", "normalized": 31, "value_occurrence": 1})
    reply = PopulationReply(references=[link], values=[scalar])
    return schema, full, reduced, reply


def test_restore_preserves_types_occurrences_attribution_and_order(population):
    schema, full, reduced, reply = population
    before, fixed, audit = _bind(reduced, schema, reply)
    assert fixed.discovery is not None and len(fixed.discovery.new_links) == 1
    prior = Control(reply, (before, fixed), audit, _verification_key(fixed.discovery), [])
    translated = _restore(reduced, full, reply)
    assert [(x.owner, x.target, x.attribution) for x in translated.references] == [(5, 6, 4)]
    _, result, _ = _bind(full, schema, translated, prior)
    assert result.view.relationships == fixed.view.relationships
    assert len(result.view.entities) == 6
    assert result.details["properties"] == [{**fixed.details["properties"][0], "owner": 5, "attribution": 4}]
    assert reply.values[0].owner == 2
    with pytest.raises(ValueError, match="changed the verified"):
        _bind(full, schema, reply, prior)


def test_restore_rejects_missing_span_changed_type_and_foreign_source(population):
    schema, full, reduced, reply = population
    wrong_type = SchemaPopulation.prepare(full.message, (*full.mentions[:-1], _mention("Luz", 2, "autor")), schema)
    for wrong in (wrong_type, SchemaPopulation.prepare(full.message, full.mentions[:-1], schema)):
        with pytest.raises(ValueError, match="missing typed operand"):
            _restore(reduced, wrong, reply)
    foreign = replace(full, message=full.message.model_copy(update={"source_id": "another"}))
    with pytest.raises(ValueError, match="across messages"):
        _restore(reduced, foreign, reply)


def test_replay_requires_the_same_completed_request(population):
    schema, full, reduced, reply = population
    req = _request(full.message, reduced.mentions, schema)
    row = {"input_digest": _digest(req.observation), "observation": req.observation,
           "outcome": "completed", "reply": reply.model_dump()}
    assert json.loads(_receipt(req, row)) == reply.model_dump()
    with pytest.raises(ValueError, match="does not belong"):
        _receipt(_request(full.message, full.mentions, schema), row)
    with pytest.raises(ValueError, match="does not belong"):
        _receipt(req, dict(row, outcome="malformed"))


def test_filtered_supplement_never_invents_an_answer_or_reuses_it_live(population):
    schema, full, reduced, reply = population
    translated = _restore(reduced, full, reply)
    joint = PopulationReply(references=[], values=translated.values)
    _, bound, _ = _bind(full, schema, joint)
    literal = literal_span(full.message.text, reply.references[0].evidence, 1)
    assert literal is not None
    plan = Mock(original=full, selected=bound.view, propositions=(Proposition(literal, ()),))
    runner = Mock(report={"mode": "offline"})
    audit = {}
    assert _supplement(runner, plan, joint, bound, [], audit) == joint
    assert _supplement(runner, plan, joint, bound, translated.references, audit) == translated
    runner.decide.assert_not_called()
    assert audit["targets_after"] == 1
    runner.report["mode"] = "live"
    runner.decide.return_value = None
    assert _supplement(runner, plan, joint, bound, translated.references, audit) is None
    assert audit["outcome"] == "incomplete"
    runner.decide.return_value = SimpleNamespace(details={"references": []})
    assert _supplement(runner, plan, joint, bound, translated.references, audit) == joint


def test_live_preserves_transport_authority(tmp_path):
    with pytest.raises(ValueError, match="cannot inject"):
        object_comparison.run(tmp_path, live=True, preserve_mentions=True, opener=Mock())

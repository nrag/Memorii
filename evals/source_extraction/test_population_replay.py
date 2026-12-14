"""Exercise the archived direct class without provider access or reviewed answers."""
from __future__ import annotations

import json
from copy import deepcopy

import pytest
from belief_worlds.diagnostic_requests import evidence
from belief_worlds.discovery_session import _digest
from belief_worlds.population_replay import _replay, run
from belief_worlds.population_trial import _request
from memorii.core.semantic_ingestion.relationship_prompts import PopulationReply
from memorii.core.semantic_ingestion.schema_population import BusinessSchema
from test_population_evidence import _compiler, _reference, _value


def _archive():
    compiler = _compiler()
    schema = BusinessSchema.parse(json.dumps({"objects": {
        "piece": {"references": {"features": ["performer"]}, "values": {"bells": "integer"}},
        "performer": {"references": {}, "values": {}},
    }}))
    request = _request(compiler.message, compiler.mentions, schema)
    edge, value = _reference(), _value()
    reply = PopulationReply(
        references=[edge.model_copy(update={"target": 2}), edge,
                    edge.model_copy(update={"evidence": "Nico doubts Opal features Lyra"}),
                    edge.model_copy(update={"evidence": "not quoted"})],
        values=[value, value.model_copy(update={"evidence": "Nico doubts Opal features Lyra tonight with seven",
                                                "occurrence": 2})],
    )
    case = json.loads(json.dumps(evidence(request.bind(reply.model_dump_json()))))
    link, = case["relationships"]
    case.update(extraction="completed", verification="completed", input_digest=_digest(request.observation),
                decisions=[{"member_id": link["member_id"], "verdict": "insufficient"}])
    return compiler.message, schema, case


def test_rejected_coordinates_do_not_supply_semantics_or_verifier_decisions():
    message, schema, case = _archive()
    frozen = deepcopy(case)
    views, details = _replay(message, case, schema)
    assert frozen == case
    assert details["proposed_links"] == 4 and details["bound_links"] == 1
    assert details["proposed_values"] == 2 and details["bound_values"] == 1
    first, last = details["coordinates"]
    assert first["reference"] == 2 and first["occurrence"] == 2
    assert message.text[slice(*first["window"])] == "Nico doubts Opal features Lyra tonight"
    assert last["reference"] == 4 and last["window"] is None
    assert not views["clipped"].result.relationships and not views["clipped"].fields
    assert views["restored"] == views["retained"]
    assert len(views["retained"].result.relationships) == 1
    assert len(views["retained"].fields) == 1
    assert not views["screened"].result.relationships
    assert views["screened"].fields == views["retained"].fields


def test_replay_checks_input_catalogue_occurrence_and_accounting():
    message, schema, case = _archive()
    for key, bad in (("input_digest", "stale"), ("proposed_references", 7), ("verification", "failed")):
        with pytest.raises(ValueError):
            _replay(message, {**case, key: bad}, schema)
    case["binding"]["rows"][0]["occurrence"] = 1
    with pytest.raises(ValueError, match="Stale evidence"):
        _replay(message, case, schema)


def test_offline_entrypoint_fails_closed_on_modified_comparison(tmp_path):
    from belief_worlds.population_replay import PIN

    saved = tmp_path / json.loads(PIN.read_bytes())["comparison"]
    saved.parent.mkdir()
    saved.write_text("{}")
    with pytest.raises(ValueError, match="modified offline input"):
        run(tmp_path)

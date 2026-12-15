"""A synthetic catalogue exercises the direct comparison without any provider or reviewed data."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from belief_worlds import object_comparison as runner
from belief_worlds.contextual_population import _verification_key
from belief_worlds.object_archive import Control
from belief_worlds.object_population import (
    grouping_request,
    missing_pages,
    value_request,
)
from belief_worlds.object_trial import _links, _publish
from belief_worlds.population_binding import bind_pair
from memorii.core.semantic_ingestion.mention_grouping import MentionGrouping
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)
from test_mention_grouping import _mention, _message


@pytest.fixture()
def sample():
    msg = _message("Sol presenta Mar y Voz. Sol tiene 31 temas.")
    schema = BusinessSchema.parse(json.dumps({"objects": {
        "ciclo": {"references": {f"pieza_{i}": ["obra"] for i in range(13)}, "values": {"temas": "integer"}},
        "obra": {"references": {}, "values": {}},
    }}))
    mentions = (_mention("Sol", label="ciclo"), _mention("Mar", label="obra"), _mention("Voz", label="obra"))
    compiler = SchemaPopulation.prepare(msg, mentions, schema)
    req = runner.trial._request(msg, mentions, schema)
    link = FieldReference(owner=1, slot=1, target=2, evidence="Sol presenta Mar", occurrence=1,
                          attribution=None, polarity="positive", modality="asserted")
    joint = PopulationReply(references=[link], values=[])
    original, fixed, repair = bind_pair(req, schema, joint.model_dump_json())
    return compiler, req, schema, joint, original, fixed, repair


def test_explicit_questions_keep_siblings_and_revisit_rejected_candidates(sample):
    compiler, req, schema, joint, _, fixed, _ = sample
    pages = missing_pages(compiler, joint, fixed)
    assert [len(p.questions) for p in pages] == [12, 1]
    triples = [(q.owner, q.slot, t) for p in pages for q in p.questions for t in q.targets]
    assert len(triples) == len(set(triples)) == 25
    assert (1, 1, 2) not in triples and (1, 1, 3) in triples
    bad = PopulationReply(references=[joint.references[0].model_copy(update={"evidence": "absent"})], values=[])
    _, rejected, _ = bind_pair(req, schema, bad.model_dump_json())
    assert missing_pages(compiler, bad, rejected)[0].questions[0].targets == (2, 3)


def test_missing_page_withholds_the_treatment(sample):
    compiler, _, _, joint, _, fixed, _ = sample
    trial = Mock()
    trial.decide.side_effect = [SimpleNamespace(details={"references": []}), None]
    audit = {}
    assert _links(trial, compiler, fixed.view, joint, fixed, "relationships", None, audit) is None
    assert audit["outcome"] == "incomplete" and trial.decide.call_count == 2


def test_scalar_request_uses_only_values_and_rebinds_the_original_slot(sample):
    compiler, req, schema, joint, _, fixed, _ = sample
    ask = value_request(compiler, fixed.view)
    ask.check()
    fields = ask.observation["fields"]
    assert isinstance(fields, list) and [v["name"] for v in fields] == ["temas"]
    value = {"owner": 1, "slot": 1, "value": "31", "value_occurrence": 1, "normalized": 31,
             "evidence": compiler.message.text, "occurrence": 1, "attribution": None,
             "modality": "asserted", "polarity": "positive"}
    raw = {"references": [], "values": [value, dict(value, owner=2), dict(value, value="1", normalized=1)]}
    out = ask.bind(json.dumps(raw)).details
    assert out["rejected"] == [[2, "invalid_scalar_owner_or_slot"], [3, "unbound_or_ambiguous_value"]]
    assert out["values"] == [dict(value, slot=14)]
    combined = {**joint.model_dump(), "values": out["values"]}
    _, candidate, _ = bind_pair(req, schema, json.dumps(combined))
    assert candidate.details["properties"][0]["normalized"] == 31
    assert candidate.view.relationships == fixed.view.relationships
    # The same name in a second sentence cannot replace the selected occurrence.
    combined["values"][0]["evidence"] = "Sol tiene 31 temas"
    _, other, _ = bind_pair(req, schema, json.dumps(combined))
    assert other.details["rejections"] == ["value/1/owner_outside_claim"]
    with pytest.raises(ValueError, match="outside scalar"):
        ask.bind(json.dumps(combined))


def test_verdict_reuse_requires_the_exact_batch(sample):
    compiler, req, schema, joint, first, fixed, repair = sample
    key = compiler.message.source_id
    verdict = {"member_id": fixed.discovery.new_links[0].member_id, "verdict": "unsupported"}
    control = Control(joint, (first, fixed), repair, _verification_key(fixed.discovery), [verdict])
    trial = Mock(report={"mode": "controlled", "cases": {key: {"properties": {}, "relationships": {}}}},
                 stages={s: {a: {} for a in runner.ARMS} for s in ("original", "repaired", "screened")})
    _publish(trial, key, "properties", (first, fixed), repair, control)
    assert not trial.stages["screened"]["properties"][key].relationships
    trial.publish.assert_not_called()
    changed = PopulationReply(references=[joint.references[0].model_copy(
        update={"target": 3, "evidence": "Sol presenta Mar y Voz"})], values=[])
    before, after, audit = bind_pair(req, schema, changed.model_dump_json())
    _publish(trial, key, "relationships", (before, after), audit, control)
    trial.publish.assert_called_once()
    assert key not in trial.stages["screened"]["relationships"]


def test_group_receipt_preserves_original_occurrences_and_rejects_wrong_ordinal():
    source = _message("Nube Clara. Clara.")
    req = grouping_request(MentionGrouping(source, (_mention("Nube Clara"), _mention("Clara"), _mention("Clara", 2))))
    req.check()
    row = {"representative": 1, "aliases": [2], "evidence": "Nube Clara", "occurrence": 1}
    got = req.bind(json.dumps({"groups": [row]}))
    assert got.details["reply"]["groups"] == [row]
    mentions = req.observation["mentions"]
    assert isinstance(mentions, list) and len(mentions) == 3
    assert [e.span.quote for e in got.view.entities] == ["Nube Clara", "Clara"]
    with pytest.raises(ValueError):
        req.bind(json.dumps({"groups": [dict(row, aliases=[3])]}))


def test_live_runner_refuses_injected_transport(tmp_path):
    with pytest.raises(ValueError, match="cannot inject"):
        runner.run(tmp_path, live=True, opener=Mock())


def test_sharing_includes_prior_attempts_only_for_the_identical_claim_batch():
    first = {"source": "sample", "stage": "verify", "input_digest": "same", "claims_digest": "typed",
             "outcome": "interrupted", "consumers": ["relationships"]}
    last = {**first, "outcome": "completed", "consumers": ["relationships", "combined"]}
    other = {**first, "claims_digest": "different"}
    receipt = runner._shared_attempts([first, last, other])
    assert len(receipt) == 3 and receipt[0]["consumers"] == last["consumers"]
    assert receipt[0]["outcome"] == "interrupted"
    assert receipt[2] == other and first["consumers"] == ["relationships"]


def test_resume_cannot_overlap_a_running_trial(tmp_path):
    fcntl = pytest.importorskip("fcntl")
    report = tmp_path / "comparison.json"
    report.touch()
    (tmp_path / "progress.json").touch()
    with (tmp_path / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(ValueError, match="already running"):
            runner.run(tmp_path, live=True, resume=report)

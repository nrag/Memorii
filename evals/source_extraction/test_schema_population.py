"""Exercise the direct class and live transport boundary with synthetic responses only."""
from __future__ import annotations

import json
from dataclasses import replace
from io import BytesIO
from unittest.mock import Mock

import pytest
from belief_worlds import population_trial as trial
from belief_worlds.diagnostic_archive import Cohort, score
from belief_worlds.diagnostic_inputs import strict_sources
from belief_worlds.situation_comparison import _labels, _messages
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    render_relationship,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)


def _schema():
    return BusinessSchema.parse(trial.SCHEMA.read_text())


def _cohort():
    messages, labels = _messages(), _labels()
    reviews = strict_sources(messages, labels, "Synthetic")
    empty = {k: x.untyped.expanded.model_copy(update={"entities": ()}) for k, x in reviews.items()}
    return Cohort(messages, 25, "controlled", "Synthetic", labels, reviews, empty, empty, {})


@pytest.fixture(scope="module")
def cohort():
    return _cohort()


def _local(monkeypatch, cohort):
    monkeypatch.setattr(trial, "load", lambda _: cohort)
    baseline = score(cohort.labels, cohort.messages, cohort.baseline)
    monkeypatch.setattr(trial, "_baseline", lambda *_: {"E0": baseline})
    monkeypatch.setattr(trial, "_control", lambda *_: {"bound": baseline, "screened": baseline})
    monkeypatch.setattr(trial, "_private_key", lambda: pytest.fail("Unexpected live credentials"))


def test_only_data_from_the_source_catalogue_and_static_definition_reach_model(cohort):
    schema = _schema()
    original = trial._batch(cohort, schema)
    stripped = {k: replace(review, links=(), inferred=(), referents=()) for k, review in cohort.reviews.items()}
    variant = trial._batch(replace(cohort, reviews=stripped, labels={}), schema)
    assert len(original) == 27
    for key, request in original.items():
        wire = json.loads(render_relationship(request.stage, request.observation).user)
        assert wire == variant[key].observation
        assert set(wire) == {"source_text", "observed_at", "mentions", "fields"}
        assert not request.past
        assert all(set(m) == {"index", "label", "occurrence", "quote"} for m in wire["mentions"])
        assert all(set(f) == {"index", "owner_type", "name", "scalar", "targets"} for f in wire["fields"])
        for name in {m["label"] for m in wire["mentions"]}:
            obj = schema.objects[name]
            assert {f["name"] for f in wire["fields"] if f["owner_type"] == name} == set(obj.references) | set(obj.values)
    with pytest.raises(ValueError):
        render_relationship("populate", {**next(iter(original.values())).observation, "answers": []})


def test_unseen_vocabulary_owner_types_force_and_literal_binding(cohort):
    from hashlib import sha256
    original = next(iter(cohort.messages.values()))
    text = "Ada cedió Iris a Sol. Iris vale 8."
    message = original.model_copy(update={"text": text, "digest": sha256(text.encode()).hexdigest()})
    schema = BusinessSchema.parse(json.dumps({"objects": {
        "work": {"references": {"transferred_to": ["collector"]}, "values": {"price": "integer"}},
        "collector": {"references": {}, "values": {}},
    }}))
    mentions = tuple(CatalogueMention(quote=q, occurrence=i, label=t)
                     for q, i, t in (("Iris", 1, "work"), ("Sol", 1, "collector"), ("Iris", 2, "work")))
    population = SchemaPopulation.prepare(message, mentions, schema)
    slots = {f.name: i for i, f in enumerate(population.fields, 1)}
    edge = {"owner": 1, "slot": slots["transferred_to"], "target": 2, "evidence": "Ada cedió Iris a Sol",
            "occurrence": 1, "attribution": None, "polarity": "positive", "modality": "reported"}
    value = {"owner": 3, "slot": slots["price"], "value": "8", "value_occurrence": 1, "normalized": 8,
             "evidence": "Iris vale 8", "occurrence": 1, "attribution": None, "polarity": "positive",
             "modality": "questioned"}
    payload = {"references": [edge, {**edge, "owner": 2}, {**edge, "target": 3},
                              {**edge, "owner": 3}, {**edge, "slot": 200}],
               "values": [value, {**value, "normalized": True}, {**value, "value": "9"},
                          {**value, "owner": 1}, {**value, "attribution": 2}, value]}
    result = population.bind(json.dumps(payload))
    link, = result.discovery.new_links
    assert (link.predicate, link.modality, link.qualification) == ("transferred_to", "reported", "unverified")
    assert link.subject == result.discovery.combined.entities[0].reference
    assert result.discovery.receipts[-1].reasons == ("subject_outside_claim",)
    prop, = result.properties
    assert (prop.field, prop.owner, prop.normalized, prop.modality) == ("price", 3, 8, "questioned")
    assert len(result.rejections) == 8
    with pytest.raises(ValueError):
        population.bind(json.dumps({"references": [{**edge, "predicate": "invented"}], "values": []}))
    with pytest.raises(ValueError):
        population.bind(json.dumps({"references": [], "values": [{**value, "slot": True}]}))
    with pytest.raises(ValueError):
        BusinessSchema.parse('{"objects":{},"objects":{}}')
    with pytest.raises(ValueError):
        BusinessSchema.parse('{"objects":{"work":{"values":{},"references":{"to":["undeclared"]}}}}')


def _answers(observation, example, *, expand):
    # This test double deliberately has the answers. It must never be selectable by the operator.
    refs, values = [], []
    review = example["expected"]
    assert example["text"] == observation["source_text"]
    ordered = sorted(review["entities"], key=lambda x: (x["mention"]["start"], x["mention"]["end"]))
    indexes = {x["id"]: i for i, x in enumerate(ordered, 1)}
    slots = {(x["owner_type"], x["name"]): x["index"] for x in observation["fields"]}
    for field in review["relationships"] + review["properties"]:
        owner = indexes[field["subject_id"]]
        slot = slots[ordered[owner-1]["type"], field["predicate"]]
        proof = field["evidence"]["text"]
        occurrence = example["text"][:field["evidence"]["start"]].count(proof)+1
        row = {"owner": owner, "slot": slot, "evidence": proof, "occurrence": occurrence,
               "attribution": indexes.get(field.get("attributed_to_id")), "polarity": field.get("polarity", "positive"),
               "modality": field.get("commitment", "asserted")}
        if "object_id" in field:
            refs.append(dict(row, target=indexes[field["object_id"]]))
        else:
            if expand:
                row.update(evidence=example["text"], occurrence=1)
            norm = field["value"]
            values.append(dict(row, value=proof, value_occurrence=occurrence,
                               normalized=None if isinstance(norm, list) else norm))
    return {"references": refs, "values": values}


def controlled(labels, calls, *, expand=True, bad_call=None, mutate=None):
    examples = {m["text"]: m for m in labels["messages"]}

    def respond(request, timeout):
        assert request.get_header("Authorization") == "Bearer controlled" and timeout > 0
        payload = json.loads(request.data)
        assert payload["model"] == trial.MODEL.slug
        assert payload["response_format"]["json_schema"]["strict"] is True
        obs = json.loads(payload["messages"][1]["content"])
        calls.append(obs)
        if "fields" in obs:
            assert set(obs) == {"source_text", "observed_at", "mentions", "fields"}
            example = examples[obs["source_text"]]
            answer = _answers(obs, example, expand=expand)
            if mutate:
                mutate(example["id"], obs, answer)
        else:
            assert set(obs) == {"source_text", "relationships"}
            flags = dict.fromkeys(("grounding", "direction", "meaning", "force", "attribution",
                                   "identity", "temporal", "conflict"), False)
            answer = {"decisions": [{**flags, "index": row["index"], "verdict": "insufficient", "evidence": None}
                                    for row in obs["relationships"]]}
        return BytesIO(json.dumps({
            "model": payload["model"], "usage": {"prompt_tokens": 17, "completion_tokens": 12, "cost": 0.001},
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant",
                         "content": json.dumps({} if bad_call == len(calls) else answer)}}],
        }).encode())

    opener = Mock()
    opener.open.side_effect = respond
    return opener


def test_cohort_projection_and_graph_queries(tmp_path, monkeypatch, cohort):
    _local(monkeypatch, cohort)
    calls = []
    path = trial.run(tmp_path, opener=controlled(cohort.labels, calls))
    report = json.loads(path.read_bytes())
    assert report["mode"] == "controlled" and report["status"] == "complete"
    assert not report["live_targets_met"]
    assert len(calls) == report["cost"]["dispatches"]
    assert len([c for c in calls if "fields" in c]) == 27
    assert report["binding"]["speaker_outside_claim"] == 5
    assert report["stages"]["bound"]["metrics"]["directed_matches"] == 141
    assert report["stages"]["screened"]["metrics"]["directed_matches"] == 0
    assert report["scalars"]["counts"]["expected"] == 90 and report["scalars"]["matches"] == 88
    graph = report["graph"]
    assert graph["correct"] == graph["expected"] == graph["measured"] == 26
    assert graph["false_clearances"] == 0
    assert graph["checks_measured"] == graph["checks_expected"] == 12
    a, b = list(cohort.messages)[-2:]
    for current, sibling in ((a, b), (b, a)):
        state = graph["snapshots"][current]
        assert state["deliveries"] == 26 and graph["snapshots"]["opening"]["deliveries"] == 25
        assert sibling not in {n["citation"]["source_id"] for n in state["entities"]}
        assert sibling not in {n["source"] for n in state["properties"]}
    assert report["screened_graph"]["correct"] < graph["correct"]


def test_unsupported_opening_clearance_cannot_pass_on_high_aggregate_scores(tmp_path, monkeypatch, cohort):
    _local(monkeypatch, cohort)

    def mutate(key, obs, answer):
        if key not in {"release-status", "fern-wash-requests-1400"}:
            return
        roles = {m["label"]: m["index"] for m in obs["mentions"]}
        slots = {(f["owner_type"], f["name"]): f["index"] for f in obs["fields"]}
        claim = {"evidence": obs["source_text"], "occurrence": 1, "attribution": None,
                 "modality": "asserted", "polarity": "positive"}
        if key == "release-status":
            for row in answer["values"]:
                if row["slot"] == slots["release_record", "signature_status"]:
                    row["normalized"] = "Signed"
            answer["references"].append({**claim, "slot": slots["release_record", "signed_by"],
                                         "owner": roles["release_record"], "target": roles["person"]})
        else:
            answer["values"].append({**claim, "slot": slots["delivery", "status"], "owner": roles["delivery"],
                                     "value": "cleared", "value_occurrence": 1, "normalized": "Ready for delivery"})

    path = trial.run(tmp_path, opener=controlled(cohort.labels, [], mutate=mutate))
    report = json.loads(path.read_bytes())
    assert report["graph"]["correct"] == 25
    assert report["graph"]["false_clearances"] == 3
    assert not report["targets"]["false_clearances"]["met"]
    assert all(t["met"] for k, t in report["targets"].items() if k != "false_clearances")


def test_bad_reply_preserves_exclusions_offline_never_dispatches(tmp_path, monkeypatch, cohort):
    _local(monkeypatch, cohort)
    assert json.loads(trial.run(tmp_path).read_bytes())["cost"]["dispatches"] == 0
    with pytest.raises(ValueError, match="inject"):
        trial.run(tmp_path, live=True, opener=Mock())
    calls = []
    with pytest.raises(SystemExit, match="Partial"):
        trial.run(tmp_path, opener=controlled(cohort.labels, calls, bad_call=1))
    report = json.loads(next(tmp_path.glob("population-controlled.*/comparison.json")).read_bytes())
    assert report["stages"]["bound"]["excluded"] == [next(iter(cohort.messages))]
    assert report["graph"]["accuracy"] is None and report["graph"]["false_clearances"] is None
    assert report["status"] == "partial" and not report["live_targets_met"]

"""Four isolated direct extraction arms. Only the provider boundary is replaced."""

from __future__ import annotations

import json
from collections import Counter
from hashlib import sha256
from types import SimpleNamespace

import pytest
from belief_worlds import situation_comparison as trial
from memorii.core.semantic_ingestion.situation_extraction import (
    SituationExtractor,
    parse_vocabulary,
)

DOMAIN = "Sound installations"
GUIDE = {
    "concepts": [
        {"name": "resonator", "meaning": "An object that resonates", "fields": ["pitch"]},
        {"name": "cavity", "meaning": "An interior space", "fields": []},
    ],
    "roles": [{"subject": "resonator", "predicate": "encloses", "object": "cavity",
               "meaning": "The interior is surrounded by the object"}],
}


def _source(text):
    original = next(iter(trial._messages().values()))
    return original.model_copy(update={"text": text, "language": "es", "digest": sha256(text.encode()).hexdigest()})


def _mention(quote, occurrence=1):
    return {"quote": quote, "occurrence": occurrence, "label": "unseen_term"}


def _proof(text):
    return {"evidence": text, "occurrence": 1, "polarity": "negative",
            "modality": "reported", "attribution": None}


def _reply(text, joint):
    left, right = text.split()[:2]
    mentions = [_mention(left), _mention(right)]
    prop = {**_proof(text), "value": right, "field": "tone", "value_occurrence": 1}
    claim = {**_proof(text), "predicate": "new_relation"}
    if joint:
        return {"mentions": mentions, "situations": [
            {"focus": 2, "roles": [{**claim, "participant": 1, "reverse": True}], "properties": [prop]},
        ]}
    return {"mentions": mentions, "relationships": [{**claim, "subject": 1, "object": 2}],
            "properties": [{**prop, "subject": 2}]}


def test_projection_is_lossless_for_new_roles_overlaps_repeats_and_force():
    source = _source("El laúd no es el laúd azul.")
    guide = parse_vocabulary(json.dumps(GUIDE))
    answers = []
    for joint in (False, True):
        extractor = SituationExtractor(DOMAIN, joint, guide)
        wire = _reply(source.text, joint)
        wire["mentions"] = [_mention("laúd", 2), _mention("laúd azul")]
        graph = extractor.bind(source, json.dumps(wire))
        assert graph.positions == (1, 2) and graph.groups == (((2, 1, 1),) if joint else ())
        assert graph.properties[0].owner == 2
        result = graph.discovery.combined
        assert result.entities[0].span.start == source.text.rindex("laúd")
        edge, = result.relationships
        assert edge.predicate == "new_relation" and edge.qualification == "unverified"
        assert edge.modality == "reported" and edge.polarity == "negative"
        assert edge.subject == result.entities[0].reference and edge.object == result.entities[1].reference
        answers.append(result)
    assert answers[0] == answers[1]


def test_invalid_positions_do_not_shift_surviving_mentions_or_repair_bad_citations():
    source = _source("Luz observa tres lunas.")
    wire = _reply(source.text, False)
    wire["mentions"].insert(0, _mention("absent"))
    link = {**wire["relationships"][0], "subject": 2, "object": 3}
    wire["relationships"].extend([
        link, {**link, "evidence": "Luz"}, {**link, "attribution": 1}, {**link, "evidence": "fiction"},
    ])
    wire["properties"][0]["value"] = "absent"
    graph = SituationExtractor(DOMAIN, False).bind(source, json.dumps(wire))
    assert graph.positions == (None, 1, 2)
    assert graph.rejected == ("invalid_span", "relationship/1/unbound_reference",
                              "relationship/4/unbound_reference", "property/1/unbound_evidence")
    assert not graph.properties and len(graph.discovery.new_links) == 1
    assert graph.discovery.rejections == ("object_outside_claim", "nonliteral_evidence")


def test_unknown_focus_and_bad_guide_fail_closed():
    source = _source("La clave cambia.")
    wire = _reply(source.text, True)
    wire["situations"][0]["focus"] = 3
    graph = SituationExtractor(DOMAIN, True).bind(source, json.dumps(wire))
    assert not graph.discovery.new_links and not graph.properties
    with pytest.raises(ValueError):
        parse_vocabulary(json.dumps({**GUIDE, "concepts": GUIDE["concepts"][:1]}))
    with pytest.raises(ValueError):
        parse_vocabulary('{"concepts":[],"concepts":[],"roles":[]}')
    with pytest.raises(ValueError):
        SituationExtractor(DOMAIN, True).observation(source.model_copy(update={"text": "changed"}))
    with pytest.raises(ValueError):
        SituationExtractor(DOMAIN, True).bind(source, json.dumps({**wire, "unexpected": True}))


def _sdk(calls, *, fail_at=None):
    def create(**request):
        assert not request["store"] and request["text"]["format"]["strict"]
        wire = json.loads(request["input"][-1]["content"][0]["text"])
        schema = request["text"]["format"]["schema"]["properties"]
        if "concepts" in schema:
            assert not calls and wire == {"domain": DOMAIN}
            answer = GUIDE
            kind = "preparation"
        elif "decisions" in schema:
            assert set(wire) == {"source_text", "relationships"}
            decision = dict.fromkeys(("grounding", "direction", "meaning", "force", "attribution",
                                      "identity", "temporal", "conflict"), False)
            answer = {"decisions": [{**decision, "index": 1, "verdict": "insufficient", "evidence": None}]}
            kind = "verify"
        else:
            assert set(wire) == {"domain", "source_text", "vocabulary"} and wire["domain"] == DOMAIN
            joint = "situations" in schema
            if wire["vocabulary"] is not None:
                assert wire["vocabulary"] == GUIDE
            kind = ("combined" if joint else "schema") if wire["vocabulary"] else ("joint" if joint else "control")
            answer = _reply(wire["source_text"], joint)
        calls.append((kind, wire.get("source_text")))
        return SimpleNamespace(status="completed", model="wrong" if len(calls) == fail_at else request["model"],
                               output=[], output_text=json.dumps(answer),
                               usage=SimpleNamespace(input_tokens=20, output_tokens=10))

    def sdk(**options):
        assert options["max_retries"] == 0
        return SimpleNamespace(responses=SimpleNamespace(create=create))

    return sdk


def test_full_direct_cohort_has_one_independent_guide_and_paired_strict_scores(tmp_path, monkeypatch):
    calls = []
    original = trial._labels

    def scoring_only():
        assert len(calls) == 217
        return original()

    monkeypatch.setattr(trial, "_labels", scoring_only)
    output = trial.run(DOMAIN, tmp_path, sdk=_sdk(calls))
    report = json.loads(output.read_text())
    assert report["status"] == "complete" and report["mode"] == "controlled"
    assert report["vocabulary_coverage"]["entities"]["expected_rows"] == 184
    assert report["vocabulary_coverage"]["relationships"]["expected_rows"] == 146
    assert report["cost"]["dispatches"] == 217 and report["cost"]["input_tokens"] == 4340
    for name in trial.ARMS:
        assert report["by_arm"][name]["dispatches"] == 54
        assert [text for kind, text in calls if kind == name] == [m.text for m in trial._messages().values()]
    assert Counter(kind for kind, _ in calls)["verify"] == 108
    for stage, expected in (("bound", 27), ("screened", 0)):
        scores = report["stages"][stage]
        assert len(scores["compared"]) == 27 and not scores["excluded"]
        assert len(scores["contrasts"]) == 5
        for arm in scores["arms"].values():
            metrics = arm["metrics"]
            assert (metrics["entities"]["expected"], metrics["relationships"]["expected"]) == (184, 146)
            assert metrics["directed_predictions"] == expected
            assert metrics["relationships"]["exact_citation_and_qualified"] == 0


@pytest.mark.parametrize("fail_at", [1, 3])
def test_bad_model_stops_and_reports_partial_without_fallback(tmp_path, fail_at):
    calls = []
    with pytest.raises(SystemExit, match="envelope_or_model"):
        trial.run(DOMAIN, tmp_path, sdk=_sdk(calls, fail_at=fail_at))
    report = json.loads(next(tmp_path.glob("*/comparison.json")).read_text())
    assert report["status"] == "partial" and report["cost"]["dispatches"] == fail_at
    assert len(report["stages"]["screened"]["excluded"]) == 27
    assert not report["stages"]["screened"]["arms"]

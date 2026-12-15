"""Direct component checks with independent labels and a controlled model boundary."""

from __future__ import annotations

import json
from dataclasses import replace
from hashlib import sha256

import pytest
from belief_worlds import contextual_population as runner
from belief_worlds.contextual_mentions import (
    ARMS,
    BASE,
    BOTH,
    EXPAND,
    FILTER,
    catalogue,
    select,
)
from belief_worlds.contextual_projection import project
from belief_worlds.contextual_scores import _one_endpoint, score_fields
from belief_worlds.diagnostic_inputs import Reviewed
from memorii.core.semantic_ingestion.belief_entity_contracts import SourceSpan
from memorii.core.semantic_ingestion.participant_typing import _view
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    Link,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)
from test_population_verification import _discovery
from test_schema_population import _cohort, controlled


@pytest.fixture(scope="module")
def cohort():
    return _cohort()


def test_boundaries_preserve_declared_and_abstained_occurrences(cohort):
    text = "Ada, Ada, Ada."
    message = next(iter(cohort.messages.values())).model_copy(
        update={"text": text, "digest": sha256(text.encode()).hexdigest()})

    def at(start, end):
        return SourceSpan(start=start, end=end, quote=text[start:end])

    one, two, three, phrase = at(0, 3), at(5, 8), at(10, 13), at(0, 8)
    original = _view(message, {one: "author", two: None, phrase: "ensemble"})
    other = _view(message, {one: "other", two: "author", three: "author"})
    extra = _view(message, {three: None})
    empty = _view(message, {})
    group = select(message, original, other, empty, extra, extra)
    assert group[BASE] is original
    assert [e.span for e in group[EXPAND].entities] == [one, phrase, two, three]
    assert [(e.span, e.proposed_type) for e in group[FILTER].entities] == [(one, "author")]
    assert [(e.span, e.proposed_type) for e in group[BOTH].entities] == [(one, "author"), (three, "author")]
    assert catalogue(message, group[BOTH])[1].occurrence == 3
    assert select(message, original, other, empty, extra, empty)[EXPAND] == original
    with pytest.raises(ValueError):
        select(message, original, other, empty, extra, next(iter(cohort.baseline.values())))


def test_replay_moves_owner_target_slot_and_speaker_as_a_unit(cohort):
    text = "Ada, Ada, Ada."
    message = next(iter(cohort.messages.values())).model_copy(
        update={"text": text, "digest": sha256(text.encode()).hexdigest()})
    schema = BusinessSchema.parse(json.dumps({"objects": {
        "artist": {"references": {"mentored": ["artist"]}, "values": {"year": "integer"}},
        "act": {"references": {}, "values": {"name": "text"}},
    }}))
    a, b, c = (CatalogueMention(quote="Ada", label="artist", occurrence=i) for i in (1, 2, 3))
    extra = CatalogueMention(quote="Ada, Ada", label="act", occurrence=1)
    old = SchemaPopulation.prepare(message, (a, b, c), schema)
    new = SchemaPopulation.prepare(message, (a, extra, b, c), schema)
    common = {"owner": 2, "evidence": text, "occurrence": 1, "attribution": 1,
              "modality": "reported", "polarity": "positive"}
    reply = PopulationReply.model_validate({
        "references": [dict(common, target=3, slot=1)],
        "values": [dict(common, value="Ada", value_occurrence=3, normalized=None, slot=2)],
    })
    mapped, omissions = project(old, new, reply)
    assert not omissions
    link, = mapped.references
    assert (link.owner, link.target, link.attribution, link.slot) == (3, 4, 1, 2)
    assert (mapped.values[0].slot, mapped.values[0].owner) == (3, 3)
    assert project(new, old, mapped) == (reply, {})
    for missing, reason, count in ((a, "attribution", 2), (b, "owner", 2), (c, "target", 1)):
        skipped = SchemaPopulation.prepare(message, tuple(m for m in old.mentions if m != missing), schema)
        reduced, losses = project(old, skipped, reply)
        assert losses == {reason: count}
        assert not reduced.references
    with pytest.raises(ValueError, match="across messages"):
        project(old, replace(new, message=next(iter(cohort.messages.values()))), reply)


def test_scalar_alignment_uses_typed_occurrence_and_keeps_unmatched_rows(cohort):
    k, m = next(iter(cohort.messages.items()))
    first, second = cohort.reviews[k].typed.slots[:2]
    view = _view(m, {first.span: "unrelated", second.span: second.proposed_type})
    props = [{"owner": 1, "attribution": None}, {"owner": 2, "attribution": 1}]
    assert score_fields(cohort, k, view, props) == [{"owner": -1, "attribution": None}, {"owner": 2, "attribution": -1}]
    assert props[1] == {"owner": 2, "attribution": 1}
    single = _view(m, {second.span: second.proposed_type})
    assert score_fields(cohort, k, single, props[:1])[0]["owner"] == 2
    with pytest.raises(ValueError, match="Invalid predicted"):
        score_fields(cohort, k, single, props)


def test_partial_edges_require_the_same_meaning_and_count_each_side_once():
    graph = _discovery(slots=(1,))
    prediction, = graph.new_links
    expected = Link(subject=2, object=3, predicate=prediction.predicate, attribution=1, occurrence=2,
                    evidence=prediction.span.quote, polarity=prediction.polarity, modality=prediction.modality)
    view = graph.combined
    left = expected.model_copy(update={"object": 1})
    right = expected.model_copy(update={"subject": 1})

    def counts(links, statuses, result=view):
        review = Reviewed(graph.catalogue, graph.catalogue, links, (), ())
        return _one_endpoint(review, result, [{"verdict": v} for v in statuses])

    missing = "missing_relationship"
    assert counts((left,), [missing]) == counts((right,), [missing]) == (1, 0)
    assert counts((left, right), [missing, missing]) == (1, 0)
    assert counts((left, expected), [missing, "citation_differs"]) == (0, 0)
    assert counts((expected.model_copy(update={"subject": 3, "object": 2}),), [missing]) == (0, 0)
    for change in ({"predicate": "other"}, {"attribution": None}, {"polarity": "positive"}, {"modality": "asserted"}):
        assert counts((left.model_copy(update=change),), [missing]) == (0, 0)
    no_link = view.model_copy(update={"entities": view.entities[:2], "relationships": ()})
    assert counts((expected,), ["missing_endpoint"], no_link) == (0, 1)


def test_offline_only_projection_uses_no_provider_and_counts_empty_sources(tmp_path, monkeypatch, cohort):
    empty = cohort.baseline
    monkeypatch.setattr(runner, "load", lambda _: cohort)
    monkeypatch.setattr(runner, "inputs", lambda *_: {a: empty for a in ARMS})
    monkeypatch.setattr(runner, "assisted_replies", lambda *_: {})
    monkeypatch.setattr(runner, "_private_key", lambda: pytest.fail("Unexpected credentials"))
    monkeypatch.setattr(runner, "Gateway", lambda *_: pytest.fail("Unexpected gateway"))
    report = json.loads(runner.run(tmp_path).read_bytes())
    assert report["status"] == "complete" and report["mode"] == "offline"
    assert report["cost"]["dispatches"] == 0
    for arm in ARMS:
        stages = report["arms"][arm]["stages"]
        assert set(stages) == {"original", "repaired"}
        assert len(stages["repaired"]["compared"]) == len(cohort.messages)
        assert stages["repaired"]["scalars"]["counts"]["expected"] == 90
        assert stages["repaired"]["graph"]["measured"] == 0
        metrics = report["arms"][arm]["standard_metrics"]["repaired"]
        assert metrics["messages"] == len(cohort.messages)
        for group in ("entities", "mentions", "relationships", "properties"):
            assert metrics[group]["precision"] is None and metrics[group]["recall"] == 0
        assert metrics["relationships"]["one_endpoint"] == 0


@pytest.mark.parametrize("bad_call", [None, 1])
def test_verifier_reuse_excludes_unrelated_mentions_and_preserves_each_view(cohort, bad_call):
    message = next(iter(cohort.messages.values()))
    text = "Mia met Ugo. Tia joined them."
    message = message.model_copy(update={"text": text, "digest": sha256(text.encode()).hexdigest()})
    schema = BusinessSchema.parse(json.dumps({"objects": {
        "author": {"references": {"knows": ["author"]}, "values": {}},
    }}))
    people = tuple(CatalogueMention(quote=name, occurrence=1, label="author") for name in ("Mia", "Ugo", "Tia"))
    row = {"owner": 1, "target": 2, "slot": 1, "attribution": None, "evidence": "Mia met Ugo",
           "occurrence": 1, "polarity": "positive", "modality": "asserted"}

    def graph(n, **kwargs):
        obj = SchemaPopulation.prepare(message, people[:n], schema)
        return obj.bind(json.dumps({"references": [{**row, **kwargs}], "values": []})).discovery

    first, second = graph(2), graph(3)
    assert runner._verification_key(first) == runner._verification_key(second)
    assert runner._verification_key(first) != runner._verification_key(graph(2, evidence=text))
    assert runner._verification_key(first) != runner._verification_key(graph(2, polarity="negative"))
    calls = []
    gateway = runner.Gateway(runner.trial.MODEL, runner.VERIFICATION_EFFORT,
                             controlled(cohort.labels, calls, bad_call=bad_call))
    prompts = {"verify": runner.context_contract("verify").registration_digest}
    session = runner.Session(runner.trial.MODEL.slug, prompts, "controlled", gateway)
    report = {"attempts": [], "cases": {message.source_id: {a: {} for a in ARMS}}}
    cache, screened = {}, {a: {} for a in ARMS}
    group = [BASE]
    assert not runner._verify(first, group, cache, gateway, session, report, screened)
    assert not runner._verify(second, [EXPAND], cache, gateway, session, report, screened)
    assert group == [BASE]
    assert len(calls) == len(report["attempts"]) == 1
    assert report["attempts"][0]["consumers"] == [BASE, EXPAND]
    for arm, size in ((BASE, 2), (EXPAND, 3)):
        if bad_call:
            assert screened[arm] == {}
            assert report["cases"][message.source_id][arm]["verification"] == "malformed"
        else:
            view = screened[arm][message.source_id]
            assert len(view.entities) == size and not view.relationships


def test_changed_catalogue_has_its_own_dispatch_group(cohort):
    key, m = next(iter(cohort.messages.items()))
    candidate = cohort.reviews[key].typed.slots[0]
    typed = _view(m, {candidate.span: candidate.proposed_type})
    changed = _view(m, {candidate.span: None})
    limited = replace(cohort, messages={key: m})
    group = {arm: {key: typed if arm == BASE else changed} for arm in ARMS}
    report = {"cases": {}}
    batch = runner.prepare(limited, group, runner.BusinessSchema.parse(runner.trial.SCHEMA.read_text()), report)
    assert len(batch[key]) == 2
    assert report["planned_population_calls"] == 1
    assert batch[key]["no_typed_mentions"][1] == [EXPAND, FILTER, BOTH]


@pytest.mark.parametrize("malformed", [False, True])
def test_direct_repair_and_screening_share_only_identical_requests(monkeypatch, tmp_path, cohort, malformed):
    # These controlled fixtures exercise the HTTP schema, never model quality.
    fixture = {k: _view(m, {e.span: e.proposed_type for e in cohort.reviews[k].typed.slots})
               for k, m in cohort.messages.items()}
    monkeypatch.setattr(runner, "load", lambda _: cohort)
    monkeypatch.setattr(runner, "inputs", lambda *_: {arm: fixture for arm in ARMS})
    monkeypatch.setattr(runner, "assisted_replies", lambda *_: pytest.fail("Unexpected assisted input"))
    monkeypatch.setattr(runner, "_private_key", lambda: pytest.fail("Unexpected credentials"))
    calls = []
    opener = controlled(cohort.labels, calls, bad_call=2 if malformed else None)
    with pytest.raises(ValueError, match="inject"):
        runner.run(tmp_path, live=True, opener=opener)
    if malformed:
        with pytest.raises(SystemExit, match="Partial"):
            runner.run(tmp_path, opener=opener)
    else:
        runner.run(tmp_path, opener=opener)
    report = json.loads(next(tmp_path.glob("*/comparison.json")).read_bytes())
    assert report["mode"] == "controlled"
    assert report["planned_population_calls"] == sum("fields" in c for c in calls) == 27
    assert report["cost"]["dispatches"] == len(calls)
    assert report["cost"]["input_tokens"] == 17 * len(calls)
    assert all(a["consumers"] == list(ARMS) for a in report["attempts"])
    for arm in ARMS:
        stages = report["arms"][arm]["stages"]
        assert not stages["repaired"]["excluded"]
        assert stages["screened"]["metrics"]["directed_matches"] == 0
        assert len(stages["screened"]["excluded"]) == int(malformed)
        assert stages["repaired"]["graph"]["correct"] == 26
        assert stages["repaired"]["scalars"]["matches"] == 88
        if malformed:
            assert stages["screened"]["graph"]["measured"] == 0
        else:
            assert report["status"] == "complete"

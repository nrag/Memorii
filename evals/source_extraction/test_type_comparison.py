"""Paired review uses one source catalogue and can change detached mention types only."""
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from belief_worlds import type_comparison as trial
from belief_worlds.candidate_inputs import CandidateInput, Receipt
from memorii.core.semantic_ingestion.belief_entity_contracts import AttestedOrigin
from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
)
from memorii.core.semantic_ingestion.semantic_type_review import prepare_type_review
from test_candidate_replay import _sample
from test_relationship_occurrences import _message, _result


def _span_review(text, mentions):
    source = _message(text).model_copy(update={
        "actor_id": "operator", "language": "en", "source_class": "note",
        "origin": AttestedOrigin(origin_id="origin", occurrence_id="s", actor_id="operator", source_class="note"),
    })
    control = prepare_catalogue(source, _result(source), (), ()).bind(CatalogueReply(mentions=[
        CatalogueMention(quote=span, occurrence=n, label="initial") for span, n in mentions
    ])).expanded
    return prepare_type_review(source, control, control)


def _reply(rows):
    return json.dumps({"entities": rows})


def _change(index=1, **updates):
    return {"index": index, "evidence": "Ada gira hacia Mar.", "occurrence": 1, "label": "nueva_clase", **updates}


def _keep(index=2):
    return {"index": index, "evidence": None, "occurrence": None, "label": None}


def test_context_is_read_only_and_uses_original_direction_and_status():
    source, control = _sample("private-key", reversed_roles=True, polarity="negative")
    link = control.relationships[0]
    fixed = control.model_copy(update={"relationships": (link.model_copy(update={"predicate": "renamed"}),)})
    review = prepare_type_review(source, control, fixed, supported=frozenset({link.member_id}))
    page, = review.pages
    plain = page.observation(relationships=False)
    context = page.observation(relationships=True)
    assert plain == {**context, "relationships": []}
    assert plain["context"] == [] and source.source_id not in json.dumps(context)
    edges = context["relationships"]
    assert isinstance(edges, list)
    edge, = edges
    assert (edge["subject"], edge["predicate"], edge["object"]) == ("Mar", "gira hacia", "Ada")
    assert edge["support"] == "advisory" and edge["polarity"] == "negative"
    assert edge["evidence"] == source.text
    readings = page.bind(_reply([_keep(), _change()]), describe=False)
    assert [r.status for r in readings] == ["changed", "abstained"]
    result = review.apply((readings,))
    revised = fixed.entities[0].model_copy(update={"proposed_type": "nueva_clase"})
    assert result == fixed.model_copy(update={"entities": (revised, fixed.entities[1])})
    assert fixed.entities[0].proposed_type != "nueva_clase"
    with pytest.raises(ValueError, match="differs"):
        review.apply(((replace(readings[0], status="abstained"), readings[1]),))


@pytest.mark.parametrize(("change", "reason"), [
    (_change(evidence="Mar"), "wrong_occurrence"),
    (_change(evidence="ada"), "nonliteral_citation"),
    (_change(evidence=None), "missing_citation"),
    (_change(label=" bad"), "invalid_label"),
    (_change(label=None), "inconsistent_abstention"),
])
def test_invalid_edit_is_local_to_one_occurrence(change, reason):
    source, control = _sample("source")
    review = prepare_type_review(source, control, control)
    rows = review.pages[0].bind(_reply([change, _change(2)]), describe=False)
    assert rows[0].reason == reason and rows[0].status == "rejected"
    assert trial._details(rows[0])["answer"] is None
    result = review.apply((rows,))
    assert result.entities[0] == control.entities[0] and result.entities[1].proposed_type == "nueva_clase"


def test_descriptions_are_separate_from_literal_evidence_and_bind_exact_occurrences():
    review = _span_review("An orb passed another orb.", [("orb", 1), ("orb", 2)])
    page, = review.pages
    change = _change(evidence="orb", description="a moving object", function=None, parent_type="object")
    rows = page.bind(_reply([change, {**change, "index": 2}]), describe=True)
    assert rows[0].status == "changed" and rows[1].reason == "wrong_occurrence"
    rows = page.bind(_reply([{**change, "description": None}, {**change, "index": 2, "occurrence": 2}]),
                     describe=True)
    assert rows[0].reason == "missing_description" and rows[1].status == "changed"
    assert review.apply((rows,)).entities[0].proposed_type == "initial"
    with pytest.raises(ValueError):
        page.bind(_reply([change, {**change, "index": 2}]), describe=False)


@pytest.mark.parametrize("rows", [
    [_change()], [_keep(), _keep()], [_change(index=True), _keep()],
    [_change(index=3), _keep()], [_change(subject="new"), _keep()],
])
def test_incomplete_or_extended_batch_never_becomes_a_prediction(rows):
    source, control = _sample("original")
    review = prepare_type_review(source, control, control)
    with pytest.raises(ValueError):
        review.pages[0].bind(_reply(rows), describe=False)
    with pytest.raises(ValueError, match="Incomplete"):
        review.apply(())


def test_preserve_locks_recoveries_aliases_and_forwards():
    source, control = _sample("source")
    first, second = control.entities
    locked = prepare_type_review(source, control, control, locked=frozenset({first.member_id}), aliases=(second,))
    assert not locked.pages and locked.apply(()) == control
    assert not prepare_type_review(source, control, control, recovered=True).pages
    forwarded, copy = _sample("relay", origin="source")
    assert not prepare_type_review(forwarded, copy, copy).pages
    with pytest.raises(ValueError, match="support"):
        prepare_type_review(source, control, control, supported=frozenset({"unknown"}))
    with pytest.raises(ValueError):
        prepare_type_review(source, control, control.model_copy(update={"relationships": ()}))


def _sdk(calls, *, wrong_model=False, malformed=False):
    class Transport:
        @property
        def responses(self):
            return self

        def create(self, **request):
            obs = json.loads(request["input"][-1]["content"][0]["text"])
            schema = request["text"]["format"]["schema"]
            fields = next(iter(schema["$defs"].values()))["properties"]
            calls.append((obs, "description" in fields))
            rows = [dict.fromkeys(fields) | {"index": e["index"]} for e in obs["entities"]]
            if malformed and len(calls) == 1:
                rows.clear()
            return SimpleNamespace(model="wrong" if wrong_model else request["model"], output=[], status="completed",
                                   usage=SimpleNamespace(input_tokens=10, output_tokens=3), output_text=_reply(rows))

    def sdk(**options):
        assert options["max_retries"] == 0
        return Transport()

    return sdk


def test_registered_dispatch_is_factorial_and_counts_real_attempts():
    source, control = _sample("first")
    review = prepare_type_review(source, control, control)
    calls, attempts = [], []
    session = trial.Session("model", trial._registrations(), _sdk(calls))
    results, details, stop = trial._run_source(review, session, "fixture", attempts, 0)
    assert not stop and len(results) == 4 and all(result == control for result in results.values())
    assert [(bool(obs["relationships"]), describe) for obs, describe in calls] == [
        (False, False), (True, False), (False, True), (True, True),
    ]
    assert calls[1][0]["relationships"][0]["support"] == "unverified"
    assert calls[0][0] == calls[2][0] and calls[1][0] == calls[3][0]
    assert trial.attempt_cost(attempts)["input_tokens"] == 40
    assert all(v["complete"] and not v["reused"] for v in details.values())


def test_no_links_reuses_identical_pages_once_per_prompt():
    spans = [f"leaf{n:02}" for n in range(14)]
    review = _span_review(" ".join(spans), [(s, 1) for s in spans])
    calls, attempts = [], []
    session = trial.Session("model", trial._registrations(), _sdk(calls))
    results, details, stop = trial._run_source(review, session, "fixture", attempts, 1)
    assert not stop and len(results) == 4 and len(calls) == len(attempts) == 4
    assert sorted(len(r["entities"]) for r, _ in calls) == [2, 2, 12, 12]
    assert len(details["combined"]["reused"]) == 2
    assert len(details["combined"]["decisions"]) == 14


def test_missing_reply_is_never_scored_as_a_successful_abstention():
    source, control = _sample("first")
    review = prepare_type_review(source, control, control)
    calls, attempts = [], []
    session = trial.Session("model", trial._registrations(), _sdk(calls, malformed=True))
    results, details, stop = trial._run_source(review, session, "fixture", attempts, 0)
    assert not stop and len(results) == 3 and "plain" not in results
    assert not details["plain"]["complete"] and attempts[0]["outcome"] == "malformed"


def test_denial_and_wrong_model_stop_without_more_dispatches():
    source, control = _sample("first")
    review = prepare_type_review(source, control, control)
    calls, attempts = [], []
    session = trial.Session("model", {}, _sdk(calls))
    results, _, stop = trial._run_source(review, session, "fixture", attempts, 0)
    assert stop and not results and not calls and not attempts[0]["dispatched"]
    session = trial.Session("model", trial._registrations(), _sdk(calls, wrong_model=True))
    results, _, stop = trial._run_source(review, session, "fixture", attempts, 0)
    assert stop and not results and len(calls) == 1 and attempts[-1]["reason"] == "envelope_or_model"


def test_strict_score_tracks_gains_and_losses_on_only_the_shared_cohort(monkeypatch):
    inputs, labels, reviews = [], [], {}
    for key in ("first", "second"):
        message, baseline = _sample(key)
        reviews[key] = prepare_type_review(message, baseline, baseline)
        inputs.append(CandidateInput(message, baseline, baseline, False, (), frozenset(), None, None, False, ()))
        labels.append({
            "id": key, "text_sha256": message.digest,
            "expected": {"entities": [
                {"id": "a", "mention": {"text": "Ada", "start": 0, "end": 3}, "type": "nueva_clase"},
                {"id": "b", "mention": {"text": "Mar", "start": 15, "end": 18}, "type": "MX/α-33"},
            ], "relationships": []},
        })
    receipt = Receipt(tuple(inputs), len(inputs), {}, {}, "fixture")
    monkeypatch.setattr(trial, "reviewed_labels", lambda _: {"messages": labels})
    views = {a.name: {i.message.source_id: i.raw for i in inputs} for a in trial.ARMS}
    review = reviews["first"]
    edits = review.pages[0].bind(_reply([_change(), _change(2)]), describe=False)
    views["relationships"]["first"] = review.apply((edits,))
    del views["combined"]["second"]
    result = trial._score(receipt, reviews, views)
    assert result["compared"] == ["first"] and result["excluded"] == ["second"]
    assert result["baseline"]["entities"]["expected"] == 4
    assert result["arms"]["plain"]["control"]["entities"]["expected"] == 2
    assert result["contrasts"]["relationships_vs_plain"] == {"added": 1, "lost": 1}
    assert result["arms"]["relationships"]["cases"]["first"]["entities"] == {"added": [0], "lost": [1]}

"""Direct diagnostic isolation tests. Fake only the responses service."""
from __future__ import annotations

import json
from collections import Counter
from types import SimpleNamespace

import pytest
from belief_worlds import diagnostic_runner as runner
from belief_worlds.diagnostic_archive import Cohort
from belief_worlds.diagnostic_history import Prefix
from belief_worlds.diagnostic_inputs import strict_sources
from belief_worlds.diagnostic_requests import fixed_request, history_request
from belief_worlds.situation_comparison import _labels, _messages
from memorii.core.semantic_ingestion.relationship_prompts import (
    CitationReply,
    SelectedCitation,
)


@pytest.fixture(scope="module")
def cohort():
    messages, labels = _messages(), _labels()
    reviews = strict_sources(messages, labels, "Local service")
    empty = {k: item.untyped.expanded.model_copy(update={"entities": ()}) for k, item in reviews.items()}
    return Cohort(messages, 25, "controlled-model", "Local service", labels, reviews, empty, empty, {})


def test_only_declared_interventions_reach_the_wire(cohort):
    for review in cohort.reviews.values():
        a, b, c, d = [fixed_request(k, review).observation for k in ("E1", "E2", "E3", "E4")]
        assert all(x["type_label"] is None for x in a["entities"]) and not a["context"]
        assert len(a["entities"]) == len(review.typed.slots)
        assert not b["pairs"] and b == {**c, "pairs": []}
        assert len(c["pairs"]) == len({tuple(sorted((e.subject, e.object))) for e in review.links})
        assert all(x["left"] < x["right"] for x in c["pairs"])
        assert all(set(x) == {"index", "subject", "object", "predicate", "polarity", "modality", "attribution"}
                   for x in d["relationships"])
        for wire in (a, b, c, d):
            assert all(name not in json.dumps(wire) for name in
                       ('"refers_to"', '"source_id"', '"expected"', '"evidence"', '"actor_id"', '"inferred"'))


def test_oracle_citations_still_require_all_operands_and_independent_qualification(cohort):
    controls = [r.supplied_citations() for r in cohort.reviews.values()]
    outcomes = Counter(row["reason"] for trial in controls for row in trial.qualification)
    assert outcomes == {"unsupported_source_form": 141, "speaker_outside_claim": 5}
    assert all(x.qualification == "unverified" for trial in controls for x in trial.discovery.new_links)
    review = next(iter(cohort.reviews.values()))
    bad = SelectedCitation(index=1, evidence="not in this source", occurrence=1, anchor="not")
    with pytest.raises(ValueError, match="Duplicate"):
        review.bind_citations(CitationReply(citations=[bad, bad]))
    probe = review.bind_citations(CitationReply(citations=[bad]))
    assert not probe.discovery.new_links and probe.qualification[0]["reason"] == "nonliteral_evidence"
    assert all(row["status"] == "abstained" for row in probe.qualification[1:])


def test_history_rejects_swapped_inputs_and_prevents_branch_leakage(cohort):
    left, right = (Prefix.empty(cohort.messages, reviewed=k) for k in (True, False))
    first = next(iter(cohort.reviews.values()))
    with pytest.raises(ValueError, match="No review"):
        right.reviewed(first)
    with pytest.raises(ValueError, match="No predictions"):
        left.predicted(first.typed.message, first.typed.expanded)
    with pytest.raises(ValueError, match="scope"):
        left.query(first.typed.message.model_copy(update={"scope": "other"}))
    for review in list(cohort.reviews.values())[:25]:
        left = left.reviewed(review)
    question, release = list(cohort.reviews.values())[-2:]
    with pytest.raises(ValueError, match="prefix"):
        left.fork().reviewed(question).query(release.typed.message)
    observation = history_request(release.typed.message, left.fork(), cohort.domain).observation
    assert len(observation["prior"]) == 25
    assert "refers_to" not in json.dumps(observation) and "source_id" not in json.dumps(observation)
    observation["prior"].clear()
    assert len(left.frames) == 25


def controlled(calls, *, fail=None):
    def create(**request):
        assert not request["store"] and request["text"]["format"]["strict"]
        obs = json.loads(request["input"][-1]["content"][0]["text"])
        text = obs["source_text"]
        fields = request["text"]["format"]["schema"]["properties"]
        kind = next(iter(fields))
        if "decisions" in fields:
            flags = dict.fromkeys(("grounding", "direction", "meaning", "force", "attribution",
                                   "identity", "temporal", "conflict"), False)
            answer = {"decisions": [{**flags, "index": row["index"], "verdict": "insufficient", "evidence": None}
                                    for row in obs["relationships"]]}
        elif "citations" in fields:
            answer = {"citations": [{"index": i["index"], "evidence": text, "anchor": text, "occurrence": 1}
                                    for i in obs["relationships"]]}
        elif "entities" in fields:
            answer = {"entities": [{"index": e["index"], "label": "novel"} for e in obs["entities"]]}
        else:
            link = {"subject": 1, "object": 2, "predicate": "new_meaning", "polarity": "positive",
                    "modality": "asserted", "attribution": None, "evidence": text, "occurrence": 1}
            answer = {"relationships": [link]}
            if "prior" in obs:
                kind = "history"
                answer.update(properties=[], mentions=[
                    {"quote": q, "occurrence": 1, "label": "new_kind"} for q in text.split()[:2]
                ])
        calls.append((kind, obs))
        if fail and fail(kind, obs):
            answer = {}
        return SimpleNamespace(status="completed", model=request["model"], output=[], output_text=json.dumps(answer),
                               usage=SimpleNamespace(input_tokens=12, output_tokens=4))

    def sdk(**options):
        assert options["max_retries"] == 0
        return SimpleNamespace(responses=SimpleNamespace(create=create))

    return sdk


def test_all_messages_run_through_real_binders_with_controlled_transport(tmp_path, monkeypatch, cohort):
    calls = []
    monkeypatch.setattr(runner, "load", lambda _: cohort)
    output = runner.run(tmp_path, sdk=controlled(calls))
    report = json.loads(output.read_text())
    assert report["mode"] == "controlled" and report["status"] == "complete"
    offline = report["offline"]
    assert offline["conditional_on_saved_outputs"]["E0"]["meaning_given_directed_candidate"]["fraction"] is None
    assert offline["prior_term_overlap"]["reviewed"]["predicate_available"] == 27
    assert offline["prior_term_overlap"]["saved_flat"]["predicate_available"] == 0
    assert len(calls) == report["cost"]["dispatches"] == 297
    assert len(report["cases"]) == 27
    for i, (key, rows) in enumerate(report["cases"].items()):
        assert set(rows) == set(runner.ARMS)
        assert rows["E5"]["prior"]["sources"] == rows["E6"]["prior"]["sources"] == list(cohort.messages)[:min(i, 25)]
        assert rows["E6"]["prior"]["mentions"] == 2 * min(i, 25)
        assert rows["E6"]["prior"]["relationships"] == min(i, 25)
        assert not report["stages"]["screened"]["E6"]["cases"][key]["produced_entity_relationships"]
        assert all(r["qualification"] == "unverified" for r in rows["E6"]["relationships"])
    assert report["stages"]["bound"]["E4"]["metrics"]["relationships"]["exact_citation_and_qualified"] == 0
    assert report["paired"]["bound"]["E5_to_E6"]["compared"] == list(cohort.messages)
    assert len([x for kind, x in calls if kind == "history" and not x["prior"]]) == 2


def test_broken_prefix_excludes_dependent_continuations_only(tmp_path, monkeypatch, cohort):
    calls = []
    monkeypatch.setattr(runner, "load", lambda _: cohort)
    # Only the self-generated graph contains the synthetic category.
    def fail(kind, obs):
        return kind == "history" and obs["prior"] and obs["prior"][0]["mentions"][0]["label"] == "new_kind"

    with pytest.raises(SystemExit, match="Partial"):
        runner.run(tmp_path, sdk=controlled(calls, fail=fail))
    report = json.loads(next(tmp_path.glob("*/comparison.json")).read_text())
    assert report["stages"]["bound"]["E6"]["excluded"] == list(cohort.messages)[1:]
    assert not report["stages"]["bound"]["E5"]["excluded"]
    assert report["cost"]["dispatches"] == len(calls)
    assert report["cases"][list(cohort.messages)[-1]]["E6"]["extraction"] == "prior_unavailable"


def test_live_and_injected_transport_are_mutually_exclusive(tmp_path):
    with pytest.raises(ValueError, match="Controlled transport"):
        runner.run(tmp_path, live=True, sdk=controlled([]))

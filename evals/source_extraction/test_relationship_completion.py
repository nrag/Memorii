"""Schema-driven coverage, strict admissions and controlled direct calls without private archives."""

from __future__ import annotations

import json
from hashlib import sha256
from io import BytesIO
from unittest.mock import Mock

import pytest
from belief_worlds import completion_comparison as runner
from belief_worlds import population_trial as trial
from belief_worlds.diagnostic_archive import score
from belief_worlds.diagnostic_requests import evidence
from belief_worlds.relationship_completion import Completion
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    render_relationship,
)
from memorii.core.semantic_ingestion.schema_population import BusinessSchema
from test_schema_population import _cohort, _schema


@pytest.fixture(scope="module")
def cohort():
    return _cohort()


def _plan(cohort, *, seed=True):
    base = next(iter(cohort.messages.values()))
    text = "Mara dice que Luz no copió Sol. Luz citó Sol."
    message = base.model_copy(update={"text": text, "digest": sha256(text.encode()).hexdigest()})
    schema = BusinessSchema.parse(json.dumps({"objects": {
        "scribe": {"references": {"copied": ["folio"], "cited": ["folio"]}, "values": {"note": "text"}},
        "folio": {"references": {"names": ["scribe"]}, "values": {}},
        "observer": {"references": {}, "values": {}},
    }}))
    request = trial._request(message, tuple(CatalogueMention(quote=q, occurrence=i, label=label) for q, i, label in (
        ("Mara", 1, "observer"), ("Luz", 1, "scribe"), ("Sol", 1, "folio"),
        ("Luz", 2, "scribe"), ("Sol", 2, "folio"))), schema)
    fields = request.observation["fields"]
    assert isinstance(fields, list)
    slots = {x["name"]: x["index"] for x in fields}
    ref = {"owner": 4, "target": 5, "slot": slots["cited"], "evidence": "Luz citó Sol", "occurrence": 1,
           "polarity": "positive", "modality": "asserted", "attribution": None}
    result = request.bind(json.dumps({"references": [ref] if seed else [], "values": []}))
    return Completion.prepare(request, schema, result, [
        {"words": ['1@14:17 "Luz" X', '2@27:30 "Sol" X'], "scopes": ["head 1 covers 1-2"]},
        {"words": ['1@32:35 "Luz" X', '2@41:44 "Sol" X'], "scopes": ["head 1 covers 1-2"]},
    ])


def _answer(plan):
    req = plan.diagnostic(0)
    pairs = req.observation["pairs"]
    pair = next(p for p in pairs if (p["owner"], p["target"]) == (2, 3))
    slot = next(f["slot"] for f in pair["fields"] if f["name"] == "copied")
    ref = {"pair": pair["index"], "slot": slot, "evidence": "Mara dice que Luz no copió Sol",
           "occurrence": 1, "polarity": "negative", "modality": "reported", "attribution": 1}
    return {"references": [ref], "abstain": [p["index"] for p in pairs if p != pair]}


def test_typed_uncovered_directions_preserve_force_existing_occurrences_and_no_oracle(cohort):
    plan = _plan(cohort)
    req = plan.diagnostic(0)
    wire = json.loads(render_relationship(req.stage, req.observation).user)
    assert set(wire) == {"source_text", "mentions", "pairs"}
    pairs = {(p["owner"], p["target"]): {f["name"] for f in p["fields"]} for p in wire["pairs"]}
    assert pairs == {(a, b): ({"copied", "cited"} if a in (2, 4) else {"names"})
                     for a in range(2, 6) for b in range(2, 6) if (a+b) % 2 and (a, b) != (4, 5)}
    answer = _answer(plan)
    result = plan.merge([req.bind(json.dumps(answer))])
    original, added = result.view.relationships
    assert original == plan.control.view.relationships[0]
    assert added.attributed_to == result.view.entities[0].reference
    assert (added.polarity, added.modality, added.qualification) == ("negative", "reported", "unverified")
    assert result.view.entities == plan.control.view.entities
    answer["references"][0]["evidence"] = "Luz copió Sol"
    rejected = req.bind(json.dumps(answer))
    assert rejected.discovery is not None
    assert rejected.discovery.receipts[0].reasons == ("nonliteral_evidence",)
    assert plan.merge([rejected]).view == plan.control.view
    answer["references"][0]["evidence"] = "Luz citó Sol"
    assert plan.merge([req.bind(json.dumps(answer))]).view == plan.control.view


@pytest.mark.parametrize("fault", ["missing", "duplicate", "unknown", "scalar", "conflicting", "invented"])
def test_malformed_page_cannot_add_a_partial_link(cohort, fault):
    plan = _plan(cohort)
    answer = _answer(plan)
    row = answer["references"][0]
    if fault == "missing":
        answer["abstain"].pop()
    elif fault == "duplicate":
        answer["references"].append(row)
    elif fault == "unknown":
        answer["abstain"][0] = 16
    elif fault == "scalar":
        row["slot"] = next(i for i, f in enumerate(plan.compiler.fields, 1) if f.scalar)
    elif fault == "conflicting":
        answer["abstain"].append(row["pair"])
    else:
        row["owner"] = 3
    with pytest.raises(ValueError):
        plan.diagnostic(0).bind(json.dumps(answer))


def test_local_selection_proxy_cannot_fill_unknowns_or_duplicate_existing_references(cohort):
    plan = _plan(cohort, seed=False)
    answer = plan.archived_choices(0, _plan(cohort).seed)
    assert len(answer.references) == 1 and len(answer.abstain) == 7
    restored = plan.merge([plan.diagnostic(0).bind(answer.model_dump_json())])
    assert restored.view == _plan(cohort).control.view
    with pytest.raises(ValueError):
        plan.merge([])
    copy = _plan(cohort)
    assert not copy.archived_choices(0, copy.seed).references
    with pytest.raises(ValueError, match="Unexpected completion"):
        copy.merge([restored])


def _fake_preflight(cohort):
    def preflight(base, report):
        schema = _schema()
        plans = {}
        for k, request in trial._batch(cohort, schema).items():
            control = request.bind('{"references":[],"values":[]}')
            plan = plans[k] = Completion.prepare(request, schema, control, [])
            report["cases"][k] = {"pages": runner._pages(plan), runner.CONTROL: evidence(control)}
        frozen = score(cohort.labels, cohort.messages, {k: p.control.view for k, p in plans.items()})
        report.update(frozen_metrics=frozen["metrics"], coverage=runner._coverage(cohort, plans, frozen))
        return cohort, [], plans
    return preflight


def test_direct_controlled_call_counts_partial_sources_and_independent_screen(tmp_path, monkeypatch, cohort):
    monkeypatch.setattr(runner, "_preflight", _fake_preflight(cohort))
    monkeypatch.setattr(runner, "_private_key", lambda: pytest.fail("Unexpected credential access"))
    seen = []

    def respond(request, timeout):
        wire = json.loads(request.data)
        data = json.loads(wire["messages"][1]["content"])
        seen.append(data)
        if "pairs" in data:
            assert set(data) == {"pairs", "mentions", "source_text"}
            answer = {"references": [], "abstain": [p["index"] for p in data["pairs"]]}
            if len(seen) == 1:
                pair = data["pairs"][0]
                answer["references"].append({"pair": answer["abstain"].pop(0), "slot": pair["fields"][0]["slot"],
                                             "evidence": data["source_text"], "occurrence": 1,
                                             "polarity": "positive", "modality": "reported", "attribution": None})
            elif len(seen) == 3:
                answer["abstain"].pop()
        else:
            assert set(data) == {"source_text", "relationships"}
            flags = dict.fromkeys(("grounding", "direction", "meaning", "force", "attribution",
                                   "identity", "temporal", "conflict"), False)
            answer = {"decisions": [{**flags, "index": 1, "verdict": "insufficient", "evidence": None}]}
        return BytesIO(json.dumps({
            "model": wire["model"], "usage": {"prompt_tokens": 7, "completion_tokens": 5, "cost": 0.001},
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(answer)}}],
        }).encode())

    opener = Mock()
    opener.open.side_effect = respond
    with pytest.raises(ValueError, match="inject"):
        runner.run(tmp_path, live=True, opener=opener)
    with pytest.raises(SystemExit, match="Partial"):
        runner.run(tmp_path, opener=opener)
    result = json.loads(next(tmp_path.glob("relationship-completion-controlled.*/comparison.json")).read_bytes())
    assert result["cost"]["dispatches"] == len(seen)
    assert result["cost"]["input_tokens"] == 7 * len(seen)
    assert result["by_stage"]["verify"]["dispatches"] == 1
    assert result["coverage"]["pairs"] == 424
    assert result["page_results"]["unmeasured_pairs"] == len(seen[2]["pairs"])
    assert result["coverage"]["missing"] == result["coverage"]["offered"] == 146
    assert result["paired"]["bound"]["excluded"] == [list(cohort.messages)[1]]
    assert result["paired"]["screened"]["excluded"] == result["paired"]["bound"]["excluded"]
    assert result["paired"]["bound"]["metrics"]["completion"]["directed_predictions"] == 1
    assert result["paired"]["screened"]["metrics"]["completion"]["directed_predictions"] == 0
    assert result["arms"]["completion"]["graph"]["accuracy"] is None

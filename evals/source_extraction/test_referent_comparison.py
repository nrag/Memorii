"""Direct, source-bound comparisons using unrelated synthetic vocabularies."""

from __future__ import annotations

import json
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from unittest.mock import Mock

import pytest
from belief_worlds import referent_comparison as runner
from belief_worlds.contextual_mentions import catalogue
from belief_worlds.referent_archive import Inputs, Replay, proxy
from memorii.core.semantic_ingestion.belief_entity_contracts import SourceSpan
from memorii.core.semantic_ingestion.participant_typing import RoleHint, _view
from memorii.core.semantic_ingestion.referent_fields import (
    FieldExamination,
    ReferentSelection,
)
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    PopulationReply,
    render_relationship,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)
from test_schema_population import _cohort


@pytest.fixture(scope="module")
def cohort():
    return _cohort()


@pytest.fixture()
def message(cohort):
    text = "Luz toca Alba con Luz."
    return next(iter(cohort.messages.values())).model_copy(
        update={"text": text, "digest": sha256(text.encode()).hexdigest()})


def _at(message, start, end):
    return SourceSpan(start=start, end=end, quote=message.text[start:end])


def _claim(**kw):
    return {"question": 1, "target": 1, "polarity": "positive", "modality": "asserted",
            "evidence": "Luz toca Alba con Luz", "occurrence": 1, "attribution": None} | kw


def _schema(count):
    return BusinessSchema.parse(json.dumps({"objects": {
        "voice": {"references": {}, "values": {}},
        "work": {"references": {f"has_{i}": ["voice"] for i in range(count)}, "values": {"size": "integer"}},
    }}))


def _compiler(message, count=1):
    schema = _schema(count)
    view = _view(message, {_at(message, 0, 3): "voice", _at(message, 9, 13): "work",
                           _at(message, 18, 21): "voice"})
    return SchemaPopulation.prepare(message, catalogue(message, view), schema)


def test_competing_alternatives_keep_nested_and_distinct_occurrences(message):
    a, b, action = _at(message, 0, 3), _at(message, 18, 21), _at(message, 4, 8)
    main = _view(message, {a: "voice", action: "act", b: "voice"})
    wider = _at(message, 4, 13)
    extra = _view(message, {wider: "act", _at(message, 9, 13): "piece"})
    plan = ReferentSelection.prepare(message, (main, extra), (RoleHint(action, wider, "act"),))
    assert [c.group for c in plan.candidates] == [1, 2, 2, 2, 3]
    assert json.loads(render_relationship(runner.PICK, plan.observation()).user) == plan.observation()
    answer = proxy(plan, main, (extra, extra))
    assert [r.index for r in answer.selections] == [1, 2, 5, 4]
    # Refinement is permitted alongside the narrower, distinct participant.
    chosen = answer.model_dump()
    chosen["selections"][1]["quote"] = wider.quote
    result = plan.bind(json.dumps(chosen))
    assert [e.span for e in result.entities] == [a, wider, _at(message, 9, 13), b]
    for bad in ({"quote": "invented"}, {"occurrence": 2}, {"index": 3}):
        changed = json.loads(json.dumps(chosen))
        changed["selections"][0].update(bad)
        with pytest.raises(ValueError):
            plan.bind(json.dumps(changed))
    with pytest.raises(ValueError):
        plan.bind(json.dumps({**chosen, "discard": []}))
    with pytest.raises(ValueError):
        ReferentSelection.prepare(message, (main,), (RoleHint(a, wider, "act"),))


def test_every_field_once_multiple_targets_and_explicit_denials(message):
    compiler = _compiler(message, 33)
    first, last = FieldExamination.pages(compiler)
    assert [len(p.questions) for p in (first, last)] == [32, 1]
    assert all(q.owner == 2 and q.targets == (1, 3) for p in (first, last) for q in p.questions)
    assert len({q.slot for p in (first, last) for q in p.questions}) == 33
    assert json.loads(render_relationship(runner.EXAMINE, last.observation()).user) == last.observation()
    rows = {"answers": [_claim(), _claim(target=3, polarity="negative")],
            "insufficient": [], "inapplicable": []}
    links = last.bind(json.dumps(rows))
    assert [(r.owner, r.target, r.polarity) for r in links] == [(2, 1, "positive"), (2, 3, "negative")]
    for mixed in ({"insufficient": [1]}, {"answers": []}, {"answers": [_claim(target=2)]},
                  {"answers": [_claim(question=2)]}, {"answers": [_claim(attribution=4)]},
                  {"answers": [_claim(), _claim()]}, {"answers": [_claim(target=True)]}):
        with pytest.raises(ValueError):
            last.bind(json.dumps(rows | mixed))
    with pytest.raises(ValueError):
        first.bind(json.dumps(rows))
    assert last.bind(json.dumps(rows | {"answers": [], "inapplicable": [1]})) == ()
    raw = last.observation()
    raw["questions"][0]["targets"] = [2]
    with pytest.raises(ValueError):
        render_relationship(runner.EXAMINE, raw)


def test_field_replay_only_transfers_compatible_proposals(message):
    compiler = _compiler(message)
    page, = FieldExamination.pages(compiler)
    answer = {"answers": [_claim()], "insufficient": [], "inapplicable": []}
    ref, = page.bind(json.dumps(answer))
    wrong = FieldReference.model_validate({**ref.model_dump(), "target": 2})
    reply = PopulationReply(references=[ref, wrong], values=[])
    view = compiler.bind(reply.model_dump_json()).discovery.combined
    plan = ReferentSelection.prepare(message, (view,), ())
    saved = Replay(proxy(plan, view, ()), ((compiler, reply), (compiler, reply)))
    assert page.bind(saved.examine(page).model_dump_json()) == (ref,)
    wrong_message = message.model_copy(update={"source_id": "another"})
    with pytest.raises(ValueError):
        saved.examine(replace(page, compiler=replace(compiler, message=wrong_message)))


def test_live_cannot_inject_opener(tmp_path):
    with pytest.raises(ValueError, match="inject"):
        runner.run(tmp_path, live=True, opener=Mock())


def test_partial_display_with_no_property_targets(cohort, capsys):
    key = next(m["id"] for m in cohort.labels["messages"] if not m["expected"]["properties"])
    subset = {key: _view(cohort.messages[key], {})}
    views = {runner.BASE: subset, runner.SELECT: {}}
    stages = {"original": views, "repaired": views}
    report = {"mode": "controlled", "attempts": [], "cases": {key: {runner.BASE: {
        stage: {"properties": [], "rejections": []} for stage in stages}}}}
    runner.summarize(cohort, views, stages, [], report)
    runner.show(report)
    output = capsys.readouterr().out
    assert "properties 0/0" in output
    assert "partial | 0 calls" in output
    assert "no measured inputs" in output

@pytest.mark.parametrize("failure", ["none", "selector", "field", "verification"])
def test_direct_transport_never_promotes_partial_answers(tmp_path, cohort, message, failure):
    schema = BusinessSchema.parse(json.dumps({"objects": {
        "voice": {"references": {}, "values": {}},
        "work": {"references": {"played_by": ["voice"]}, "values": {}},
    }}))
    m = message
    baseline = _view(m, {_at(m, 0, 3): "voice", _at(m, 9, 13): "work"})
    alt = _view(m, {_at(m, 18, 21): "voice"})
    selector = ReferentSelection.prepare(m, (baseline, alt), ())
    calls = []

    def respond(request, timeout):
        assert request.get_header("Authorization") == "Bearer controlled"
        payload = json.loads(request.data)
        obs = json.loads(payload["messages"][1]["content"])
        calls.append(obs)
        if "candidates" in obs:
            answer = {"selections": [{"index": c["index"], "quote": c["quote"], "occurrence": c["occurrence"]}
                                     for c in obs["candidates"]], "discard": []}
            if failure == "selector":
                answer["discard"] = [1]
        elif "fields" in obs:
            answer = {"references": [], "values": []}
        elif "questions" in obs:
            answer = {"answers": [] if failure == "field" else [_claim()], "insufficient": [], "inapplicable": []}
        else:
            assert "relationships" in obs
            flags = dict.fromkeys(("grounding", "direction", "meaning", "force", "attribution",
                                   "identity", "temporal", "conflict"), False)
            answer = {"decisions": [] if failure == "verification" else [
                {**flags, "index": 1, "verdict": "insufficient", "evidence": None}]}
        return BytesIO(json.dumps({
            "model": payload["model"], "usage": {"prompt_tokens": 12, "completion_tokens": 5, "cost": 0.002},
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(answer)}}],
        }).encode())

    opener = Mock()
    opener.open.side_effect = respond
    contracts = {s: runner.relationship_contract(s) for s in (runner.PICK, runner.EXAMINE, "populate")}
    contracts["verify"] = runner.context_contract("verify")
    registrations = {s: c.registration_digest for s, c in contracts.items()}
    model = runner.trial.MODEL
    clients = {}
    for stage in contracts:
        gateway = runner.Gateway(model, runner.EXTRACTION_EFFORT, opener)
        clients[stage] = gateway, runner.Session(model.slug, registrations, "controlled", gateway)
    report = {"mode": "controlled", "cases": {}, "attempts": []}
    stages = {s: {a: {} for a in runner.ARMS} for s in ("original", "repaired", "screened")}
    k = m.source_id
    local = replace(cohort, messages={k: m})
    experiment = runner.Trial(local, schema, report, tmp_path / "report.json",
                              {a: {} for a in runner.ARMS}, stages, clients)
    experiment.one(k, Inputs(baseline, selector, alt), None)
    assert len(calls) == sum(a["dispatched"] for a in report["attempts"])
    assert (k in experiment.mentions[runner.SELECT]) == (failure != "selector")
    assert k in stages["screened"][runner.BASE]
    assert not stages["repaired"][runner.BASE][k].relationships
    assert (k in stages["repaired"][runner.FIELDS]) == (failure != "field")
    assert (k in stages["screened"][runner.FIELDS]) == (failure not in ("field", "verification"))
    if failure == "none":
        assert len(stages["repaired"][runner.BOTH][k].relationships) == 1
        assert not stages["screened"][runner.BOTH][k].relationships
        assert stages["repaired"][runner.FIELDS][k].entities == stages["repaired"][runner.BASE][k].entities
        assert len(stages["repaired"][runner.BOTH][k].entities) == 3
        assert sum("questions" in o for o in calls) == 2


def _trial(tmp_path, cohort, message, opener, journal):
    stage = runner.EXAMINE
    model = runner.trial.MODEL
    gateway = runner.Gateway(model, runner.EXTRACTION_EFFORT, opener)
    session = runner.Session(model.slug, {stage: runner.relationship_contract(stage).registration_digest},
                             "controlled", gateway)
    report = {"attempts": journal.attempts, "mode": "controlled"}
    journal.load(tmp_path / "journal.json", report)
    return runner.Trial(replace(cohort, messages={message.source_id: message}), _schema(1),
                        report, tmp_path / "report.json", {}, {}, {stage: (gateway, session)}, recovery=journal)


def _response(answer):
    return BytesIO(json.dumps({
        "model": runner.trial.MODEL.slug, "usage": {"prompt_tokens": 7, "completion_tokens": 2, "cost": 0.002},
        "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(answer)}}],
    }).encode())


def test_resume_failed_page_rebinds_success_and_preserves_three_attempt_budget(tmp_path, cohort, message):
    compiler = _compiler(message, 16)
    view = compiler._empty().catalogue.typed
    opener = Mock()
    count = 0

    def respond(request, timeout):
        nonlocal count
        obs = json.loads(json.loads(request.data)["messages"][1]["content"])
        count += 1
        indices = [q["index"] for q in obs["questions"]]
        if count == 2:
            indices.pop()
        if count == 3:
            raise KeyboardInterrupt
        return _response({"answers": [], "insufficient": indices, "inapplicable": []})

    opener.open.side_effect = respond
    first = _trial(tmp_path, cohort, message, opener, runner.Ledger([]))
    with pytest.raises(KeyboardInterrupt):
        first.examine(compiler, view, [runner.FIELDS], None, {})
    assert [a["questions"] for a in first.log.attempts] == [12, 4]
    assert first.log.attempts[1]["reason"] == "field/4/disposition/missing"
    second = _trial(tmp_path, cohort, message, opener, runner.Ledger([]))
    assert second.examine(compiler, view, [runner.FIELDS], None, {}) == []
    second.log.validate_replay()
    assert [a["attempt_number"] for a in second.log.attempts] == [1, 1, 2, 3]
    assert second.log.attempts[2]["reason"] == "delivery_unknown"
    assert second.log.summary()["prior_cost"]["missing_costs"] == 1
    assert second.log.summary()["new_cost"]["dispatches"] == 1
    third = _trial(tmp_path, cohort, message, opener, runner.Ledger([]))
    assert third.examine(compiler, view, [runner.FIELDS], None, {}) == []
    assert third.log.summary()["reused_calls"] == 2
    assert opener.open.call_count == 4
    journal = tmp_path / "journal.json"
    changes = json.loads(journal.read_bytes())
    changes["records"][0]["reply"]["insufficient"] = []
    journal.write_text(json.dumps(changes))
    with pytest.raises(ValueError, match="Checkpoint"):
        _trial(tmp_path, cohort, message, opener, runner.Ledger([]))


def test_invalid_response_never_contributes_data_or_leaks_text(tmp_path, cohort, message):
    opener = Mock()
    bad = {"answers": [_claim(target="private text")], "insufficient": [], "inapplicable": []}
    opener.open.side_effect = lambda *args, **kwargs: _response(bad)
    compiler = _compiler(message)
    view = compiler._empty().catalogue.typed
    for _ in range(2):
        trial = _trial(tmp_path, cohort, message, opener, runner.Ledger([]))
        assert trial.examine(compiler, view, [runner.FIELDS], None, {}) is None
        assert trial.log.attempts[-1]["reason"].startswith("schema/answers/1/target/")
        assert not trial.log.answers
    assert opener.open.call_count == 3
    assert "private text" not in (tmp_path / "journal.json").read_text()


def test_http_diagnostics_are_limited_to_known_codes_and_fields(tmp_path, cohort, message):
    from email.message import Message
    from urllib.error import HTTPError

    error = {"error": {"message": "sensitive", "param": "response_format", "code": "invalid_json_schema",
                       "metadata": {"raw": "sensitive"}}}
    opener = Mock()
    opener.open.side_effect = HTTPError("url", 400, "sensitive", Message(), BytesIO(json.dumps(error).encode()))
    trial = _trial(tmp_path, cohort, message, opener, runner.Ledger([]))
    compiler = _compiler(message)
    assert trial.examine(compiler, compiler._empty().catalogue.typed, [runner.FIELDS], None, {}) is None
    receipt, = trial.log.attempts
    assert receipt["reason"] == "http_400"
    assert receipt["gateway"]["error_code"] == "invalid_json_schema"
    assert receipt["gateway"]["error_param"] == "response_format"
    assert "sensitive" not in (tmp_path / "journal.json").read_text()


def test_archived_page_failures_count_against_every_subpage(tmp_path, cohort, message):
    compiler = _compiler(message, 32)
    opener = Mock()
    opener.open.side_effect = lambda *args, **kwargs: _response({"answers": [], "insufficient": [], "inapplicable": []})
    trial = _trial(tmp_path, cohort, message, opener, runner.Ledger([]))
    parent, = FieldExamination.pages(compiler)
    trial.log.attempts.append({"source": message.source_id, "stage": runner.EXAMINE, "dispatched": True,
                               "input_digest": runner._digest(parent.observation()), "outcome": "malformed"})
    sizes = [(len(p.questions), n) for p, n in trial.examination_pages(compiler)]
    assert sizes == [(12, 1), (12, 1), (8, 1)]
    assert trial.examine(compiler, compiler._empty().catalogue.typed, [runner.FIELDS], None, {}) is None
    assert [r["attempt_number"] for r in trial.log.attempts[1:]] == [2, 3] * 3


def test_diagnostic_history_leaves_the_strict_gap_intact(cohort):
    from belief_worlds.contextual_scores import partial_graph
    from belief_worlds.population_graph import graph_report

    missing = next(iter(cohort.messages))
    available = {k: _view(m, {}) for k, m in cohort.messages.items() if k != missing}
    fields = {k: [] for k in available}
    strict = graph_report(cohort, available, fields, [])
    diagnostic = partial_graph(cohort, available, fields, [])
    assert strict["accuracy"] is None and not strict["snapshots"]
    assert all(step["unavailable_from"] == missing for step in strict["progress"])
    assert diagnostic["diagnostic_only"] and diagnostic["missing"] == [missing]
    assert len(diagnostic["progress"]) == len(available) and "accuracy" not in diagnostic
    empty = partial_graph(cohort, {}, {}, [])
    assert empty["measured"] == 0 and empty["missing"] == list(cohort.messages)


def test_stop_keeps_saved_pages_and_correct_attempt_index(cohort, message, tmp_path):
    opener = Mock()
    opener.open.side_effect = [
        _response({"answers": [], "insufficient": [1], "inapplicable": []}),
        *[_response({"answers": [], "insufficient": [], "inapplicable": []}) for _ in range(3)],
    ]
    trial = _trial(tmp_path, cohort, message, opener, runner.Ledger([]))
    valid = _compiler(message)
    view = valid._empty().catalogue.typed
    assert trial.examine(valid, view, [runner.FIELDS], None, {}) == []
    audit = {}
    assert trial.examine(_compiler(message, 2), view, [runner.FIELDS], None, audit) is None
    assert audit["pages"][0]["attempt"] == 3
    assert trial.log.attempts[3]["field_error"]["question"] == 1
    trial.stop = True
    assert trial.examine(_compiler(message, 3), view, [runner.FIELDS], None, {}) is None
    assert trial.examine(valid, view, [runner.FIELDS], None, {}) == []
    assert opener.open.call_count == 4

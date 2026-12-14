"""Direct participant experiments with synthetic replies. No provider account or private archive."""

from __future__ import annotations

import json
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from unittest.mock import Mock

import pytest
from belief_worlds import participant_comparison as runner
from belief_worlds.diagnostic_archive import score
from belief_worlds.participant_archive import _proxy
from memorii.core.semantic_ingestion.participant_typing import (
    ContextualTyping,
    ParticipantDiscovery,
)
from memorii.core.semantic_ingestion.schema_population import BusinessSchema
from test_schema_population import _cohort


@pytest.fixture(scope="module")
def cohort():
    return _cohort()


def _message(cohort, text):
    base = next(iter(cohort.messages.values()))
    return base.model_copy(update={"text": text, "digest": sha256(text.encode()).hexdigest()})


def _schema():
    return BusinessSchema.parse(json.dumps({"objects": {
        "manuscrito": {"references": {"copiado_por": ["copista"]}, "values": {"hojas": "integer"}},
        "copista": {"references": {}, "values": {}},
    }}))


def _reply(proof, *rows):
    return {"propositions": [{"evidence": proof, "occurrence": 1,
                              "participants": [{"quote": q, "occurrence": n, "role": "r", "label": label}
                                               for q, n, label in rows]}]}


def test_discovery_nested_repeated_unbound_and_disputed(cohort):
    message = _message(cohort, "Luz llegó. Luz copió Estrella.")
    extract = ParticipantDiscovery(message)
    assert extract.observation() == {"source_text": message.text}
    proposal = _reply("Luz copió Estrella", ("Luz", 1, "foreigner"), ("Luz", 2, "copista"),
                      ("copió Estrella", 1, "copia"), ("Estrella", 1, "manuscrito"),
                      ("llegó Estrella", 1, "invented"))
    proposal["propositions"].extend(_reply(message.text, ("Luz", 2, "otro"))["propositions"])
    result = extract.bind(json.dumps(proposal))
    assert [(e.span.quote, e.span.start, e.proposed_type) for e in result.view.entities] == [
        ("Luz", 11, None), ("copió Estrella", 15, "copia"), ("Estrella", 21, "manuscrito")]
    assert [r.get("reason") for r in result.receipts if "reason" in r] == [
        "outside_proposition", "invalid_mention"]
    assert not result.view.relationships
    assert all(e.disposition == "unresolved" for e in result.view.entities)
    stale = message.model_copy(update={"text": "changed"})
    with pytest.raises(ValueError, match="Stale"):
        ParticipantDiscovery(stale).observation()


def test_discovery_preserves_maximum_catalogue_and_rejects_overflow(cohort):
    text = " ".join(f"item{i:03}" for i in range(65))
    request = ParticipantDiscovery(_message(cohort, text))
    rows = [(word, 1, None) for word in text.split()]
    groups = [_reply(text, *rows[i:i + 16])["propositions"][0] for i in range(0, len(rows), 16)]
    full = request.bind(json.dumps({"propositions": groups[:-1]}))
    assert len(full.view.entities) == 64
    assert len(ContextualTyping.pages(request.message, full.view, _schema())) == 4
    with pytest.raises(ValueError):
        request.bind(json.dumps({"propositions": groups}))


def test_typing_fixed_spans_declared_schema_only_and_proof(cohort):
    message = _message(cohort, "Luz llegó. Luz copió Estrella.")
    raw = _reply(message.text, ("Luz", 2, "hidden_type"), ("Estrella", 1, None))
    first = ParticipantDiscovery(message).bind(json.dumps(raw))
    plan, = ContextualTyping.pages(message, first.view, _schema())
    request = runner._request(plan)
    request.check()
    assert set(request.observation) == {"source_text", "mentions", "classes"}
    assert "hidden_type" not in json.dumps(request.observation)
    assert request.observation["mentions"] == [
        {"index": 1, "quote": "Luz", "occurrence": 2, "contexts": []},
        {"index": 2, "quote": "Estrella", "occurrence": 1, "contexts": []}]
    assert request.observation["classes"] == [
        {"index": 1, "name": "copista", "fields": [], "references": []},
        {"index": 2, "name": "manuscrito", "fields": ["hojas: integer"], "references": ["copiado_por -> copista"]}]
    data = [{"index": 2, "choice": 2, "evidence": "copió Estrella", "occurrence": 1},
            {"index": 1, "choice": 1, "evidence": "Luz", "occurrence": 1}]
    page = request.bind(json.dumps({"decisions": data}))
    assert page.details["receipts"][1]["reason"] == "unbound_type_evidence"
    view = ContextualTyping.merge(message, first.view, [page.view])
    assert [e.span for e in first.view.entities] == [e.span for e in view.entities]
    assert [e.proposed_type for e in view.entities] == [None, "manuscrito"]
    assert first.view.entities[0].proposed_type == "hidden_type"
    for change in ({"index": 2}, {"choice": 3}, {"choice": None}, {"occurrence": None}, {"choice": True}):
        with pytest.raises(ValueError):
            request.bind(json.dumps({"decisions": [data[0], {**data[1], **change}]}))
    with pytest.raises(ValueError):
        request.bind(json.dumps({"decisions": data[:1]}))
    with pytest.raises(ValueError):
        ContextualTyping.merge(message, first.view, [view, view])
    with pytest.raises(ValueError):
        ContextualTyping.merge(message, first.view, [])


def test_offline_controls_bind_predictions_without_oracle(cohort):
    message = _message(cohort, "Luz copió Estrella.")
    raw = _reply(message.text, ("Luz", 1, "copista"), ("Estrella", 1, "unknown"))
    source = ParticipantDiscovery(message)
    initial = source.bind(json.dumps(raw)).view
    proxy = _proxy(message, (initial, initial), _schema())
    discovered = source.bind(proxy.discovery).view
    plan, = ContextualTyping.pages(message, discovered, _schema())
    bound = plan.bind(proxy.decisions(plan))
    assert [e.proposed_type for e in bound.view.entities] == ["copista", None]
    assert bound.receipts[-1]["abstained"]


@pytest.mark.parametrize("broken", [False, True])
def test_controlled_full_comparison_isolates_arms_and_accounts_for_calls(tmp_path, monkeypatch, cohort, broken):
    baseline = {k: ParticipantDiscovery(m).bind(json.dumps(
        _reply(m.text, (m.text[:4], 1, "hidden_type")))).view for k, m in cohort.messages.items()}
    cohort = replace(cohort, baseline=baseline)
    monkeypatch.setattr(runner, "load", lambda _: cohort)
    monkeypatch.setattr(runner, "_baseline", lambda *_: {
        "E0": score(cohort.labels, cohort.messages, baseline), "receipt_sha256": "synthetic"})
    monkeypatch.setattr(runner, "_private_key", lambda: pytest.fail("Unexpected credential access"))
    seen = []

    def respond(request, timeout):
        wire = json.loads(request.data)
        data = json.loads(wire["messages"][1]["content"])
        text = data["source_text"]
        seen.append(data)
        if "classes" not in data:
            assert set(data) == {"source_text"}
            reply = _reply(text, (text[:6], 1, "open_name"))
            if broken and len(seen) == 1:
                reply = {"bad": []}
        else:
            mention, = data["mentions"]
            assert "hidden_type" not in json.dumps(data)
            assert "open_name" not in json.dumps(data)
            if mention["contexts"]:
                assert mention["quote"] == text[:6]
                assert mention["contexts"] == [{"role": "r", "evidence": text, "occurrence": 1}]
            else:
                assert mention["quote"] == text[:4]
            reply = {"decisions": [{"index": 1, "choice": None, "evidence": None, "occurrence": None}]}
        return BytesIO(json.dumps({
            "model": wire["model"], "usage": {"prompt_tokens": 7, "completion_tokens": 5, "cost": 0.001},
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(reply)}}],
        }).encode())

    opener = Mock()
    opener.open.side_effect = respond
    with pytest.raises(ValueError, match="inject"):
        runner.run(tmp_path, live=True, opener=opener)
    if broken:
        with pytest.raises(SystemExit, match="Partial"):
            runner.run(tmp_path, opener=opener)
    else:
        runner.run(tmp_path, opener=opener)
    report = json.loads(next(tmp_path.glob("participant-typing-controlled.*/comparison.json")).read_bytes())
    assert report["cost"]["dispatches"] == len(seen) == 81 - int(broken)
    assert report["cost"]["input_tokens"] == len(seen) * 7
    assert report["cost"]["output_tokens"] == len(seen) * 5
    assert report["by_arm"]["discovery"]["dispatches"] == 27
    assert report["by_arm"]["typing"]["dispatches"] == 27
    assert not report["arms"]["typing"]["excluded"]
    for key in ("discovery", "combined"):
        assert report["arms"][key]["excluded"] == (list(cohort.messages)[:1] if broken else [])
    assert report["status"] == ("partial" if broken else "complete")

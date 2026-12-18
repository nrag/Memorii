"""Probe the real model comparison through an offline HTTP boundary."""
from __future__ import annotations

import json
from email.message import Message
from io import BytesIO
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest
from belief_worlds import model_comparison as trial
from belief_worlds.diagnostic_archive import Cohort, score
from belief_worlds.diagnostic_inputs import strict_sources
from belief_worlds.extraction_openrouter import MODELS, _response, portable_schema
from belief_worlds.jury_openrouter import OpenRouter
from belief_worlds.situation_comparison import _labels, _messages


@pytest.fixture
def local(monkeypatch):
    messages, labels = _messages(), _labels()
    reviews = strict_sources(messages, labels, "Local service")
    empty = {k: item.untyped.expanded.model_copy(update={"entities": ()}) for k, item in reviews.items()}
    cohort = Cohort(messages, 25, "controlled-model", "Local service", labels, reviews, empty, empty, {})
    monkeypatch.setattr(trial, "load", lambda _: cohort)
    monkeypatch.setattr(trial, "_baseline", lambda _, c: {"E0": score(c.labels, c.messages, c.baseline)})
    monkeypatch.setattr(trial, "_private_key", lambda: pytest.fail("Unexpected live credentials"))
    return cohort


def controlled(calls, *, bad_call=None):
    def response(request, timeout):
        assert request.full_url == "https://openrouter.ai/api/v1/chat/completions"
        assert request.get_header("Authorization") == "Bearer controlled"
        assert timeout > 0
        payload = json.loads(request.data)
        assert payload["provider"] == {"require_parameters": True, "allow_fallbacks": False}
        assert payload["response_format"]["json_schema"]["strict"] is True
        system, user = payload["messages"]
        assert system["role"] == "system" and user["role"] == "user"
        obs = json.loads(user["content"])
        text = obs["source_text"]
        calls.append(payload)
        if "relationships" in obs:
            assert set(obs) == {"source_text", "relationships"}
            assert payload["model"] == MODELS["luna"].slug and payload["reasoning"]["effort"] == "none"
            flags = dict.fromkeys(("grounding", "direction", "meaning", "force", "attribution",
                                   "identity", "temporal", "conflict"), False)
            answer = {"decisions": [{**flags, "index": row["index"], "verdict": "insufficient", "evidence": None}
                                    for row in obs["relationships"]]}
        else:
            assert payload["reasoning"]["effort"] == "low"
            link = {"subject": 1, "object": 2, "predicate": "unseen_relation", "attribution": None,
                    "polarity": "positive", "modality": "asserted", "evidence": text, "occurrence": 1}
            if len(calls) == bad_call:
                link["predicate"] = "x" * 161
            answer = {"relationships": [link]}
            if "syntax" in obs:
                assert set(obs) == {"source_text", "domain", "syntax"} and obs["syntax"] is None
                answer.update(properties=[], mentions=[
                    {"quote": q, "occurrence": 1, "label": "unseen_type"} for q in text.split()[:2]
                ])
            else:
                assert set(obs) == {"source_text", "mentions", "pairs", "context"}
                assert not obs["pairs"] and not obs["context"] and obs["mentions"]
        return BytesIO(json.dumps({
            "model": payload["model"], "provider": "controlled",
            "usage": {"prompt_tokens": 17, "completion_tokens": 9, "cost": 0.001,
                      "completion_tokens_details": {"reasoning_tokens": 1}},
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": json.dumps(answer)}}],
        }).encode())

    opener = Mock()
    opener.open.side_effect = response
    return opener


def test_both_tasks_same_inputs_all_models_and_one_verifier(tmp_path, local):
    calls = []
    path = trial.run(tmp_path, opener=controlled(calls))
    report = json.loads(path.read_bytes())
    assert report["mode"] == "controlled" and report["status"] == "complete"
    assert report["cost"]["dispatches"] == len(calls) == 324
    assert report["cost"]["cost_usd"] == pytest.approx(0.324)
    assert report["cost"]["input_tokens"] == 324 * 17 and report["cost"]["output_tokens"] == 324 * 9
    assert len(report["cases"]) == 27 and len(report["by_arm"]) == 6
    assert all(row["verification"]["dispatches"] == row["extraction"]["dispatches"] == 27
               for row in report["by_arm"].values())
    assert all(len(v["compared"]) == 27 for groups in report["common"].values() for v in groups.values())
    assert all(len(v["compared"]) == 27 for v in report["verification"].values())
    payloads = {}
    for call, attempt in zip(calls, report["attempts"], strict=True):
        assert attempt["gateway"]["reported_model"] == attempt["model"] == call["model"]
        if attempt["stage"] == "verify":
            continue
        source, arm = attempt["source"], attempt["arm"]
        task, name = trial.ARMS[arm]
        assert report["cases"][source][arm]["input_digest"] == report["inputs"][source][task]
        assert call.pop("model") == MODELS[name].slug
        assert payloads.setdefault((source, task), call) == call
    assert len(payloads) == 54
    assert all(not case["produced_entity_relationships"] for arm in report["stages"]["screened"].values()
               for case in arm["cases"].values())


def test_invalid_bound_excluded_from_the_affected_comparison(tmp_path, local):
    calls = []
    with pytest.raises(SystemExit, match="Partial"):
        trial.run(tmp_path, opener=controlled(calls, bad_call=3))
    report = json.loads(next(tmp_path.glob("models-controlled.*/comparison.json")).read_bytes())
    assert report["status"] == "partial"
    assert len(calls) == 323
    for stage in ("bound", "screened"):
        assert report["common"][stage]["current"]["excluded"] == [next(iter(local.messages))]
        assert not report["common"][stage]["E2"]["excluded"]
        assert len(report["paired"][stage]["current_sonnet"]["compared"]) == 27
        assert len(report["paired"][stage]["current_sol"]["compared"]) == 26


def test_offline_and_live_boundaries_and_redacted_rate_limit(tmp_path, local):
    offline = json.loads(trial.run(tmp_path).read_bytes())
    assert offline["cost"]["dispatches"] == 0 and offline["status"] == "offline_complete"
    opener = Mock()
    opener.open.side_effect = HTTPError("url", 429, "private detail", Message(), None)
    with pytest.raises(ValueError, match="inject"):
        trial.run(tmp_path, live=True, opener=opener)
    with pytest.raises(SystemExit, match="Partial"):
        trial.run(tmp_path, opener=opener)
    raw = next(tmp_path.glob("models-controlled.*/comparison.json")).read_text()
    report = json.loads(raw)
    assert report["offline"]["E0"] == offline["offline"]["E0"]
    assert opener.open.call_count == report["cost"]["dispatches"] == 1
    assert report["attempts"][0]["reason"] == "http_429" and report["cost"]["cost_usd"] is None
    assert "private detail" not in raw and "Bearer" not in raw


def test_portable_limits_are_preserved_in_original_schema():
    fields = {"type": "string", "minLength": 1, "maxLength": 5}
    template = {"properties": {"choices": {"items": {"anyOf": [fields, {"type": "null"}]}}}}
    converted = portable_schema(template)
    assert converted["properties"]["choices"]["items"]["anyOf"][0] == {
        "type": "string", "description": "minLength=1 maxLength=5",
    }
    assert template["properties"]["choices"]["items"]["anyOf"][0]["maxLength"] == 5


def test_mismatched_refused_and_truncated_responses_fail_closed():
    model = MODELS["sonnet"]
    choice = {"finish_reason": "stop", "message": {"role": "assistant", "content": "{}"}}
    body = {"model": model.canonical, "choices": [choice], "usage": {"cost": False}}
    receipt = {}
    assert _response(model, body, receipt).status == "completed"
    assert receipt["cost_usd"] is None
    assert _response(MODELS["luna"], body, {}).status == "failed"
    assert _response(model, {**body, "choices": [choice, choice]}, {}).status == "failed"
    choice["message"]["refusal"] = "refused"
    refused = {}
    assert _response(model, body, refused).status == "failed"
    assert refused["completion_issue"] == "refusal"
    assert "refused" not in json.dumps(refused)
    choice["finish_reason"] = "length"
    truncated = {}
    assert _response(model, body, truncated).status == "incomplete"
    assert truncated["incomplete_reason"] == "max_output_tokens"


@pytest.mark.parametrize("encoded", [False, True])
def test_gateway_diagnostics_keep_only_known_error_fields(encoded):
    upstream = {"error": {"code": "invalid_json_schema", "param": "private detail", "type": "server_error"}}
    metadata = {"raw": json.dumps(upstream) if encoded else upstream}
    body = {"error": {"code": 400, "type": "invalid_request_error", "metadata": metadata}}
    opener = Mock()
    opener.open.side_effect = HTTPError("url", 400, "private detail", Message(), BytesIO(json.dumps(body).encode()))
    diagnostics = {}
    reply = OpenRouter("controlled", opener=opener).post(b"{}", diagnostics=diagnostics)
    assert reply.error == "http_400"
    assert diagnostics == {"error_code": "invalid_json_schema", "error_type": "invalid_request_error"}
    assert opener.open.call_count == 1

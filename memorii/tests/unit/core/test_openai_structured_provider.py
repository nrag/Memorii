from __future__ import annotations

import sys
from asyncio import CancelledError
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest
from memorii.core.llm_config import LLMRuntimeConfig
from memorii.core.llm_provider.models import LLMStructuredRequest
from memorii.core.llm_provider.openai_provider import OpenAIStructuredClient, _build_structured_request_kwargs
from memorii.core.llm_provider.structured_query_dispatch import StructuredQueryDispatchRecorder
from memorii.core.prompts.models import PromptModelDefaults
from memorii.domain.enums import ProviderAttemptStatus


class _FakeOpenAIError(Exception):
    pass


def _fake_openai_module(client_type: type[object]) -> SimpleNamespace:
    return SimpleNamespace(OpenAI=client_type, OpenAIError=_FakeOpenAIError)


def _request() -> LLMStructuredRequest:
    return LLMStructuredRequest(
        request_id="r1",
        prompt_ref="x:v1",
        prompt_hash="h",
        system="sys",
        user="usr",
        output_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False},
        model_defaults=PromptModelDefaults(
            provider="openai",
            model=None,
            temperature=0.2,
            max_tokens=321,
            timeout_seconds=5,
        ),
    )


def test_sdk_missing_raises_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "openai", None)
    with pytest.raises(RuntimeError, match="Install the local, live, or prod extra"):
        OpenAIStructuredClient().complete_structured(_request(), config=LLMRuntimeConfig(provider="openai", api_key=None))


def test_missing_key_raises_safe() -> None:
    with pytest.raises(RuntimeError, match="required"):
        OpenAIStructuredClient().complete_structured(_request(), config=LLMRuntimeConfig(provider="openai"))


def test_fake_sdk_response_maps_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class _Responses:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                id="resp_provider_1",
                model="gpt-4.1-mini-2026-06-01",
                status="completed",
                output_text='{"ok": true}',
                usage={"total_tokens": 12},
                refusal=None,
            )

    class _Client:
        def __init__(self, **kwargs):
            captured["client_kwargs"] = kwargs
            self.responses = _Responses()

    monkeypatch.setitem(sys.modules, "openai", _fake_openai_module(_Client))
    resp = OpenAIStructuredClient().complete_structured(
        _request(),
        config=LLMRuntimeConfig(provider="openai", api_key="x", max_retries=0),
    )
    assert resp.provider == "openai"
    assert resp.raw_text == '{"ok": true}'
    assert resp.usage["total_tokens"] == 12
    assert resp.latency_ms is not None
    assert resp.requested_model == "gpt-4.1-mini"
    assert resp.actual_model == "gpt-4.1-mini-2026-06-01"
    assert resp.provider_request_id == "resp_provider_1"
    assert resp.response_status == "completed"
    assert resp.effective_settings == {
        "model": "gpt-4.1-mini",
        "temperature": 0.2,
        "max_output_tokens": 321,
        "timeout_seconds": 5.0,
    }
    assert resp.attempt_count == 1
    assert resp.sdk_max_retries == 0
    assert captured["text"]["format"]["schema"]["type"] == "object"
    assert captured["temperature"] == 0.2
    assert captured["max_output_tokens"] == 321
    assert captured["client_kwargs"]["max_retries"] == 0


def test_sdk_retry_budget_does_not_claim_an_unobservable_attempt_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Responses:
        def create(self, **kwargs):
            return SimpleNamespace(
                output_text='{"ok": true}',
                usage=None,
                refusal=None,
            )

    class _Client:
        def __init__(self, **kwargs):
            self.responses = _Responses()

    monkeypatch.setitem(sys.modules, "openai", _fake_openai_module(_Client))
    response = OpenAIStructuredClient().complete_structured(
        _request(),
        config=LLMRuntimeConfig(provider="openai", api_key="x", max_retries=2),
    )

    assert response.actual_model is None
    assert response.attempt_count is None
    assert response.sdk_max_retries == 2
    assert response.finish_reason is None


def test_structured_request_kwargs_shape() -> None:
    kwargs = _build_structured_request_kwargs(request=_request(), model="gpt-4.1-mini")
    assert kwargs["model"] == "gpt-4.1-mini"
    assert kwargs["text"]["format"]["type"] == "json_schema"
    assert kwargs["text"]["format"]["strict"] is True
    assert kwargs["temperature"] == 0.2
    assert kwargs["max_output_tokens"] == 321


def test_refusal_extraction(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Responses:
        def create(self, **kwargs):
            return SimpleNamespace(output=[], usage=None, refusal="policy")

    class _Client:
        def __init__(self, **kwargs):
            self.responses = _Responses()

    monkeypatch.setitem(sys.modules, "openai", _fake_openai_module(_Client))
    resp = OpenAIStructuredClient().complete_structured(_request(), config=LLMRuntimeConfig(provider="openai", api_key="x"))
    assert resp.refusal == "policy"


def test_api_key_not_exposed(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "not-a-real-key"

    class _Responses:
        def create(self, **kwargs):
            return SimpleNamespace(output_text="{}", usage=None, refusal=None)

    class _Client:
        def __init__(self, **kwargs):
            self.responses = _Responses()

    monkeypatch.setitem(sys.modules, "openai", _fake_openai_module(_Client))
    resp = OpenAIStructuredClient().complete_structured(_request(), config=LLMRuntimeConfig(provider="openai", api_key=secret))
    assert secret not in str(resp.model_dump())


def test_sdk_provider_error_is_wrapped_without_payload_leakage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Responses:
        def create(self, **kwargs):
            del kwargs
            raise _FakeOpenAIError("sensitive upstream payload")

    class _Client:
        def __init__(self, **kwargs):
            del kwargs
            self.responses = _Responses()

    monkeypatch.setitem(sys.modules, "openai", _fake_openai_module(_Client))

    with pytest.raises(RuntimeError, match="OpenAI request failed: _FakeOpenAIError") as exc_info:
        OpenAIStructuredClient().complete_structured(
            _request(),
            config=LLMRuntimeConfig(provider="openai", api_key="x"),
        )

    assert "sensitive upstream payload" not in str(exc_info.value)


def test_sdk_constructor_error_is_wrapped_without_payload_leakage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Client:
        def __init__(self, **kwargs):
            del kwargs
            raise _FakeOpenAIError("sensitive constructor payload")

    monkeypatch.setitem(sys.modules, "openai", _fake_openai_module(_Client))

    with pytest.raises(RuntimeError, match="OpenAI request failed: _FakeOpenAIError") as exc_info:
        OpenAIStructuredClient().complete_structured(
            _request(),
            config=LLMRuntimeConfig(provider="openai", api_key="x"),
        )

    assert "sensitive constructor payload" not in str(exc_info.value)


def test_observed_dispatch_preserves_physical_attempts_across_retry_and_repeated_request(monkeypatch) -> None:
    calls: list[str] = []

    def create(*, model: str, **_kwargs: object) -> SimpleNamespace:
        calls.append(model)
        if len(calls) == 1:
            raise _FakeOpenAIError("controlled initial failure")
        return SimpleNamespace(output_text='{"ok": true}', model=f"{model}-2026-06-01")

    class _Client:
        def __init__(self, *, max_retries, **_kwargs):
            assert max_retries == 0
            self.responses = SimpleNamespace(create=create)

    monkeypatch.setitem(sys.modules, "openai", _fake_openai_module(_Client))
    config = LLMRuntimeConfig(provider="openai", api_key="secret", model="gpt-4.1-mini", max_retries=0)
    evidence = StructuredQueryDispatchRecorder()
    client = OpenAIStructuredClient(dispatches=evidence)
    request = _request()
    with evidence.invocation() as first:
        with pytest.raises(RuntimeError, match="_FakeOpenAIError"):
            client.complete_structured(request, config=config)
        assert client.complete_structured(request, config=config).actual_model == "gpt-4.1-mini-2026-06-01"
        with pytest.raises(ValueError, match="incomplete"):
            evidence.attempts(first)
    with evidence.invocation() as second:
        assert client.complete_structured(request, config=config).actual_model == "gpt-4.1-mini-2026-06-01"

    assert len(calls) == 3 and first != second
    first_error, first_success = evidence.attempts(first)
    second_success, = evidence.attempts(second)
    assert (first_error.outcome, first_error.actual_model) == ("sdk_error", None)
    assert (first_success.outcome, first_success.actual_model) == ("response_received", "gpt-4.1-mini-2026-06-01")
    assert [attempt.ordinal for attempt in (first_error, first_success, second_success)] == [1, 2, 1]
    assert first_error.request_digest == first_success.request_digest == second_success.request_digest
    assert [attempt.invocation_id for attempt in (first_error, first_success, second_success)] == [first, first, second]
    assert first_error.provider_status == ProviderAttemptStatus.PROVIDER_ERROR
    assert first_success.provider_status == second_success.provider_status == ProviderAttemptStatus.SUCCEEDED
    assert set(first_success.model_dump()) == {
        "invocation_id", "ordinal", "request_digest", "requested_model", "actual_model", "outcome", "provider_status",
    }
    assert type(first_success).model_validate(first_success.model_dump(mode="json")) == first_success


def test_observed_query_does_not_count_pre_dispatch_failures(monkeypatch) -> None:
    class _Client:
        def __init__(self, **_kwargs):
            raise _FakeOpenAIError("controlled configuration failure")

    config = LLMRuntimeConfig(provider="openai", api_key="secret", max_retries=0)
    evidence = StructuredQueryDispatchRecorder()
    client = OpenAIStructuredClient(dispatches=evidence)
    monkeypatch.setitem(sys.modules, "openai", None)
    with evidence.invocation() as sdk_missing, pytest.raises(RuntimeError, match="OpenAI SDK is required"):
        client.complete_structured(_request(), config=config)
    monkeypatch.setitem(sys.modules, "openai", _fake_openai_module(_Client))
    with evidence.invocation() as credential_missing, pytest.raises(RuntimeError, match="API key is required"):
        client.complete_structured(_request(), config=config.model_copy(update={"api_key": None}))
    with evidence.invocation() as constructor_failed, pytest.raises(RuntimeError, match="_FakeOpenAIError"):
        client.complete_structured(_request(), config=config)
    with evidence.invocation() as retries_enabled, pytest.raises(ValueError, match="retries to be disabled"):
        client.complete_structured(_request(), config=config.model_copy(update={"max_retries": 1}))

    for invocation_id in (sdk_missing, credential_missing, constructor_failed, retries_enabled):
        assert evidence.attempts(invocation_id) == ()


@pytest.mark.parametrize(("body", "has_text_block", "expected"), [
    (None, False, ProviderAttemptStatus.PROVIDER_ERROR),
    ("", False, ProviderAttemptStatus.PROVIDER_ERROR),
    ("", True, ProviderAttemptStatus.INVALID_JSON),
    ("{", True, ProviderAttemptStatus.INVALID_JSON),
    ("[]", True, ProviderAttemptStatus.SCHEMA_ERROR),
    ('{"ok": 1}', True, ProviderAttemptStatus.SCHEMA_ERROR),
    ('{"ok": true}', True, ProviderAttemptStatus.SUCCEEDED),
])
def test_observed_query_classifies_available_wire_body(monkeypatch, body, has_text_block, expected) -> None:
    output = [SimpleNamespace(content=[SimpleNamespace(type="output_text", text=body)])] if has_text_block else []

    class _Client:
        def __init__(self, **_kwargs):
            self.responses = SimpleNamespace(create=lambda **_kwargs: SimpleNamespace(output_text=body, output=output))

    monkeypatch.setitem(sys.modules, "openai", _fake_openai_module(_Client))
    evidence = StructuredQueryDispatchRecorder()
    client = OpenAIStructuredClient(dispatches=evidence)
    with evidence.invocation() as invocation_id:
        response = client.complete_structured(
            _request(), config=LLMRuntimeConfig(provider="openai", api_key="secret", max_retries=0),
        )
    attempt, = evidence.attempts(invocation_id)
    assert response.raw_text == (body or "")
    assert attempt.outcome == "response_received"
    assert attempt.provider_status == expected


def test_observed_query_requires_invocation_and_keeps_parallel_cancellation(monkeypatch) -> None:
    waiting = Barrier(2)

    def create(*, model: str, **_kwargs: object) -> SimpleNamespace:
        waiting.wait(timeout=5)
        if model == "cancelled-model":
            raise CancelledError()
        return SimpleNamespace(output_text='{"ok": true}', model=model)

    class _Client:
        def __init__(self, **_kwargs):
            self.responses = SimpleNamespace(create=create)

    monkeypatch.setitem(sys.modules, "openai", _fake_openai_module(_Client))
    evidence = StructuredQueryDispatchRecorder()
    client = OpenAIStructuredClient(dispatches=evidence)
    config = LLMRuntimeConfig(provider="openai", api_key="secret", max_retries=0)
    with pytest.raises(ValueError, match="requires a caller invocation"):
        client.complete_structured(_request(), config=config)

    def complete(model: str) -> str:
        with evidence.invocation() as invocation_id:
            query_config = config.model_copy(update={"model": model})
            if model == "cancelled-model":
                with pytest.raises(CancelledError):
                    client.complete_structured(_request(), config=query_config)
            else:
                client.complete_structured(_request(), config=query_config)
        return invocation_id

    with ThreadPoolExecutor(2) as executor:
        failed, succeeded = executor.map(complete, ("cancelled-model", "succeeded-model"))
    failed_attempt, = evidence.attempts(failed)
    succeeded_attempt, = evidence.attempts(succeeded)
    assert failed_attempt.request_digest == succeeded_attempt.request_digest
    assert (failed_attempt.outcome, failed_attempt.requested_model) == ("sdk_error", "cancelled-model")
    assert (succeeded_attempt.outcome, succeeded_attempt.actual_model) == ("response_received", "succeeded-model")

from __future__ import annotations

import sys
from hashlib import sha256
from types import SimpleNamespace

import pytest

from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaProjectAssertionTransport,
    LunaResponsesSdkError,
    ProjectAssertionDispatchResult,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatchRecorder
from tests.unit.core.semantic_ingestion.test_project_assertions import _adapter, _response
from tests.unit.core.semantic_ingestion.test_project_assertions import _request as _project_request

_TEXT = "Atlas owner is Bob."
_MODEL = "gpt-6-luna"
_OWNER = _response({
    "predicate_id": "project_owner",
    "assertion_quote": _TEXT,
    "subject_quote": "Atlas",
    "predicate_anchor_quote": "owner",
    "value_quote": "Bob",
})


def _request(text: str):
    request = _project_request(text)
    request.segment.segment_governance = SimpleNamespace(
        egress_disposition="allow_verbatim",
        provider_egress_decision_digest=request.provider_egress_decision_digest,
    )
    request.segment.context_text.segment_local_span = SimpleNamespace(start=0)
    request.segment.context_text.projection_span = SimpleNamespace(start=0)
    request.segment.bootstrap_projection = SimpleNamespace(bootstrap_route=SimpleNamespace(
        unicode_scalar_start=0, unicode_scalar_end=len(text), raw_segment_digest=sha256(text.encode()).hexdigest(),
    ))
    return request


def _reply(output: str = _OWNER, *, model: str | None = _MODEL, status: str = "completed", refusal: bool = False):
    return SimpleNamespace(
        model=model, status=status, output_text=output,
        output=[SimpleNamespace(content=[SimpleNamespace(type="refusal")])] if refusal else [],
    )


def _transport(*, create, authorize=lambda _: True, credential=lambda: "controlled", factory=None):
    dispatches = ProjectAssertionDispatchRecorder()
    transport = LunaProjectAssertionTransport(
        adapter=_adapter(_TEXT), egress_authorized=authorize, credential_resolver=credential,
        sdk_factory=factory if factory is not None else lambda **_: SimpleNamespace(
            responses=SimpleNamespace(create=create)
        ),
        dispatches=dispatches, model=_MODEL,
    )
    return transport, dispatches


def test_verified_dispatch_consumes_permit_immediately_before_the_only_sdk_call() -> None:
    steps = []

    def create(**kwargs):
        steps.append("wire")
        assert kwargs["model"] == _MODEL and kwargs["store"] is False
        assert kwargs["background"] is False
        return _reply()

    def factory(**kwargs):
        steps.append("sdk")
        assert kwargs["max_retries"] == 0
        return SimpleNamespace(responses=SimpleNamespace(create=create))

    def permit() -> bool:
        steps.append("permit")
        return True

    transport, dispatches = _transport(create=create, factory=factory)
    result = transport.dispatch_once(_request(_TEXT), permit=permit)

    assert steps == ["sdk", "permit", "wire"]
    assert result.outcome == "accepted" and result.dispatched
    assert result.proposal is not None and result.proposal.facts[0].predicate_id == "project_owner"
    assert result.response_bytes == _OWNER.encode("utf-8")
    attempt, = dispatches.attempts()
    assert attempt.requested_model == attempt.actual_model == _MODEL
    assert attempt.semantic_validation == "accepted"


def test_only_the_owned_child_is_sent_to_luna() -> None:
    first = "A separate observation. "
    request = _request(first + _TEXT)
    request.segment.bootstrap_projection.bootstrap_route = SimpleNamespace(
        unicode_scalar_start=len(first), unicode_scalar_end=len(first) + len(_TEXT),
        raw_segment_digest=sha256(_TEXT.encode()).hexdigest(),
    )
    sent = []

    def create(**kwargs):
        sent.append(kwargs["input"][1]["content"][0]["text"])
        return _reply()

    transport, _ = _transport(create=create)
    assert transport.dispatch_once(request, permit=lambda: True).outcome == "accepted"
    assert sent == [_TEXT]
    request.segment.bootstrap_projection.bootstrap_route.raw_segment_digest = "0" * 64
    assert transport.dispatch_once(request, permit=lambda: True).outcome == "denied"
    assert sent == [_TEXT]


@pytest.mark.parametrize(
    ("status_code", "connection_error", "expected"),
    [
        (None, True, "indeterminate"),
        (408, False, "retryable_failure"),
        (429, False, "retryable_failure"),
        (500, False, "retryable_failure"),
        (599, False, "retryable_failure"),
        (None, False, "indeterminate"),
        (400, False, "retryable_failure"),
        (401, False, "retryable_failure"),
        (403, False, "retryable_failure"),
        (409, False, "retryable_failure"),
        (422, False, "retryable_failure"),
    ],
)
def test_transport_errors_separate_retryable_failures_from_permanent_rejections(
    status_code, connection_error, expected
) -> None:
    def create(**_kwargs):
        raise LunaResponsesSdkError("untrusted diagnostic", status_code=status_code, connection_error=connection_error)

    transport, dispatches = _transport(create=create)
    result = transport.dispatch_once(_request(_TEXT), permit=lambda: True)
    assert result == ProjectAssertionDispatchResult(expected, dispatched=True)
    attempt, = dispatches.attempts()
    assert attempt.outcome == "sdk_error" and attempt.failure_code == "provider_error"
    assert "untrusted diagnostic" not in repr(result) + repr(attempt)


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (_reply(_response()), "abstained"),
        (_reply("{"), "rejected"),
        (_reply("{}"), "rejected"),
        (_reply(_OWNER.replace('"Bob"', '"Alice"')), "rejected"),
        (_reply(model=None), "rejected"),
        (_reply(model="gpt-4.1-nano"), "rejected"),
        (_reply(status="incomplete"), "rejected"),
        (_reply(refusal=True), "rejected"),
        (_reply(_response() + "\ud800"), "rejected"),
    ],
)
def test_semantic_abstention_and_rejected_responses_do_not_enable_recovery(response, expected) -> None:
    transport, dispatches = _transport(create=lambda **_: response)
    result = transport.dispatch_once(_request(_TEXT), permit=lambda: True)
    assert result.outcome == expected and result.dispatched
    assert (result.proposal is not None) == (expected == "abstained")
    assert (result.response_bytes is not None) == (expected == "abstained")
    attempt, = dispatches.attempts()
    assert attempt.outcome == "response_received"


@pytest.mark.parametrize("status", ["queued", "in_progress", "cancelling", "unknown", None])
def test_unfinished_or_unknown_response_never_authorizes_another_dispatch(status) -> None:
    transport, dispatches = _transport(create=lambda **_: _reply(status=status))
    result = transport.dispatch_once(_request(_TEXT), permit=lambda: True)
    assert result.outcome == "indeterminate" and result.dispatched
    assert not result.retryable_validation_rejection
    attempt, = dispatches.attempts()
    assert attempt.provider_status == "provider_error" and attempt.semantic_validation == "not_evaluated"


@pytest.mark.parametrize("status", ["queued", "in_progress", "failed", "cancelled"])
def test_response_rechecks_egress_and_records_revocation(status) -> None:
    allowed = True

    def create(**_kwargs):
        nonlocal allowed
        allowed = False
        return _reply(status=status)

    transport, dispatches = _transport(create=create, authorize=lambda _: allowed)
    result = transport.dispatch_once(_request(_TEXT), permit=lambda: True)
    assert result.outcome == "denied" and result.dispatched
    assert dispatches.attempts()[0].semantic_validation == "egress_revoked"


@pytest.mark.parametrize(("response", "retryable"), [
    (_reply("{"), True),
    (_reply("{}"), True),
    (_reply(_OWNER.replace('"Bob"', '"Alice"')), True),
    (_reply(model="gpt-4.1-nano"), False),
    (_reply(model=None), False),
    (_reply(refusal=True), False),
])
def test_validation_retryability_requires_confirmed_requested_model_and_no_refusal(response, retryable) -> None:
    transport, _ = _transport(create=lambda **_: response)
    result = transport.dispatch_once(_request(_TEXT), permit=lambda: True)
    assert result.outcome == "rejected" and result.dispatched
    assert result.retryable_validation_rejection is retryable


@pytest.mark.parametrize("case", [
    "missing_egress", "denied_egress", "unauthorized", "missing_credential", "factory_error", "permit_denied",
])
def test_predispatch_failures_never_emit_an_sdk_attempt(case) -> None:
    credentials = []
    permits = []

    def credential():
        credentials.append(True)
        return None if case == "missing_credential" else "controlled"

    def create(**_):
        pytest.fail("blocked dispatch reached the SDK")

    def factory(**_):
        if case == "factory_error":
            raise LunaResponsesSdkError("untrusted diagnostic", status_code=503)
        return SimpleNamespace(responses=SimpleNamespace(create=create))

    def permit():
        permits.append(True)
        return False

    request = _request(_TEXT)
    if case == "missing_egress":
        request.provider_egress_decision_digest = None
    elif case == "denied_egress":
        request.segment.segment_governance.egress_disposition = "deny"
    transport, dispatches = _transport(
        create=create, authorize=lambda _: case != "unauthorized", credential=credential, factory=factory,
    )
    result = transport.dispatch_once(request, permit=permit)
    expected = "denied" if case in {"missing_egress", "denied_egress", "unauthorized", "permit_denied"} else "unavailable"
    assert result == ProjectAssertionDispatchResult(expected, dispatched=False)
    assert dispatches.attempts() == ()
    assert credentials == ([] if case in {"missing_egress", "denied_egress", "unauthorized"} else [True])
    assert permits == ([True] if case == "permit_denied" else [])


@pytest.mark.parametrize("revocation_at", ["permit", "success", "retryable_error"])
def test_revocation_overrides_fallback_and_blocks_proposal_delivery(revocation_at) -> None:
    current = True

    def permit():
        nonlocal current
        if revocation_at == "permit":
            current = False
        return True

    def create(**_):
        nonlocal current
        assert revocation_at != "permit"
        current = False
        if revocation_at == "retryable_error":
            raise LunaResponsesSdkError("untrusted diagnostic", status_code=429)
        return _reply()

    transport, dispatches = _transport(create=create, authorize=lambda _: current)
    result = transport.dispatch_once(_request(_TEXT), permit=permit)
    assert result == ProjectAssertionDispatchResult("denied", dispatched=revocation_at != "permit")
    if revocation_at == "permit":
        assert dispatches.attempts() == ()
    else:
        attempt, = dispatches.attempts()
        assert attempt.semantic_validation == "egress_revoked"


@pytest.mark.parametrize(("error_kind", "expected"), [
    ("connect_error", "retryable_failure"),
    ("connect_timeout", "retryable_failure"),
    ("read_timeout", "indeterminate"),
    ("forbidden", "retryable_failure"),
])
def test_stock_sdk_error_types_use_the_same_closed_outcomes(monkeypatch, error_kind, expected) -> None:
    class _SdkError(Exception):
        pass

    class _ApiConnectionError(_SdkError):
        pass

    class _ApiStatusError(_SdkError):
        status_code = 403

    class _ConnectError(Exception):
        pass

    class _ConnectTimeout(Exception):
        pass

    class _ReadTimeout(Exception):
        pass

    def create(**_kwargs):
        if error_kind == "forbidden":
            raise _ApiStatusError("untrusted diagnostic")
        cause = {
            "connect_error": _ConnectError,
            "connect_timeout": _ConnectTimeout,
            "read_timeout": _ReadTimeout,
        }[error_kind]
        raise _ApiConnectionError("untrusted diagnostic") from cause("controlled transport failure")

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(
        OpenAI=lambda **_: SimpleNamespace(responses=SimpleNamespace(create=create)),
        OpenAIError=_SdkError, APIConnectionError=_ApiConnectionError, APIStatusError=_ApiStatusError,
    ))
    monkeypatch.setitem(sys.modules, "httpx", SimpleNamespace(
        ConnectError=_ConnectError, ConnectTimeout=_ConnectTimeout, ReadTimeout=_ReadTimeout,
    ))
    transport = LunaProjectAssertionTransport(
        adapter=_adapter(_TEXT), egress_authorized=lambda _: True, credential_resolver=lambda: "controlled",
        dispatches=ProjectAssertionDispatchRecorder(), model=_MODEL,
    )

    assert transport.dispatch_once(_request(_TEXT), permit=lambda: True) == ProjectAssertionDispatchResult(
        expected, dispatched=True,
    )

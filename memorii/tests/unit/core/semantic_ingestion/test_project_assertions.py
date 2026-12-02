from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from types import SimpleNamespace
from typing import cast

import pytest
from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    SourceSpanReference,
    contract_digest,
)
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OPENAI_PROJECT_ASSERTIONS_MODEL,
    BootstrapV3OpenAIProjectAssertionsTransport,
    OpenAIResponsesApiClient,
    OpenAIResponsesSdkError,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatchRecorder
from memorii.core.semantic_ingestion.project_assertions import (
    PROJECT_ASSERTIONS_OUTPUT_SCHEMA,
    PROJECT_ASSERTIONS_PROMPT,
    ProjectAssertionProviderProposalAdapter,
)
from memorii.domain.enums import ExtractionFailureCode, ProviderAttemptStatus


class _Quotes:
    def __init__(self, text: str, *, ambiguous: bool = False) -> None:
        self.text = text
        self.ambiguous = ambiguous

    def __call__(self, quote, context, _owned):
        text = getattr(context, "text", self.text)
        if text.count(quote) != 1 or (self.ambiguous and quote == "Atlas"):
            raise ValueError("quote is not unique")
        return cast(
            SourceSpanReference,
            SimpleNamespace(projection_digest=context.projection_digest, text=quote),
        )

    def verify_quote(self, **_kwargs):
        return None


def _request(
    text: str = "Atlas owner is Bob. Atlas status is active. Atlas deadline is 2026-10-01.",
) -> BootstrapSemanticProposalRequestV3:
    context = SimpleNamespace(projection_digest="a" * 64, text=text)
    return cast(
        BootstrapSemanticProposalRequestV3,
        SimpleNamespace(
            request_digest="d" * 64,
            provider_egress_decision_digest="b" * 64,
            segment=SimpleNamespace(
                source_id="source", source_digest="e" * 64, preparation_fingerprint="f" * 64,
                segment_id="segment", context_text=context, segment_text=text,
            ),
            predicate_catalog=SimpleNamespace(predicates=tuple(SimpleNamespace(predicate_id=value) for value in (
                "project_deadline", "project_owner", "project_status",
            ))),
        ),
    )


def _adapter(text: str, *, ambiguous: bool = False, semantic_digest: str = "c" * 64):
    quotes = _Quotes(text, ambiguous=ambiguous)
    return ProjectAssertionProviderProposalAdapter(
        semantic_contract_digest=semantic_digest, resolve_quote=quotes, projection_quote_verifier=quotes,
    )


def _response(*candidates: dict[str, str]) -> str:
    return json.dumps({"abstained": not candidates, "candidates": list(candidates)})


def test_adapter_converts_owner_status_and_deadline_quote_hints() -> None:
    text = "Atlas owner is Bob. Atlas status is active. Atlas deadline is 2026-10-01."
    proposal = _adapter(text).from_response(request=_request(text), response_text=_response(
        {"predicate_id": "project_owner", "assertion_quote": "Atlas owner is Bob.", "subject_quote": "Atlas", "predicate_anchor_quote": "owner", "value_quote": "Bob"},
        {"predicate_id": "project_status", "assertion_quote": "Atlas status is active.", "subject_quote": "Atlas", "predicate_anchor_quote": "status", "value_quote": "active"},
        {"predicate_id": "project_deadline", "assertion_quote": "Atlas deadline is 2026-10-01.", "subject_quote": "Atlas", "predicate_anchor_quote": "deadline", "value_quote": "2026-10-01"},
    ))
    assert proposal is not None
    assert proposal.abstained is False
    assert [fact.predicate_id for fact in proposal.facts] == ["project_owner", "project_status", "project_deadline"]
    assert proposal.facts[0].object.kind == "entity"
    status = proposal.facts[1].object
    deadline = proposal.facts[2].object
    assert status.kind == "literal" and status.literal_type == "text" and status.canonical_value == "active"
    assert deadline.kind == "literal" and deadline.literal_type == "date" and deadline.canonical_value == "2026-10-01"


def test_proposal_identity_uses_semantic_contract_not_provider_manifest() -> None:
    text = "Atlas owner is Bob."
    hint = {
        "predicate_id": "project_owner", "assertion_quote": text,
        "subject_quote": "Atlas", "predicate_anchor_quote": "owner", "value_quote": "Bob",
    }
    proposal = _adapter(text).from_response(request=_request(text), response_text=_response(hint))
    assert proposal is not None
    identity = {
        "source_id": "source", "segment_id": "segment",
        "semantic_contract_digest": "c" * 64, **hint,
    }
    assert proposal.facts[0].local_id == contract_digest(
        b"memorii.project-assertions.provider-fact.v1", identity
    )
    revised = _adapter(text, semantic_digest="d" * 64).from_response(
        request=_request(text), response_text=_response(hint)
    )
    assert revised is not None
    assert revised.facts[0].local_id != proposal.facts[0].local_id


def test_adapter_converts_malformed_duplicate_and_ambiguous_hints_to_abstention() -> None:
    text = "Atlas owner is Bob."
    owner = {"predicate_id": "project_owner", "assertion_quote": text, "subject_quote": "Atlas", "predicate_anchor_quote": "owner", "value_quote": "Bob"}
    adapter = _adapter(text)
    for response in (
        "not json",
        _response(owner, owner),
        _response(owner),
    ):
        candidate = (
            _adapter(text, ambiguous=True) if response == _response(owner) else adapter
        ).from_response(request=_request(text), response_text=response)
        assert candidate is not None
        assert candidate.abstained is True


def test_adapter_enforces_eight_candidate_limit_locally() -> None:
    text = " ".join(f"Project{i} status is active{i}." for i in range(9))
    candidates = tuple({
        "predicate_id": "project_status",
        "assertion_quote": f"Project{i} status is active{i}.",
        "subject_quote": f"Project{i}",
        "predicate_anchor_quote": "status",
        "value_quote": f"active{i}",
    } for i in range(9))
    proposal = _adapter(text).from_response(request=_request(text), response_text=_response(*candidates))
    assert proposal is not None
    assert proposal.abstained is True


class _Client:
    def __init__(self, response: str | None) -> None:
        self.response = response
        self.calls: list[dict[str, object]] = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def test_transport_denial_and_refusal_have_no_wire_effect() -> None:
    text = "Atlas owner is Bob."
    client = _Client(_response({"predicate_id": "project_owner", "assertion_quote": text, "subject_quote": "Atlas", "predicate_anchor_quote": "owner", "value_quote": "Bob"}))
    transport = BootstrapV3OpenAIProjectAssertionsTransport(
        adapter=_adapter(text), egress_authorized=lambda _request: False,
        credential_resolver=lambda: "secret", client=client,
    )
    assert transport(_request(text)) is None
    assert client.calls == []

    refused = BootstrapV3OpenAIProjectAssertionsTransport(
        adapter=_adapter(text), egress_authorized=lambda _request: True,
        credential_resolver=lambda: "secret", client=_Client(None),
    )
    assert refused(_request(text)) is None


def test_transport_forces_profile_model_no_stateful_response_or_background_work() -> None:
    text = "Atlas owner is Bob."
    payload = _response({"predicate_id": "project_owner", "assertion_quote": text, "subject_quote": "Atlas", "predicate_anchor_quote": "owner", "value_quote": "Bob"})
    client = _Client(payload)
    transport = BootstrapV3OpenAIProjectAssertionsTransport(
        adapter=_adapter(text), egress_authorized=lambda _request: True,
        credential_resolver=lambda: "secret", client=client,
    )
    result = transport(_request(text))
    assert result is not None
    assert result[1] == payload.encode("utf-8")
    assert client.calls == [{
        "api_key": "secret", "model": OPENAI_PROJECT_ASSERTIONS_MODEL,
        "system_prompt": client.calls[0]["system_prompt"], "source_segment": text,
        "output_schema": client.calls[0]["output_schema"], "store": False, "background": False,
    }]


def test_api_client_sets_timeout_and_disables_sdk_retries(monkeypatch) -> None:
    created: list[dict[str, object]] = []

    class _OpenAI:
        def __init__(self, **kwargs):
            created.append(kwargs)
            self.responses = SimpleNamespace(create=lambda **_kwargs: SimpleNamespace(output_text='{"abstained":true,"candidates":[]}'))

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=_OpenAI, OpenAIError=Exception))
    result = OpenAIResponsesApiClient().complete(
        api_key="secret", model=OPENAI_PROJECT_ASSERTIONS_MODEL, system_prompt="prompt",
        source_segment="source", output_schema={}, store=False, background=False,
    )
    assert result == '{"abstained":true,"candidates":[]}'
    assert created == [{"api_key": "secret", "timeout": 10.0, "max_retries": 0}]


@dataclass(frozen=True)
class _SdkResponses:
    create: Callable[..., object]


@dataclass(frozen=True)
class _Sdk:
    responses: _SdkResponses


@pytest.mark.parametrize(
    ("reply", "provider_status", "validation", "failure"),
    [
        ("{", ProviderAttemptStatus.INVALID_JSON, "not_evaluated", ExtractionFailureCode.INVALID_JSON),
        ("{}", ProviderAttemptStatus.SCHEMA_ERROR, "not_evaluated", ExtractionFailureCode.SCHEMA_VALIDATION),
        ('{"abstained":true,"candidates":[]}', ProviderAttemptStatus.SUCCEEDED, "abstained", None),
        (
            '{"abstained":false,"candidates":[{"predicate_id":"project_owner","assertion_quote":"Atlas owner is Bob.",'
            '"subject_quote":"Atlas","predicate_anchor_quote":"owner","value_quote":"Iris"}]}',
            ProviderAttemptStatus.SUCCEEDED, "invalid_evidence", ExtractionFailureCode.OUTPUT_VALIDATION,
        ),
    ],
)
def test_observed_project_transport_separates_validation_from_provider_outcome(reply, provider_status, validation, failure) -> None:
    text = "Atlas owner is Bob."
    attempts = ProjectAssertionDispatchRecorder()
    wire = _Sdk(_SdkResponses(lambda **_: SimpleNamespace(output_text=reply, model="gpt-4.1-nano-2025-04-14")))
    transport = BootstrapV3OpenAIProjectAssertionsTransport(
        adapter=_adapter(text), egress_authorized=lambda _: True, credential_resolver=lambda: "test",
        client=OpenAIResponsesApiClient(sdk_factory=lambda **_: wire), dispatches=attempts,
    )

    request = _request(text)
    result = transport(request)
    assert result is not None and result[0].abstained
    attempt, = attempts.attempts()
    assert attempt.request_digest == request.request_digest and attempt.source_digest == request.segment.source_digest
    assert attempt.preparation_fingerprint == request.segment.preparation_fingerprint
    assert attempt.segment_id == request.segment.segment_id
    assert attempt.requested_model == OPENAI_PROJECT_ASSERTIONS_MODEL
    assert attempt.actual_model == "gpt-4.1-nano-2025-04-14"
    assert (attempt.provider_status, attempt.semantic_validation, attempt.failure_code) == (provider_status, validation, failure)


def test_observed_project_transport_excludes_predispatch_and_records_retried_request() -> None:
    text = "Atlas owner is Bob."
    attempts = ProjectAssertionDispatchRecorder()
    authorized = False
    credential = None
    factory_error = True
    dispatches = 0

    def create(**_kwargs):
        nonlocal dispatches
        dispatches += 1
        if dispatches == 1:
            raise OpenAIResponsesSdkError("first SDK dispatch failed")
        return SimpleNamespace(output_text='{"abstained":true,"candidates":[]}', model="gpt-4.1-nano")

    def factory(**kwargs):
        assert kwargs["max_retries"] == 0
        if factory_error:
            raise OpenAIResponsesSdkError("client construction failed")
        return _Sdk(_SdkResponses(create))

    transport = BootstrapV3OpenAIProjectAssertionsTransport(
        adapter=_adapter(text), egress_authorized=lambda _: authorized, credential_resolver=lambda: credential,
        client=OpenAIResponsesApiClient(sdk_factory=factory), dispatches=attempts,
    )
    request = _request(text)
    assert transport(request) is None
    authorized = True
    assert transport(request) is None
    credential = "test"
    assert transport(request) is None
    assert tuple(attempts.attempts()) == () and dispatches == 0

    factory_error = False
    assert transport(request) is None
    assert transport(request) is not None
    first, second = attempts.attempts()
    assert dispatches == 2 and first.ordinal == 1 and second.ordinal == 2
    assert first.attempt_id != second.attempt_id and first.request_digest == second.request_digest
    assert first.provider_status == ProviderAttemptStatus.PROVIDER_ERROR
    assert second.provider_status == ProviderAttemptStatus.SUCCEEDED


def test_sdk_factory_observes_only_authorized_stock_responses_envelope(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "openai", None)
    text = "Atlas owner is Bob."
    payload = _response({"predicate_id": "project_owner", "assertion_quote": text, "subject_quote": "Atlas", "predicate_anchor_quote": "owner", "value_quote": "Bob"})
    constructions: list[dict[str, object]] = []
    sent: list[dict[str, object]] = []
    credential_requests = []
    authorized = False

    def create(**kwargs):
        sent.append(kwargs)
        return SimpleNamespace(output_text=payload)

    def sdk_factory(**kwargs: object) -> _Sdk:
        constructions.append(kwargs)
        return _Sdk(_SdkResponses(create))

    def resolve_credential():
        credential_requests.append("requested")
        return "controlled-sdk"

    transport = BootstrapV3OpenAIProjectAssertionsTransport(
        adapter=_adapter(text), egress_authorized=lambda _request: authorized,
        credential_resolver=resolve_credential, client=OpenAIResponsesApiClient(sdk_factory=sdk_factory),
    )
    assert transport(_request(text)) is None
    assert constructions == sent == credential_requests == []

    authorized = True
    result = transport(_request(text))
    assert result is not None and result[1] == payload.encode("utf-8")
    assert [fact.predicate_id for fact in result[0].facts] == ["project_owner"]
    assert credential_requests == ["requested"]
    assert constructions == [{"api_key": "controlled-sdk", "timeout": 10.0, "max_retries": 0}]
    assert sent == [{
        "model": OPENAI_PROJECT_ASSERTIONS_MODEL,
        "input": [
            {"role": "system", "content": [{"type": "input_text", "text": PROJECT_ASSERTIONS_PROMPT}]},
            {"role": "user", "content": [{"type": "input_text", "text": text}]},
        ],
        "text": {"format": {"type": "json_schema", "name": "memorii_project_assertions", "strict": True, "schema": PROJECT_ASSERTIONS_OUTPUT_SCHEMA}},
        "store": False,
        "background": False,
    }]


@pytest.mark.parametrize("error", [OpenAIResponsesSdkError, AssertionError])
def test_explicit_sdk_failure_never_constructs_default_client(monkeypatch, error) -> None:
    def default_factory(**_kwargs):
        pytest.fail("explicit SDK failure used the default client")

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=default_factory, OpenAIError=Exception))

    def create(**_kwargs):
        raise error("controlled SDK failure")

    client = OpenAIResponsesApiClient(
        sdk_factory=lambda **_kwargs: _Sdk(_SdkResponses(create))
    )

    def complete():
        return client.complete(
            api_key="controlled-sdk", model=OPENAI_PROJECT_ASSERTIONS_MODEL, system_prompt="prompt",
            source_segment="source", output_schema={}, store=False, background=False,
        )

    if error is OpenAIResponsesSdkError:
        assert complete() is None
    else:
        with pytest.raises(error, match="controlled SDK failure"):
            complete()

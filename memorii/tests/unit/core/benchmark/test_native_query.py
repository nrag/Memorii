"""The governed belief read's provider boundary."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from memorii.core.benchmark.directory_checkpoint import directory_checkpoint_fixture
from memorii.core.benchmark.memory_evolution_runtime.native_query import GovernedBeliefQueryRuntime
from memorii.core.benchmark.memory_evolution_runtime.native_session import (
    NativeCertificationSession,
    NativeSessionAccess,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import RuntimeCheckpointReadRequest
from memorii.core.llm_config import LLMRuntimeConfig
from memorii.core.memory_evolution.directory_source import (
    HostObservedSourceV1,
    OwnershipSubjectMentionV1,
    OwnershipSubjectV1,
)
from memorii.core.memory_evolution.ingestion_contracts import DeliveryIdentity, DeliveryPrincipalBinding
from memorii.core.provider.directory_read import RankedOwnershipEvidenceRequestV1, RankedOwnershipEvidenceResponseV1
from memorii.core.provider.service import OwnershipEvidenceReadIngress, ProviderMemoryService
from memorii.domain.enums import ProviderAttemptStatus

_MODEL = "gpt-4.1-mini"
_QUESTION = "Which Atlas migration ownership hypothesis should rank highest?"


def _request() -> RuntimeCheckpointReadRequest:
    return RuntimeCheckpointReadRequest(
        query_or_task=_QUESTION,
        reference_time=datetime(2031, 5, 18, 9, tzinfo=UTC),
        query_language="en",
        task_id="task:private",
        session_id="session:private",
        user_id="user:private",
        checkpoint_index=2,
    )


def _runtime() -> GovernedBeliefQueryRuntime:
    return GovernedBeliefQueryRuntime(
        LLMRuntimeConfig(provider="openai", api_key="controlled-query-token", model=_MODEL, max_retries=0),
    )


def _install_sdk(
    monkeypatch: pytest.MonkeyPatch,
    output: Callable[[], str],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    constructions: list[dict[str, object]] = []
    calls: list[dict[str, object]] = []

    def create(**request: object) -> SimpleNamespace:
        calls.append(request)
        return SimpleNamespace(output_text=output(), model=f"{_MODEL}-2026-06-01")

    def openai(**settings: object) -> SimpleNamespace:
        constructions.append(settings)
        return SimpleNamespace(responses=SimpleNamespace(create=create))

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=openai, OpenAIError=RuntimeError))
    return constructions, calls


def _proposal() -> dict[str, object]:
    return {
        "language": "en",
        "temporal_intent": "belief",
        "temporal_expression": {"expression_kind": "current"},
        "candidate_entity_ids": [],
        "predicate_id": "owner",
        "subject_entity_id": None,
        "graph_patterns": [],
        "entity_mentions": ["Atlas"],
        "model_confidence": 0.9,
        "abstention_reason": None,
    }


@pytest.mark.parametrize(
    ("changes", "confirmed"),
    [
        pytest.param({}, True, id="belief"),
        pytest.param(
            {"temporal_intent": "ambiguous", "temporal_expression": None, "abstention_reason": "unclear"},
            False,
            id="abstention",
        ),
        pytest.param({"temporal_intent": "current"}, False, id="wrong-intent"),
        pytest.param(
            {"candidate_entity_ids": ["invented-entity"], "subject_entity_id": "invented-entity"},
            False,
            id="untrusted-identity",
        ),
    ],
)
def test_belief_query_requires_a_valid_interpretation_from_the_observed_sdk_response(
    monkeypatch: pytest.MonkeyPatch,
    changes: dict[str, object],
    confirmed: bool,
) -> None:
    constructions, calls = _install_sdk(monkeypatch, lambda: json.dumps(_proposal() | changes))
    request = _request()
    authorizations = []

    def authorize(candidate: RuntimeCheckpointReadRequest, model: str) -> bool:
        authorizations.append((candidate, model))
        return True

    accepted, observation = _runtime().confirm(request, authorize=authorize)

    assert accepted is confirmed
    assert authorizations and all(item == (request, _MODEL) for item in authorizations)
    (construction,) = constructions
    (call,) = calls
    assert construction["max_retries"] == 0
    assert call["model"] == _MODEL
    assert call["store"] is False
    assert _QUESTION in str(call["input"])
    for private in (request.task_id, request.session_id, request.user_id):
        assert private is not None and private not in str(call["input"])
    assert observation is not None and observation.checkpoint_index == request.checkpoint_index
    (attempt,) = observation.attempts
    assert attempt.invocation_id == observation.invocation_id
    assert attempt.ordinal == 1 and attempt.outcome == "response_received"
    assert attempt.requested_model == _MODEL and attempt.actual_model == f"{_MODEL}-2026-06-01"
    assert attempt.provider_status is ProviderAttemptStatus.SUCCEEDED


@pytest.mark.parametrize("missing_index", [False, True], ids=["denied-egress", "uncorrelated-checkpoint"])
def test_belief_query_preflight_denial_does_not_construct_the_sdk(
    monkeypatch: pytest.MonkeyPatch,
    missing_index: bool,
) -> None:
    constructions, calls = _install_sdk(monkeypatch, lambda: pytest.fail("denied query reached the SDK"))
    request = replace(_request(), checkpoint_index=None) if missing_index else _request()
    assert _runtime().confirm(request, authorize=lambda *_: missing_index) == (False, None)
    assert not constructions and not calls


def test_belief_query_rechecks_authorization_at_the_transport_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    constructions, calls = _install_sdk(monkeypatch, lambda: pytest.fail("revoked query reached the SDK"))
    grants = iter((True, False))

    assert _runtime().confirm(_request(), authorize=lambda *_: next(grants)) == (False, None)
    assert not constructions and not calls


def test_belief_query_revoked_during_response_keeps_dispatch_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    current = True

    def revoke() -> str:
        nonlocal current
        current = False
        return json.dumps(_proposal())

    _, calls = _install_sdk(monkeypatch, revoke)

    confirmed, observation = _runtime().confirm(_request(), authorize=lambda *_: current)

    assert not confirmed and len(calls) == 1
    assert observation is not None
    (attempt,) = observation.attempts
    assert attempt.provider_status is ProviderAttemptStatus.SUCCEEDED


@pytest.mark.parametrize("path", ["confirmed", "abstained", "egress-denied", "scope-denied", "expires-during-read"])
def test_native_session_gates_the_protected_belief_read_on_the_observed_query(
    monkeypatch: pytest.MonkeyPatch,
    path: str,
) -> None:
    proposal = _proposal()
    if path == "abstained":
        proposal.update(temporal_intent="ambiguous", temporal_expression=None, abstention_reason="unclear")
    _, calls = _install_sdk(monkeypatch, lambda: json.dumps(proposal))
    request = _request()
    confirmed = path == "confirmed"
    expires_during_read = path == "expires-during-read"
    dispatched = path in {"confirmed", "abstained"} or expires_during_read
    grant_current = True
    fixture, _ = directory_checkpoint_fixture("belief_dependency_and_reranking")
    subject = OwnershipSubjectV1(
        connector_namespace="org_directory",
        tenant_partition_id="private-test-tenant",
        fact_scope=f"task:{request.task_id}",
        kind="project",
        external_id="private-test-subject",
    )
    mention = "Atlas migration"
    source_text = f"{mention} owner = Bob.".encode()
    principal = DeliveryPrincipalBinding.create(
        principal_subject_id="test-subject",
        tenant_partition_id=subject.tenant_partition_id,
        provider_identity="test-provider",
    )
    retained = HostObservedSourceV1(
        kind="participant_assertion",
        enrollment_id="prior-enrollment",
        delivery_identity=DeliveryIdentity.create(principal, "retained-ownership"),
        retained_message_reference="retained-message",
        source_time=request.reference_time - timedelta(minutes=1),
        content_digest=sha256(source_text).hexdigest(),
        required_scope_set_digest="1" * 64,
        subject=OwnershipSubjectMentionV1(subject=subject, start=0, end=len(mention), quote=mention),
        signature="0" * 128,
    )
    protected_access = Mock(spec=OwnershipEvidenceReadIngress)
    provider = Mock(spec=ProviderMemoryService)
    protected_request = RankedOwnershipEvidenceRequestV1(
        subject=subject,
        reference_time=request.reference_time,
        purpose="belief",
    )

    def retrieve(
        candidate: RankedOwnershipEvidenceRequestV1,
        *,
        opaque_host_ingress: object,
    ) -> RankedOwnershipEvidenceResponseV1:
        nonlocal grant_current
        assert len(calls) == 1
        assert candidate == protected_request and opaque_host_ingress is protected_access
        grant_current = not expires_during_read
        return RankedOwnershipEvidenceResponseV1(status="empty")

    def require_current_grant() -> None:
        if not grant_current:
            raise ValueError("scenario grant is no longer current")

    provider.retrieve_context.side_effect = retrieve
    scope = Mock(return_value=None if path == "scope-denied" else protected_access)
    continuation = Mock(return_value=None)
    native = NativeCertificationSession(
        0,
        NativeSessionAccess(
            provider=provider,
            fixture=fixture,
            observe_source=Mock(),
            directory_connector=Mock(),
            admit_action=Mock(),
            graph_requests=Mock(),
            ownership_access=scope,
            continuation_access=continuation,
            extraction_attempts=tuple,
            authorize_query_egress=lambda *_: path != "egress-denied",
            belief_query_runtime=_runtime(),
            require_current_grant=require_current_grant,
        ),
    )
    # Seed the post-intake binding. Durable intake is exercised by the directory checkpoint tests.
    native._ownership_sources["retained-source"] = (retained, source_text)

    if expires_during_read:
        with pytest.raises(ValueError, match="scenario grant is no longer current"):
            native.read_checkpoint(request)
        with pytest.raises(ValueError, match="scenario grant is no longer current"):
            native.provider_evidence()
        provider.retrieve_context.assert_called_once_with(protected_request, opaque_host_ingress=protected_access)
        return

    read = native.read_checkpoint(request)

    scope.assert_called_once_with(request, subject)
    assert len(calls) == int(dispatched)
    if confirmed:
        provider.retrieve_context.assert_called_once_with(protected_request, opaque_host_ingress=protected_access)
    else:
        provider.retrieve_context.assert_not_called()
    assert read.ownership_evidence is None and read.retrieval_decision is None
    if path in {"abstained", "egress-denied"}:
        continuation.assert_not_called()
        assert read.composition_failures == ("governed_belief_query_unavailable",)
    assert len(read.provider_dispatches) == int(dispatched)
    assert (read.provider_invocation_id is not None) is dispatched
    evidence = native.provider_evidence()
    assert not evidence.extraction_attempts and len(evidence.queries) == int(dispatched)
    if dispatched:
        (observed,) = evidence.queries
        assert observed.checkpoint_index == request.checkpoint_index
        assert observed.invocation_id == read.provider_invocation_id and observed.attempts == read.provider_dispatches

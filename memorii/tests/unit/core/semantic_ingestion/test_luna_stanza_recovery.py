from dataclasses import dataclass
from hashlib import sha256

import pytest

from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchProgress,
    is_luna_recovery_dispatch_transition,
)
from memorii.core.semantic_ingestion.luna_stanza_recovery import LunaStanzaProjectAssertionRecovery
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)


@dataclass
class _Journal:
    value: object = None

    def read(self) -> tuple[bool, object]:
        return True, self.value

    def advance(self, *, expected: object, updated: object) -> bool:
        if self.value != expected or not is_luna_recovery_dispatch_transition(expected, updated):
            return False
        self.value = updated
        return True


@dataclass(frozen=True)
class _Candidate:
    proposal: ProviderSemanticProposal
    artifact_bytes: bytes = b'{"producer":"stanza"}'
    analyzer_manifest_digest: str = "b" * 64


@pytest.fixture
def request_payload():
    text = "Mars Venus project owner is Ada Ray."
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:luna-stanza", source_text=text, source_digest=sha256(text.encode()).hexdigest(),
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    return request


def test_confirmed_transport_failures_authorize_only_one_local_call(request_payload) -> None:
    journal = _Journal()
    events = []

    def dispatch(request, *, permit):
        assert request == request_payload and permit()
        assert not permit()
        events.append("luna")
        return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)

    def recover(request):
        assert request == request_payload
        assert LunaRecoveryDispatchProgress.model_validate(journal.value).recovery_permitted
        events.append("stanza")
        text = request.segment.segment_text
        return _Candidate(ProviderSemanticProposal(
            mentions=(
                ProviderMention(local_id="project", mention_quote="Mars Venus", mention_context_quote=text),
                ProviderMention(local_id="person", mention_quote="Ada Ray", mention_context_quote=text),
            ),
            facts=(ProviderFact(
                local_id="owner", predicate_id="project_owner", subject_entity_ref="project",
                object=ProviderEntityObject(entity_ref="person"), assertion_quote=text,
                predicate_anchor_quote="owner", polarity="positive", commitment="asserted",
            ),),
            abstained=False,
        ))

    result = LunaStanzaProjectAssertionRecovery(
        profile_digest="a" * 64, analyzer_manifest_digest="b" * 64,
        request_is_authorized=lambda _: True, dispatch=dispatch, recover=recover,
    ).propose(request=request_payload, journal=journal)

    assert result is not None and result.origin == "stanza"
    assert result.analyzer_manifest_digest == "b" * 64
    assert events == ["luna", "luna", "luna", "stanza"]


def test_confirmed_provider_authorization_errors_use_the_three_call_fallback_budget(request_payload) -> None:
    from memorii.core.semantic_ingestion.luna_project_assertion_transport import LunaResponsesSdkError
    from tests.unit.core.semantic_ingestion.test_luna_project_assertion_dispatch import _transport

    events = []

    def create(**_kwargs):
        events.append("luna")
        raise LunaResponsesSdkError("controlled provider error", status_code=401)

    transport, recorder = _transport(create=create)
    text = request_payload.segment.segment_text
    candidate = _Candidate(ProviderSemanticProposal(
        mentions=(ProviderMention(local_id="project", mention_quote="Mars Venus", mention_context_quote=text),
                  ProviderMention(local_id="person", mention_quote="Ada Ray", mention_context_quote=text)),
        facts=(ProviderFact(local_id="owner", predicate_id="project_owner", subject_entity_ref="project",
                            object=ProviderEntityObject(entity_ref="person"), assertion_quote=text,
                            predicate_anchor_quote="owner", polarity="positive", commitment="asserted"),),
        abstained=False,
    ))

    def recover(_request):
        events.append("stanza")
        return candidate

    result = LunaStanzaProjectAssertionRecovery(
        profile_digest="a" * 64, analyzer_manifest_digest="b" * 64,
        request_is_authorized=lambda _: True, dispatch=transport.dispatch_once, recover=recover,
    ).propose(request=request_payload, journal=_Journal())
    assert result is not None and result.origin == "stanza"
    assert events == ["luna", "luna", "luna", "stanza"]
    assert len(recorder.attempts()) == 3


def test_in_progress_provider_response_never_triggers_retry_or_fallback(request_payload) -> None:
    from tests.unit.core.semantic_ingestion.test_luna_project_assertion_dispatch import _reply, _transport

    events = []

    def create(**_kwargs):
        events.append("luna")
        return _reply(status="in_progress")

    transport, _ = _transport(create=create)
    controller = LunaStanzaProjectAssertionRecovery(
        profile_digest="a" * 64, analyzer_manifest_digest="b" * 64,
        request_is_authorized=lambda _: True, dispatch=transport.dispatch_once,
        recover=lambda _: pytest.fail("unknown completion cannot authorize fallback"),
    )
    journal = _Journal()
    first = controller.propose(request=request_payload, journal=journal)
    assert first is not None and first.origin == "source_only"
    assert controller.propose(request=request_payload, journal=journal, allow_dispatch=False) == first
    assert events == ["luna"]


@pytest.mark.parametrize("retryable_before_abstention", [0, 1, 2])
def test_luna_abstention_terminates_the_budget_and_resumes_without_dispatch(
    request_payload, retryable_before_abstention,
) -> None:
    journal = _Journal()
    calls = 0

    def dispatch(request, *, permit):
        nonlocal calls
        assert permit()
        calls += 1
        if calls <= retryable_before_abstention:
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        return ProjectAssertionDispatchResult(
            "abstained", dispatched=True, proposal=ProviderSemanticProposal(abstained=True), response_bytes=b"{}",
        )

    def recover(request):
        raise AssertionError("A valid Luna abstention cannot invoke Stanza")

    controller = LunaStanzaProjectAssertionRecovery(
        profile_digest="a" * 64, analyzer_manifest_digest="b" * 64,
        request_is_authorized=lambda _: True, dispatch=dispatch, recover=recover,
    )
    result = controller.propose(request=request_payload, journal=journal)
    assert result is not None and result.origin == "luna" and result.proposal.abstained
    assert controller.propose(request=request_payload, journal=journal, allow_dispatch=False) == result
    assert calls == retryable_before_abstention + 1


def test_reserved_attempt_after_restart_does_not_authorize_dispatch_or_recovery(request_payload) -> None:
    pending = LunaRecoveryDispatchProgress(
        profile_digest="a" * 64, request_digest=request_payload.request_digest,
        dispatches=("retryable_failure", "retryable_failure", "reserved"),
    )

    def unexpected(*args, **kwargs):
        raise AssertionError("An indeterminate dispatch cannot be retried or treated as a failure")

    result = LunaStanzaProjectAssertionRecovery(
        profile_digest="a" * 64, analyzer_manifest_digest="b" * 64,
        request_is_authorized=lambda _: True, dispatch=unexpected, recover=unexpected,
    ).propose(request=request_payload, journal=_Journal(pending.model_dump(mode="json")))
    assert result is not None and result.origin == "source_only" and result.dispatch_progress == pending


def test_unanswered_luna_call_leaves_its_reservation_unresolved(request_payload) -> None:
    journal = _Journal()
    calls = []

    def dispatch(request, *, permit):
        assert permit()
        calls.append(request)
        return ProjectAssertionDispatchResult("indeterminate", dispatched=True)

    def recover(request):
        pytest.fail("an unanswered request must not invoke Stanza")

    controller = LunaStanzaProjectAssertionRecovery(
        profile_digest="a" * 64, analyzer_manifest_digest="b" * 64,
        request_is_authorized=lambda _: True, dispatch=dispatch, recover=recover,
    )
    first = controller.propose(request=request_payload, journal=journal)
    assert first is not None and first.origin == "source_only"
    assert controller.propose(request=request_payload, journal=journal, allow_dispatch=False) == first
    assert calls == [request_payload]
    assert LunaRecoveryDispatchProgress.model_validate(journal.value).dispatches == ("reserved",)


def test_startup_never_dispatches_an_unused_permit(request_payload) -> None:
    progress = LunaRecoveryDispatchProgress(
        profile_digest="a" * 64, request_digest=request_payload.request_digest, dispatches=("retryable_failure",),
    )
    journal = _Journal(progress.model_dump(mode="json"))

    def unexpected(*args, **kwargs):
        pytest.fail("Startup resume must only use retained evidence")

    controller = LunaStanzaProjectAssertionRecovery(
        profile_digest="a" * 64, analyzer_manifest_digest="b" * 64,
        request_is_authorized=lambda _: True, dispatch=unexpected, recover=unexpected,
    )
    assert controller.propose(request=request_payload, journal=journal, allow_dispatch=False) is None
    assert journal.value == progress.model_dump(mode="json")

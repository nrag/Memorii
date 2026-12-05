"""The open profile retries only confirmed failed provider calls."""

from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.contracts import BootstrapStanzaLanePayloadV3, ProviderSemanticProposal
from memorii.core.semantic_ingestion.detected_luna_stanza_recovery import (
    DetectedLunaStanzaRecovery,
    classify_open_luna_dispatch,
)
from memorii.core.semantic_ingestion.detected_stanza_qualification import assess_detected_stanza_candidates
from memorii.core.semantic_ingestion.linguistic_adapters import LinguisticAdapterUnavailable
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import is_luna_recovery_dispatch_transition


@pytest.mark.parametrize("qualified", [False, True])
def test_confirmed_semantic_rejection_is_failed_dispatch(qualified):
    original = ProjectAssertionDispatchResult(
        "accepted", dispatched=True, proposal=ProviderSemanticProposal(abstained=False), response_bytes=b"{}",
    )
    result = classify_open_luna_dispatch(original, qualification="qualified" if qualified else "rejected")
    assert result.outcome == ("accepted" if qualified else "retryable_failure")
    assert result.dispatched


def test_confirmed_validation_failure_retries_but_unverified_or_denied_calls_do_not():
    invalid = ProjectAssertionDispatchResult("rejected", dispatched=True, retryable_validation_rejection=True)
    assert classify_open_luna_dispatch(invalid).outcome == "retryable_failure"
    for original in (
        ProjectAssertionDispatchResult("rejected", dispatched=True),
        ProjectAssertionDispatchResult("indeterminate", dispatched=True),
        ProjectAssertionDispatchResult("denied", dispatched=False),
        ProjectAssertionDispatchResult("unavailable", dispatched=False),
        ProjectAssertionDispatchResult(
            "abstained", dispatched=True, proposal=ProviderSemanticProposal(abstained=True), response_bytes=b"{}",
        ),
    ):
        assert classify_open_luna_dispatch(original) == original
    with pytest.raises(ValueError):
        ProjectAssertionDispatchResult("denied", dispatched=False, retryable_validation_rejection=True)


@pytest.mark.parametrize("failure", ["transport", "schema", "semantic"])
def test_three_confirmed_failures_dispatch_three_times_then_recover(failure):
    class Journal:
        value = None

        def read(self):
            return True, self.value

        def advance(self, *, expected, updated):
            if self.value != expected or not is_luna_recovery_dispatch_transition(expected, updated):
                return False
            self.value = updated
            return True

    calls = []
    def dispatch(_request, *, permit):
        assert permit()
        calls.append(failure)
        if failure == "transport":
            result = ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
            return classify_open_luna_dispatch(result)
        if failure == "schema":
            result = ProjectAssertionDispatchResult("rejected", dispatched=True, retryable_validation_rejection=True)
            return classify_open_luna_dispatch(result)
        result = ProjectAssertionDispatchResult(
            "accepted", dispatched=True, proposal=ProviderSemanticProposal(abstained=False), response_bytes=b"{}",
        )
        return classify_open_luna_dispatch(result, qualification="rejected")

    lanes = SimpleNamespace(
        selection=SimpleNamespace(selection_digest="a" * 64),
        for_route=lambda _route: SimpleNamespace(stanza_manifest=SimpleNamespace(manifest_digest="b" * 64)),
    )
    request = SimpleNamespace(
        request_digest="c" * 64, segment=SimpleNamespace(bootstrap_projection=SimpleNamespace(bootstrap_route=object())),
    )
    controller = DetectedLunaStanzaRecovery(
        lanes=lanes, request_is_authorized=lambda _request: True, dispatch=dispatch,
        recover=lambda _request, manifest: SimpleNamespace(
            proposal=ProviderSemanticProposal(abstained=False), artifact_bytes=b"qualified", analyzer_manifest_digest=manifest,
        ),
    )
    result = controller.propose(request=request, journal=Journal())
    assert result is not None and result.origin == "stanza"
    assert len(calls) == 3 and result.dispatch_progress.dispatches == ("retryable_failure",) * 3


def test_unavailable_local_qualification_stops_after_one_dispatch_and_replays_without_egress():
    class Journal:
        value = None

        def read(self):
            return True, self.value

        def advance(self, *, expected, updated):
            if self.value != expected or not is_luna_recovery_dispatch_transition(expected, updated):
                return False
            self.value = updated
            return True

    calls = []
    def dispatch(_request, *, permit):
        assert permit()
        calls.append("dispatched")
        result = ProjectAssertionDispatchResult(
            "accepted", dispatched=True, proposal=ProviderSemanticProposal(abstained=False), response_bytes=b"{}",
        )
        return classify_open_luna_dispatch(result, qualification="unavailable")

    lanes = SimpleNamespace(
        selection=SimpleNamespace(selection_digest="a" * 64),
        for_route=lambda _route: SimpleNamespace(stanza_manifest=SimpleNamespace(manifest_digest="b" * 64)),
    )
    request = SimpleNamespace(
        request_digest="c" * 64, segment=SimpleNamespace(bootstrap_projection=SimpleNamespace(bootstrap_route=object())),
    )
    journal = Journal()
    controller = DetectedLunaStanzaRecovery(
        lanes=lanes, request_is_authorized=lambda _request: True, dispatch=dispatch,
        recover=lambda *_args: pytest.fail("unavailable parser evidence must not trigger fallback"),
    )
    first = controller.propose(request=request, journal=journal)
    assert first is not None and first.origin == "source_only"
    assert first.dispatch_progress.dispatches == ("qualification_unavailable",)
    assert calls == ["dispatched"]
    replay = controller.propose(request=request, journal=journal, allow_dispatch=False)
    assert replay == first
    assert calls == ["dispatched"]


@pytest.mark.parametrize("evidence", [
    None, LinguisticAdapterUnavailable("parser unavailable"), (),
    (SimpleNamespace(lane="stanza", lane_payload=BootstrapStanzaLanePayloadV3.model_construct(
        analysis=SimpleNamespace(status="partial"),
    )),),
])
def test_assessment_distinguishes_missing_parser_from_rejected_candidate(monkeypatch, evidence):
    from memorii.core.semantic_ingestion.bootstrap_v3_evidence import BootstrapV3EvidenceProducer

    def produce(_self, **_kwargs):
        if isinstance(evidence, Exception):
            raise evidence
        return evidence

    monkeypatch.setattr(BootstrapV3EvidenceProducer, "produce", produce)
    request = object()
    material = SimpleNamespace(
        runtime_authority=SimpleNamespace(proposal_requests=(request,), payload_limit_authority=object()),
        linguistic_request=object(), predicate_request=object(), temporal_request=object(),
    )
    lanes = SimpleNamespace(stanza=object(), spacy=object(), predicate=object(), temporal=object())
    assessment = assess_detected_stanza_candidates(
        request=request, candidate=SimpleNamespace(proposal=ProviderSemanticProposal(abstained=False)),
        material=material, lanes=lanes, resolve_quote=object(), projection_quote_verifier=object(),
        is_current=lambda: True,
    )
    assert assessment.status == ("rejected" if evidence == () else "unavailable")
    assert assessment.proposal is None

@pytest.mark.parametrize("changed_selection", ["nominal_selection_digest", "syntax_selection_digest", "literal_date_selection_digest"])
def test_selected_pack_change_cannot_replay_prior_dispatch(changed_selection):
    class Journal:
        value = None

        def read(self):
            return True, self.value

        def advance(self, *, expected, updated):
            if self.value != expected or not is_luna_recovery_dispatch_transition(expected, updated):
                return False
            self.value = updated
            return True

    calls = []

    def dispatch(_request, *, permit):
        assert permit()
        calls.append(1)
        return ProjectAssertionDispatchResult("unavailable", dispatched=True)

    lanes = SimpleNamespace(
        selection=SimpleNamespace(selection_digest="a" * 64),
        for_route=lambda _route: SimpleNamespace(stanza_manifest=SimpleNamespace(manifest_digest="b" * 64)),
    )
    request = SimpleNamespace(
        request_digest="c" * 64, segment=SimpleNamespace(bootstrap_projection=SimpleNamespace(bootstrap_route=object())),
    )
    selections = {"mention_selection_digest": "d" * 64, "nominal_selection_digest": "e" * 64,
                  "syntax_selection_digest": "f" * 64, "literal_date_selection_digest": "1" * 64}
    def controller(selected):
        return DetectedLunaStanzaRecovery(lanes=lanes, request_is_authorized=lambda _: True,
                                          dispatch=dispatch, recover=lambda *_: None,
                                          enable_mention_only=True, **selected)
    journal = Journal()
    assert controller(selections).propose(request=request, journal=journal) is not None
    changed = selections | {changed_selection: "2" * 64}
    assert controller(changed).propose(request=request, journal=journal, allow_dispatch=False) is None
    assert calls == [1]


def test_selected_recovery_profile_preserves_legacy_digests():
    from memorii.core.semantic_ingestion.contracts import contract_digest
    from memorii.core.semantic_ingestion.detected_luna_stanza_recovery import detected_recovery_profile_digest

    assert detected_recovery_profile_digest(base="a" * 64) == "a" * 64
    assert detected_recovery_profile_digest(base="a" * 64, mention="b" * 64) == contract_digest(
        b"memorii.semantic-ingestion.detected-mention-recovery-profile.v1", ("a" * 64, "b" * 64))
    assert detected_recovery_profile_digest(base="a" * 64, event_fact="c" * 64) == contract_digest(
        b"memorii.semantic-ingestion.detected-selected-recovery-profile.v4",
        ("a" * 64, None, None, None, None, None, "c" * 64))
    assert detected_recovery_profile_digest(base="a" * 64, nominal_date="d" * 64) == contract_digest(
        b"memorii.semantic-ingestion.detected-selected-recovery-profile.v5",
        ("a" * 64, None, None, None, None, None, None, "d" * 64))

@pytest.mark.parametrize("selection", ["nominal_selection_digest", "literal_date_selection_digest", "source_clause_selection_digest", "event_fact_selection_digest", "nominal_date_selection_digest"])
def test_nonmention_selected_pack_change_cannot_resume_legacy_progress(selection):
    from memorii.core.semantic_ingestion.luna_recovery_dispatch import LunaRecoveryDispatchProgressV2

    lanes = SimpleNamespace(
        selection=SimpleNamespace(selection_digest="a" * 64),
        for_route=lambda _route: SimpleNamespace(stanza_manifest=SimpleNamespace(manifest_digest="b" * 64)),
    )
    request = SimpleNamespace(
        request_digest="c" * 64, segment=SimpleNamespace(bootstrap_projection=SimpleNamespace(bootstrap_route=object())),
    )
    legacy = LunaRecoveryDispatchProgressV2(profile_digest="a" * 64, request_digest=request.request_digest,
                                            dispatches=("retryable_failure",))
    journal = SimpleNamespace(read=lambda: (True, legacy.model_dump(mode="json")))
    controller = DetectedLunaStanzaRecovery(lanes=lanes, request_is_authorized=lambda _: True,
        dispatch=lambda *_args, **_kwargs: pytest.fail("foreign replay cannot dispatch"),
        recover=lambda *_args: pytest.fail("foreign replay cannot recover"), **{selection: "d" * 64})
    assert controller.propose(request=request, journal=journal, allow_dispatch=False) is None

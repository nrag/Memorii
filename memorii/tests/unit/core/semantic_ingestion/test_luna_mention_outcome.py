"""The opt-in journal binds operation-free mentions to a real selected outcome."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import RecoverableBootstrapV3ProposalProducer
from memorii.core.semantic_ingestion.contracts import ProviderMention, ProviderSemanticProposal
from memorii.core.semantic_ingestion.detected_luna_stanza_recovery import (
    DetectedLunaStanzaRecovery,
    classify_open_luna_dispatch,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchProgressV2,
    LunaRecoveryDispatchProgressV3,
    validate_luna_recovery_publication,
)
from memorii.core.semantic_ingestion.luna_stanza_recovery import LunaStanzaProjectAssertionRecovery
from tests.unit.core.semantic_ingestion.test_luna_stanza_recovery import _Candidate, _Journal
from tests.unit.core.semantic_ingestion.test_open_graph_proposals import _fixture


@pytest.mark.parametrize("mode", ("primary", "fallback", "abstention"))
def test_detected_controller_selects_opt_in_mention_outcome_without_confusing_abstention(mode):
    text = "Mira met the archivist"
    request, material, quotes, _adapter = _fixture(text)
    candidate = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="mira", mention_quote="Mira", mention_context_quote=text),
    ), abstained=False)
    lanes = SimpleNamespace(selection=SimpleNamespace(selection_digest="a" * 64),
                            for_route=lambda _: SimpleNamespace(stanza_manifest=SimpleNamespace(manifest_digest="b" * 64)))
    calls = []

    def dispatch(_request, *, permit):
        assert permit()
        calls.append("luna")
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        if mode == "abstention":
            return classify_open_luna_dispatch(ProjectAssertionDispatchResult(
                "abstained", dispatched=True, proposal=ProviderSemanticProposal(abstained=True), response_bytes=b"{}"))
        return classify_open_luna_dispatch(ProjectAssertionDispatchResult(
            "accepted", dispatched=True, proposal=candidate, response_bytes=b"response"), qualification="qualified")

    def recover(_request, manifest):
        assert mode == "fallback" and manifest == "b" * 64
        calls.append("stanza")
        return _Candidate(candidate)

    detected = DetectedLunaStanzaRecovery(lanes=lanes, request_is_authorized=lambda _: True,
        dispatch=dispatch, recover=recover, enable_mention_only=True, mention_selection_digest="d" * 64)
    producer = RecoverableBootstrapV3ProposalProducer(recovery=detected, resolve_quote=quotes.resolve,
        projection_quote_verifier=quotes, enable_mention_only=True)
    journal = _Journal()
    payload = producer.produce(requests=(request,), payload_limit_authority=material.runtime_authority.payload_limit_authority,
                               journal=journal, allow_dispatch=True)
    assert payload is not None
    progress = validate_luna_recovery_publication(journal.value, payload)
    assert isinstance(progress, LunaRecoveryDispatchProgressV3) and progress.proposal is not None
    if mode == "abstention":
        assert calls == ["luna"] and progress.proposal.outcome == "operations"
        assert not payload.normalized_proposals[0].mentions
    else:
        assert calls == (["luna"] if mode == "primary" else ["luna"] * 3 + ["stanza"])
        assert progress.proposal.outcome == "mentions"
        assert payload.normalized_proposals[0].mentions[0].mention_quote == "Mira"


@pytest.mark.parametrize("mode", ("primary", "fallback"))
def test_selected_mentions_bind_primary_or_three_failed_dispatches_and_replay(mode):
    text = "Mira met the archivist"
    request, material, quotes, _adapter = _fixture(text)
    candidate = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="mira", mention_quote="Mira", mention_context_quote=text,
                        proposed_type="unrestricted label"),
    ), abstained=False)
    calls = []

    def dispatch(_request, *, permit):
        assert permit()
        calls.append("luna")
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=candidate, response_bytes=b"response")

    controller = LunaStanzaProjectAssertionRecovery(
        profile_digest="a" * 64, analyzer_manifest_digest="b" * 64, request_is_authorized=lambda _: True,
        dispatch=dispatch, recover=lambda _: _Candidate(candidate), progress_type=LunaRecoveryDispatchProgressV3,
    )
    producer = RecoverableBootstrapV3ProposalProducer(recovery=controller, resolve_quote=quotes.resolve,
        projection_quote_verifier=quotes, enable_mention_only=True)
    journal = _Journal()
    limits = material.runtime_authority.payload_limit_authority
    payload = producer.produce(requests=(request,), payload_limit_authority=limits, journal=journal, allow_dispatch=True)
    assert payload is not None
    proposal, = payload.normalized_proposals
    assert proposal.status == "abstained" and not proposal.operation_members
    assert tuple(item.mention_quote for item in proposal.mentions) == ("Mira",)
    selected = validate_luna_recovery_publication(journal.value, payload)
    assert isinstance(selected, LunaRecoveryDispatchProgressV3)
    assert selected.proposal is not None and selected.proposal.outcome == "mentions"
    assert selected.proposal.origin == ("luna" if mode == "primary" else "stanza")
    assert len(calls) == (1 if mode == "primary" else 3)
    assert producer.produce(requests=(request,), payload_limit_authority=limits, journal=journal,
                            allow_dispatch=False) == payload
    assert len(calls) == (1 if mode == "primary" else 3)

    changed = deepcopy(journal.value)
    changed["proposal"]["outcome"] = "operations"
    with pytest.raises(ValueError):
        validate_luna_recovery_publication(changed, payload)
    if mode == "primary":
        changed = deepcopy(journal.value)
        changed["primary_evidence"]["proposal"]["mentions"][0]["mention_quote"] = "archivist"
        with pytest.raises(ValueError):
            validate_luna_recovery_publication(changed, payload)
    else:
        changed = deepcopy(journal.value)
        changed["dispatches"][0] = "rejected"
        with pytest.raises(ValueError):
            validate_luna_recovery_publication(changed, payload)


@pytest.mark.parametrize("enabled,progress_type", [
    (False, LunaRecoveryDispatchProgressV3), (True, LunaRecoveryDispatchProgressV2),
])
def test_mention_only_is_not_selected_without_both_explicit_opt_in_and_new_journal(enabled, progress_type):
    text = "Mira met the archivist"
    request, material, quotes, _adapter = _fixture(text)
    candidate = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="mira", mention_quote="Mira", mention_context_quote=text),
    ), abstained=False)

    def dispatch(_request, *, permit):
        assert permit()
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=candidate, response_bytes=b"response")

    controller = LunaStanzaProjectAssertionRecovery(
        profile_digest="a" * 64, analyzer_manifest_digest="b" * 64, request_is_authorized=lambda _: True,
        dispatch=dispatch, recover=lambda _: pytest.fail("accepted primary cannot invoke fallback"),
        progress_type=progress_type,
    )
    producer = RecoverableBootstrapV3ProposalProducer(recovery=controller, resolve_quote=quotes.resolve,
        projection_quote_verifier=quotes, enable_mention_only=enabled)
    assert producer.produce(requests=(request,), payload_limit_authority=material.runtime_authority.payload_limit_authority,
                            journal=_Journal(), allow_dispatch=True) is None


def test_merged_segment_journal_binds_primary_and_fallback_independently():
    from memorii.core.semantic_ingestion.bootstrap_v3_proposal import _merge_segment_payloads
    from memorii.core.semantic_ingestion.contracts import (
        BootstrapAnalysisProvenanceV1,
        BootstrapNormalizedProposalV3,
        BootstrapProposalAttemptV3,
        BootstrapProposalTransportRequestV3,
        contract_digest,
    )
    from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
        LunaRecoveryDispatchBatchV3,
        _proposal_run,
    )

    text = "Mira met the archivist"
    request, material, quotes, _adapter = _fixture(text)
    candidate = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="mira", mention_quote="Mira", mention_context_quote=text),
    ), abstained=False)

    def produce(fallback):
        def dispatch(_request, *, permit):
            assert permit()
            if fallback:
                return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
            return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=candidate, response_bytes=b"response")
        controller = LunaStanzaProjectAssertionRecovery(
            profile_digest="a" * 64, analyzer_manifest_digest="b" * 64, request_is_authorized=lambda _: True,
            dispatch=dispatch, recover=lambda _: _Candidate(candidate), progress_type=LunaRecoveryDispatchProgressV3,
        )
        producer = RecoverableBootstrapV3ProposalProducer(recovery=controller, resolve_quote=quotes.resolve,
            projection_quote_verifier=quotes, enable_mention_only=True)
        journal = _Journal()
        payload = producer.produce(requests=(request,), payload_limit_authority=material.runtime_authority.payload_limit_authority,
                                   journal=journal, allow_dispatch=True)
        assert payload is not None
        progress = validate_luna_recovery_publication(journal.value, payload)
        assert isinstance(progress, LunaRecoveryDispatchProgressV3)
        return payload, progress

    primary, primary_progress = produce(False)
    fallback, old_progress = produce(True)
    old_provenance, = fallback.bootstrap_analysis_provenances
    body = old_provenance.model_dump(mode="python", exclude={"provenance_digest"})
    body["segment_id"] += ":second"
    provenance = BootstrapAnalysisProvenanceV1(**body, provenance_digest=contract_digest(
        b"memorii.semantic-ingestion.bootstrap-analysis-provenance.v1", body))
    progress = LunaRecoveryDispatchProgressV3(
        profile_digest=old_progress.profile_digest, request_digest="c" * 64,
        dispatches=old_progress.dispatches,
    )
    old_remote, old_local = fallback.transport_requests
    remote = BootstrapProposalTransportRequestV3.create(**{
        **old_remote.model_dump(mode="python", exclude={"schema_version", "request_digest", "provenance_keys"}),
        "provenance_keys": (provenance.provenance_digest,),
    })
    local = BootstrapProposalTransportRequestV3.create(**{
        **old_local.model_dump(mode="python", exclude={"schema_version", "request_digest", "provenance_keys", "request_bytes_digest"}),
        "provenance_keys": (provenance.provenance_digest,),
        "request_bytes_digest": progress.local_input_digest("stanza", old_progress.proposal.analyzer_manifest_digest),
    })
    attempts = tuple(BootstrapProposalAttemptV3.create(
        attempt_ordinal=i, transport_request_digest=remote.request_digest,
        provider_response_digest=progress.unsuccessful_dispatch_digest(i), transport_status="failed",
    ) for i in range(3))
    attempts += (BootstrapProposalAttemptV3.create(attempt_ordinal=3, transport_request_digest=local.request_digest,
        provider_response_digest=old_progress.proposal.artifact_digest, transport_status="succeeded"),)
    old_normalized, = fallback.normalized_proposals
    normalized = BootstrapNormalizedProposalV3.create(**{
        **old_normalized.model_dump(mode="python", exclude={"schema_version", "proposal_digest", "segment_id",
                                                          "bootstrap_analysis_provenance", "originating_attempt_digest"}),
        "segment_id": provenance.segment_id, "bootstrap_analysis_provenance": provenance,
        "originating_attempt_digest": attempts[-1].attempt_digest,
    })
    second = _proposal_run(template=primary, provenance=provenance, transports=(remote, local),
                           attempts=attempts, normalized=normalized)
    selected = old_progress.proposal.model_copy(update={"remote_transport_digest": remote.request_digest,
                                                        "payload_digest": second.payload_digest})
    progress = progress.model_copy(update={"proposal": selected})
    merged = _merge_segment_payloads((primary, second))
    batch = LunaRecoveryDispatchBatchV3(request_digests=(primary_progress.request_digest, progress.request_digest),
                                        segments=(primary_progress, progress))
    assert validate_luna_recovery_publication(batch.model_dump(mode="json"), merged) == batch
    changed = batch.model_dump(mode="json")
    changed["segments"][1]["proposal"]["outcome"] = "operations"
    with pytest.raises(ValueError):
        validate_luna_recovery_publication(changed, merged)

"""Event-only states require the selected mention and independent source scope."""

from __future__ import annotations

import pytest
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import RecoverableBootstrapV3ProposalProducer
from memorii.core.semantic_ingestion.contracts import ProviderMention, ProviderSemanticProposal
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchProgressV3,
    validate_luna_recovery_publication,
)
from memorii.core.semantic_ingestion.luna_stanza_recovery import LunaStanzaProjectAssertionRecovery
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_event_observation import EventStatePattern, observe_source_event
from memorii.core.semantic_ingestion.source_event_state_publication_v2 import (
    event_mention_matches_selected_proposal,
    selected_event_mention,
)
from memorii.core.semantic_ingestion.source_event_state_records import build_source_observed_event_state
from tests.unit.core.semantic_ingestion.test_luna_stanza_recovery import _Candidate, _Journal
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture


def _selected(mode):
    text = "Lina finished Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("finished", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    pattern = EventStatePattern(state="finished", marker_lemmas=("finished",), marker_pos=("VERB",), on_event_head=True)
    source, bundle, selection = _fixture(text, words, state_patterns=(pattern,))
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    provider = ProviderSemanticProposal(mentions=(ProviderMention(local_id="event", mention_quote="finished",
        mention_context_quote=text),), abstained=False)
    def dispatch(_request, *, permit):
        assert permit()
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=provider, response_bytes=b"response")
    controller = LunaStanzaProjectAssertionRecovery(profile_digest="a" * 64, analyzer_manifest_digest="b" * 64,
        request_is_authorized=lambda _: True, dispatch=dispatch, recover=lambda _: _Candidate(provider),
        progress_type=LunaRecoveryDispatchProgressV3)
    producer = RecoverableBootstrapV3ProposalProducer(recovery=controller, resolve_quote=quotes.resolve,
        projection_quote_verifier=quotes, enable_mention_only=True)
    journal = _Journal()
    payload = producer.produce(requests=(request,), payload_limit_authority=material.runtime_authority.payload_limit_authority,
                               journal=journal, allow_dispatch=True)
    assert payload is not None
    progress = validate_luna_recovery_publication(journal.value, payload)
    assert isinstance(progress, LunaRecoveryDispatchProgressV3)
    record = build_source_observed_event_state(source=source, bundle=bundle, selection=selection,
                                               operation_fence_digest="e" * 64)
    assert record is not None
    return source, bundle, selection, payload.normalized_proposals[0], progress, record


@pytest.mark.parametrize("mode", ["primary", "fallback"])
def test_event_only_requires_exact_selected_primary_or_three_failure_mention(mode):
    _, _, _, proposal, progress, record = _selected(mode)
    assert selected_event_mention(record=record, proposal=proposal, progress=progress)
    assert event_mention_matches_selected_proposal(observation=record.observation, bundle=record.bundle,
                                                   proposal=proposal)
    assert len(progress.dispatches) == (1 if mode == "primary" else 3)
    assert record.observation.state is not None and record.observation.state.state == "finished"
    assert {role.role for role in record.observation.roles} == {"actor", "target"}
    mention, = proposal.mentions
    wrong_span = mention.model_copy(update={"mention_span": mention.mention_span.model_copy(update={"source_reference": "wrong"})})
    assert not selected_event_mention(record=record, proposal=proposal.model_copy(update={"mentions": (wrong_span,)}),
                                      progress=progress)
    assert not event_mention_matches_selected_proposal(observation=record.observation, bundle=record.bundle,
        proposal=proposal.model_copy(update={"mentions": (wrong_span,)}))
    assert not selected_event_mention(record=record, proposal=proposal.model_copy(update={"mentions": ()}), progress=progress)
    assert not selected_event_mention(record=record, proposal=proposal.model_copy(update={"segment_id": "foreign"}),
                                      progress=progress)
    assert not selected_event_mention(record=record, proposal=proposal.model_copy(update={"status": "complete"}),
                                      progress=progress)


def test_event_state_does_not_promote_negation_or_conditional_scope():
    for marker in ("not", "if"):
        text = f"Lina {marker} finished Orion."
        words = (("Lina", "PROPN", 2, "nsubj", ()), (marker, "PART", 2, "advmod", ()),
                 ("finished", "VERB", -1, "root", ()), ("Orion", "PROPN", 2, "obj", ()),
                 (".", "PUNCT", 2, "punct", ()))
        pattern = EventStatePattern(state="finished", marker_lemmas=("finished",), marker_pos=("VERB",), on_event_head=True)
        source, bundle, selection = _fixture(text, words, state_patterns=(pattern,))
        assert observe_source_event(source=source, bundle=bundle, selection=selection) is None

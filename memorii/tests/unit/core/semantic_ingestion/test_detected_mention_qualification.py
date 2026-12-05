"""Mention-only selection requires exact independent source observations."""

from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import RecoverableBootstrapV3ProposalProducer
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.detected_luna_stanza_recovery import DetectedLunaStanzaRecovery
from memorii.core.semantic_ingestion.detected_mention_qualification import (
    assess_primary_mentions,
    attach_stanza_mentions,
    select_stanza_mentions,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import validate_luna_recovery_publication
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from tests.unit.core.semantic_ingestion.test_luna_stanza_recovery import _Journal
from tests.unit.core.semantic_ingestion.test_source_mention_observation import _named_fixture


def _context(*, second_indices=(0, 2)):
    source, bundle, selection = _named_fixture(second_indices=second_indices)
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    return request, material, quotes, selection, bundle


def test_primary_requires_an_exact_independently_supported_model_mention():
    request, material, quotes, selection, bundle = _context(second_indices=(0,))
    candidate = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="a", mention_quote="Lina", mention_context_quote="Lina called Vega.",
                        proposed_type="open arbitrary label"),
        ProviderMention(local_id="b", mention_quote="Vega", mention_context_quote="Lina called Vega."),
    ), abstained=False)
    result = assess_primary_mentions(request=request, material=material, candidate=candidate,
        selection=selection, bundle=bundle, resolve_quote=quotes.resolve, projection_quote_verifier=quotes)
    assert result.status == "qualified" and result.proposal is not None
    assert [item.mention_quote for item in result.proposal.mentions] == ["Lina"]
    assert result.proposal.mentions[0].proposed_type == "open arbitrary label"
    assert assess_primary_mentions(request=request, material=material, candidate=ProviderSemanticProposal(abstained=True),
        selection=selection, bundle=bundle, resolve_quote=quotes.resolve, projection_quote_verifier=quotes).status == "rejected"


def test_stanza_fallback_selects_only_source_mentions_and_binds_manifest():
    request, material, _quotes, selection, bundle = _context(second_indices=(0,))
    selected = select_stanza_mentions(request=request, material=material, selection=selection,
        bundle=bundle, analyzer_manifest_digest=selection.stanza_manifest_digest)
    assert selected is not None
    assert [item.mention_quote for item in selected.proposal.mentions] == ["Lina"]
    assert not selected.proposal.facts and not selected.proposal.abstained
    assert select_stanza_mentions(request=request, material=material, selection=selection,
        bundle=bundle, analyzer_manifest_digest="f" * 64) is None


def test_selected_stanza_type_mapping_preserves_unverified_arbitrary_labels():
    from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
    from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
    from memorii.core.semantic_ingestion.source_mention_capability import (
        SourceMentionCapabilitySelectionV2, SourceMentionLabelMappingV1, SourceMentionLabelPackV1,
    )
    from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection, observe_source_mentions

    request, material, _quotes, selection, bundle = _context(second_indices=(0,))
    pack = SourceMentionLabelPackV1(language=bundle.stanza.analysis.language,
        stanza_fingerprint=bundle.stanza.analysis.analyzer_fingerprint,
        labels=(SourceMentionLabelMappingV1(raw_label="PER", suggested_type="arbitrary-open-kind"),))
    selected = SourceMentionCapabilitySelectionV2.create(base_selection_digest="a" * 64,
        component_fingerprint="b" * 64, language_packs=(pack,))
    selected_raw = tuple(RawSourceAnalysisV1.create(lane=raw.lane, selection_digest=selected.selection_digest,
        analysis=raw.analysis) for raw in (bundle.stanza, bundle.spacy))
    bundle = RawAnalysisBundleV1.create(**{**bundle.model_dump(mode="python", exclude={"bundle_digest", "selection_digest",
        "stanza", "spacy", "schema_version"}), "selection_digest": selected.selection_digest,
        "stanza": selected_raw[0], "spacy": selected_raw[1]})
    selection = MentionAnalyzerSelection.create(**{**selection.model_dump(mode="python", exclude={"selection_digest",
        "capability_digest", "schema_version"}), "capability_digest": selected.selection_digest})
    result = observe_source_mentions(source=material.source, bundle=bundle, selection=selection)
    assert result.status == "complete" and result.observations[0].proposed_types == ("PER", "PERSON")
    mapped = select_stanza_mentions(request=request, material=material, selection=selection, bundle=bundle,
        analyzer_manifest_digest=selection.stanza_manifest_digest, type_selection=selected)
    assert mapped is not None and mapped.proposal.mentions[0].proposed_type == "arbitrary-open-kind"
    plain = select_stanza_mentions(request=request, material=material, selection=selection, bundle=bundle,
        analyzer_manifest_digest=selection.stanza_manifest_digest)
    assert plain is not None and plain.proposal.mentions[0].proposed_type is None
    foreign = SourceMentionCapabilitySelectionV2.create(base_selection_digest="a" * 64,
        component_fingerprint="c" * 64, language_packs=(pack,))
    with pytest.raises(ValueError, match="selected capability"):
        select_stanza_mentions(request=request, material=material, selection=selection, bundle=bundle,
            analyzer_manifest_digest=selection.stanza_manifest_digest, type_selection=foreign)


def test_local_qualified_fact_keeps_an_independent_standalone_mention():
    from memorii.core.semantic_ingestion.stanza_source_proposals import QualifiedStanzaSourceRecoveryCandidate

    request, material, quotes, selection, bundle = _context()
    original = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="event", mention_quote="called", mention_context_quote="Lina called Vega."),
        ProviderMention(local_id="person", mention_quote="Lina", mention_context_quote="Lina called Vega."),
    ), facts=(ProviderFact(local_id="fact", predicate_id="actor", subject_entity_ref="event",
        object=ProviderEntityObject(entity_ref="person"), assertion_quote="Lina called Vega.",
        predicate_anchor_quote="called", polarity="positive", commitment="asserted"),), abstained=False)
    candidate = QualifiedStanzaSourceRecoveryCandidate(proposal=original, artifact_bytes=b"qualified fact",
                                                       analyzer_manifest_digest=selection.stanza_manifest_digest)
    additional = select_stanza_mentions(request=request, material=material, selection=selection, bundle=bundle,
                                         analyzer_manifest_digest=selection.stanza_manifest_digest)
    assert additional is not None
    merged = attach_stanza_mentions(request=request, material=material, candidate=candidate, additional=additional,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes)
    assert merged.proposal.facts == original.facts
    assert {row.mention_quote for row in merged.proposal.mentions} == {"called", "Lina", "Vega"}


def test_unavailable_analyzer_cannot_authorize_a_mention():
    request, material, quotes, selection, bundle = _context()
    invalid = bundle.model_copy(update={"stanza": bundle.stanza.model_copy(update={
        "analysis": bundle.stanza.analysis.model_copy(update={"status": "partial"}),
    })})
    candidate = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="a", mention_quote="Lina", mention_context_quote="Lina called Vega."),
    ), abstained=False)
    assert assess_primary_mentions(request=request, material=material, candidate=candidate, selection=selection,
        bundle=invalid, resolve_quote=quotes.resolve, projection_quote_verifier=quotes).status == "unavailable"
    assert select_stanza_mentions(request=request, material=material, selection=selection, bundle=invalid,
                                  analyzer_manifest_digest=selection.stanza_manifest_digest) is None


def test_selected_quote_locator_cannot_be_substituted():
    from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
    from memorii.core.semantic_ingestion.source_mention_observation import observe_source_mentions
    from memorii.core.semantic_ingestion.source_mention_publication import _same_mention_span

    request, material, quotes, selection, bundle = _context(second_indices=(0,))
    candidate = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="a", mention_quote="Lina", mention_context_quote="Lina called Vega."),
    ), abstained=True)
    normalized = normalize_bootstrap_provider_proposal(provider=candidate, request=request,
        originating_attempt_digest="0" * 64, resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority)
    span = normalized.mentions[0].mention_span
    observed = observe_source_mentions(source=material.source, bundle=bundle, selection=selection).observations[0]
    assert span.source_reference == "Lina" and observed.source_span.source_reference is None
    assert _same_mention_span(span, observed.source_span, quote="Lina")
    altered = type(span).create(**{**span.model_dump(mode="python", exclude={"schema_version", "reference_digest",
                                                                          "source_reference"}),
                                    "source_reference": "foreign locator"})
    assert not _same_mention_span(altered, observed.source_span, quote="Lina")


@pytest.mark.parametrize("mode", ("primary", "fallback"))
def test_independently_qualified_mentions_flow_through_detected_controller(mode):
    request, material, quotes, selection, bundle = _context(second_indices=(0,))
    model_proposal = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="a", mention_quote="Lina", mention_context_quote="Lina called Vega."),
        ProviderMention(local_id="b", mention_quote="Vega", mention_context_quote="Lina called Vega."),
    ), abstained=False)
    calls = []
    lanes = SimpleNamespace(selection=SimpleNamespace(selection_digest="a" * 64),
                            for_route=lambda _: SimpleNamespace(stanza_manifest=SimpleNamespace(
                                manifest_digest=selection.stanza_manifest_digest)))

    def dispatch(_request, *, permit):
        assert permit()
        calls.append("luna")
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        result = assess_primary_mentions(request=request, material=material, candidate=model_proposal,
            selection=selection, bundle=bundle, resolve_quote=quotes.resolve, projection_quote_verifier=quotes)
        assert result.status == "qualified"
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=result.proposal, response_bytes=b"response")

    def recover(_request, manifest):
        calls.append("stanza")
        return select_stanza_mentions(request=request, material=material, selection=selection, bundle=bundle,
                                       analyzer_manifest_digest=manifest)

    controller = DetectedLunaStanzaRecovery(lanes=lanes, request_is_authorized=lambda _: True,
        dispatch=dispatch, recover=recover, enable_mention_only=True, mention_selection_digest=selection.capability_digest)
    producer = RecoverableBootstrapV3ProposalProducer(recovery=controller, resolve_quote=quotes.resolve,
        projection_quote_verifier=quotes, enable_mention_only=True)
    journal = _Journal()
    payload = producer.produce(requests=(request,), payload_limit_authority=material.runtime_authority.payload_limit_authority,
                               journal=journal, allow_dispatch=True)
    assert payload is not None and [item.mention_quote for item in payload.normalized_proposals[0].mentions] == ["Lina"]
    progress = validate_luna_recovery_publication(journal.value, payload)
    assert progress is not None and progress.proposal is not None and progress.proposal.outcome == "mentions"
    assert calls == (["luna"] if mode == "primary" else ["luna"] * 3 + ["stanza"])

"""Source syntax can retain spans without endorsing a semantic type or state."""

from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
from memorii.core.semantic_ingestion.contracts import ProviderEntityObject, ProviderFact, ProviderMention, ProviderSemanticProposal
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.detected_syntax_qualification import assess_primary_syntax, select_stanza_syntax
from memorii.core.semantic_ingestion.detected_luna_stanza_recovery import classify_open_luna_dispatch
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from tests.unit.core.semantic_ingestion.test_source_syntax_observation import _case
from tests.unit.core.semantic_ingestion.test_source_literal_qualification import TEXT, WORDS, _setup
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture


def test_syntax_qualifies_only_selected_exact_source_spans():
    source, bundle, selection, pack = _case()
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    proposal = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="noun", mention_quote="The audit report", mention_context_quote=source.semantic_text,
                        proposed_type="user supplied unverified label"),
        ProviderMention(local_id="unmatched", mention_quote="audit", mention_context_quote=source.semantic_text),
    ), abstained=False)
    selected = assess_primary_syntax(request=request, material=material, candidate=proposal, selection=selection,
        bundle=bundle, pack=pack, resolve_quote=quotes.resolve, projection_quote_verifier=quotes)
    assert selected.status == "qualified" and selected.proposal is not None
    assert [item.mention_quote for item in selected.proposal.mentions] == ["The audit report"]
    assert selected.proposal.mentions[0].proposed_type == "user supplied unverified label"
    fallback = select_stanza_syntax(request=request, material=material, selection=selection, bundle=bundle,
                                     pack=pack, analyzer_manifest_digest=selection.stanza_manifest_digest)
    assert fallback is not None
    assert {item.mention_quote for item in fallback.proposal.mentions} == {"The audit report", "arrived"}
    assert all(item.proposed_type is None for item in fallback.proposal.mentions)
    assert not fallback.proposal.facts and not fallback.proposal.action_states


def test_qualified_primary_fact_preserves_an_independent_syntax_sibling():
    from memorii.core.semantic_ingestion.source_literal_qualification import qualifies_open_source_literal_fact
    from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection
    from memorii.core.semantic_ingestion.source_syntax_observation import SourceSyntaxPackV1, observe_source_syntax
    from memorii.core.semantic_ingestion.source_mention_publication import _same_mention_span

    _fact, _proposal, lanes, source = _setup()
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    model = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="person", mention_quote="Lina", mention_context_quote=TEXT),
        ProviderMention(local_id="item", mention_quote="Orion", mention_context_quote=TEXT),
        ProviderMention(local_id="action", mention_quote="repaired", mention_context_quote=TEXT),
    ), facts=(ProviderFact(local_id="fact", predicate_id="repaired", subject_entity_ref="person",
        object=ProviderEntityObject(entity_ref="item"), assertion_quote=TEXT, predicate_anchor_quote="repaired",
        polarity="positive", commitment="asserted"),), abstained=False)
    dispatched = ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=model, response_bytes=b"model")
    selected = classify_open_luna_dispatch(dispatched, qualification="qualified")
    assert selected.proposal == model
    normalized = normalize_bootstrap_provider_proposal(provider=selected.proposal, request=request,
        originating_attempt_digest="0" * 64, resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority)
    fact, = normalized.operation_members
    assert qualifies_open_source_literal_fact(fact=fact, proposal=normalized, lane_results=lanes, source=source)
    syntax_source, bundle, old_selection = _fixture(TEXT, WORDS)
    selection = MentionAnalyzerSelection.create(capability_digest=old_selection.capability_digest,
        source_id=old_selection.source_id, source_digest=old_selection.source_digest,
        preparation_fingerprint=old_selection.preparation_fingerprint, segment_id=old_selection.segment_id,
        language_route_digest=old_selection.language_route_digest,
        stanza_manifest_digest=old_selection.stanza.analyzer_manifest_digest,
        stanza_fingerprint=old_selection.stanza.analyzer_fingerprint,
        spacy_manifest_digest=old_selection.spacy.analyzer_manifest_digest,
        spacy_fingerprint=old_selection.spacy.analyzer_fingerprint)
    pack = SourceSyntaxPackV1.create(language="en", stanza_phrase_head_upos=(), spacy_phrase_head_upos=(),
                                     stanza_subtree_relations=(), shared_token_upos=("VERB",))
    observed, = observe_source_syntax(source=syntax_source, bundle=bundle, selection=selection, pack=pack).observations
    assert any(row.mention_quote == observed.quote and _same_mention_span(row.mention_span, observed.source_span,
                                                                          quote=observed.quote)
               for row in normalized.mentions)

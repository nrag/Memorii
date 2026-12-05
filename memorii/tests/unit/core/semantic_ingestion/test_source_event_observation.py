"""Generic semantic event observations require two source-bound analyzers."""


import pytest
from memorii.core.semantic_ingestion.contracts import LinguisticAnalysis, SourceMention
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_event_observation import (
    EventLanePolicy,
    EventRolePattern,
    EventStatePattern,
    SourceEventSelection,
    observe_source_event,
    qualifies_source_event,
    qualifies_source_event_relation,
)
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)
from tests.unit.core.semantic_ingestion.test_source_literal_clause_analysis import _analysis


def _fixture(text, words, *, state_patterns=()):
    first, _ = _analysis(text, words)
    body = {name: getattr(first, name) for name in type(first).model_fields if name != "analysis_digest"}
    second = LinguisticAnalysis.create(**{**body, "analyzer_manifest_digest": "b" * 64,
                                          "analyzer_fingerprint": "c" * 64})
    source = build_bootstrap_freeform_prepared_source(
        source_id=first.source_id, source_digest=first.source_digest, source_text=text,
    )
    roles = (EventRolePattern(role="actor", dependencies=("nsubj",), name_component_pos=("PROPN",)),
             EventRolePattern(role="target", dependencies=("obj",), name_component_pos=("PROPN",)))
    def lane(analysis):
        return EventLanePolicy(
            analyzer_manifest_digest=analysis.analyzer_manifest_digest, analyzer_fingerprint=analysis.analyzer_fingerprint,
            event_pos=("VERB",), allowed_dependencies=("advmod", "aux", "nsubj", "obj", "punct", "root"),
            forbidden_lemmas=("if", "no", "not", "si"),
            forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
            terminal_punctuation=(".",), roles=roles, states=state_patterns,
        )
    selection = SourceEventSelection.create(
        capability_digest="f" * 64, source_id=first.source_id, source_digest=first.source_digest,
        preparation_fingerprint=first.preparation_fingerprint, segment_id=first.segment_id,
        language_route_digest=first.segment_language_route_digest, stanza=lane(first), spacy=lane(second),
    )
    raw = tuple(RawSourceAnalysisV1.create(lane=name, selection_digest=selection.capability_digest, analysis=analysis)
                for name, analysis in (("stanza", first), ("spacy", second)))
    bundle = RawAnalysisBundleV1.create(selection_digest=selection.capability_digest, source_id=selection.source_id,
        source_digest=selection.source_digest, preparation_fingerprint=selection.preparation_fingerprint,
        segment_id=selection.segment_id, stanza=raw[0], spacy=raw[1])
    return source, bundle, selection


@pytest.mark.parametrize(("text", "verb"), [
    ("Lina called Vega.", "called"),
    ("Lina llamó Vega.", "llamó"),
    ("Lina contacte Vega.", "contacte"),
])
def test_pack_selected_events_are_generic_source_observations(text, verb):
    words = (("Lina", "PROPN", 1, "nsubj", ()), (verb, "VERB", -1, "root", (("Tense", "Past"),)),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection = _fixture(text, words)
    result = observe_source_event(source=source, bundle=bundle, selection=selection)
    assert result is not None
    assert result.event.quote == verb and result.assertion.quote == text[:-1]
    assert {(item.role, item.participant.quote) for item in result.roles} == {("actor", "Lina"), ("target", "Vega")}
    assert result.state is None  # Past tense alone is not proof of completion.
    assert qualifies_source_event(candidate=result, source=source, bundle=bundle, selection=selection)
    assert not qualifies_source_event(candidate=result.model_copy(update={"state": "completed"}), source=source,
                                       bundle=bundle, selection=selection)


def test_source_event_candidate_augmentation_is_bound_and_keeps_existing_proposal():
    from dataclasses import replace

    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
    from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
    from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
    from memorii.core.semantic_ingestion.source_event_capability import SelectedSourceEventProposal
    from memorii.core.semantic_ingestion.source_event_proposals import (
        augment_with_source_event_candidate,
        build_source_event_proposal,
    )
    from tests.unit.core.semantic_ingestion.test_stanza_source_proposals import _extractor, _syntax

    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection = _fixture(text, words)
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    event = build_source_event_proposal(source=source, bundle=bundle, selection=selection)
    assert event is not None
    selected = SelectedSourceEventProposal(selection=selection, bundle=bundle, candidate=event)
    candidate = _extractor(lambda value, _language: (_syntax(value, "Lina", "called", "Vega"),)).extract(
        text=text, language="en")
    augmented = augment_with_source_event_candidate(request=request, source=source, candidate=candidate,
                                                     selected=selected)
    assert augmented.proposal.facts[:len(candidate.proposal.facts)] == candidate.proposal.facts
    assert {fact.predicate_id for fact in augmented.proposal.facts} >= {"actor", "target"}
    assert len({item.local_id for item in (*augmented.proposal.mentions, *augmented.proposal.facts)}) == (
        len(augmented.proposal.mentions) + len(augmented.proposal.facts))
    with pytest.raises(ValueError, match="requested source"):
        augment_with_source_event_candidate(request=request, source=source,
            candidate=replace(candidate, source_text="foreign"), selected=selected)
    with pytest.raises(ValueError, match="differs from its source evidence"):
        augment_with_source_event_candidate(request=request, source=source, candidate=candidate,
            selected=selected.model_copy(update={"candidate": event.model_copy(update={"proposal": candidate.proposal})}))


def test_state_requires_the_same_explicit_pack_marker_from_both_analyzers():
    text = "Lina finished Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("finished", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    pattern = EventStatePattern(state="finished", marker_lemmas=("finished",), marker_pos=("VERB",),
                                on_event_head=True)
    source, bundle, selection = _fixture(text, words, state_patterns=(pattern,))
    result = observe_source_event(source=source, bundle=bundle, selection=selection)
    assert result is not None and result.state is not None
    assert result.state.state == "finished" and result.state.marker.quote == "finished"
    one_lane = SourceEventSelection.create(**{
        **selection.model_dump(mode="python", exclude={"schema_version", "selection_digest"}),
        "spacy": selection.spacy.model_copy(update={"states": ()}),
    })
    result = observe_source_event(source=source, bundle=bundle, selection=one_lane)
    assert result is not None and result.state is None


@pytest.mark.parametrize("marker", ["not", "no", "si"])
def test_negative_or_conditional_scope_is_not_promoted(marker):
    text = f"Lina {marker} called Vega."
    words = (("Lina", "PROPN", 2, "nsubj", ()), (marker, "PART", 2, "advmod", ()),
             ("called", "VERB", -1, "root", ()), ("Vega", "PROPN", 2, "obj", ()),
             (".", "PUNCT", 2, "punct", ()))
    source, bundle, selection = _fixture(text, words)
    assert observe_source_event(source=source, bundle=bundle, selection=selection) is None


def test_incomplete_analyzer_and_substituted_source_are_not_evidence():
    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection = _fixture(text, words)
    broken = bundle.model_copy(update={"stanza": bundle.stanza.model_copy(update={
        "analysis": bundle.stanza.analysis.model_copy(update={"status": "partial"}),
    })})
    assert observe_source_event(source=source, bundle=broken, selection=selection) is None
    changed = source.model_copy(update={"semantic_text": text.replace("Lina", "Mina")})
    assert observe_source_event(source=changed, bundle=bundle, selection=selection) is None


def test_event_participants_accept_source_bound_named_mentions():
    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection = _fixture(text, words)
    captures = []
    for name in ("stanza", "spacy"):
        old = getattr(bundle, name).analysis
        tokens = (old.tokens[0], old.tokens[2])
        mentions = tuple(sorted((SourceMention.create(kind="named_entity", source_span=token.source_span,
            token_ids=(token.token_id,), head_token_id=token.token_id, entity_label="PERSON",
            coordination_group_id=None) for token in tokens),
            key=lambda item: (item.source_span.reference_digest, item.kind, item.mention_digest)))
        values = old.model_dump(mode="python", exclude={"analysis_digest", "mentions"})
        analysis = LinguisticAnalysis.create(**values, mentions=mentions)
        captures.append(RawSourceAnalysisV1.create(lane=name, selection_digest=selection.capability_digest,
                                                    analysis=analysis))
    named_bundle = RawAnalysisBundleV1.create(selection_digest=selection.capability_digest,
        source_id=selection.source_id, source_digest=selection.source_digest,
        preparation_fingerprint=selection.preparation_fingerprint, segment_id=selection.segment_id,
        stanza=captures[0], spacy=captures[1])
    result = observe_source_event(source=source, bundle=named_bundle, selection=selection)
    assert result is not None
    assert {(role.role, role.participant.quote) for role in result.roles} == {("actor", "Lina"), ("target", "Vega")}


def test_event_relation_binds_exact_direction_and_citation_without_execution_action():
    from memorii.core.semantic_ingestion.source_event_records import (
        SourceEventFactRecordV1,
        decode_source_event_fact_record,
        encode_source_event_fact_record,
    )
    from tests.unit.core.semantic_ingestion.test_source_literal_qualification import _setup

    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection = _fixture(text, words)
    fact, proposal, _, normalized_source = _setup(
        predicate="actor", text=text, words=words, anchor="called", subject="called", obj="Lina",
    )
    assert normalized_source == source
    assert qualifies_source_event_relation(fact=fact, proposal=proposal, source=source,
                                            bundle=bundle, selection=selection)
    observation = observe_source_event(source=source, bundle=bundle, selection=selection)
    assert observation is not None
    record = SourceEventFactRecordV1.create(
        capability_digest=selection.capability_digest, selection=selection, bundle=bundle, observation=observation,
        proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest,
    )
    encoded = encode_source_event_fact_record(record)
    assert decode_source_event_fact_record(encoded) == record
    with pytest.raises(ValueError):
        decode_source_event_fact_record(encoded + b" ")
    with pytest.raises(ValueError, match="differs"):
        SourceEventFactRecordV1.create(
            capability_digest="0" * 64, selection=selection, bundle=bundle, observation=observation,
            proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest,
        )
    reversed_fact, reversed_proposal, _, _ = _setup(
        predicate="actor", text=text, words=words, anchor="called", subject="called", obj="Lina", reverse=True,
    )
    assert not qualifies_source_event_relation(fact=reversed_fact, proposal=reversed_proposal, source=source,
                                                bundle=bundle, selection=selection)
    assert not qualifies_source_event_relation(fact=fact.model_copy(update={"predicate_id": "target"}),
                                                proposal=proposal, source=source, bundle=bundle, selection=selection)


def test_generic_event_proposal_normalizes_and_revalidates_each_role():
    from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
    from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
    from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
    from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
    from memorii.core.semantic_ingestion.source_event_proposals import build_source_event_proposal

    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection = _fixture(text, words)
    candidate = build_source_event_proposal(source=source, bundle=bundle, selection=selection)
    assert candidate is not None and not candidate.proposal.action_states
    assert all(item.proposed_type is None for item in candidate.proposal.mentions)
    material = CurrentBootstrapV3RequestMaterializer(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle()),
    ).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    normalized = normalize_bootstrap_provider_proposal(
        provider=candidate.proposal, request=request, originating_attempt_digest="a" * 64,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority,
    )
    assert {fact.predicate_id for fact in normalized.operation_members} == {"actor", "target"}
    assert all(qualifies_source_event_relation(fact=fact, proposal=normalized, source=source,
                                               bundle=bundle, selection=selection)
               for fact in normalized.operation_members)

"""Qualification joins actual source spans and two retained analyzer lanes."""

from __future__ import annotations

from hashlib import sha256

import pytest
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    ClauseAnalysis,
    ClauseArgument,
    DependencyArc,
    LinguisticAnalysis,
    LinguisticToken,
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_literal_clause_analysis import build_source_literal_clauses
from memorii.core.semantic_ingestion.source_literal_qualification import qualifies_open_source_literal_fact
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)
from tests.unit.core.semantic_ingestion.test_source_literal_clause_analysis import _POLICY, _analysis

TEXT = "Lina repaired Orion."
WORDS = (("Lina", "PROPN", 1, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
         ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))


def _with_predicate_lemma(analysis: LinguisticAnalysis, surface: str, lemma: str | None) -> LinguisticAnalysis:
    if lemma is None:
        return analysis
    previous, = (token for token in analysis.tokens if token.surface_text == surface)
    values = {name: getattr(previous, name) for name in type(previous).model_fields if name != "token_id"}
    replacement = LinguisticToken.create(**{**values, "lemma": lemma})
    tokens = tuple(replacement if token == previous else token for token in analysis.tokens)

    arcs = tuple(DependencyArc.create(
        dependent_token_id=(replacement.token_id if arc.dependent_token_id == previous.token_id
                            else arc.dependent_token_id),
        governor_token_id=(replacement.token_id if arc.governor_token_id == previous.token_id
                           else arc.governor_token_id),
        relation=arc.relation, enhanced=arc.enhanced,
    ) for arc in analysis.dependencies)
    body = {name: getattr(analysis, name) for name in type(analysis).model_fields if name != "analysis_digest"}
    return LinguisticAnalysis.create(**{**body, "tokens": tokens, "dependencies": arcs})


def _setup(*, predicate: str = "repaired", reverse: bool = False, text: str = TEXT, words=WORDS,
           anchor: str = "repaired", subject: str = "Lina", obj: str = "Orion",
           lemmas: tuple[str | None, str | None] = (None, None), lemma_surface: str | None = None):
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:literal-clause", source_text=text, source_digest=sha256(text.encode()).hexdigest(),
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    proposal = ProviderSemanticProposal(
        mentions=(
            ProviderMention(local_id="lina", mention_quote=subject, mention_context_quote=text,
                            proposed_type="archival craftsperson"),
            ProviderMention(local_id="orion", mention_quote=obj, mention_context_quote=text,
                            proposed_type="orbital instrument"),
        ),
        facts=(ProviderFact(
            local_id="fact", predicate_id=predicate, subject_entity_ref="orion" if reverse else "lina",
            object=ProviderEntityObject(entity_ref="lina" if reverse else "orion"), assertion_quote=text,
            predicate_anchor_quote=anchor, polarity="positive", commitment="asserted",
        ),), abstained=False,
    )
    normalized = normalize_bootstrap_provider_proposal(
        provider=proposal, request=request, originating_attempt_digest="a" * 64, resolve_quote=quotes.resolve,
        projection_quote_verifier=quotes, payload_limit_authority=material.runtime_authority.payload_limit_authority,
    )
    raw, context = _analysis(text, words)
    first = build_source_literal_clauses(
        analysis=_with_predicate_lemma(raw, lemma_surface or anchor, lemmas[0]),
        context=context, source_text=text, policy=_POLICY,
    )
    other = build_source_literal_clauses(
        analysis=_with_predicate_lemma(raw, lemma_surface or anchor, lemmas[1]),
        context=context, source_text=text, policy=_POLICY,
    )
    values = {name: getattr(other, name) for name in type(other).model_fields if name != "analysis_digest"}
    values.update(analyzer_manifest_digest=material.spacy_manifest.manifest_digest,
                  analyzer_fingerprint=material.spacy_manifest.analyzer_fingerprint)
    second = LinguisticAnalysis.create(**values)
    payloads = (
        ("stanza", BootstrapStanzaLanePayloadV3.create(analyzer_fingerprint=first.analyzer_fingerprint, analysis=first)),
        ("spacy", BootstrapSpacyLanePayloadV3.create(analyzer_fingerprint=second.analyzer_fingerprint, analysis=second)),
    )
    authority = material.runtime_authority.payload_limit_authority
    lanes = tuple(BootstrapAnalysisLaneResultV3.create(
        lane=name, source_id=normalized.source_id, source_digest=normalized.source_digest,
        preparation_fingerprint=normalized.preparation_fingerprint, segment_id=normalized.segment_id,
        lane_payload=payload, payload_limit_policy_digest=authority.policy.policy_digest,
        payload_limit_authority_digest=authority.authority_digest, payload_digest=payload.payload_digest,
        bootstrap_analysis_provenance=normalized.bootstrap_analysis_provenance,
    ) for name, payload in payloads)
    fact, = normalized.operation_members
    return fact, normalized, lanes, source


def test_source_literal_open_fact_requires_two_bound_analyzer_lanes() -> None:
    fact, proposal, lanes, source = _setup()
    assert qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lanes, source=source)
    assert not qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lanes[:1], source=source)
    assert not qualifies_open_source_literal_fact(fact=fact, proposal=proposal,
                                                  lane_results=(lanes[0], lanes[0], lanes[1]), source=source)
    assert not qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lanes,
                                                  source=source.model_copy(update={"semantic_text": TEXT.replace("Lina", "Mina")}))


@pytest.mark.parametrize("kwargs", ({"predicate": "performed_maintenance"}, {"reverse": True}))
def test_inferred_or_reversed_relation_is_not_approved_by_literal_syntax(kwargs) -> None:
    fact, proposal, lanes, source = _setup(**kwargs)
    assert not qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lanes, source=source)


@pytest.mark.parametrize(("text", "anchor", "lemma", "words"), [
    (TEXT, "repaired", "repair", WORDS),
    ("Lina reparó Orion.", "reparó", "reparar",
     (("Lina", "PROPN", 1, "nsubj", ()), ("reparó", "VERB", -1, "root", ()),
      ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))),
    ("Lina chronicled Orion.", "chronicled", "chronicle",
     (("Lina", "PROPN", 1, "nsubj", ()), ("chronicled", "VERB", -1, "root", ()),
      ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))),
])
def test_open_relation_accepts_only_two_independently_agreed_head_lemmas(text, anchor, lemma, words):
    fact, proposal, lanes, source = _setup(
        predicate=lemma, text=text, words=words, anchor=anchor, lemmas=(lemma, lemma),
    )
    assert qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lanes, source=source)


@pytest.mark.parametrize("lemmas", [("repair", "restore"), ("repair", ""), ("", "repair"),
                                    ("restore", "restore")])
def test_nonliteral_relation_requires_matching_nonempty_lemma_from_each_lane(lemmas):
    fact, proposal, lanes, source = _setup(predicate="repair", lemmas=lemmas)
    assert not qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lanes, source=source)


def test_lemma_cannot_override_role_reversal_negation_or_fabricated_anchor():
    fact, proposal, lanes, source = _setup(predicate="repair", reverse=True, lemmas=("repair", "repair"))
    assert not qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lanes, source=source)
    text = "No Lina repaired Orion."
    words = (("No", "DET", 1, "det", (("PronType", "Neg"),)),
             ("Lina", "PROPN", 2, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 2, "obj", ()), (".", "PUNCT", 2, "punct", ()))
    fact, proposal, lanes, source = _setup(predicate="repair", text=text, words=words, lemmas=("repair", "repair"))
    assert not qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lanes, source=source)
    with pytest.raises(ValueError):
        _setup(predicate="repair", anchor="invented", lemmas=("repair", "repair"))


def test_source_literal_relation_does_not_require_agreed_lemmas():
    fact, proposal, lanes, source = _setup(lemmas=("repair", "restore"))
    assert qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lanes, source=source)


def test_nonliteral_label_must_bind_the_lemma_head_to_the_exact_source_anchor():
    fact, proposal, lanes, source = _setup(
        predicate="repair", anchor="repaired Orion", lemma_surface="repaired", lemmas=("repair", "repair"),
    )
    changed_lanes = []
    for lane in lanes:
        analysis = lane.lane_payload.analysis
        clause, = analysis.clauses
        clause_values = {name: getattr(clause, name) for name in type(clause).model_fields if name != "clause_id"}
        clause_values["predicate_span"] = fact.predicate_anchor.span
        changed_clause = ClauseAnalysis.create(**clause_values)
        analysis_values = {name: getattr(analysis, name) for name in type(analysis).model_fields
                           if name != "analysis_digest"}
        analysis_values["clauses"] = (changed_clause,)
        changed_analysis = LinguisticAnalysis.create(**analysis_values)
        payload_type = BootstrapStanzaLanePayloadV3 if lane.lane == "stanza" else BootstrapSpacyLanePayloadV3
        payload = payload_type.create(analyzer_fingerprint=changed_analysis.analyzer_fingerprint,
                                      analysis=changed_analysis)
        values = {name: getattr(lane, name) for name in type(lane).model_fields
                  if name not in {"schema_version", "result_digest"}}
        changed_lanes.append(BootstrapAnalysisLaneResultV3.create(
            **{**values, "lane_payload": payload, "payload_digest": payload.payload_digest},
        ))
    assert not qualifies_open_source_literal_fact(
        fact=fact, proposal=proposal, lane_results=tuple(changed_lanes), source=source,
    )


def test_negative_quantifier_is_not_qualified_even_if_clause_was_emitted() -> None:
    text = "No Lina repaired Orion."
    words = (("No", "DET", 1, "det", (("PronType", "Neg"),)),
             ("Lina", "PROPN", 2, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 2, "obj", ()), (".", "PUNCT", 2, "punct", ()))
    fact, proposal, lanes, source = _setup(text=text, words=words)
    assert not qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lanes, source=source)


def test_clause_role_head_must_follow_the_retained_dependency_tree() -> None:
    fact, proposal, lanes, source = _setup()
    lane = lanes[0]
    analysis = lane.lane_payload.analysis
    clause, = analysis.clauses
    subject = next(argument for argument in clause.arguments if argument.grammatical_role == "subject")
    replaced = ClauseArgument.create(
        grammatical_role=subject.grammatical_role, head_token_id=clause.predicate_head_token_id,
        source_span=subject.source_span, mention_digest=subject.mention_digest,
    )
    arguments = tuple(sorted(
        (replaced if item == subject else item for item in clause.arguments),
        key=lambda item: (item.source_span.reference_digest, item.grammatical_role, item.argument_digest),
    ))
    clause_values = {name: getattr(clause, name) for name in type(clause).model_fields if name != "clause_id"}
    clause_values["arguments"] = arguments
    changed_clause = ClauseAnalysis.create(**clause_values)
    analysis_values = {name: getattr(analysis, name) for name in type(analysis).model_fields if name != "analysis_digest"}
    analysis_values["clauses"] = (changed_clause,)
    changed_analysis = LinguisticAnalysis.create(**analysis_values)
    payload = BootstrapStanzaLanePayloadV3.create(
        analyzer_fingerprint=changed_analysis.analyzer_fingerprint, analysis=changed_analysis,
    )
    values = {name: getattr(lane, name) for name in type(lane).model_fields
              if name not in {"schema_version", "result_digest"}}
    values.update(lane_payload=payload, payload_digest=payload.payload_digest)
    changed_lane = BootstrapAnalysisLaneResultV3.create(**values)
    assert not qualifies_open_source_literal_fact(
        fact=fact, proposal=proposal, lane_results=(changed_lane, lanes[1]), source=source,
    )

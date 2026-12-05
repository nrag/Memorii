"""Bounded source-literal clause evidence from already independent parsers."""

from __future__ import annotations

from hashlib import sha256

import pytest

from memorii.core.semantic_ingestion.contracts import (
    DependencyArc,
    LinguisticAnalysis,
    LinguisticFeature,
    LinguisticToken,
    ProjectionTextSpan,
    SegmentLocalTextSpan,
    SourceSpanReference,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_literal_clause_analysis import (
    LiteralStructurePolicy,
    build_source_literal_clauses,
)
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)


def _analysis(text: str, words: tuple[tuple[str, str, int, str, tuple[tuple[str, str], ...]], ...]):
    source = build_bootstrap_freeform_prepared_source(
        source_id="source:literal-clause", source_text=text, source_digest=sha256(text.encode()).hexdigest(),
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    context = request.segment.context_text
    tokens = []
    cursor = 0
    for index, (surface, upos, _head, _relation, features) in enumerate(words):
        start = text.index(surface, cursor)
        end = start + len(surface)
        cursor = end
        digest = sha256(surface.encode()).hexdigest()
        span = SourceSpanReference.create(
            source_id=context.source_id, projection_digest=context.projection_digest,
            projection_segment_id=context.projection_segment_id, retained_text_artifact=context.retained_text_artifact,
            projection_span=ProjectionTextSpan.create(
                artifact=context.projection_span.artifact, start=context.projection_span.start + start,
                end=context.projection_span.start + end, substring_digest=digest,
            ),
            segment_local_span=SegmentLocalTextSpan.create(
                artifact=context.segment_local_span.artifact, start=context.segment_local_span.start + start,
                end=context.segment_local_span.start + end, substring_digest=digest,
            ),
            text_mapping_proof=context.text_mapping_proof, source_reference=context.source_reference,
        )
        tokens.append(LinguisticToken.create(
            source_span=span, surface_text=surface, lemma=surface.casefold(), upos=upos, xpos=None,
            morphological_features=tuple(sorted(
                (LinguisticFeature.create(name=name, value=value) for name, value in features),
                key=lambda item: (item.name, item.value, item.feature_digest),
            )), sentence_index=0, word_index=index, syntactic_word_index=index, multi_word_token_span=None,
        ))
    arcs = tuple(DependencyArc.create(
        dependent_token_id=tokens[index].token_id,
        governor_token_id=None if head < 0 else tokens[head].token_id,
        relation=relation, enhanced=False,
    ) for index, (_surface, _upos, head, relation, _features) in enumerate(words))
    analysis = LinguisticAnalysis.create(
        source_id=request.segment.source_id, source_digest=request.segment.source_digest,
        preparation_fingerprint=request.segment.preparation_fingerprint, segment_id=request.segment.segment_id,
        segment_language_route_digest=request.segment.bootstrap_projection.bootstrap_route.route_digest,
        analyzer_manifest_digest=material.stanza_manifest.manifest_digest,
        analyzer_fingerprint=material.stanza_manifest.analyzer_fingerprint,
        language="en", tokens=tuple(tokens), mentions=(), clauses=(), dependencies=arcs,
        status="complete", diagnostics=(),
    )
    return analysis, context


_POLICY = LiteralStructurePolicy(
    subject_dependencies=frozenset({"nsubj"}), object_dependencies=frozenset({"obj", "dobj"}),
    argument_dependencies=frozenset({"compound", "det"}), terminal_punctuation=frozenset({"."}),
)


def test_direct_open_predicate_retains_exact_bound_spans():
    text = "Lina repaired Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    analysis, context = _analysis(text, words)
    result = build_source_literal_clauses(analysis=analysis, context=context, source_text=text, policy=_POLICY)
    clause, = result.clauses
    assert result.analyzer_fingerprint == analysis.analyzer_fingerprint and result.status == "complete"
    assert text[clause.predicate_span.projection_span.start:clause.predicate_span.projection_span.end] == "repaired"
    spans = {arg.grammatical_role: arg.source_span.projection_span for arg in clause.arguments}
    assert text[spans["subject"].start:spans["subject"].end] == "Lina"
    assert text[spans["object"].start:spans["object"].end] == "Orion"
    assert result.analysis_digest != analysis.analysis_digest


def test_argument_subtree_keeps_open_noun_phrase():
    text = "Amir handles the vendor call."
    words = (("Amir", "PROPN", 1, "nsubj", ()), ("handles", "VERB", -1, "root", ()),
             ("the", "DET", 4, "det", ()), ("vendor", "NOUN", 4, "compound", ()),
             ("call", "NOUN", 1, "dobj", ()), (".", "PUNCT", 1, "punct", ()))
    analysis, context = _analysis(text, words)
    result = build_source_literal_clauses(analysis=analysis, context=context, source_text=text, policy=_POLICY)
    clause, = result.clauses
    argument = next(item for item in clause.arguments if item.grammatical_role == "object")
    assert text[argument.source_span.projection_span.start:argument.source_span.projection_span.end] == "the vendor call"


@pytest.mark.parametrize(("text", "words"), [
    ("No volunteers repaired Orion.", (("No", "DET", 1, "det", (("PronType", "Neg"),)),
                                     ("volunteers", "NOUN", 2, "nsubj", ()),
                                     ("repaired", "VERB", -1, "root", ()), ("Orion", "PROPN", 2, "obj", ()),
                                     (".", "PUNCT", 2, "punct", ()))),
    ("Lina did not repair Orion.", (("Lina", "PROPN", 3, "nsubj", ()), ("did", "AUX", 3, "aux", ()),
                                  ("not", "PART", 3, "neg", (("Polarity", "Neg"),)),
                                  ("repair", "VERB", -1, "root", ()), ("Orion", "PROPN", 3, "obj", ()),
                                  (".", "PUNCT", 3, "punct", ()))),
    ("If Lina repairs Orion.", (("If", "SCONJ", 2, "mark", ()), ("Lina", "PROPN", 2, "nsubj", ()),
                               ("repairs", "VERB", -1, "root", ()), ("Orion", "PROPN", 2, "obj", ()),
                               (".", "PUNCT", 2, "punct", ()))),
    ('"Lina repaired Orion"', (("\"", "PUNCT", 2, "punct", ()), ("Lina", "PROPN", 2, "nsubj", ()),
                               ("repaired", "VERB", -1, "root", ()), ("Orion", "PROPN", 2, "obj", ()),
                               ("\"", "PUNCT", 2, "punct", ()))),
])
def test_unsupported_scope_is_explicit_and_never_an_active_clause(text, words):
    analysis, context = _analysis(text, words)
    result = build_source_literal_clauses(analysis=analysis, context=context, source_text=text, policy=_POLICY)
    assert result.clauses == () and result.status == "partial"
    assert result.diagnostics == ("source_literal_scope_unresolved",)


def test_rejects_substituted_source_and_unsafe_punctuation_policy():
    text = "Lina repaired Orion."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    analysis, context = _analysis(text, words)
    with pytest.raises(ValueError, match="does not match"):
        build_source_literal_clauses(analysis=analysis, context=context, source_text=text.replace("Lina", "Mina"), policy=_POLICY)
    for punctuation in ('"', '?', '¿', '？'):
        with pytest.raises(ValueError, match="policy"):
            LiteralStructurePolicy(frozenset({"nsubj"}), frozenset({"obj"}), frozenset(), frozenset({punctuation}))

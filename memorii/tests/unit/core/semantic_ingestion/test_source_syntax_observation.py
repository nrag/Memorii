"""Syntax observations retain independent evidence without semantic type claims."""
from hashlib import sha256

import pytest
from memorii.core.semantic_ingestion.contracts import (
    LinguisticAnalysis,
    ProjectionTextSpan,
    SegmentLocalTextSpan,
    SourceMention,
    SourceSpanReference,
)
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection
from memorii.core.semantic_ingestion.source_syntax_observation import (
    SourceSyntaxPackV1,
    decode_source_syntax_observation,
    encode_source_syntax_observation,
    observe_source_syntax,
    verify_source_syntax_observation,
)
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture


def _case():
    text = "The audit report arrived."
    words = (("The", "DET", 2, "det", ()), ("audit", "NOUN", 2, "compound", ()),
             ("report", "NOUN", 3, "nsubj", ()), ("arrived", "VERB", -1, "root", ()),
             (".", "PUNCT", 3, "punct", ()))
    source, old, route = _fixture(text, words)
    spacy = old.spacy.analysis
    base = spacy.tokens[0].source_span
    end = text.index(" arrived")
    digest = sha256(text[:end].encode()).hexdigest()
    reference = SourceSpanReference.create(source_id=base.source_id, projection_digest=base.projection_digest,
        projection_segment_id=base.projection_segment_id, retained_text_artifact=base.retained_text_artifact,
        projection_span=ProjectionTextSpan.create(artifact=base.projection_span.artifact, start=0, end=end, substring_digest=digest),
        segment_local_span=SegmentLocalTextSpan.create(artifact=base.segment_local_span.artifact, start=0, end=end, substring_digest=digest),
        text_mapping_proof=base.text_mapping_proof, source_reference=base.source_reference)
    phrase = SourceMention.create(kind="noun_phrase", source_span=reference,
        token_ids=tuple(token.token_id for token in spacy.tokens[:3]), head_token_id=spacy.tokens[2].token_id,
        entity_label=None, coordination_group_id=None)
    fields = spacy.model_dump(mode="python", exclude={"analysis_digest", "mentions"})
    enhanced = LinguisticAnalysis.create(**fields, mentions=(phrase,))
    raw = RawSourceAnalysisV1.create(lane="spacy", selection_digest=route.capability_digest, analysis=enhanced)
    bundle = RawAnalysisBundleV1.create(selection_digest=route.capability_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=route.segment_id, stanza=old.stanza, spacy=raw)
    selection = MentionAnalyzerSelection.create(capability_digest=route.capability_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=route.segment_id, language_route_digest=route.language_route_digest,
        stanza_manifest_digest=route.stanza.analyzer_manifest_digest, stanza_fingerprint=route.stanza.analyzer_fingerprint,
        spacy_manifest_digest=route.spacy.analyzer_manifest_digest, spacy_fingerprint=route.spacy.analyzer_fingerprint)
    pack = SourceSyntaxPackV1.create(language="en", stanza_phrase_head_upos=("NOUN",), spacy_phrase_head_upos=("NOUN",),
        stanza_subtree_relations=("compound", "det"), shared_token_upos=("VERB",))
    return source, bundle, selection, pack


def test_shared_token_and_real_stanza_subtree_use_distinct_evidence():
    source, bundle, selection, pack = _case()
    result = observe_source_syntax(source=source, bundle=bundle, selection=selection, pack=pack)
    assert result.status == "complete"
    phrase, token = result.observations
    assert (phrase.kind, phrase.quote) == ("stanza_subtree_spacy_noun_phrase", "The audit report")
    assert phrase.spacy_mention_digest is not None and len(phrase.stanza_token_ids) == 3
    assert (token.kind, token.quote, token.spacy_mention_digest) == ("shared_token", "arrived", None)
    assert not hasattr(phrase, "proposed_type") and not hasattr(token, "event_state")
    wire = encode_source_syntax_observation(phrase)
    assert decode_source_syntax_observation(wire) == phrase
    assert verify_source_syntax_observation(observation=phrase, source=source, bundle=bundle,
                                            selection=selection, pack=pack)
    with pytest.raises(ValueError):
        decode_source_syntax_observation(wire + b" ")


def test_phrase_requires_selected_dependency_evidence_and_matching_source():
    source, bundle, selection, pack = _case()
    narrower = SourceSyntaxPackV1.create(language="en", stanza_phrase_head_upos=("NOUN",),
        spacy_phrase_head_upos=("NOUN",), stanza_subtree_relations=("det",), shared_token_upos=("VERB",))
    result = observe_source_syntax(source=source, bundle=bundle, selection=selection, pack=narrower)
    assert [item.kind for item in result.observations] == ["shared_token"]
    wrong_language = SourceSyntaxPackV1.create(language="fr", stanza_phrase_head_upos=("NOUN",),
        spacy_phrase_head_upos=("NOUN",), stanza_subtree_relations=("compound", "det"), shared_token_upos=("VERB",))
    assert observe_source_syntax(source=source, bundle=bundle, selection=selection, pack=wrong_language).status == "unavailable"
    altered = source.model_copy(update={"semantic_text": "The audit report vanished."})
    assert observe_source_syntax(source=altered, bundle=bundle, selection=selection, pack=pack).status == "unavailable"
    corrupt = bundle.model_copy(update={"stanza": bundle.stanza.model_copy(update={
        "analysis": bundle.stanza.analysis.model_copy(update={"status": "partial"})})})
    assert observe_source_syntax(source=source, bundle=corrupt, selection=selection, pack=pack).status == "unavailable"


def test_two_noun_phrases_keep_the_projection_parent_binding():
    text = "The audit report met the vendor."
    words = (("The", "DET", 2, "det", ()), ("audit", "NOUN", 2, "compound", ()),
             ("report", "NOUN", 3, "nsubj", ()), ("met", "VERB", -1, "root", ()),
             ("the", "DET", 5, "det", ()), ("vendor", "NOUN", 3, "obj", ()),
             (".", "PUNCT", 3, "punct", ()))
    source, old, route = _fixture(text, words)
    analysis = old.spacy.analysis
    def phrase(indices, head_index):
        selected = tuple(analysis.tokens[i] for i in indices)
        base = selected[0].source_span
        start, end = base.projection_span.start, selected[-1].source_span.projection_span.end
        digest = sha256(text[start:end].encode()).hexdigest()
        ref = SourceSpanReference.create(source_id=base.source_id, projection_digest=base.projection_digest,
            projection_segment_id=base.projection_segment_id, retained_text_artifact=base.retained_text_artifact,
            projection_span=ProjectionTextSpan.create(artifact=base.projection_span.artifact, start=start, end=end, substring_digest=digest),
            segment_local_span=SegmentLocalTextSpan.create(artifact=base.segment_local_span.artifact, start=start, end=end, substring_digest=digest),
            text_mapping_proof=base.text_mapping_proof, source_reference=base.source_reference)
        return SourceMention.create(kind="noun_phrase", source_span=ref, token_ids=tuple(t.token_id for t in selected),
            head_token_id=analysis.tokens[head_index].token_id, entity_label=None, coordination_group_id=None)
    mentions = tuple(sorted((phrase((0, 1, 2), 2), phrase((4, 5), 5)),
                            key=lambda item: (item.source_span.reference_digest, item.kind, item.mention_digest)))
    fields = analysis.model_dump(mode="python", exclude={"analysis_digest", "mentions"})
    raw = RawSourceAnalysisV1.create(lane="spacy", selection_digest=route.capability_digest,
                                     analysis=LinguisticAnalysis.create(**fields, mentions=mentions))
    bundle = RawAnalysisBundleV1.create(selection_digest=route.capability_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=route.segment_id, stanza=old.stanza, spacy=raw)
    selection = MentionAnalyzerSelection.create(capability_digest=route.capability_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=route.segment_id, language_route_digest=route.language_route_digest,
        stanza_manifest_digest=route.stanza.analyzer_manifest_digest, stanza_fingerprint=route.stanza.analyzer_fingerprint,
        spacy_manifest_digest=route.spacy.analyzer_manifest_digest, spacy_fingerprint=route.spacy.analyzer_fingerprint)
    pack = SourceSyntaxPackV1.create(language="en", stanza_phrase_head_upos=("NOUN",), spacy_phrase_head_upos=("NOUN",),
        stanza_subtree_relations=("compound", "det"), shared_token_upos=())
    result = observe_source_syntax(source=source, bundle=bundle, selection=selection, pack=pack)
    assert result.status == "complete"
    assert [item.quote for item in result.observations] == ["The audit report", "the vendor"]


@pytest.mark.parametrize(("text", "words", "expected"), [
    ("Lina did not depart.", (("Lina", "PROPN", 3, "nsubj", ()), ("did", "AUX", 3, "aux", ()),
     ("not", "PART", 3, "advmod", ()), ("depart", "VERB", -1, "root", ()),
     (".", "PUNCT", 3, "punct", ())), "depart"),
    ("The meeting is 2027.", (("The", "DET", 1, "det", ()), ("meeting", "NOUN", 2, "nsubj", ()),
     ("is", "AUX", -1, "root", ()), ("2027", "NUM", 2, "obj", ()),
     (".", "PUNCT", 2, "punct", ())), "2027"),
])
def test_shared_event_or_time_token_does_not_assert_occurrence_or_meaning(text, words, expected):
    source, bundle, route = _fixture(text, words)
    selection = MentionAnalyzerSelection.create(capability_digest=route.capability_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=route.segment_id, language_route_digest=route.language_route_digest,
        stanza_manifest_digest=route.stanza.analyzer_manifest_digest, stanza_fingerprint=route.stanza.analyzer_fingerprint,
        spacy_manifest_digest=route.spacy.analyzer_manifest_digest, spacy_fingerprint=route.spacy.analyzer_fingerprint)
    pack = SourceSyntaxPackV1.create(language="en", stanza_phrase_head_upos=(), spacy_phrase_head_upos=(),
                                     stanza_subtree_relations=(), shared_token_upos=("NUM", "VERB"))
    result = observe_source_syntax(source=source, bundle=bundle, selection=selection, pack=pack)
    assert result.status == "complete" and [item.quote for item in result.observations] == [expected]
    assert not hasattr(result.observations[0], "event_state")
    assert not hasattr(result.observations[0], "temporal_value")

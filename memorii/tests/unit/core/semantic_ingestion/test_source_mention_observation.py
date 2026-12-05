"""Standalone mention evidence is source-bound and has no type authority."""

from memorii.core.semantic_ingestion.contracts import LinguisticAnalysis, SourceMention
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_mention_observation import (
    MentionAnalyzerSelection,
    observe_source_mentions,
)
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture


def _named_fixture(*, second_label="PERSON", second_indices=(0, 2)):
    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, old_bundle, old_selection = _fixture(text, words)
    raw_items = []
    for lane, indices, label in (("stanza", (0, 2), "PER"), ("spacy", second_indices, second_label)):
        analysis = getattr(old_bundle, lane).analysis
        mentions = tuple(sorted((SourceMention.create(
            kind="named_entity", source_span=analysis.tokens[index].source_span,
            token_ids=(analysis.tokens[index].token_id,), head_token_id=analysis.tokens[index].token_id,
            entity_label=label, coordination_group_id=None,
        ) for index in indices), key=lambda item: (item.source_span.reference_digest, item.kind, item.mention_digest)))
        values = analysis.model_dump(mode="python", exclude={"analysis_digest", "mentions"})
        raw_items.append(RawSourceAnalysisV1.create(
            lane=lane, selection_digest=old_selection.capability_digest,
            analysis=LinguisticAnalysis.create(**values, mentions=mentions),
        ))
    bundle = RawAnalysisBundleV1.create(
        selection_digest=old_selection.capability_digest, source_id=old_selection.source_id,
        source_digest=old_selection.source_digest, preparation_fingerprint=old_selection.preparation_fingerprint,
        segment_id=old_selection.segment_id, stanza=raw_items[0], spacy=raw_items[1],
    )
    selection = MentionAnalyzerSelection.create(
        capability_digest=old_selection.capability_digest, source_id=old_selection.source_id,
        source_digest=old_selection.source_digest, preparation_fingerprint=old_selection.preparation_fingerprint,
        segment_id=old_selection.segment_id, language_route_digest=old_selection.language_route_digest,
        stanza_manifest_digest=old_selection.stanza.analyzer_manifest_digest,
        stanza_fingerprint=old_selection.stanza.analyzer_fingerprint,
        spacy_manifest_digest=old_selection.spacy.analyzer_manifest_digest,
        spacy_fingerprint=old_selection.spacy.analyzer_fingerprint,
    )
    return source, bundle, selection


def test_independent_named_mentions_keep_open_labels_as_suggestions():
    source, bundle, selection = _named_fixture(second_label="invented-open-label")
    result = observe_source_mentions(source=source, bundle=bundle, selection=selection)
    assert result.status == "complete"
    assert [item.quote for item in result.observations] == ["Lina", "Vega"]
    assert all(item.proposed_types == ("PER", "invented-open-label") for item in result.observations)
    assert all(item.source_id == source.source_id for item in result.observations)
    assert all(item.source_span.projection_digest == source.semantic_text_projection.projection_digest
               for item in result.observations)


def test_unmatched_named_span_is_not_published():
    source, bundle, selection = _named_fixture(second_indices=(0,))
    result = observe_source_mentions(source=source, bundle=bundle, selection=selection)
    assert result.status == "complete"
    assert [item.quote for item in result.observations] == ["Lina"]


def test_substituted_source_or_selection_is_unavailable():
    source, bundle, selection = _named_fixture()
    changed_source = source.model_copy(update={"semantic_text": "Mina called Vega."})
    assert observe_source_mentions(source=changed_source, bundle=bundle, selection=selection).status == "unavailable"
    changed_selection = selection.model_copy(update={"spacy_fingerprint": "0" * 64})
    assert observe_source_mentions(source=source, bundle=bundle, selection=changed_selection).status == "unavailable"
    resealed_selection = MentionAnalyzerSelection.create(**{
        **selection.model_dump(mode="python", exclude={"schema_version", "selection_digest"}),
        "spacy_fingerprint": "0" * 64,
    })
    assert observe_source_mentions(source=source, bundle=bundle, selection=resealed_selection).status == "unavailable"


def test_missing_or_partial_analysis_is_unavailable():
    source, bundle, selection = _named_fixture()
    partial = bundle.model_copy(update={"stanza": bundle.stanza.model_copy(update={
        "analysis": bundle.stanza.analysis.model_copy(update={"status": "partial"}),
    })})
    assert observe_source_mentions(source=source, bundle=partial, selection=selection).status == "unavailable"

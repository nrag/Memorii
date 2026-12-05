"""Selected nominal and event publications share the exact V3 generation."""

from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationResultV3
from memorii.core.semantic_ingestion.nominal_overlay_atomic import NominalNormalizationPublicationV1
from memorii.core.semantic_ingestion.source_event_state_publication import SourceEventStatePublicationV1
from memorii.core.semantic_ingestion.source_normalization_stage import BootstrapV3SourceNormalizationStage


def test_stage_composes_both_selected_publications_in_one_call(monkeypatch):
    request, nominal_overlay, event_overlay = object(), object(), object()
    nominal_publication, event_publication = object(), object()
    result = BootstrapSourceNormalizationResultV3.model_construct()
    calls = []
    class Publisher:
        def normalize(self, actual, **kwargs):
            calls.append((actual, kwargs))
            return result
    stage = BootstrapV3SourceNormalizationStage(publisher=Publisher())
    nominal = SimpleNamespace(base_lanes=object(), selection=object())
    event = object()
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_normalization_stage.build_selected_nominal_overlay",
                        lambda *_args, **_kwargs: (request, nominal_overlay))
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_event_state_rederivation.build_selected_event_state_overlay",
                        lambda **_kwargs: event_overlay)
    monkeypatch.setattr(NominalNormalizationPublicationV1, "for_request", classmethod(lambda cls, **_: nominal_publication))
    monkeypatch.setattr(SourceEventStatePublicationV1, "for_request", classmethod(lambda cls, **_: event_publication))
    inputs = SimpleNamespace(prepared_source=object())
    assert stage.normalize(inputs, nominal_capability=nominal, nominal_contexts={},
                           event_state_capability=event, event_state_candidates=()) is result
    assert calls == [(request, {"nominal_publication": nominal_publication, "event_state_publication": event_publication})]
    with pytest.raises(ValueError, match="requires selected capability"):
        stage.normalize(inputs, event_state_capability=event)


def test_stage_allows_syntax_only_publication_in_the_same_generation(monkeypatch):
    from memorii.core.semantic_ingestion.source_syntax_publication import SourceSyntaxPublicationV1

    request, syntax_overlay, syntax_publication = object(), object(), object()
    result = BootstrapSourceNormalizationResultV3.model_construct()
    calls = []

    class Publisher:
        def normalize(self, actual, **kwargs):
            calls.append((actual, kwargs))
            return result

    stage = BootstrapV3SourceNormalizationStage(publisher=Publisher())
    mention = SimpleNamespace(base_lanes=SimpleNamespace(selection=SimpleNamespace(selection_digest="a" * 64)),
                              selection=SimpleNamespace(selection_digest="b" * 64))
    syntax = SimpleNamespace(mentions=mention, selection=SimpleNamespace(selection_digest="c" * 64))
    monkeypatch.setattr(stage, "build_request", lambda _inputs: request)
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_normalization_stage._capture_stage_selected_sources",
                        lambda **_: {})
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_mention_rederivation.build_selected_mention_overlay",
                        lambda **_: None)
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_syntax_rederivation.build_selected_syntax_overlay",
                        lambda **_: syntax_overlay)
    monkeypatch.setattr(SourceSyntaxPublicationV1, "for_request", classmethod(lambda cls, **_: syntax_publication))
    assert stage.normalize(SimpleNamespace(prepared_source=object()), mention_capability=mention,
        mention_material=object(), mention_journal=object(), syntax_capability=syntax) is result
    assert calls == [(request, {"nominal_publication": None, "event_state_publication": None,
                                "mention_publication": None, "syntax_publication": syntax_publication})]

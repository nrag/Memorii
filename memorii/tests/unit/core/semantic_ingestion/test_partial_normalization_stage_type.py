"""Partial-source reload considers only selected child routes."""
from hashlib import sha256
from types import SimpleNamespace

from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationResultV3, LanguageCandidate
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelPartialPreparedSourceV4,
    ModelTextPreparationRequest,
)
from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDecision
from memorii.core.semantic_ingestion.source_normalization_stage import (
    validate_reloaded_bootstrap_v3_source_normalization_result,
)
from tests.unit.core.semantic_ingestion.test_model_source_preparation import _producer


def test_partial_source_reload_uses_selected_child_routes(tmp_path, monkeypatch):
    text = "Lina repaired Orion.  NonEnglish text."
    scores = [0.001] * len(text)
    scores[text.index(".")] = 0.99
    _, observation, producer = _producer(tmp_path, monkeypatch, text, scores)
    original = producer._source_language_decision

    def detect(child):
        if "NonEnglish" not in child:
            return original(child)
        return SourceLanguageDecision("unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
            (LanguageCandidate(language="fr", probability_ppm=950_000, model_fingerprint="d" * 64),))

    monkeypatch.setattr(producer, "_source_language_decision", detect)
    source = producer.prepare(ModelTextPreparationRequest.create(observation=observation,
                                                                  policy=producer.model_preparation_policy))
    assert isinstance(source, ModelPartialPreparedSourceV4)
    route, = source.segment_language_routes.routes
    provenance = SimpleNamespace(segment_id=route.segment_id, bootstrap_route_digest=route.route_digest,
                                 source_id=source.source_id, source_digest=source.source_digest,
                                 preparation_fingerprint=source.preparation_fingerprint)
    result = BootstrapSourceNormalizationResultV3.model_construct(bootstrap_analysis_provenance=(provenance,))
    monkeypatch.setattr(BootstrapSourceNormalizationResultV3, "model_validate", classmethod(lambda cls, _: result))
    monkeypatch.setattr(BootstrapSourceNormalizationResultV3, "model_dump", lambda self, **kwargs: {})
    assert validate_reloaded_bootstrap_v3_source_normalization_result(result=result, source=source) is result
    provenance.bootstrap_route_digest = "a" * 64
    assert validate_reloaded_bootstrap_v3_source_normalization_result(result=result, source=source) is None

"""Selected partial-source evidence is recomputed from the same local models."""

from hashlib import sha256

from memorii.core.semantic_ingestion.contracts import LanguageCandidate
from memorii.core.semantic_ingestion.model_prepared_source import ModelTextPreparationRequest
from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDecision
from tests.unit.core.semantic_ingestion.test_model_source_preparation import _producer


def test_partial_source_replays_selected_and_unresolved_language_decisions(tmp_path, monkeypatch):
    text = "Lina repaired Orion.  NonEnglish text."
    scores = [0.001] * len(text)
    scores[text.index(".")] = 0.99
    _, observation, producer = _producer(tmp_path, monkeypatch, text, scores)
    original = producer._source_language_decision

    def detect(child):
        if "NonEnglish" not in child:
            return original(child)
        return SourceLanguageDecision(
            "unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
            (LanguageCandidate(language="fr", probability_ppm=950000, model_fingerprint="d" * 64),),
        )

    monkeypatch.setattr(producer, "_source_language_decision", detect)
    source = producer.prepare(ModelTextPreparationRequest.create(
        observation=observation, policy=producer.model_preparation_policy,
    ))
    assert producer.revalidates_partial_source(source)
    producer._enable_partial = False
    assert not producer.revalidates_partial_source(source)
    producer._enable_partial = True
    monkeypatch.setattr(producer, "_source_language_decision", original)
    assert not producer.revalidates_partial_source(source)


def test_partial_source_rejects_a_changed_sentence_model_decision(tmp_path, monkeypatch):
    text = "Lina repaired Orion.  NonEnglish text."
    scores = [0.001] * len(text)
    scores[text.index(".")] = 0.99
    _, observation, producer = _producer(tmp_path, monkeypatch, text, scores)
    original = producer._source_language_decision

    def detect(child):
        if "NonEnglish" not in child:
            return original(child)
        return SourceLanguageDecision("unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
                                      (LanguageCandidate(language="fr", probability_ppm=950000,
                                                         model_fingerprint="d" * 64),))

    monkeypatch.setattr(producer, "_source_language_decision", detect)
    source = producer.prepare(ModelTextPreparationRequest.create(
        observation=observation, policy=producer.model_preparation_policy,
    ))
    monkeypatch.setattr(producer._segmenter._model, "predict_probabilities", lambda _: [0.001] * len(text))
    assert not producer.revalidates_partial_source(source)

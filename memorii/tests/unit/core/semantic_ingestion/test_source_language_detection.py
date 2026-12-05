from hashlib import sha256

import pytest

from memorii.core.semantic_ingestion.source_language_detection import (
    FastTextSourceLanguageDetector,
    SourceLanguageDecision,
    SourceLanguageDetectorUnavailable,
)


class Predictor:
    def __init__(self, labels, scores):
        self.labels = labels
        self.scores = scores
        self.inputs = []

    def predict(self, text, *, k):
        self.inputs.append((text, k))
        return self.labels, self.scores


@pytest.mark.parametrize(("labels", "scores", "languages", "status", "selected"), [
    (("__label__fr", "__label__en"), (0.91, 0.05), ("fr", "en"), "selected", "fr"),
    (("__label__ko", "__label__fr"), (0.91, 0.05), ("fr",), "unsupported", None),
    (("__label__de", "__label__fr"), (0.55, 0.45), ("de", "fr"), "uncertain", None),
    (("__label__ja", "__label__fr"), (0.3, 0.2), ("ja", "fr"), "uncertain", None),
])
def test_detects_from_source_with_configured_packs(labels, scores, languages, status, selected):
    predictor = Predictor(labels, scores)
    detector = FastTextSourceLanguageDetector(predictor=predictor, model_fingerprint="a" * 64,
                                               minimum_probability_ppm=500_000, minimum_margin_ppm=150_000)
    text = "Un texte indépendant."
    result = detector.detect(text, available_languages=languages)
    assert (result.status, result.language) == (status, selected)
    assert result.source_digest == sha256(text.encode()).hexdigest()
    assert predictor.inputs == [(text, 3)]


def test_rejects_broken_predictor_output_and_decision():
    detector = FastTextSourceLanguageDetector(predictor=Predictor(("__label__fr",), (float("nan"),)),
                                               model_fingerprint="a" * 64, minimum_probability_ppm=0,
                                               minimum_margin_ppm=0)
    with pytest.raises(SourceLanguageDetectorUnavailable):
        detector.detect("hello", available_languages=("fr",))
    with pytest.raises(ValueError):
        SourceLanguageDecision("bad", None, "a" * 64, "b" * 64, ())


def test_empty_source_does_not_call_model():
    predictor = Predictor((), ())
    detector = FastTextSourceLanguageDetector(predictor=predictor, model_fingerprint="a" * 64,
                                               minimum_probability_ppm=0, minimum_margin_ppm=0)
    assert detector.detect("  ", available_languages=("fr",)).status == "empty"
    assert predictor.inputs == []

"""Source-bound multilingual language decisions for local extraction candidates.

Selection here is not admission or semantic-write authority.  A production
profile must separately bind the detector, installed packs and thresholds.
"""

from __future__ import annotations

import math
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Literal, Protocol

from memorii.core.semantic_ingestion.contracts import LanguageCandidate, contract_digest


class SourceLanguageDetectorUnavailable(ValueError):
    """A configured offline language detector cannot be loaded or trusted."""


@dataclass(frozen=True)
class SourceLanguageDecision:
    """One source-only model decision, not an authorization or a gold label."""

    status: Literal["selected", "uncertain", "unsupported", "empty"]
    language: str | None
    source_digest: str
    model_fingerprint: str
    candidates: tuple[LanguageCandidate, ...]

    def __post_init__(self) -> None:
        if (self.status not in {"selected", "uncertain", "unsupported", "empty"}
                or re.fullmatch(r"[0-9a-f]{64}", self.source_digest) is None
                or re.fullmatch(r"[0-9a-f]{64}", self.model_fingerprint) is None):
            raise ValueError("source language decision is invalid")
        if (self.status == "selected") != (self.language is not None):
            raise ValueError("selected source language and decision must agree")
        if self.language is not None and (not self.candidates or self.candidates[0].language != self.language):
            raise ValueError("selected source language must be the top candidate")
        if any(item.model_fingerprint != self.model_fingerprint for item in self.candidates):
            raise ValueError("language candidates must bind the detector fingerprint")
        if (self.status == "empty" and self.candidates) or len({item.language for item in self.candidates}) != len(self.candidates):
            raise ValueError("source language candidates are invalid")
        if self.candidates != tuple(sorted(self.candidates, key=lambda item: (-item.probability_ppm, item.language))):
            raise ValueError("source language candidates must be ordered")


class SourceLanguageDetector(Protocol):
    def detect(self, text: str, *, available_languages: Collection[str]) -> SourceLanguageDecision: ...


class _FastTextPredictor(Protocol):
    def predict(self, text: str, *, k: int) -> tuple[Sequence[str], Sequence[float]]: ...


def _canonical_tag(raw: str) -> str:
    if not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*", raw):
        raise ValueError("language detector produced an invalid language tag")
    parts = raw.split("-")
    return "-".join([parts[0].lower(), *(
        part.title() if len(part) == 4 and part.isalpha() else
        part.upper() if (len(part) == 2 and part.isalpha()) or (len(part) == 3 and part.isdigit()) else
        part.lower() for part in parts[1:]
    )])


class FastTextSourceLanguageDetector:
    """Use a pinned local fastText model without relying on evaluation labels.

    Scores are model outputs, not automatically calibrated probabilities.  The
    caller supplies the threshold and margin as configuration; production
    activation requires separate calibration and code-switch handling.
    """

    def __init__(
        self, *, predictor: _FastTextPredictor, model_fingerprint: str,
        minimum_probability_ppm: int, minimum_margin_ppm: int, max_candidates: int = 3,
    ) -> None:
        if (
            re.fullmatch(r"[0-9a-f]{64}", model_fingerprint) is None
            or not 0 <= minimum_probability_ppm <= 1_000_000
            or not 0 <= minimum_margin_ppm <= 1_000_000
            or not 1 <= max_candidates <= 32
        ):
            raise ValueError("language detector policy is invalid")
        self._predictor = predictor
        self._fingerprint = model_fingerprint
        self._minimum_probability_ppm = minimum_probability_ppm
        self._minimum_margin_ppm = minimum_margin_ppm
        self._max_candidates = max_candidates

    @property
    def model_fingerprint(self) -> str:
        return self._fingerprint

    @property
    def minimum_probability_ppm(self) -> int:
        return self._minimum_probability_ppm

    @property
    def minimum_margin_ppm(self) -> int:
        return self._minimum_margin_ppm

    @classmethod
    def from_local_model(
        cls, *, model_path: Path, model_sha256: str, expected_fasttext_version: str,
        minimum_probability_ppm: int, minimum_margin_ppm: int, max_candidates: int = 3,
    ) -> FastTextSourceLanguageDetector:
        if model_path.is_symlink() or not model_path.is_file():
            raise SourceLanguageDetectorUnavailable("language detector model is absent or symlinked")
        with model_path.open("rb") as handle:
            actual_sha = sha256(handle.read()).hexdigest()
        if actual_sha != model_sha256:
            raise SourceLanguageDetectorUnavailable("language detector model fingerprint differs")
        try:
            package_version = version("fasttext-wheel")
            numpy_version = version("numpy")
            import fasttext
        except (ImportError, PackageNotFoundError) as error:
            raise SourceLanguageDetectorUnavailable("offline fastText runtime is unavailable") from error
        if package_version != expected_fasttext_version or int(numpy_version.split(".", 1)[0]) >= 2:
            raise SourceLanguageDetectorUnavailable("fastText runtime version or NumPy compatibility differs")
        predictor = fasttext.load_model(str(model_path))
        fingerprint = contract_digest(b"memorii.semantic-ingestion.source-fasttext-detector.v1", {
            "model_sha256": actual_sha, "fasttext_version": package_version, "numpy_version": numpy_version,
        })
        return cls(
            predictor=predictor, model_fingerprint=fingerprint,
            minimum_probability_ppm=minimum_probability_ppm, minimum_margin_ppm=minimum_margin_ppm,
            max_candidates=max_candidates,
        )

    def detect(self, text: str, *, available_languages: Collection[str]) -> SourceLanguageDecision:
        try:
            digest = sha256(text.encode("utf-8")).hexdigest()
        except UnicodeEncodeError as error:
            raise ValueError("source text contains invalid Unicode") from error
        if not text.strip():
            return SourceLanguageDecision("empty", None, digest, self._fingerprint, ())
        configured = {_canonical_tag(language) for language in available_languages}
        labels, scores = self._predictor.predict(" ".join(text.split()), k=self._max_candidates)
        values = []
        try:
            pairs = tuple(zip(labels, scores, strict=True))
        except (TypeError, ValueError) as error:
            raise SourceLanguageDetectorUnavailable("language detector output shape is invalid") from error
        for label, score in pairs:
            try:
                numeric = float(score)
            except (TypeError, ValueError) as error:
                raise SourceLanguageDetectorUnavailable("language detector score is invalid") from error
            if not isinstance(label, str) or not label.startswith("__label__") or not math.isfinite(numeric) or not 0 <= numeric <= 1.00002:
                raise SourceLanguageDetectorUnavailable("language detector output is invalid")
            tag = _canonical_tag(label.removeprefix("__label__"))
            values.append(LanguageCandidate(language=tag, probability_ppm=min(1_000_000, int(numeric * 1_000_000)),
                                            model_fingerprint=self._fingerprint))
        candidates = tuple(sorted(values, key=lambda item: (-item.probability_ppm, item.language)))
        if len({item.language for item in candidates}) != len(candidates):
            raise SourceLanguageDetectorUnavailable("language detector returned duplicate tags")
        if not candidates:
            return SourceLanguageDecision("uncertain", None, digest, self._fingerprint, ())
        top = candidates[0]
        margin = top.probability_ppm - (candidates[1].probability_ppm if len(candidates) > 1 else 0)
        if top.probability_ppm < self._minimum_probability_ppm or margin < self._minimum_margin_ppm:
            return SourceLanguageDecision("uncertain", None, digest, self._fingerprint, candidates)
        if top.language not in configured:
            return SourceLanguageDecision("unsupported", None, digest, self._fingerprint, candidates)
        return SourceLanguageDecision("selected", top.language, digest, self._fingerprint, candidates)

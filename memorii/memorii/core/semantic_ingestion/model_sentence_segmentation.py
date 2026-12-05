"""Typed, source-bound contracts for opt-in model sentence boundaries.

The model policy is independently versioned and does not change the
historical V1 preparation policy or assert the source's semantic meaning.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from hashlib import sha256
from itertools import pairwise
from typing import Annotated, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.contracts import SourceSemanticTextProjection, contract_digest

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_POLICY_DOMAIN = b"memorii.semantic-ingestion.model-sentence-segmentation-policy.v1"
_PROOF_DOMAIN = b"memorii.semantic-ingestion.model-sentence-segmentation-proof.v1"
_SOURCE_DOMAIN = b"memorii.semantic-ingestion.model-segmented-source.v1"


class SentenceSegmentationPolicy(BaseModel):
    """Pin the exact model, tokenizer, inference adapter and decision policy."""

    schema_id: Literal["memorii.semantic_ingestion.model_sentence_segmentation_policy"]
    schema_version: Literal[1]
    model_digest: _Digest
    tokenizer_digest: _Digest
    runtime_digest: _Digest
    adapter_digest: _Digest
    split_threshold_ppm: int = Field(ge=1, le=999_999)
    uncertainty_floor_ppm: int = Field(ge=0, le=999_998)
    max_parent_characters: int = Field(ge=1)
    max_sentence_characters: int = Field(ge=1)
    policy_digest: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _validate_policy(self) -> Self:
        if self.uncertainty_floor_ppm >= self.split_threshold_ppm:
            raise ValueError("sentence uncertainty floor must be below the split threshold")
        body = self.model_dump(mode="python", exclude={"policy_digest"})
        if self.policy_digest != contract_digest(_POLICY_DOMAIN, body):
            raise ValueError("sentence segmentation policy digest mismatch")
        return self

    @classmethod
    def create(cls, **values: object) -> Self:
        body = {
            "schema_id": "memorii.semantic_ingestion.model_sentence_segmentation_policy",
            "schema_version": 1,
            **values,
        }
        return cls(**body, policy_digest=contract_digest(_POLICY_DOMAIN, body))


class SentenceSourceRange(BaseModel):
    """One half-open source range in Unicode scalar and UTF-8 coordinates."""

    scalar_start: int = Field(ge=0)
    scalar_end: int = Field(ge=1)
    byte_start: int = Field(ge=0)
    byte_end: int = Field(ge=1)
    text_digest: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _nonempty(self) -> Self:
        if self.scalar_end <= self.scalar_start or self.byte_end <= self.byte_start:
            raise ValueError("sentence source range must be nonempty")
        return self


class SentenceSegmentationProof(BaseModel):
    """Retain a model decision without asserting the sentence's meaning."""

    schema_id: Literal["memorii.semantic_ingestion.model_sentence_segmentation_proof"]
    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: _Digest
    projection_digest: _Digest
    projection_text_digest: _Digest
    parent_segment_id: str = Field(min_length=1)
    parent_start: int = Field(ge=0)
    parent_end: int = Field(ge=1)
    parent_digest: _Digest
    policy: SentenceSegmentationPolicy
    probabilities_ppm: tuple[int, ...]
    outcome: Literal["selected", "uncertain", "too_long"]
    ranges: tuple[SentenceSourceRange, ...]
    proof_digest: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _validate_proof(self) -> Self:
        length = self.parent_end - self.parent_start
        if length <= 0:
            raise ValueError("sentence segmentation parent must be nonempty")
        if self.outcome == "too_long":
            if self.probabilities_ppm or self.ranges:
                raise ValueError("over-limit segmentation must not contain model output")
        elif len(self.probabilities_ppm) != length or any(
            value < 0 or value > 1_000_000 for value in self.probabilities_ppm
        ):
            raise ValueError("sentence probabilities must cover the exact parent text")
        if self.outcome == "selected":
            if not self.ranges or self.ranges[0].scalar_start != self.parent_start:
                raise ValueError("selected sentence ranges must start at the parent boundary")
            cursor = self.parent_start
            for item in self.ranges:
                if item.scalar_start != cursor or item.scalar_end - item.scalar_start > self.policy.max_sentence_characters:
                    raise ValueError("sentence ranges must be contiguous and bounded")
                cursor = item.scalar_end
            if cursor != self.parent_end:
                raise ValueError("sentence ranges must cover the complete parent")
        elif self.ranges:
            raise ValueError("unresolved segmentation must not provide selected ranges")
        body = self.model_dump(mode="python", exclude={"proof_digest"})
        if self.proof_digest != contract_digest(_PROOF_DOMAIN, body):
            raise ValueError("sentence segmentation proof digest mismatch")
        return self

    def verify_projection(self, projection: SourceSemanticTextProjection) -> None:
        """Join retained source identity and mapping to exact projection text."""
        type(self).model_validate(self.model_dump(mode="python"))
        projection = SourceSemanticTextProjection.model_validate(projection.model_dump(mode="python"))
        source_text = projection.projection_text
        if (
            projection.segment_governance_carriers.source_id != self.source_id
            or projection.retained_source_digest != self.source_digest
            or projection.projection_digest != self.projection_digest
            or projection.projection_text_artifact.content_digest != self.projection_text_digest
            or sha256(source_text.encode("utf-8")).hexdigest() != self.projection_text_digest
            or self.parent_end > len(source_text)
        ):
            raise ValueError("sentence proof differs from the retained source projection")
        matches = tuple(parent for parent in projection.segments if parent.segment_id == self.parent_segment_id)
        if len(matches) != 1 or (
            matches[0].projection_span.start, matches[0].projection_span.end,
            matches[0].projection_span.substring_digest,
        ) != (self.parent_start, self.parent_end, self.parent_digest):
            raise ValueError("sentence proof does not bind an exact governed parent")
        parent = source_text[self.parent_start:self.parent_end]
        if sha256(parent.encode("utf-8")).hexdigest() != self.parent_digest:
            raise ValueError("sentence proof parent differs from the retained projection")
        expected_outcome, expected_ranges = _resolve_boundaries(
            source_text=source_text, parent_start=self.parent_start, parent_end=self.parent_end,
            policy=self.policy, probabilities_ppm=self.probabilities_ppm,
        )
        if (self.outcome, self.ranges) != (expected_outcome, expected_ranges):
            raise ValueError("sentence decision is inconsistent with retained probabilities")


class SentenceBoundaryModel(Protocol):
    """One source-only model, identified by the enrolled policy."""

    @property
    def model_digest(self) -> str: ...

    @property
    def tokenizer_digest(self) -> str: ...

    @property
    def runtime_digest(self) -> str: ...

    @property
    def adapter_digest(self) -> str: ...

    def predict_probabilities(self, text: str) -> Iterable[float]: ...


class ModelSegmentedSource(BaseModel):
    """Source-bound sentence decisions, before language routing or admission.

    The V3 prepared source consumes this model result; it is not itself a V1
    ``PreparedSource`` or graph authority. Its parents match the projection's actual governed
    segments; synthetic separators remain in the projection, without an
    invented parent. A later prepared-source version must bind each selected
    range to its actual governance carrier and source-derived language route.
    """

    schema_id: Literal["memorii.semantic_ingestion.model_segmented_source"]
    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: _Digest
    projection_digest: _Digest
    projection_text_digest: _Digest
    parents: tuple[SentenceSegmentationProof, ...] = Field(min_length=1)
    source_fingerprint: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _validate_source(self) -> Self:
        if (
            len({item.parent_segment_id for item in self.parents}) != len(self.parents)
            or len({item.policy.policy_digest for item in self.parents}) != 1
            or any(
                (item.source_id, item.source_digest, item.projection_digest, item.projection_text_digest)
                != (self.source_id, self.source_digest, self.projection_digest, self.projection_text_digest)
                for item in self.parents
            )
        ):
            raise ValueError("segmented source parents must share one source and policy")
        cursor = 0
        for parent in self.parents:
            if parent.parent_start < cursor:
                raise ValueError("segmented source parents must be ordered and nonoverlapping")
            cursor = parent.parent_end
        body = self.model_dump(mode="python", exclude={"source_fingerprint"})
        if self.source_fingerprint != contract_digest(_SOURCE_DOMAIN, body):
            raise ValueError("segmented source fingerprint mismatch")
        return self

    @classmethod
    def create(
        cls, *, projection: SourceSemanticTextProjection, parents: tuple[SentenceSegmentationProof, ...],
    ) -> Self:
        body = {
            "schema_id": "memorii.semantic_ingestion.model_segmented_source", "schema_version": 1,
            "source_id": projection.segment_governance_carriers.source_id,
            "source_digest": projection.retained_source_digest,
            "projection_digest": projection.projection_digest,
            "projection_text_digest": projection.projection_text_artifact.content_digest,
            "parents": tuple(parent.model_dump(mode="python") for parent in parents),
        }
        result = cls(**body, source_fingerprint=contract_digest(_SOURCE_DOMAIN, body))
        result.verify_projection(projection)
        return result

    def verify_projection(self, projection: SourceSemanticTextProjection) -> None:
        type(self).model_validate(self.model_dump(mode="python"))
        projection = SourceSemanticTextProjection.model_validate(projection.model_dump(mode="python"))
        if (
            projection.segment_governance_carriers.source_id != self.source_id
            or projection.retained_source_digest != self.source_digest
            or projection.projection_digest != self.projection_digest
            or projection.projection_text_artifact.content_digest != self.projection_text_digest
        ):
            raise ValueError("segmented source differs from the retained source projection")
        if tuple(item.parent_segment_id for item in self.parents) != tuple(
            item.segment_id for item in projection.segments
        ):
            raise ValueError("segmented source must cover each governed projection parent")
        for parent in self.parents:
            parent.verify_projection(projection)


def _source_range(source_text: str, start: int, end: int) -> SentenceSourceRange:
    text = source_text[start:end]
    return SentenceSourceRange(
        scalar_start=start, scalar_end=end, byte_start=len(source_text[:start].encode("utf-8")),
        byte_end=len(source_text[:end].encode("utf-8")), text_digest=sha256(text.encode("utf-8")).hexdigest(),
    )


def _resolve_boundaries(
    *, source_text: str, parent_start: int, parent_end: int, policy: SentenceSegmentationPolicy,
    probabilities_ppm: tuple[int, ...],
) -> tuple[Literal["selected", "uncertain", "too_long"], tuple[SentenceSourceRange, ...]]:
    text = source_text[parent_start:parent_end]
    if len(text) > policy.max_parent_characters:
        return "too_long", ()
    if len(probabilities_ppm) != len(text):
        raise ValueError("model output does not cover each parent character")
    # A score is assigned to the end of a character. A terminal boundary is
    # implicit; trailing whitespace always remains in the final source range.
    last_content = next((i for i in range(len(text) - 1, -1, -1) if not text[i].isspace()), -1)
    if last_content < 0:
        return "uncertain", ()
    decisions = tuple((i + 1, score) for i, score in enumerate(probabilities_ppm) if i < last_content)
    if any(policy.uncertainty_floor_ppm <= score <= policy.split_threshold_ppm for _, score in decisions):
        return "uncertain", ()
    ends = tuple(parent_start + offset for offset, score in decisions if score > policy.split_threshold_ppm)
    offsets = (parent_start, *ends, parent_end)
    ranges = tuple(_source_range(source_text, start, end) for start, end in pairwise(offsets))
    if any(item.scalar_end - item.scalar_start > policy.max_sentence_characters for item in ranges):
        return "uncertain", ()
    return "selected", ranges


class ModelSentenceSegmenter:
    """Generate a source-bound boundary proof from an explicitly pinned model."""

    def __init__(self, *, policy: SentenceSegmentationPolicy, model: SentenceBoundaryModel) -> None:
        self._policy = SentenceSegmentationPolicy.model_validate(policy.model_dump(mode="python"))
        if (
            model.model_digest, model.tokenizer_digest, model.runtime_digest, model.adapter_digest,
        ) != (policy.model_digest, policy.tokenizer_digest, policy.runtime_digest, policy.adapter_digest):
            raise ValueError("sentence model does not match the selected policy")
        self._model = model

    @property
    def policy(self) -> SentenceSegmentationPolicy:
        return self._policy

    def segment(
        self, *, projection: SourceSemanticTextProjection, parent_segment_id: str,
    ) -> SentenceSegmentationProof:
        projection = SourceSemanticTextProjection.model_validate(projection.model_dump(mode="python"))
        matches = tuple(parent for parent in projection.segments if parent.segment_id == parent_segment_id)
        if len(matches) != 1:
            raise ValueError("sentence segmentation requires one governed projection parent")
        source_text = projection.projection_text
        parent_start, parent_end = matches[0].projection_span.start, matches[0].projection_span.end
        if not 0 <= parent_start < parent_end <= len(source_text):
            raise ValueError("sentence segmentation requires a valid retained parent range")
        parent = source_text[parent_start:parent_end]
        probabilities: tuple[int, ...] = ()
        if len(parent) <= self._policy.max_parent_characters:
            values = tuple(float(item) for item in self._model.predict_probabilities(parent))
            if len(values) != len(parent) or any(not math.isfinite(item) or not 0 <= item <= 1 for item in values):
                raise ValueError("sentence model probabilities must match the exact parent text")
            probabilities = tuple(int(math.floor(item * 1_000_000 + 0.5)) for item in values)
        outcome, ranges = _resolve_boundaries(
            source_text=source_text, parent_start=parent_start, parent_end=parent_end,
            policy=self._policy, probabilities_ppm=probabilities,
        )
        body = {
            "schema_id": "memorii.semantic_ingestion.model_sentence_segmentation_proof", "schema_version": 1,
            "source_id": projection.segment_governance_carriers.source_id,
            "source_digest": projection.retained_source_digest,
            "projection_digest": projection.projection_digest,
            "projection_text_digest": projection.projection_text_artifact.content_digest,
            "parent_segment_id": parent_segment_id, "parent_start": parent_start, "parent_end": parent_end,
            "parent_digest": sha256(parent.encode("utf-8")).hexdigest(), "policy": self._policy.model_dump(mode="python"),
            "probabilities_ppm": probabilities, "outcome": outcome,
            "ranges": tuple(item.model_dump(mode="python") for item in ranges),
        }
        proof = SentenceSegmentationProof(**body, proof_digest=contract_digest(_PROOF_DOMAIN, body))
        proof.verify_projection(projection)
        return proof

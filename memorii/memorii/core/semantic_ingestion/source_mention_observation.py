"""Source-local named mentions agreed by two selected analyzers.

These observations do not resolve entity identity or validate a type label.
The caller must authenticate the selection and retained source before using
them for persistence; rederive them from the selected analyzers on replay.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.semantic_ingestion.contracts import PreparedSource, SourceSpanReference, _ContentAddressedContract
from memorii.core.semantic_ingestion.detected_source_contracts import PreparedSourceV2
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1


class MentionAnalyzerSelection(_ContentAddressedContract):
    """The host-selected analyzers and exact source route for a mention."""

    schema_version: Literal[1]
    capability_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_id: str = Field(min_length=1)
    language_route_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    stanza_manifest_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    stanza_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    spacy_manifest_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    spacy_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-mention-selection.v1"
    _digest_field = "selection_digest"

    @classmethod
    def create(cls, **values: object) -> MentionAnalyzerSelection:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _independent(self) -> Self:
        if self.stanza_fingerprint == self.spacy_fingerprint:
            raise ValueError("mention selection requires independent analyzers")
        return self


class SourceMentionObservation(_ContentAddressedContract):
    """A source-local span, with open type labels kept as model suggestions."""

    schema_version: Literal[1]
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    raw_bundle_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_id: str = Field(min_length=1)
    source_span: SourceSpanReference
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    quote: str = Field(min_length=1)
    stanza_mention_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    spacy_mention_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    proposed_types: tuple[str, ...]
    observation_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-mention-observation.v1"
    _digest_field = "observation_digest"

    @classmethod
    def create(cls, **values: object) -> SourceMentionObservation:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if ((self.start, self.end) != (self.source_span.projection_span.start, self.source_span.projection_span.end)
                or self.source_span.source_id != self.source_id
                or sha256(self.quote.encode("utf-8")).hexdigest() != self.source_span.projection_span.substring_digest
                or self.end - self.start != len(self.quote)
                or self.proposed_types != tuple(sorted(set(self.proposed_types)))
                or any(not value.strip() for value in self.proposed_types)):
            raise ValueError("mention observation has invalid source span or type suggestions")
        return self


@dataclass(frozen=True)
class SourceMentionObservationResult:
    status: Literal["complete", "unavailable"]
    observations: tuple[SourceMentionObservation, ...] = ()


def observe_source_mentions(
    *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, selection: MentionAnalyzerSelection,
) -> SourceMentionObservationResult:
    """Intersect exact named spans; never infer identity or endorse type labels."""
    unavailable = SourceMentionObservationResult("unavailable")
    if not isinstance(source, (PreparedSource, ModelPreparedSourceV3, ModelPartialPreparedSourceV4)):
        return unavailable
    try:
        if isinstance(source, PreparedSourceV2):
            source = PreparedSourceV2.model_validate({
                **source.model_dump(mode="python"),
                "detected_proofs": tuple(proof.model_dump(mode="python") for proof in source.detected_proofs),
            })
        else:
            source = type(source).model_validate(source.model_dump(mode="python"))
        bundle = RawAnalysisBundleV1.model_validate(bundle.model_dump(mode="python"))
        selection = MentionAnalyzerSelection.model_validate(selection.model_dump(mode="python"))
    except (AttributeError, TypeError, ValueError):
        return unavailable
    if ((source.source_id, source.source_digest, source.preparation_fingerprint)
            != (selection.source_id, selection.source_digest, selection.preparation_fingerprint)
            or (bundle.selection_digest, bundle.source_id, bundle.source_digest, bundle.preparation_fingerprint,
                bundle.segment_id) != (selection.capability_digest, selection.source_id, selection.source_digest,
                                       selection.preparation_fingerprint, selection.segment_id)):
        return unavailable
    segments = tuple(item for item in source.segments if item.segment_id == selection.segment_id)
    if len(segments) != 1:
        return unavailable
    segment, = segments
    detected = getattr(source, "detected_proofs", ())
    if detected:
        matches = tuple(item for item in detected if item.route.segment_id == segment.segment_id)
        if len(matches) != 1 or matches[0].route.route_digest != selection.language_route_digest:
            return unavailable
    elif segment.language_route.route_digest != selection.language_route_digest:
        return unavailable
    projection = source.semantic_text_projection
    parents = tuple(item for item in projection.segments if item.segment_id == segment.parent_projection_segment_id)
    if len(parents) != 1:
        return unavailable
    parent, = parents
    text = source.semantic_text
    analyses = (bundle.stanza.analysis, bundle.spacy.analysis)
    expected = ((selection.stanza_manifest_digest, selection.stanza_fingerprint),
                (selection.spacy_manifest_digest, selection.spacy_fingerprint))
    selected = []
    for analysis, identity in zip(analyses, expected, strict=True):
        if (analysis.status != "complete"
                or (analysis.analyzer_manifest_digest, analysis.analyzer_fingerprint) != identity
                or analysis.segment_language_route_digest != selection.language_route_digest):
            return unavailable
        spans = {}
        for mention in analysis.mentions:
            if mention.kind != "named_entity":
                continue
            reference = mention.source_span
            span = reference.projection_span
            key = (span.start, span.end)
            if (not segment.owned_projection_span.start <= span.start < span.end <= segment.owned_projection_span.end
                    or span.end > len(text) or reference.source_id != selection.source_id
                    or reference.projection_digest != projection.projection_digest
                    or reference.projection_segment_id != parent.segment_id
                    or reference.retained_text_artifact != projection.retained_text_artifact
                    or reference.text_mapping_proof != parent.text_mapping_proof
                    or span.artifact != projection.projection_text_artifact
                    or sha256(text[span.start:span.end].encode("utf-8")).hexdigest() != span.substring_digest
                    or key in spans):
                return unavailable
            spans[key] = mention
        selected.append(spans)
    first, second = selected
    if any(first[key].source_span != second[key].source_span for key in first.keys() & second.keys()):
        return unavailable
    observations = tuple(SourceMentionObservation.create(
        selection_digest=selection.selection_digest, raw_bundle_digest=bundle.bundle_digest,
        source_id=selection.source_id, source_digest=selection.source_digest,
        preparation_fingerprint=selection.preparation_fingerprint, segment_id=selection.segment_id,
        source_span=first[(start, end)].source_span, start=start, end=end, quote=text[start:end],
        stanza_mention_digest=first[(start, end)].mention_digest,
        spacy_mention_digest=second[(start, end)].mention_digest,
        proposed_types=tuple(sorted({label for label in (first[(start, end)].entity_label,
                                                         second[(start, end)].entity_label) if label})),
    ) for start, end in sorted(first.keys() & second.keys()))
    return SourceMentionObservationResult("complete", observations)

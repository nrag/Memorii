"""Capture raw parser evidence beside, never inside, historical lane results."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import Field, model_validator

from memorii.core.semantic_ingestion.contracts import LinguisticAnalysis, SourceSpanReference, _ContentAddressedContract
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_literal_clause_analysis import (
    LiteralStructurePolicy,
    build_source_literal_clauses,
)


@dataclass(frozen=True)
class CapturedSourceAnalysis:
    raw: RawSourceAnalysisV1
    literal_analysis: LinguisticAnalysis


def capture_source_analysis(
    *, lane: Literal["stanza", "spacy"], selection_digest: str,
    analysis: LinguisticAnalysis, context: SourceSpanReference, source_text: str,
    policy: LiteralStructurePolicy,
) -> CapturedSourceAnalysis:
    """Capture original parser output and derive the unchanged literal result."""
    raw = RawSourceAnalysisV1.create(lane=lane, selection_digest=selection_digest, analysis=analysis)
    literal = build_source_literal_clauses(analysis=analysis, context=context, source_text=source_text, policy=policy)
    return CapturedSourceAnalysis(raw=raw, literal_analysis=literal)


class RawAnalysisBundleV1(_ContentAddressedContract):
    """New independently retained member; old lane payloads remain byte-identical."""
    schema_version: Literal[1]
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_id: str = Field(min_length=1)
    stanza: RawSourceAnalysisV1
    spacy: RawSourceAnalysisV1
    bundle_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.raw-analysis-bundle.v1"
    _digest_field = "bundle_digest"

    @classmethod
    def create(cls, **values: object) -> RawAnalysisBundleV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def check_members(self) -> RawAnalysisBundleV1:
        if self.stanza.lane != "stanza" or self.spacy.lane != "spacy":
            raise ValueError("raw bundle requires the selected Stanza and spaCy lanes")
        for raw in (self.stanza, self.spacy):
            analysis = raw.analysis
            if (raw.selection_digest != self.selection_digest
                    or (analysis.source_id, analysis.source_digest, analysis.preparation_fingerprint, analysis.segment_id)
                    != (self.source_id, self.source_digest, self.preparation_fingerprint, self.segment_id)):
                raise ValueError("raw analysis does not bind its bundle")
        if (self.stanza.analysis.analyzer_fingerprint == self.spacy.analysis.analyzer_fingerprint
                or self.stanza.analysis.segment_language_route_digest != self.spacy.analysis.segment_language_route_digest):
            raise ValueError("raw bundle requires independent analyzers on one route")
        return self

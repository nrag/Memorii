"""Retained source-bound evidence for an explicit relational-noun candidate."""
from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import Field, model_validator

from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    PreparedSource,
    SourceSpanReference,
    _ContentAddressedContract,
)
from memorii.core.semantic_ingestion.relational_noun_candidates import RelationalNounCandidate

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelPartialPreparedSourceV4,
        ModelPreparedSourceV3,
    )
    from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
    from memorii.core.semantic_ingestion.relational_noun_qualification import RelationalNounSelection


class RelationalNounRecordV1(_ContentAddressedContract):
    schema_version: Literal[1]
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    raw_bundle_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    proposal_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    fact_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    predicate: str = Field(min_length=1)
    predicate_span: tuple[int, int]
    subject_span: tuple[int, int]
    object_span: tuple[int, int]
    assertion_span: tuple[int, int]
    evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.relational-noun-record.v1"
    _digest_field = "evidence_digest"

    @classmethod
    def create(cls, **values: object) -> RelationalNounRecordV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def validate_spans(self) -> RelationalNounRecordV1:
        if any(start < 0 or end <= start for start, end in
               (self.predicate_span, self.subject_span, self.object_span, self.assertion_span)):
            raise ValueError("relational noun record contains an invalid source span")
        if self.subject_span == self.object_span:
            raise ValueError("relational noun endpoints must differ")
        return self

    def candidate(self) -> RelationalNounCandidate:
        return RelationalNounCandidate(self.predicate, self.predicate_span, self.subject_span,
                                       self.object_span, self.assertion_span)

    def binds(self, *, selection_digest: str, raw_bundle_digest: str, fact: BootstrapProposalFactV3,
              proposal: BootstrapNormalizedProposalV3) -> bool:
        return (self.selection_digest == selection_digest and self.raw_bundle_digest == raw_bundle_digest
                and self.proposal_digest == proposal.proposal_digest and self.fact_digest == fact.fact_digest
                and fact in proposal.operation_members)


def qualifies_relational_noun_fact(
    *, record: RelationalNounRecordV1, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    bundle: RawAnalysisBundleV1, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    selection: RelationalNounSelection,
) -> bool:
    """Recheck an exact source fact against the selected complete raw lanes."""
    from unicodedata import normalize

    from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
    from memorii.core.semantic_ingestion.relational_noun_qualification import (
        RelationalNounSelection,
        qualifies_relational_noun_candidate,
    )
    from memorii.core.semantic_ingestion.source_literal_qualification import _contains, _source_matches

    if (not isinstance(bundle, RawAnalysisBundleV1) or not isinstance(selection, RelationalNounSelection)
            or not record.binds(selection_digest=selection.selection_digest, raw_bundle_digest=bundle.bundle_digest,
                                fact=fact, proposal=proposal)
            or (source.source_id, source.source_digest, source.preparation_fingerprint)
            != (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint)
            or fact.object.kind != "entity" or fact.polarity != "positive" or fact.commitment != "asserted"
            or fact.attributed_to_mention_digest is not None or fact.temporal_qualifiers
            or normalize("NFC", fact.predicate_id).casefold() != normalize("NFC", record.predicate).casefold()
            or not _source_matches(fact.assertion.span, source.semantic_text, fact.assertion.quote)
            or not _source_matches(fact.predicate_anchor.span, source.semantic_text, fact.predicate_anchor.quote)):
        return False
    segments = tuple(segment for segment in source.segments if segment.segment_id == proposal.segment_id)
    mentions = {m.mention_digest: m for m in proposal.mentions}
    subject, obj = mentions.get(fact.subject_mention_digest), mentions.get(fact.object.mention_digest)
    if len(segments) != 1 or subject is None or obj is None or subject.mention_digest == obj.mention_digest:
        return False
    def coords(span: SourceSpanReference) -> tuple[int, int]:
        return span.projection_span.start, span.projection_span.end
    if (coords(fact.predicate_anchor.span) != record.predicate_span
            or coords(subject.mention_span) != record.subject_span or coords(obj.mention_span) != record.object_span
            or any(not _source_matches(m.mention_span, source.semantic_text, m.mention_quote)
                   or not _contains(fact.assertion.span, m.mention_span) for m in (subject, obj))
            or not _contains(fact.assertion.span, fact.predicate_anchor.span)
            or not (record.assertion_span[0] <= fact.assertion.span.projection_span.start
                    < fact.assertion.span.projection_span.end <= record.assertion_span[1])):
        return False
    owned = segments[0].owned_projection_span
    return qualifies_relational_noun_candidate(
        candidate=record.candidate(), text=source.semantic_text, segment_start=owned.start, segment_end=owned.end,
        raw_lanes=(bundle.stanza, bundle.spacy), selection=selection,
    )

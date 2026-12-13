"""Review the types of fixed source occurrences without changing qualifications or graph state."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    ExtractionResult,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_prompts import EntityNormalization, Normalization, _decode
from memorii.core.semantic_ingestion.context_review import _indices, _label
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_evidence import contains, literal_span
from memorii.core.semantic_ingestion.relationship_guidance import RefinementBatch, prepare_refinement
from memorii.core.semantic_ingestion.relationship_prompts import (
    TYPE_REVIEW_LIMIT,
    CitedType,
    CitedTypes,
    DescribedType,
    DescribedTypes,
)
from memorii.core.semantic_ingestion.semantic_typing import _direct


@dataclass(frozen=True)
class TypeReading:
    member: str
    mention: SourceSpan
    original: str | None
    status: Literal["changed", "unchanged", "abstained", "rejected"]
    answer: CitedType | DescribedType
    citation: SourceSpan | None
    reason: str | None = None


def _bind(text: str, entity: EntityProposal, row: CitedType | DescribedType) -> TypeReading:
    def rejected(reason: str) -> TypeReading:
        return TypeReading(entity.member_id, entity.span, entity.proposed_type, "rejected", row, None, reason)

    fields = (row.description, row.function, row.parent_type) if isinstance(row, DescribedType) else ()
    if row.label is None:
        if any(item is not None for item in (row.evidence, row.occurrence, *fields)):
            return rejected("inconsistent_abstention")
        return TypeReading(entity.member_id, entity.span, entity.proposed_type, "abstained", row, None)
    if isinstance(row, DescribedType) and not row.description:
        return rejected("missing_description")
    if any(v is not None and (not v.strip() or v.strip() != v) for v in fields):
        return rejected("invalid_description")
    try:
        _label(row.label)
        if isinstance(row, DescribedType):
            _label(row.parent_type)
    except ValueError:
        return rejected("invalid_label")
    if row.evidence is None or row.occurrence is None:
        return rejected("missing_citation")
    citation = literal_span(text, row.evidence, row.occurrence)
    if citation is None:
        return rejected("nonliteral_citation")
    if not contains(citation, entity.span):
        return rejected("wrong_occurrence")
    return TypeReading(entity.member_id, entity.span, entity.proposed_type,
                       "unchanged" if row.label == entity.proposed_type else "changed", row, citation)


@dataclass(frozen=True)
class TypeReviewBatch:
    """A common page for every arm. Edges carry original proposal wording and advisory status."""

    page: RefinementBatch
    evidence: RefinementBatch
    supported: frozenset[str]

    def observation(self, *, relationships: bool) -> dict[str, object]:
        wire = self.page.observation()
        if relationships:
            original = self.evidence.review.original
            links = self.evidence.observation()["relationships"]
            if not isinstance(links, list):
                raise ValueError("Missing relationship observations")
            for link, offset in zip(links, self.evidence.relationships, strict=True):
                member = original.relationships[offset].member_id
                link["support"] = "advisory" if member in self.supported else "unverified"
            wire["relationships"] = links
        return wire

    def bind(self, text: str, *, describe: bool) -> tuple[TypeReading, ...]:
        payload = _decode(text)
        reply = DescribedTypes.model_validate(payload) if describe else CitedTypes.model_validate(payload)
        _indices([r.index for r in reply.entities], len(self.page.entities))
        source = self.page.review
        return tuple(_bind(source.message.text, source.original.entities[self.page.entities[r.index - 1]], r)
                     for r in sorted(reply.entities, key=lambda row: row.index))


@dataclass(frozen=True)
class TypeReview:
    refinement: RefinementBatch
    pages: tuple[TypeReviewBatch, ...]

    def apply(self, answers: tuple[tuple[TypeReading, ...], ...]) -> ExtractionResult:
        if len(answers) != len(self.pages):
            raise ValueError("Incomplete review")
        edits = []
        for page, rows in zip(self.pages, answers, strict=True):
            for index, (offset, row) in enumerate(zip(page.page.entities, rows, strict=True), 1):
                entity = self.refinement.review.original.entities[offset]
                if (row.answer.index != index or row != _bind(self.refinement.review.message.text, entity, row.answer)):
                    raise ValueError("Type decision differs from its bound occurrence")
                edits.append(EntityNormalization(index=len(edits) + 1,
                                                 label=row.answer.label if row.status == "changed" else None))
        return self.refinement.normalize(Normalization(entities=edits, relationships=[])).typed


def prepare_type_review(message: SourceMessage, control: ExtractionResult, baseline: ExtractionResult, *,
                        aliases: tuple[EntityProposal, ...] = (), locked: frozenset[str] = frozenset(),
                        supported: frozenset[str] = frozenset(), recovered: bool = False) -> TypeReview:
    validate_source(message, control)
    validate_source(message, baseline)
    if (any(left.model_copy(update={"proposed_type": right.proposed_type}) != right
            for left, right in zip(control.entities, baseline.entities, strict=True))
            or any(left.model_copy(update={"predicate": right.predicate}) != right
                   for left, right in zip(control.relationships, baseline.relationships, strict=True))):
        raise ValueError("Review requires identical occurrences and relationship bindings")
    if not supported.issubset(r.member_id for r in control.relationships
                              if r.qualification == "unverified" and r.disposition == "review"):
        raise ValueError("Unknown relationship support")
    reference = prepare_refinement(message, baseline, (), aliases)
    original = prepare_refinement(message, control, (), aliases)
    direct = (_direct(control.source) and message.origin is not None
              and message.origin.source_class == message.source_class)
    offsets = tuple(i for i in reference.entities if direct and not recovered and i in original.entities
                    and baseline.entities[i].member_id not in locked)
    refinement = RefinementBatch(replace(reference.review, entities=offsets, relationships=()))
    pages = []
    for start in range(0, len(offsets), TYPE_REVIEW_LIMIT):
        indices = offsets[start:start + TYPE_REVIEW_LIMIT]
        current = RefinementBatch(replace(refinement.review, entities=indices))
        refs = tuple(control.entities[i].reference for i in indices)
        links = tuple(i for i in original.relationships
                      if control.relationships[i].subject in refs or control.relationships[i].object in refs)
        context = RefinementBatch(replace(original.review, entities=(), relationships=links))
        pages.append(TypeReviewBatch(current, context, supported))
    return TypeReview(refinement, tuple(pages))

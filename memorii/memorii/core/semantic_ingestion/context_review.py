"""Detached, source-bound projections for the contextual extraction trial."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    EntityReference,
    ExtractionResult,
    RelationshipProposal,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_prompts import Normalization, SchemaHint, Verification


class ReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    member_id: str
    verdict: str


def _bound(text: str, span: SourceSpan) -> bool:
    return span.end <= len(text) and text[span.start:span.end] == span.quote


def _occurrence(text: str, span: SourceSpan) -> int:
    return sum(1 for i in range(span.start + 1) if text.startswith(span.quote, i))


def _label(value: str | None) -> str | None:
    if value is not None and (not value.strip() or value != value.strip() or len(value) > 160
                              or any(unicodedata.category(c).startswith("C") for c in value)):
        raise ValueError("invalid review label")
    return value


def _indices(rows: list[int], count: int) -> None:
    if len(rows) != count or set(rows) != set(range(1, count + 1)):
        raise ValueError("review indices must bind every candidate exactly once")


def _eligible_entity(entity: EntityProposal, text: str) -> bool:
    return (entity.reference == EntityReference(kind="local", entity_id=f"mention:{entity.span.start}:{entity.span.end}")
            and entity.identity == "unresolved" and entity.disposition == "unresolved" and entity.literal is None
            and entity.issuer_namespace is None and not entity.identity_evidence and _bound(text, entity.span))


def _operands(row: RelationshipProposal, entities: tuple[EntityProposal, ...], text: str) -> tuple[EntityProposal, EntityProposal] | None:
    if (row.qualification != "unverified" or row.disposition != "review" or row.assessment.projected_status == "disputed"
            or row.subject.kind != "local" or not isinstance(row.object, EntityReference) or row.object.kind != "local"
            or row.subject == row.object or row.conversation_proof is not None or row.versioned_slot_proof is not None
            or row.source_evidence_id is not None or row.inference is not None or row.compared
            or row.correction_target is not None or row.attachment_target is not None or not _bound(text, row.span)
            or len(row.evidence) != 1 or row.evidence[0].span != row.span):
        return None
    subject = [e for e in entities if e.reference == row.subject and _eligible_entity(e, text)]
    target = [e for e in entities if e.reference == row.object and _eligible_entity(e, text)]
    if len(subject) != 1 or len(target) != 1:
        return None
    spans = [subject[0].span, target[0].span, *row.qualifiers]
    if row.attribution_span is not None:
        spans.append(row.attribution_span)
    if (row.attributed_to is None) != (row.attribution_span is None):
        return None
    if row.attributed_to is not None and not any(
        e.reference == row.attributed_to and e.span == row.attribution_span and _eligible_entity(e, text)
        for e in entities
    ):
        return None
    if any(not _bound(text, span) or span.start < row.span.start or span.end > row.span.end for span in spans):
        return None
    return subject[0], target[0]


def _row(index: int, row: RelationshipProposal, operands: tuple[EntityProposal, EntityProposal],
         text: str) -> dict[str, object]:
    return {"index": index, "subject": operands[0].span.quote, "object": operands[1].span.quote,
            "subject_occurrence": _occurrence(text, operands[0].span),
            "object_occurrence": _occurrence(text, operands[1].span),
            "predicate": row.predicate, "polarity": row.polarity, "modality": row.modality, "basis": row.basis,
            "attribution": row.attribution_span.quote if row.attribution_span else None,
            "interval": row.interval.model_dump(mode="json"), "evidence": row.span.quote}


@dataclass(frozen=True)
class VerifiedReview:
    supported: ExtractionResult
    decisions: tuple[ReviewDecision, ...]


@dataclass(frozen=True)
class ReviewBatch:
    message: SourceMessage
    original: ExtractionResult
    hints: tuple[SchemaHint, ...]
    entities: tuple[int, ...]
    relationships: tuple[int, ...]

    @property
    def empty(self) -> bool:
        return not self.entities and not self.relationships

    def observation(self) -> dict[str, object]:
        entity_rows = []
        for index, offset in enumerate(self.entities, 1):
            entity = self.original.entities[offset]
            occurrence = _occurrence(self.message.text, entity.span)
            entity_rows.append({"index": index, "quote": entity.span.quote, "occurrence": occurrence,
                                "type_label": entity.proposed_type})
        return {"source_text": self.message.text, "entities": entity_rows,
                "relationships": self.unchanged().observation()["relationships"],
                "context": [hint.model_dump(mode="json") for hint in self.hints]}

    def unchanged(self) -> NormalizedReview:
        return NormalizedReview(self, self.original.model_copy(deep=True), self.original.model_copy(deep=True))

    def normalize(self, answer: Normalization) -> NormalizedReview:
        _indices([item.index for item in answer.entities], len(self.entities))
        _indices([item.index for item in answer.relationships], len(self.relationships))
        entities = list(self.original.entities)
        for decision in answer.entities:
            label = _label(decision.label)
            offset = self.entities[decision.index - 1]
            if label is not None:
                entities[offset] = entities[offset].model_copy(update={"proposed_type": label})
        typed = self.original.model_copy(deep=True, update={"entities": tuple(entities)})
        relationships = list(typed.relationships)
        for decision in answer.relationships:
            label = _label(decision.label)
            if decision.reverse and label is None:
                raise ValueError("reversal requires a predicate label")
            offset = self.relationships[decision.index - 1]
            row = relationships[offset]
            if label is not None:
                update: dict[str, object] = {"predicate": label}
                if decision.reverse:
                    update.update(subject=row.object, object=row.subject)
                relationships[offset] = row.model_copy(update=update)
        normalized = typed.model_copy(deep=True, update={"relationships": tuple(relationships)})
        return NormalizedReview(self, typed, normalized)


@dataclass(frozen=True)
class NormalizedReview:
    batch: ReviewBatch
    typed: ExtractionResult
    normalized: ExtractionResult

    def observation(self) -> dict[str, object]:
        rows: list[dict[str, object]] = []
        for index, offset in enumerate(self.batch.relationships, 1):
            row = self.normalized.relationships[offset]
            operands = _operands(row, self.normalized.entities, self.batch.message.text)
            if operands is None:
                raise ValueError("normalized relationship lost its binding")
            rows.append(_row(index, row, operands, self.batch.message.text))
        return {"source_text": self.batch.message.text, "relationships": rows}

    def verify(self, answer: Verification) -> VerifiedReview:
        validate_decisions(answer, tuple(self.normalized.relationships[i].span.quote for i in self.batch.relationships))
        keep: set[int] = set()
        decisions = []
        for item in answer.decisions:
            offset = self.batch.relationships[item.index - 1]
            row = self.normalized.relationships[offset]
            if item.verdict == "supported":
                keep.add(offset)
            decisions.append(ReviewDecision(member_id=row.member_id, verdict=item.verdict))
        eligible = set(self.batch.relationships)
        relationships = tuple(row for offset, row in enumerate(self.normalized.relationships)
                              if offset in keep or (offset not in eligible and not (
                                  row.qualification == "unverified" and isinstance(row.object, EntityReference))))
        return VerifiedReview(self.normalized.model_copy(deep=True, update={"relationships": relationships}), tuple(decisions))


def validate_decisions(answer: Verification, quotes: tuple[str, ...]) -> None:
    """Apply the same evidence and polarity checks to real candidates and verifier controls."""
    _indices([item.index for item in answer.decisions], len(quotes))
    for item in answer.decisions:
        quote = quotes[item.index - 1]
        checks = (item.grounding, item.direction, item.meaning, item.force, item.attribution, item.identity, item.temporal)
        if item.evidence is not None and item.evidence != quote:
            raise ValueError("verification evidence does not match bound claim")
        if item.verdict == "supported" and (not all(checks) or item.conflict or item.evidence != quote):
            raise ValueError("inconsistent support decision")


def prepare_review(message: SourceMessage, original: ExtractionResult, hints: tuple[SchemaHint, ...]) -> ReviewBatch:
    if original.source != SourceReference.from_message(message):
        raise ValueError("review source mismatch")
    if len(hints) > 24:
        raise ValueError("too many context hints")
    if (len({e.member_id for e in original.entities}) != len(original.entities)
            or len({r.member_id for r in original.relationships}) != len(original.relationships)):
        raise ValueError("duplicate member IDs")
    entities = tuple(i for i, entity in enumerate(original.entities) if _eligible_entity(entity, message.text))[:64]
    relationships = tuple(i for i, row in enumerate(original.relationships)
                          if _operands(row, original.entities, message.text) is not None
                          and all((e.scope, e.source_id, e.revision, e.digest) ==
                                  (message.scope, message.source_id, message.revision, message.digest)
                                  for e in row.evidence))[:64]
    return ReviewBatch(message, original, hints, entities, relationships)

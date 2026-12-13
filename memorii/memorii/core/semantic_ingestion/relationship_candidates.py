"""Source-bound, detached candidate views for the relationship discovery trial."""
from __future__ import annotations

import re
from dataclasses import dataclass

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    BeliefAssessment,
    EffectiveInterval,
    EntityProposal,
    EntityReference,
    ExtractionResult,
    PriorAssessment,
    RelationshipProposal,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.belief_entity_reader import source_evidence
from memorii.core.semantic_ingestion.context_prompts import SchemaHint, Verification
from memorii.core.semantic_ingestion.context_review import _eligible_entity, _label, _row, validate_decisions
from memorii.core.semantic_ingestion.relationship_evidence import (
    BindingTrace,
    LinkEvidence,
    LinkReceipt,
    Reason,
    bounds,
    check_evidence,
    literal_span,
)
from memorii.core.semantic_ingestion.relationship_occurrences import read_only_slots
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueReply,
    Link,
    LinkReply,
)
from memorii.core.semantic_ingestion.statement_extraction import MentionSuggestion, _check_catalogue


def _ordinal(text: str, span: SourceSpan) -> int | None:
    return next((i for i, m in enumerate(re.finditer(re.escape(span.quote), text), 1)
                 if m.start() == span.start and m.end() == span.end), None)


def _context(hints: tuple[SchemaHint, ...]) -> list[dict[str, object]]:
    return [h.model_dump(mode="json") for h in hints]


def _protected(raw: ExtractionResult) -> set[EntityReference]:
    protected: set[EntityReference] = set()
    for row in raw.relationships:
        if row.conversation_proof is not None or row.versioned_slot_proof is not None or row.source_evidence_id is not None:
            protected.add(row.subject)
            if isinstance(row.object, EntityReference):
                protected.add(row.object)
            if row.attributed_to is not None:
                protected.add(row.attributed_to)
    return protected


def _eligible(raw: ExtractionResult, text: str) -> dict[tuple[int, int], int]:
    protected = _protected(raw)
    eligible: dict[tuple[int, int], int] = {}
    for i, entity in enumerate(raw.entities):
        key = (entity.span.start, entity.span.end)
        same_span = [e for e in raw.entities if (e.span.start, e.span.end) == key]
        same_ref = [e for e in raw.entities if e.reference == entity.reference]
        if (len(same_span) == len(same_ref) == 1 and entity.reference not in protected
                and _eligible_entity(entity, text) and _ordinal(text, entity.span) is not None
                and len(entity.span.quote) <= 1024):
            eligible[key] = i
    return eligible


def _new_id(prefix: str, used: set[str]) -> str:
    index = 1
    while f"{prefix}:{index}" in used:
        index += 1
    result = f"{prefix}:{index}"
    used.add(result)
    return result


@dataclass(frozen=True)
class CatalogueRequest:
    message: SourceMessage
    raw: ExtractionResult
    suggestions: tuple[MentionSuggestion, ...]
    hints: tuple[SchemaHint, ...]
    offsets: tuple[int, ...]
    rejections: tuple[str, ...] = ()

    def observation(self) -> dict[str, object]:
        return {"source_text": self.message.text,
                "mentions": [{"quote": self.raw.entities[i].span.quote,
                              "occurrence": _ordinal(self.message.text, self.raw.entities[i].span),
                              "label": self.raw.entities[i].proposed_type} for i in self.offsets],
                "suggestions": [{"quote": s.quote, "occurrence": s.occurrence} for s in self.suggestions],
                "context": _context(self.hints)}

    def bind(self, answer: CatalogueReply) -> Catalogue:
        text = self.message.text
        eligible = _eligible(self.raw, text)
        occupied = {(e.span.start, e.span.end) for e in self.raw.entities}
        occupied_refs = {e.reference.entity_id for e in self.raw.entities
                         if e.reference is not None and e.reference.kind == "local"}
        entities = list(self.raw.entities)
        additions: list[EntityProposal] = []
        rejected: list[str] = []
        seen: set[tuple[int, int]] = set()
        used = {e.member_id for e in entities} | {r.member_id for r in self.raw.relationships}
        for item in answer.mentions:
            span = literal_span(text, item.quote, item.occurrence)
            if span is None:
                rejected.append("invalid_span")
                continue
            key = (span.start, span.end)
            if key in seen:
                rejected.append("duplicate_mention")
                continue
            seen.add(key)
            try:
                label = _label(item.label)
            except ValueError:
                rejected.append("invalid_label")
                continue
            if key in eligible:
                offset = eligible[key]
                if offset not in self.offsets:
                    rejected.append("mention_limit")
                    continue
                entity = entities[offset]
                if label is not None:
                    entity = entity.model_copy(update={"proposed_type": label})
                    entities[offset] = entity
            elif key in occupied or f"mention:{span.start}:{span.end}" in occupied_refs:
                rejected.append("protected_or_ambiguous_mention")
                continue
            else:
                if len(self.offsets) + len(additions) >= 64:
                    rejected.append("mention_limit")
                    continue
                member = _new_id("catalogue-mention", used)
                insufficient = PriorAssessment(status="insufficient")
                entity = EntityProposal(member_id=member, span=span, proposed_type=label,
                    reference=EntityReference(kind="local", entity_id=f"mention:{span.start}:{span.end}"),
                    identity="unresolved", existence=insufficient, type_assessment=insufficient,
                    evidence=(source_evidence(self.message, member, span),), disposition="unresolved")
                additions.append(entity)
        typed = self.raw.model_copy(deep=True, update={"entities": tuple(entities)})
        expanded = typed.model_copy(deep=True, update={"entities": (*typed.entities, *additions)})
        editable = tuple(entities[i] for i in self.offsets) + tuple(additions)
        aliases, overflow = read_only_slots(self.message, expanded, editable)
        if overflow:
            rejected.append("read_only_limit")
        return Catalogue(self.message, typed, expanded, self.hints, editable + aliases,
                         aliases, overflow, tuple(rejected))


@dataclass(frozen=True)
class Catalogue:
    message: SourceMessage
    typed: ExtractionResult
    expanded: ExtractionResult
    hints: tuple[SchemaHint, ...]
    slots: tuple[EntityProposal, ...]
    aliases: tuple[EntityProposal, ...]
    overflow: int
    rejections: tuple[str, ...]

    def observation(self) -> dict[str, object]:
        return {"source_text": self.message.text,
                "mentions": [{"index": i, "quote": e.span.quote, "occurrence": _ordinal(self.message.text, e.span),
                              "label": e.proposed_type} for i, e in enumerate(self.slots, 1)],
                "context": _context(self.hints)}

    def trace(self, rows: tuple[LinkReceipt, ...] | None = None) -> BindingTrace:
        start = len(self.slots) - len(self.aliases) + 1
        return BindingTrace(tuple(bounds(s.span) for s in self.slots),
                            tuple(range(start, len(self.slots) + 1)), self.overflow, rows)

    def project(self, links: tuple[RelationshipProposal, ...]) -> ExtractionResult:
        used = tuple(ref for row in links for ref in (row.subject, row.object, row.attributed_to))
        aliases = tuple(e for e in self.aliases if e.reference in used)
        return self.expanded.model_copy(deep=True, update={
            "entities": (*self.expanded.entities, *aliases),
            "relationships": (*self.expanded.relationships, *links),
        })

    def bind(self, answer: LinkReply) -> Discovery:
        links: list[RelationshipProposal] = []
        receipts: list[LinkReceipt] = []
        used = {e.member_id for e in (*self.expanded.entities, *self.aliases)}
        used.update(r.member_id for r in self.expanded.relationships)
        keys = {_link_key(row) for row in self.expanded.relationships}
        for ordinal, item in enumerate(answer.relationships, 1):
            issues: list[Reason] = []
            evidence = check_evidence(item, self.slots, self.message.text, issues)
            try:
                _label(item.predicate)
            except ValueError:
                issues.append("invalid_label")
            key = _selection_key(item, evidence)
            if key is not None and key in keys:
                issues.append("duplicate_link")
            if not issues:
                if key is None:
                    raise ValueError("Missing link binding")
                member = _new_id("catalogue-link", used)
                links.append(_proposal(self.message, member, item, evidence))
                keys.add(key)
            receipts.append(evidence.receipt(item, ordinal, issues, None if issues else len(links)))
        return Discovery(self, self.project(tuple(links)), tuple(links), tuple(receipts))


def _proposal(message: SourceMessage, member: str, item: Link, bound: LinkEvidence) -> RelationshipProposal:
    subject, target, speaker = bound.subject, bound.target, bound.speaker
    if not (subject and target and subject.reference and target.reference and bound.claim):
        raise ValueError("Unresolved link operands or claim")
    basis = "attributed" if speaker else "direct"
    evidence = source_evidence(message, member, bound.claim).model_copy(update={"basis": basis, "stance": "contextual"})
    return RelationshipProposal(
        member_id=member, span=bound.claim, subject=subject.reference,
        predicate=item.predicate, object=target.reference, qualifiers=(), interval=EffectiveInterval.unknown(),
        polarity=item.polarity, modality=item.modality, basis=basis, qualification="unverified",
        evidence=(evidence,), assessment=BeliefAssessment(projected_status="insufficient",
        reason="local_discovery_unverified"), disposition="review",
        attributed_to=speaker.reference if speaker else None,
        attribution_span=speaker.span if speaker else None,
    )


def _selection_key(item: Link, evidence: LinkEvidence) -> tuple[object, ...] | None:
    speaker = evidence.speaker
    span = evidence.claim
    if (not evidence.subject or not evidence.target or not span
            or (item.attribution is not None and not speaker)):
        return None
    return (evidence.subject.reference, evidence.target.reference, item.predicate, span.start, span.end,
            item.polarity, item.modality, speaker.reference if speaker else None, speaker.span if speaker else None)


def _link_key(row: RelationshipProposal) -> tuple[object, ...]:
    return (row.subject, row.object, row.predicate, row.span.start, row.span.end, row.polarity, row.modality,
            row.attributed_to, row.attribution_span)


@dataclass(frozen=True)
class Discovery:
    catalogue: Catalogue
    combined: ExtractionResult
    new_links: tuple[RelationshipProposal, ...]
    receipts: tuple[LinkReceipt, ...]

    @property
    def rejections(self) -> tuple[str, ...]:
        return tuple(row.reasons[0] for row in self.receipts if row.reasons)

    def observation(self) -> dict[str, object]:
        rows = []
        text = self.catalogue.message.text
        # Rebind against the exact detached catalogue, never against a canonical identity.
        accepted = (r for r in self.receipts if r.review_index is not None)
        for index, (row, receipt) in enumerate(zip(self.new_links, accepted, strict=True), 1):
            item = Link(
                subject=receipt.subject, object=receipt.object, attribution=receipt.attribution,
                predicate=row.predicate, modality=row.modality, polarity=row.polarity,
                evidence=row.span.quote, occurrence=receipt.occurrence,
            )
            issues: list[Reason] = []
            bound = check_evidence(item, self.catalogue.slots, text, issues)
            if (issues or receipt.review_index != index or not bound.subject or not bound.target or not bound.claim
                    or receipt.claim != bounds(bound.claim)
                    or row != _proposal(self.catalogue.message, row.member_id, item, bound)):
                raise ValueError("discovery relationship lost its binding")
            wire = _row(index, row, (bound.subject, bound.target), text)
            wire.update(subject_occurrence=_ordinal(text, bound.subject.span),
                        object_occurrence=_ordinal(text, bound.target.span))
            rows.append(wire)
        return {"source_text": text, "relationships": rows}

    def screen(self, answer: Verification) -> ExtractionResult:
        validate_decisions(answer, tuple(row.span.quote for row in self.new_links))
        supported = {item.index for item in answer.decisions if item.verdict == "supported"}
        return self.catalogue.project(tuple(row for i, row in enumerate(self.new_links, 1) if i in supported))


def prepare_catalogue(message: SourceMessage, raw: ExtractionResult, suggestions: tuple[MentionSuggestion, ...],
                      hints: tuple[SchemaHint, ...]) -> CatalogueRequest:
    if raw.source != SourceReference.from_message(message):
        raise ValueError("catalogue source mismatch")
    _check_catalogue(suggestions, message.text)
    if len(hints) > 24 or any(not isinstance(hint, SchemaHint) for hint in hints):
        raise ValueError("invalid context hints")
    if (len({e.member_id for e in raw.entities}) != len(raw.entities)
            or len({r.member_id for r in raw.relationships}) != len(raw.relationships)):
        raise ValueError("duplicate member IDs")
    offsets = tuple(_eligible(raw, message.text).values())
    rejections = ("mention_limit",) if len(offsets) > 64 else ()
    return CatalogueRequest(message, raw, suggestions, hints, offsets[:64], rejections)

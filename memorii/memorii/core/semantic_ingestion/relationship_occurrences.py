"""Detached, source-local read-only mentions for relationship discovery."""

from __future__ import annotations

import re

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    EntityReference,
    ExtractionResult,
    PriorAssessment,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.belief_entity_reader import source_evidence


def _representable(text: str, span: SourceSpan) -> bool:
    if not span.quote.strip() or len(span.quote) > 1024 or text[span.start:span.end] != span.quote:
        return False
    return any(match.start() == span.start and match.end() == span.end
               for match in re.finditer(re.escape(span.quote), text))


def read_only_slots(
    message: SourceMessage, expanded: ExtractionResult, editable: tuple[EntityProposal, ...],
    *, suggestions: tuple[SourceSpan, ...] | None = None,
) -> tuple[tuple[EntityProposal, ...], int]:
    """Return extra source occurrences and the count omitted by the 64-slot cap.

    Each alias is independently constructed and never copies an entity's identity,
    type, evidence, or reference. Existing proposals and relationships stay intact.
    For a second pass over suggestions, reserve all existing slots and originals.
    """
    if expanded.source != SourceReference.from_message(message):
        raise ValueError("occurrence source mismatch")

    members = {entity.member_id for entity in (*expanded.entities, *editable)}
    members.update(row.member_id for row in expanded.relationships)
    members.update(item.member_id for item in expanded.unresolved if item.member_id is not None)
    refs: set[EntityReference] = set()
    refs.update(entity.reference for entity in (*expanded.entities, *editable) if entity.reference is not None)
    for row in expanded.relationships:
        refs.add(row.subject)
        if isinstance(row.object, EntityReference):
            refs.add(row.object)
        if row.attributed_to is not None:
            refs.add(row.attributed_to)
    for evidence in expanded.source_evidence:
        refs.update(role.reference for role in evidence.roles if role.reference is not None)
    for unresolved in expanded.unresolved:
        refs.update(unresolved.candidates)

    occupied = {(entity.span.start, entity.span.end) for entity in editable}
    if suggestions is None:
        candidates = tuple(entity.span for entity in expanded.entities
                           if entity.reference is not None and entity.reference.entity_id.strip()
                           and entity.literal is None)
    else:
        occupied.update((entity.span.start, entity.span.end) for entity in expanded.entities)
        candidates = suggestions
    spans = {(span.start, span.end): span for span in candidates
             if (span.start, span.end) not in occupied and _representable(message.text, span)}

    additions: list[EntityProposal] = []
    capacity = max(0, 64 - len(editable))
    ordered = sorted(spans.items())
    insufficient = PriorAssessment(status="insufficient")
    for (start, end), span in ordered[:capacity]:
        index = 1
        while True:
            member = f"occurrence-member:{index}"
            reference = EntityReference(kind="local", entity_id=f"occurrence:{start}:{end}:{index}")
            if member not in members and reference not in refs:
                break
            index += 1
        members.add(member)
        refs.add(reference)
        additions.append(EntityProposal(
            member_id=member, span=span, proposed_type=None, reference=reference, identity="unresolved",
            existence=insufficient, type_assessment=insufficient,
            evidence=(source_evidence(message, member, span),), disposition="unresolved",
        ))
    return tuple(additions), max(0, len(ordered) - capacity)

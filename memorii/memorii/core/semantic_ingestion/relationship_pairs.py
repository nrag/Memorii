"""Deterministic source-local candidates for directed relationship review."""
from __future__ import annotations

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    ExtractionResult,
    SourceMessage,
    SourceReference,
)
from memorii.core.semantic_ingestion.relationship_prompts import PAIR_LIMIT


def _index(
    message: SourceMessage, screened: ExtractionResult, slots: tuple[tuple[int, int], ...],
) -> tuple[dict[int, tuple[int, int]], set[tuple[int, int]]]:
    if screened.source != SourceReference.from_message(message):
        raise ValueError("pair source mismatch")
    if len(slots) > 64:
        raise ValueError("pair slot limit exceeded")
    counts = {slot: slots.count(slot) for slot in slots}
    valid = {i: span for i, span in enumerate(slots, 1)
             if counts[span] == 1 and 0 <= span[0] < span[1] <= len(message.text)
             and message.text[span[0]:span[1]].strip()}
    entities = {}
    for entity in screened.entities:
        if entity.reference is not None and entity.reference.kind == "local":
            entities.setdefault(entity.reference, []).append((entity.span.start, entity.span.end))
    numbers = {span: i for i, span in valid.items()}
    covered: set[tuple[int, int]] = set()
    for row in screened.relationships:
        if not isinstance(row.object, EntityReference):
            continue
        left, right = entities.get(row.subject, []), entities.get(row.object, [])
        if len(set(left)) != 1 or len(set(right)) != 1:
            continue
        a, b = left[0], right[0]
        if (a in numbers and b in numbers and row.span.start <= min(a[0], b[0])
                and max(a[1], b[1]) <= row.span.end):
            covered.add((numbers[a], numbers[b]))
    return valid, covered


def eligible_subset(
    message: SourceMessage, screened: ExtractionResult, slots: tuple[tuple[int, int], ...],
    candidates: tuple[tuple[int, int], ...],
) -> frozenset[tuple[int, int]]:
    """Apply the same direction exclusions without materializing the Cartesian product."""
    valid, covered = _index(message, screened, slots)
    return frozenset((i, j) for a, b in candidates for i, j in ((a, b), (b, a))
                     if i in valid and j in valid and i != j and (i, j) not in covered)


def uncovered_directions(
    message: SourceMessage, screened: ExtractionResult, slots: tuple[tuple[int, int], ...],
) -> tuple[tuple[int, int], ...]:
    """Return eligible directed pairs, excluding existing covered directions."""
    valid, covered = _index(message, screened, slots)
    return tuple((i, j) for i in valid for j in valid if i != j and (i, j) not in covered)


def missing_pairs(
    message: SourceMessage, screened: ExtractionResult, slots: tuple[tuple[int, int], ...],
) -> tuple[tuple[int, int], ...]:
    """Rank unordered shortlists while retaining either uncovered orientation."""
    directions = set(uncovered_directions(message, screened, slots))
    pairs = {(min(i, j), max(i, j)) for i, j in directions}
    role_groups = [{(role.span.start, role.span.end) for role in evidence.roles}
                   for evidence in screened.source_evidence]
    role_groups.extend({(role.span.start, role.span.end) for role in evidence.business_statement.roles}
                       for evidence in screened.source_evidence if evidence.business_statement is not None)
    def rank(pair: tuple[int, int]) -> tuple[int, int, int, int, int, int]:
        i, j = pair
        a, b = slots[i - 1], slots[j - 1]
        joint_roles = any(a in group and b in group for group in role_groups)
        shared_claim = any(row.span.start <= min(a[0], b[0]) and max(a[1], b[1]) <= row.span.end
                           for row in screened.relationships)
        unconnected = (i, j) in directions and (j, i) in directions
        return (-int(joint_roles), -int(unconnected), -int(shared_claim), abs(a[0] - b[0]), i, j)
    return tuple(sorted(pairs, key=rank)[:PAIR_LIMIT])

"""Read-only experiments over screened extraction results. No grant or graph mutation."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    EntityReference,
    EvidenceReference,
    ExtractionResult,
    IdentityCoverage,
    PriorProposition,
    SourceMessage,
    SourceReference,
)
from memorii.core.semantic_ingestion.context_prompts import (
    EntityNormalization,
    Normalization,
    RelationshipNormalization,
)
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_guidance import prepare_refinement
from memorii.core.semantic_ingestion.relationship_pairs import missing_pairs, uncovered_directions
from memorii.core.semantic_ingestion.relationship_prompts import PAIR_LIMIT

Pair = tuple[int, int]
PAGE_BUDGETS = (1, 2, 4, 8)


@dataclass(frozen=True)
class ReviewOrder:
    directions: frozenset[Pair]
    ranked: tuple[Pair, ...]
    distance: tuple[Pair, ...]
    possible: int

    def pages(self, budget: int) -> int:
        return min(budget, ceil(self.possible / PAIR_LIMIT))


def review_order(message: SourceMessage, control: ExtractionResult, slots: tuple[Pair, ...]) -> ReviewOrder:
    """Reserve the original request, then simulate disjoint pages without dispatch."""
    first = missing_pairs(message, control, slots)
    directions = frozenset(uncovered_directions(message, control, slots))
    remaining = {(min(i, j), max(i, j)) for i, j in directions} - set(first)
    joint: set[Pair] = set()
    for item in control.source_evidence:
        roles = item.business_statement.roles if item.business_statement else item.roles
        overlaps = [
            {i for i, (start, end) in enumerate(slots, 1) if start < r.span.end and r.span.start < end}
            for r in roles
        ]
        for n, left in enumerate(overlaps):
            for right in overlaps[n + 1:]:
                joint.update((min(a, b), max(a, b)) for a in left for b in right if a != b)

    def distance(pair: Pair) -> tuple[int, int, int]:
        i, j = pair
        a, b = slots[i - 1], slots[j - 1]
        return max(0, max(a[0], b[0]) - min(a[1], b[1])), i, j

    def rank(pair: Pair) -> tuple[bool, bool, int, int, int]:
        a, b = (slots[i - 1] for i in pair)
        shared = any(row.span.start <= min(a[0], b[0]) and max(a[1], b[1]) <= row.span.end
                     for row in control.relationships)
        return pair not in joint, not shared, *distance(pair)

    limit = PAIR_LIMIT * max(PAGE_BUDGETS) - len(first)
    return ReviewOrder(directions, first + tuple(sorted(remaining, key=rank)[:limit]),
                       first + tuple(sorted(remaining, key=distance)[:limit]), len(first) + len(remaining))


@dataclass(frozen=True)
class InventoryEntry:
    name: str
    label: str | None
    evidence: EvidenceReference


@dataclass(frozen=True)
class ParticipantSnapshot:
    """Only the recorded, original (pre-experiment) history at one delivery."""

    result: ExtractionResult
    inventory: tuple[InventoryEntry, ...]
    reads: tuple[IdentityCoverage, ...]
    admitted: tuple[tuple[str, PriorProposition], ...]


@dataclass(frozen=True)
class TypeSuggestion:
    member: str
    reason: str
    label: str | None = None
    witnesses: tuple[str, ...] = ()


def _origin(source: SourceReference, target: SourceMessage) -> str | None:
    origin = source.origin
    if (not origin or not target.origin or origin.occurrence_id != source.source_id
            or origin.origin_id == target.origin.origin_id or origin.actor_id != source.actor_id
            or not source.actor_id or not source.language or source.language != target.language
            or source.observed_at >= target.observed_at or source.scope != target.scope):
        return None
    return origin.origin_id


def _participant(snapshot: ParticipantSnapshot, entity: EntityProposal, entry: InventoryEntry) -> bool:
    ref = entity.reference
    if (not ref or ref.kind != "canonical" or entity.identity != "linked"
            or entity.identity_evidence != (entry.evidence,)):
        return False
    reads = [read for read in snapshot.reads if read.key.name == entry.name and read.matches]
    if len(reads) != 1:
        return False
    read = reads[0]
    if (read.status != "complete" or len(read.matches) != 1 or read.key.proposed_type != entry.label
            or read.key.issuer_namespace != entity.issuer_namespace):
        return False
    match = read.matches[0]
    if (not match.verified or match.match_kind != "identifier" or match.entity_id != ref.entity_id
            or match.scope != snapshot.result.source.scope or match.matched_identifier != entry.name
            or match.issuer_namespace != entity.issuer_namespace or match.identity_evidence != entity.identity_evidence
            or (match.existence and match.existence.status == "disputed")
            or any(item.assessment.status == "disputed" for item in match.types)):
        return False
    members = {row.member_id: row for row in snapshot.result.relationships}
    for member, effect in snapshot.admitted:
        proposal = members.get(member)
        if (proposal is None or proposal.qualification != "qualified" or proposal.disposition == "review"
                or effect.scope != match.scope or effect.status != "supported" or effect.lifecycle != "active"
                or effect.predicate != proposal.predicate):
            continue
        if (proposal.subject == ref and effect.subject_id == ref.entity_id
                or proposal.object == ref and effect.object == ref):
            return True
    return False


def _disputed(entity: EntityProposal) -> bool:
    return entity.existence.status == "disputed" or entity.type_assessment.status == "disputed"


def _suggest(target: SourceMessage, entity: EntityProposal,
             history: tuple[ParticipantSnapshot, ...]) -> TypeSuggestion:
    name, member = entity.span.quote, entity.member_id
    rows = [e for e in history[-1].inventory if e.name == name] if history else []
    if len(rows) != 1:
        return TypeSuggestion(member, "ambiguous_inventory" if rows else "no_prior_name")
    entry = rows[0]
    proof = entry.evidence
    if (not entry.label or not proof.span or proof.span.quote != name or proof.scope != target.scope
            or proof.stance != "supporting"):
        return TypeSuggestion(member, "no_literal_witness")

    creations = [(idx, candidate) for idx, snapshot in enumerate(history)
                 if snapshot.result.source.source_id == proof.source_id
                 for candidate in snapshot.result.entities
                 if candidate.disposition == "create" and candidate.identity == "new_referent"
                 and candidate.span == proof.span and candidate.proposed_type == entry.label
                 and proof in candidate.evidence]
    if len(creations) != 1:
        return TypeSuggestion(member, "no_unique_creation")
    start, created = creations[0]
    initial = history[start].result.source
    origin = _origin(initial, target)
    if (not origin or _disputed(created) or entry not in history[start].inventory
            or (proof.revision, proof.digest, proof.actor_id, proof.origin) !=
            (initial.revision, initial.digest, initial.actor_id, initial.origin)):
        return TypeSuggestion(member, "unusable_creation")

    ids: set[EntityReference] = set()
    witness = None
    for snapshot in history[start + 1:]:
        source = snapshot.result.source
        for linked in snapshot.result.entities:
            if linked.disposition != "link" or linked.span.quote != name:
                continue
            if (linked.issuer_namespace != created.issuer_namespace or linked.proposed_type != entry.label
                    or _disputed(linked) or linked.reference is None):
                return TypeSuggestion(member, "conflicting_participant")
            ids.add(linked.reference)
            other = _origin(source, target)
            if (other and other != origin and initial.observed_at < source.observed_at
                    and _participant(snapshot, linked, entry)):
                witness = source.source_id
    if len(ids) > 1:
        return TypeSuggestion(member, "conflicting_participant")
    if not witness:
        return TypeSuggestion(member, "no_independent_participant")
    reason = "agreement" if entity.proposed_type == entry.label else "proposed"
    return TypeSuggestion(member, reason, entry.label, (initial.source_id, witness))


def participant_types(message: SourceMessage, normalized: ExtractionResult, history: tuple[ParticipantSnapshot, ...],
                      *, aliases: tuple[EntityProposal, ...], contextual: frozenset[str],
                      recovered: bool) -> tuple[ExtractionResult, tuple[TypeSuggestion, ...]]:
    """Estimate vocabulary transfer only. Identity, evidence, assessments and votes stay untouched."""
    validate_source(message, normalized)
    if any(s.result.source.scope != message.scope or s.result.source.observed_at > message.observed_at
           or s.result.source.source_id == message.source_id for s in history):
        raise ValueError("Invalid participant prefix")
    if recovered:
        return normalized, tuple(TypeSuggestion(e.member_id, "recovery_only") for e in normalized.entities)
    batch = prepare_refinement(message, normalized, (), aliases)
    suggestions = tuple(
        _suggest(message, entity, history) if i in batch.entities and entity.member_id not in contextual
        else TypeSuggestion(entity.member_id, "protected")
        for i, entity in enumerate(normalized.entities)
    )
    answer = Normalization(
        entities=[EntityNormalization(index=n, label=suggestions[i].label)
                  for n, i in enumerate(batch.entities, 1)],
        relationships=[RelationshipNormalization(index=n, label=None, reverse=False)
                       for n in range(1, len(batch.relationships) + 1)],
    )
    return batch.normalize(answer).typed, suggestions

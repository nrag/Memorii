"""Detached type proposals from retained field contracts and analogous participants."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_business_evidence import declared_operand_type
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceEvidence,
    SourceMessage,
    SourceReference,
)
from memorii.core.semantic_ingestion.context_prompts import (
    EntityNormalization,
    Normalization,
    RelationshipNormalization,
)
from memorii.core.semantic_ingestion.grounded_candidates import CandidateLayer, _term, validate_source
from memorii.core.semantic_ingestion.relationship_guidance import prepare_refinement


@dataclass(frozen=True)
class TypeWitness:
    source_id: str
    origin_id: str
    actor_id: str
    member: str
    span: tuple[int, int]
    label: str
    basis: Literal["declaration", "analogy"]
    role: str
    predicate: str | None = None
    peer_type: str | None = None


@dataclass(frozen=True)
class TypeDecision:
    member: str
    span: tuple[int, int]
    original: str | None
    proposed: str | None
    reason: Literal["proposed", "agreement", "conflict", "insufficient"]
    witnesses: tuple[TypeWitness, ...]


@dataclass(frozen=True)
class SemanticTyping:
    declarations: ExtractionResult
    analogies: ExtractionResult
    combined: ExtractionResult
    decisions: tuple[TypeDecision, ...]


@dataclass(frozen=True)
class _Position:
    predicate: str
    side: str
    peer_type: str


def _direct(source: SourceReference) -> bool:
    origin = source.origin
    return bool(source.language and source.actor_id and origin and origin.actor_id == source.actor_id
                and origin.occurrence_id == source.source_id)


def _positions(layer: CandidateLayer) -> dict[str, list[tuple[_Position, str]]]:
    """Match ordered, supported assertions only. Never compare bare names or swap endpoints."""
    positions: dict[str, list[tuple[_Position, str]]] = defaultdict(list)
    mentions = {m.member_id: m for m in layer.mentions if m.editable}
    for claim in layer.claims:
        row = claim.proposal
        if (not claim.reviewed_support or row.qualification != "unverified" or row.disposition != "review"
                or row.basis != "direct" or row.modality != "asserted" or row.polarity != "positive"
                or row.attributed_to or row.attribution_span or row.qualifiers or row.inference or row.source_evidence_id
                or row.assessment.projected_status == "disputed" or row.assessment.prior_status == "disputed"
                or not claim.subject or not claim.target or claim.subject == claim.target):
            continue
        predicate = _term(row.predicate)
        for who, peer, side in ((claim.subject, claim.target, "subject"), (claim.target, claim.subject, "object")):
            if who not in mentions or peer not in mentions:
                continue
            peer_type = mentions[peer].label
            if peer_type and (side, predicate, row.modality, row.polarity) in mentions[who].contexts:
                positions[who].append((_Position(predicate, side, _term(peer_type)), row.member_id))
    return positions


def _examples(prior: tuple[CandidateLayer, ...], current: SourceReference) -> dict[_Position, list[tuple[str, TypeWitness]]]:
    examples: dict[_Position, list[tuple[str, TypeWitness]]] = defaultdict(list)
    for layer in prior:
        source = layer.source
        if (source.scope != current.scope or source.observed_at > current.observed_at):
            raise ValueError("Invalid typing prefix")
        if (not _direct(source) or not source.origin or not source.actor_id or not current.origin
                or source.language != current.language or source.observed_at == current.observed_at
                or source.origin.source_class != current.origin.source_class
                or source.origin.origin_id == current.origin.origin_id or source.source_id == current.source_id):
            continue
        positions = _positions(layer)
        for mention in layer.mentions:
            if not mention.label:
                continue
            for position, member in positions.get(mention.member_id, ()):
                witness = TypeWitness(source.source_id, source.origin.origin_id, source.actor_id, member,
                                      (mention.span.start, mention.span.end), _term(mention.label), "analogy",
                                      position.side, position.predicate, position.peer_type)
                examples[position].append((mention.span.quote, witness))
    return examples


def _independent(rows: list[tuple[str, TypeWitness]]) -> bool:
    # Two different participants and speakers must agree within one position.
    return any(a != b and x.origin_id != y.origin_id and x.actor_id != y.actor_id and x.source_id != y.source_id
               for i, (a, x) in enumerate(rows) for b, y in rows[i + 1:])


def _unique(witnesses: list[TypeWitness]) -> str | None:
    labels = {w.label for w in witnesses}
    return next(iter(labels)) if len(labels) == 1 else None


def project_semantic_types(
    message: SourceMessage, reference: ExtractionResult, layers: tuple[CandidateLayer, ...],
    retained: tuple[SourceEvidence, ...], *, excluded: frozenset[str],
) -> SemanticTyping:
    """Use the last authorized delivery and the strictly earlier prefix. No result feeds its own history."""
    validate_source(message, reference)
    if not layers or layers[-1].source != reference.source:
        raise ValueError("Typing requires the current delivery")
    current = layers[-1]
    if ([(e.member_id, e.span) for e in reference.entities] != [(m.member_id, m.span) for m in current.mentions]
            or any(e not in current.observations or e not in reference.source_evidence for e in retained)):
        raise ValueError("Typing inputs differ from the screened delivery")
    if (not _direct(current.source) or not message.origin or not message.actor_id
            or message.origin.source_class != message.source_class):
        return SemanticTyping(reference, reference, reference, ())

    declarations: dict[tuple[int, int], list[TypeWitness]] = defaultdict(list)
    for occurrence in retained:
        statement = occurrence.business_statement
        if (not statement or occurrence.origin != message.origin or statement.polarity != "positive"
                or statement.modality == "questioned"):
            continue
        for role in statement.roles:
            label = declared_operand_type(role)
            if label is not None:
                span = role.span.start, role.span.end
                declarations[span].append(TypeWitness(message.source_id, message.origin.origin_id, message.actor_id,
                                                      occurrence.occurrence_id, span, label, "declaration", role.role))

    history = _examples(layers[:-1], current.source)
    positions = _positions(current)
    review = prepare_refinement(message, reference, (), ())
    direct: dict[int, str] = {}
    analogies: dict[int, str] = {}
    combined: dict[int, str] = {}
    decisions = []
    for i in review.entities:
        entity = reference.entities[i]
        coords = entity.span.start, entity.span.end
        mention = current.mentions[i]
        if (entity.member_id in excluded or not mention.editable
                or entity.proposed_type not in (mention.label, _term(mention.label) if mention.label else None)):
            continue
        explicit = declarations.get(coords, [])
        analogues = []
        supported = False
        for position, _ in positions.get(entity.member_id, ()):
            examples = [(quote, w) for quote, w in history.get(position, ()) if quote != entity.span.quote]
            supported |= _independent(examples)
            analogues.extend(w for _, w in examples)
        witnesses = [*explicit, *analogues]
        if not witnesses:
            continue
        if label := _unique(explicit):
            direct[i] = label
        if supported and (label := _unique(analogues)):
            analogies[i] = label
        candidate = _unique(witnesses)
        if candidate is None:
            reason = "conflict"
        elif not explicit and not supported:
            candidate = None
            reason = "insufficient"
        elif candidate == entity.proposed_type:
            reason = "agreement"
        else:
            reason = "proposed"
            combined[i] = candidate
        decisions.append(TypeDecision(entity.member_id, coords, entity.proposed_type, candidate, reason,
                                      tuple(dict.fromkeys(witnesses))))

    def apply(edits: dict[int, str]) -> ExtractionResult:
        if not edits:
            return reference
        answer = Normalization(
            entities=[EntityNormalization(index=n, label=edits.get(i)) for n, i in enumerate(review.entities, 1)],
            relationships=[RelationshipNormalization(index=n, label=None, reverse=False)
                           for n in range(1, len(review.relationships) + 1)],
        )
        return review.normalize(answer).typed

    return SemanticTyping(apply(direct), apply(analogies), apply(combined), tuple(decisions))

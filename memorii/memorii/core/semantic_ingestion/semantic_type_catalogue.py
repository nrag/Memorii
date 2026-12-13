"""Detached canonical type and subtype proposals from a scoped, earlier vocabulary."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_prompts import EntityNormalization, Normalization
from memorii.core.semantic_ingestion.grounded_candidates import GroundedCandidates, _term
from memorii.core.semantic_ingestion.relationship_prompts import DescribedType
from memorii.core.semantic_ingestion.semantic_type_review import TypeReading, TypeReview
from memorii.core.semantic_ingestion.semantic_typing import _direct


@dataclass(frozen=True)
class TypeUse:
    source: str
    origin: str
    speaker: str
    member: str
    span: SourceSpan


ChoiceReason = Literal["existing_parent", "known_parent", "known_label", "provisional", "unchanged"]


@dataclass(frozen=True)
class TypeChoice:
    member: str
    mention: SourceSpan
    original: str | None
    canonical: str | None
    subtype: str | None
    proposed_label: str
    proposed_parent: str | None
    description: str
    function: str | None
    citation: SourceSpan
    reason: ChoiceReason


@dataclass(frozen=True)
class CatalogueTrial:
    vocabulary: dict[str, tuple[TypeUse, TypeUse]]
    decisions: tuple[TypeChoice, ...]
    specific: ExtractionResult
    parent_first: ExtractionResult
    canonical: ExtractionResult


def _vocabulary(history: GroundedCandidates, message: SourceMessage) -> dict[str, tuple[TypeUse, TypeUse]]:
    # Recheck scope, time and permission on the entire prefix. No candidate reply is appended here.
    history.lookup(message)
    uses: dict[str, list[TypeUse]] = defaultdict(list)
    known: dict[str, tuple[TypeUse, TypeUse]] = {}
    for layer in history.layers():
        source = layer.source
        origin = source.origin
        if (not _direct(source) or not origin or not source.actor_id or not message.origin
                or source.observed_at >= message.observed_at or source.language != message.language
                or source.source_id == message.source_id or origin.origin_id == message.origin.origin_id):
            continue
        for mention in layer.mentions:
            if not mention.editable or not mention.label:
                continue
            # Use the original term, never a previous projected label or a predicate.
            term = _term(mention.label)
            if term in known:
                continue
            current = TypeUse(source.source_id, origin.origin_id, source.actor_id, mention.member_id, mention.span)
            prior = next((u for u in uses[term] if u.origin != current.origin and u.speaker != current.speaker
                          and u.source != current.source), None)
            if prior is not None:
                known[term] = (prior, current)
            else:
                uses[term].append(current)
    return known


def _choose(row: TypeReading, known: dict[str, tuple[TypeUse, TypeUse]]) -> TypeChoice:
    answer = row.answer
    if (not isinstance(answer, DescribedType) or not answer.description or not answer.label
            or not row.citation or row.status not in ("changed", "unchanged")):
        raise ValueError("Expected a cited, described type")
    label = _term(answer.label)
    parent = _term(answer.parent_type) if answer.parent_type else None
    if parent == label:
        parent = None
    canonical = row.original
    reason: ChoiceReason
    if row.status == "unchanged":
        reason = "unchanged"
    elif parent and parent == row.original:
        reason = "existing_parent"
    elif parent and parent in known:
        canonical, reason = parent, "known_parent"
    elif label in known:
        canonical, reason = label, "known_label"
    else:
        reason = "provisional"
    subtype = label if parent and canonical == parent else None
    return TypeChoice(row.member, row.mention, row.original, canonical, subtype, label, parent,
                      answer.description, answer.function, row.citation, reason)


def _project(review: TypeReview, edits: Mapping[str, str | None]) -> ExtractionResult:
    baseline = review.refinement.review.original
    entities = [EntityNormalization(index=n, label=edits.get(baseline.entities[i].member_id))
                for n, i in enumerate(review.refinement.entities, 1)]
    return review.refinement.normalize(Normalization(entities=entities, relationships=[])).typed


def classify_types(history: GroundedCandidates, review: TypeReview,
                   answers: tuple[tuple[TypeReading, ...], ...]) -> CatalogueTrial:
    """Compare the same bound answers as specific labels, parent-first and catalogue choices."""
    specific = review.apply(answers)
    message = review.refinement.review.message
    known = _vocabulary(history, message)
    choices = tuple(_choose(row, known) for page in answers for row in page
                    if row.status in ("changed", "unchanged"))
    parents = {c.member: c.proposed_parent or c.proposed_label for c in choices if c.reason != "unchanged"}
    types = {c.member: c.canonical for c in choices}
    return CatalogueTrial(known, choices, specific, _project(review, parents), _project(review, types))


@dataclass(frozen=True)
class ResolvedType:
    member: str
    mention: SourceSpan
    original: str | None
    canonical: str | None
    subtype: str | None
    conflict: Literal["canonical", "subtype"] | None


def resolve_types(history: GroundedCandidates, review: TypeReview,
                  alternatives: Mapping[str, tuple[tuple[TypeReading, ...], ...]]
                  ) -> tuple[dict[str, CatalogueTrial], tuple[ResolvedType, ...], ExtractionResult]:
    """Alternative readings share a source. They cannot supply independent vocabulary evidence."""
    if not alternatives:
        raise ValueError("Missing all readings for this source")
    trials = {name: classify_types(history, review, answers) for name, answers in alternatives.items()}
    by_member: dict[str, list[TypeChoice]] = defaultdict(list)
    for trial in trials.values():
        for choice in trial.decisions:
            if choice.reason != "provisional":
                by_member[choice.member].append(choice)
    resolved = []
    for member, options in by_member.items():
        first = options[0]
        classes = {c.canonical for c in options}
        subtypes = {c.subtype for c in options if c.subtype}
        conflict = "canonical" if len(classes) > 1 else "subtype" if len(subtypes) > 1 else None
        canonical = first.original if conflict == "canonical" else first.canonical
        subtype = next(iter(subtypes)) if subtypes and not conflict else None
        resolved.append(ResolvedType(member, first.mention, first.original, canonical, subtype, conflict))
    return trials, tuple(resolved), _project(review, {r.member: r.canonical for r in resolved})

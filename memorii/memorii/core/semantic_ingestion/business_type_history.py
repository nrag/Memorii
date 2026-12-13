"""Read-only development trial for learning a vocabulary and revisiting earlier mentions."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_business_evidence import declared_operand_type
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    ExtractionResult,
    SourceEvidence,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.grounded_candidates import (
    CandidateLayer,
    GroundedCandidates,
    _term,
)
from memorii.core.semantic_ingestion.relationship_candidates import _ordinal, prepare_catalogue
from memorii.core.semantic_ingestion.relationship_prompts import CatalogueMention, CatalogueReply
from memorii.core.semantic_ingestion.semantic_type_catalogue import TypeChoice, _project, resolve_types
from memorii.core.semantic_ingestion.semantic_type_review import TypeReading, TypeReview
from memorii.core.semantic_ingestion.semantic_typing import _direct, _positions


@dataclass(frozen=True)
class ClassUse:
    label: str
    source: str
    speaker: str
    origin: str
    span: SourceSpan
    basis: Literal["original", "field", "description"]
    anchor: str
    subtype: str | None = None
    citation: SourceSpan | None = None


@dataclass(frozen=True)
class TypeRevision:
    member: str
    span: SourceSpan
    original: str | None
    canonical: str
    subtype: str | None
    witnesses: tuple[ClassUse, ClassUse]
    citation: SourceSpan


@dataclass(frozen=True)
class TypeSnapshot:
    result: ExtractionResult
    revisions: tuple[TypeRevision, ...]
    vocabulary: tuple[str, ...]


@dataclass(frozen=True)
class _Record:
    message: SourceMessage
    review: TypeReview
    baseline: ExtractionResult
    pending: tuple[TypeChoice, ...]
    uses: tuple[ClassUse, ...]
    nested: tuple[ClassUse, ...]


def _uses(layer: CandidateLayer, retained: tuple[SourceEvidence, ...],
          choices: tuple[TypeChoice, ...]) -> tuple[ClassUse, ...]:
    source = layer.source
    origin = source.origin
    if not _direct(source) or not origin or not source.actor_id:
        return ()
    key, speaker, identifier = source.source_id, source.actor_id, origin.origin_id
    terms = [ClassUse(_term(m.label), key, speaker, identifier, m.span, "original", m.member_id)
             for m in layer.mentions if m.label and m.editable]
    fields: dict[tuple[int, int], str] = {}
    for row in retained:
        statement = row.business_statement
        if not statement or statement.polarity != "positive" or statement.modality != "reported":
            continue
        for role in statement.roles:
            fields[role.span.start, role.span.end] = row.occurrence_id
            label = declared_operand_type(role)
            if label:
                terms.append(ClassUse(label, key, speaker, identifier, role.span, "field", row.occurrence_id))

    # A description alone is insufficient. Require a matching business field or a participant
    # in a supported, direct assertion. These anchors do not verify the inferred class.
    positions = _positions(layer)
    for choice in choices:
        if not choice.proposed_parent:
            continue
        anchor = fields.get((choice.mention.start, choice.mention.end))
        if anchor is None and choice.member in positions:
            anchor = positions[choice.member][0][1]
        if anchor:
            terms.append(ClassUse(choice.proposed_parent, key, speaker, identifier, choice.mention,
                                  "description", anchor, choice.proposed_label, choice.citation))
    return tuple(terms)


def _pair(uses: list[ClassUse]) -> tuple[ClassUse, ClassUse] | None:
    for index, right in enumerate(uses):
        for left in uses[:index]:
            if left.source == right.source or left.origin == right.origin or left.speaker == right.speaker:
                continue
            if left.basis == right.basis == "description" and (
                    left.subtype == right.subtype or left.span.quote == right.span.quote):
                continue
            return left, right
    return None


def _recover(record: _Record, visible: list[ClassUse], result: ExtractionResult
             ) -> tuple[ExtractionResult, tuple[TypeRevision, ...]]:
    # A missing mention needs its own exact typed field and two independent uses of
    # that same literal in typed fields. Never recover a span by searching a name alone.
    added = []
    candidates = []
    for field in record.uses:
        if field.basis != "field":
            continue
        span = field.span
        if (any(e.span.start < span.end and span.start < e.span.end for e in result.entities)
                or any(r.span == span and r.label != field.label for r in record.uses if r.basis == "field")
                or any(r[0].span == span for r in added)):
            continue
        repeats = [u for u in visible if u.basis == "field" and u.span.quote == span.quote]
        witnesses = _pair(repeats)
        if not witnesses or any(u.label != field.label for u in repeats):
            continue
        occurrence = _ordinal(record.message.text, span)
        if occurrence is None:
            raise ValueError("Invalid business field occurrence")
        candidates.append(CatalogueMention(quote=span.quote, occurrence=occurrence, label=field.label))
        added.append((field, witnesses))
    if not candidates:
        return result, ()
    bound = prepare_catalogue(record.message, result, (), ()).bind(CatalogueReply(mentions=candidates))
    if bound.rejections:
        raise ValueError("Recovered fields failed catalogue checks")
    extras = bound.expanded.entities[len(result.entities):]
    return bound.expanded, tuple(
        TypeRevision(e.member_id, e.span, None, f.label, None, witnesses, f.span)
        for e, (f, witnesses) in zip(extras, added, strict=True)
    )


class BusinessTypeHistory:
    """One scoped prefix. Snapshot reads never append their own inferences as evidence."""

    def __init__(self, scope: str, authorized: Callable[[SourceMessage], bool]):
        self._scope = scope
        self._authorized = authorized
        self._graph = GroundedCandidates(scope, authorized)
        self._records: tuple[_Record, ...] = ()

    def fork(self) -> BusinessTypeHistory:
        branch = BusinessTypeHistory(self._scope, self._authorized)
        branch._graph = self._graph.fork()
        branch._records = self._records
        return branch

    def advance(self, review: TypeReview, control: ExtractionResult,
                answers: Mapping[str, tuple[tuple[TypeReading, ...], ...]], *,
                retained: tuple[SourceEvidence, ...], supported: frozenset[str] = frozenset(),
                aliases: tuple[EntityProposal, ...] = (), recovered: bool = False) -> ExtractionResult:
        message = review.refinement.review.message
        if any(row not in control.source_evidence or not row.origin or row.origin != message.origin
               or row.origin.occurrence_id != message.source_id or row.origin.actor_id != message.actor_id
               or row.origin.source_class != message.source_class for row in retained):
            raise ValueError("Unbound retained observation")
        frozen = review.refinement.review.original
        if (control.source != frozen.source
                or [(e.member_id, e.span) for e in control.entities] != [(e.member_id, e.span) for e in frozen.entities]):
            raise ValueError("Review and control disagree on source or membership")
        trials, resolved, baseline = resolve_types(self._graph, review, answers)
        locked = {row.member for row in resolved}
        choices = tuple(c for trial in trials.values() for c in trial.decisions)
        pending = tuple(c for c in choices if c.member not in locked and c.reason == "provisional")
        branch = self._graph.fork()
        layer = branch.advance(message, control, supported=supported, recovered=recovered, aliases=aliases).layer
        eligible = {m.member_id for m in layer.mentions if m.editable}
        if any(frozen.entities[i].member_id not in eligible for i in review.refinement.entities):
            raise ValueError("Protected member in type review")
        uses = _uses(layer, retained, choices)
        nested = tuple(u for u in uses if u.basis == "field"
                       and not any(e.span == u.span for e in baseline.entities)
                       and any(e.span.start <= u.span.start and u.span.end <= e.span.end for e in baseline.entities))
        # Recovery-only sources can be review targets but may never teach another source.
        self._records += (_Record(message, review, baseline, pending, () if recovered else uses, nested),)
        self._graph = branch
        return baseline

    def nested_hints(self) -> tuple[tuple[ClassUse, ClassUse, ClassUse], ...]:
        """Return review candidates only. An overlapping mention never changes a prediction."""
        self._graph.layers()
        hints = []
        for record in self._records:
            for field in record.nested:
                matches = []
                for later in self._records:
                    if (later.message.observed_at <= record.message.observed_at
                            or later.message.language != record.message.language):
                        continue
                    for use in later.uses:
                        if (use.basis == "field" and use.origin != field.origin and use.span.quote == field.span.quote
                                and any(e.span == use.span for e in later.baseline.entities)):
                            matches.append(use)
                witnesses = _pair(matches)
                if witnesses and all(u.label == field.label for u in matches):
                    hints.append((field, *witnesses))
        return tuple(hints)

    def snapshot(self, source_id: str, *, business: bool, recover: bool = False) -> TypeSnapshot:
        self._graph.layers()  # Check the current authorization of every contributing message.
        matches = [r for r in self._records if r.message.source_id == source_id]
        if len(matches) != 1:
            raise ValueError("Unknown or ambiguous source")
        current, = matches
        message = current.message
        visible = [
            u for other in self._records
            if other.message.source_id != source_id and other.message.language == message.language
            and other.message.observed_at != message.observed_at
            for u in other.uses
            if message.origin and u.origin != message.origin.origin_id and (business or u.basis == "original")
        ]
        candidates: dict[str, list[ClassUse]] = defaultdict(list)
        for use in visible:
            candidates[use.label].append(use)
        known = {label: pair for label, terms in candidates.items() if (pair := _pair(terms))}
        alternatives: dict[str, list[tuple[str, TypeChoice]]] = defaultdict(list)
        for choice in current.pending:
            label = choice.proposed_parent if choice.proposed_parent in known else choice.proposed_label
            if label in known:
                alternatives[choice.member].append((label, choice))
        changes = []
        edits = {e.member_id: e.proposed_type for e in current.baseline.entities}
        for member, options in alternatives.items():
            label, first = options[0]
            if any(option != label for option, _ in options) or edits[member] == label:
                continue
            details = {c.proposed_label for _, c in options if c.proposed_parent == label}
            changes.append(TypeRevision(member, first.mention, edits[member], label,
                                        next(iter(details)) if len(details) == 1 else None, known[label], first.citation))
            edits[member] = label
        result = _project(current.review, edits) if changes else current.baseline
        if recover:
            result, extras = _recover(current, visible, result)
            changes.extend(extras)
        return TypeSnapshot(result, tuple(changes), tuple(sorted(known)))

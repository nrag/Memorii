"""Branch-local vocabulary and attributed observations. Never a committed graph reader."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    EntityReference,
    ExtractionResult,
    RelationshipProposal,
    SourceEvidence,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.belief_entity_reader import source_evidence
from memorii.core.semantic_ingestion.context_prompts import (
    EntityNormalization,
    Normalization,
    RelationshipNormalization,
)
from memorii.core.semantic_ingestion.context_review import _bound, _label
from memorii.core.semantic_ingestion.relationship_candidates import _link_key
from memorii.core.semantic_ingestion.relationship_evidence import contains
from memorii.core.semantic_ingestion.relationship_guidance import prepare_refinement

_Context = tuple[str, str, str, str]
_Kind = Literal["entity", "predicate"]


def _term(value: str) -> str:
    """Change separators only between words. Identifiers and punctuation are opaque."""
    _label(value)
    words = value.split(" ")
    if len(words) > 1 and all(w.isalpha() for w in words):
        return "_".join(words)
    return value


@dataclass(frozen=True)
class VocabularyUse:
    kind: _Kind
    member_id: str
    original: str
    label: str
    citation: SourceSpan
    # Predicate alternatives are comparable only at the same ordered type signature.
    signature: tuple[str | None, str | None] | None = None


@dataclass(frozen=True)
class CandidateMention:
    member_id: str
    span: SourceSpan
    label: str | None
    contexts: frozenset[_Context]
    editable: bool


@dataclass(frozen=True)
class AttributedClaim:
    # Endpoints are occurrence-local member IDs. None means an unresolved or scalar endpoint.
    subject: str | None
    target: str | None
    speaker: str | None
    proposal: RelationshipProposal
    reviewed_support: bool


@dataclass(frozen=True)
class CandidateLayer:
    source: SourceReference
    mentions: tuple[CandidateMention, ...]
    claims: tuple[AttributedClaim, ...]
    observations: tuple[SourceEvidence, ...]
    vocabulary: tuple[VocabularyUse, ...]


@dataclass(frozen=True)
class CandidateRead:
    source: SourceReference
    mentions: tuple[CandidateMention, ...]
    claims: tuple[AttributedClaim, ...]
    observations: tuple[SourceEvidence, ...]
    vocabulary: tuple[VocabularyUse, ...]


@dataclass(frozen=True)
class CandidateProjection:
    normalized: ExtractionResult
    layer: CandidateLayer
    prior: tuple[CandidateRead, ...]
    spelling_edits: tuple[str, ...]
    contextual_edits: tuple[str, ...]
    conflicts: tuple[str, ...]
    alternatives: tuple[tuple[str, tuple[str, ...]], ...]


def validate_source(message: SourceMessage, result: ExtractionResult) -> None:
    """Bind the saved projection back to this envelope, including locally cited evidence."""
    if (result.source != SourceReference.from_message(message) or result.read_context.scope != message.scope
            or sha256(message.text.encode()).hexdigest() != message.digest):
        raise ValueError("Candidate source mismatch")
    members = (*result.entities, *result.relationships)
    if len({row.member_id for row in members}) != len(members):
        raise ValueError("Repeated candidate member")
    for row in members:
        if not _bound(message.text, row.span) or not row.evidence:
            raise ValueError("Missing source-bound member evidence")
        for item in row.evidence:
            if item.evidence_id != source_evidence(message, row.member_id, row.span).evidence_id:
                raise ValueError("Stale member evidence ID")
            if (item.scope, item.source_id, item.revision, item.digest, item.source_class,
                item.actor_id, item.origin, item.span) != (
                message.scope, message.source_id, message.revision, message.digest, message.source_class,
                message.actor_id, message.origin, row.span,
            ):
                raise ValueError("Candidate evidence disagrees with delivery")
    for claim in result.relationships:
        if any(not _bound(message.text, span) for span in claim.qualifiers) or (
            claim.attribution_span is not None and not _bound(message.text, claim.attribution_span)
        ):
            raise ValueError("Unbound attribution or qualifier")
    ids = set()
    for occurrence in result.source_evidence:
        if (occurrence.source != result.source or occurrence.occurrence_id in ids
                or any(not _bound(message.text, span) for span in occurrence.spans)):
            raise ValueError("Invalid source observation")
        statement = occurrence.statement or occurrence.business_statement
        if statement and (statement.actor.scope, statement.actor.actor_id) != (message.scope, message.actor_id):
            raise ValueError("Observation actor differs from the source")
        ids.add(occurrence.occurrence_id)


def _prior_type(mention: CandidateMention, history: tuple[CandidateRead, ...],
                message: SourceMessage) -> tuple[str | None, bool]:
    """Repeated names are terminology hints, never evidence for identity."""
    if not mention.contexts or message.origin is None or message.origin.occurrence_id != message.source_id:
        return None, False
    labels: dict[str, set[str]] = defaultdict(set)
    for read in history:
        origin = read.source.origin
        if (not origin or origin.occurrence_id != read.source.source_id or origin.origin_id == message.origin.origin_id
                or read.source.language != message.language):
            continue
        for other in read.mentions:
            if (other.editable and other.span.quote == mention.span.quote and other.label
                    and other.contexts & mention.contexts):
                labels[_term(other.label)].add(origin.origin_id)
    if len(labels) > 1:
        return None, True
    return next((name for name, origins in labels.items() if len(origins) >= 2), None), False


def _project(message: SourceMessage, control: ExtractionResult, prior: tuple[CandidateRead, ...],
             supported: frozenset[str], *, recovered: bool, aliases: tuple[EntityProposal, ...]) -> CandidateProjection:
    batch = prepare_refinement(message, control, (), aliases)
    entities, relationships = control.entities, control.relationships
    index: dict[EntityReference, list[int]] = defaultdict(list)
    for i, entity in enumerate(entities):
        if entity.reference is not None:
            index[entity.reference].append(i)

    def endpoint(ref: object, span: SourceSpan) -> str | None:
        offsets = index.get(ref, []) if isinstance(ref, EntityReference) else []
        if len(offsets) != 1:
            return None
        entity = entities[offsets[0]]
        return entity.member_id if contains(span, entity.span) else None

    contexts: dict[str, set[_Context]] = defaultdict(set)
    claims = []
    for i, row in enumerate(relationships):
        left, right = endpoint(row.subject, row.span), endpoint(row.object, row.span)
        speaker = endpoint(row.attributed_to, row.span)
        claims.append(AttributedClaim(left, right, speaker, row, row.member_id in supported))
        if i in batch.relationships and left and right:
            for ref, side in ((left, "subject"), (right, "object")):
                contexts[ref].add((side, _term(row.predicate), row.modality, row.polarity))

    vocabulary: list[VocabularyUse] = []
    mentions = []
    conflicts: list[str] = []
    spelling: list[str] = []
    contextual: list[str] = []
    types: dict[str, str | None] = {}
    labels: dict[int, str | None] = {}
    for i, entity in enumerate(entities):
        member, raw = entity.member_id, entity.proposed_type
        mention = CandidateMention(member, entity.span, raw, frozenset(contexts[member]),
                                   not recovered and i in batch.entities)
        mentions.append(mention)
        label = raw
        if mention.editable:
            preferred, conflict = _prior_type(mention, prior, message)
            if conflict:
                conflicts.append(member)
            label = _term(raw) if raw else None
            if preferred is not None and preferred != label:
                label = preferred
                contextual.append(member)
            elif label != raw:
                spelling.append(member)
        labels[i] = types[member] = label
        if raw and label:
            vocabulary.append(VocabularyUse("entity", member, raw, label, entity.span))

    # A spelling collision must not duplicate a relationship or delete either original.
    proposed = [row.model_copy(update={"predicate": _term(row.predicate)}) if i in batch.relationships else row
                for i, row in enumerate(relationships)]
    counts = Counter(_link_key(row) for row in proposed)
    for i, (row, candidate, claim) in enumerate(zip(relationships, proposed, claims, strict=True)):
        if candidate != row:
            if counts[_link_key(candidate)] > 1:
                conflicts.append(row.member_id)
                proposed[i] = row
            else:
                spelling.append(row.member_id)
        signature = (types.get(claim.subject) if claim.subject else None,
                     types.get(claim.target) if claim.target else None)
        vocabulary.append(VocabularyUse("predicate", row.member_id, row.predicate, proposed[i].predicate,
                                        row.span, signature))

    answer = Normalization(
        entities=[EntityNormalization(index=n, label=labels[i]) for n, i in enumerate(batch.entities, 1)],
        relationships=[RelationshipNormalization(index=n, label=proposed[i].predicate, reverse=False)
                       for n, i in enumerate(batch.relationships, 1)],
    )
    normalized = batch.normalize(answer).normalized
    layer = CandidateLayer(control.source, tuple(mentions), tuple(claims),
                           tuple(e for e in control.source_evidence if e.statement or e.business_statement),
                           tuple(vocabulary))
    # The same ordered types can support multiple relations. Expose alternatives without
    # transferring a predicate, a vote or an identity across deliveries.
    known: dict[tuple[str | None, str | None], set[str]] = defaultdict(set)
    for hit in prior:
        for use in hit.vocabulary:
            if use.signature and all(use.signature) and hit.source.language == message.language:
                known[use.signature].add(use.label)
    alternatives = tuple(
        (use.member_id, tuple(sorted(known[use.signature] - {use.label})))
        for use in vocabulary if use.signature and known[use.signature] - {use.label}
    )
    return CandidateProjection(normalized, layer, prior, tuple(spelling), tuple(contextual), tuple(conflicts),
                               alternatives)


class GroundedCandidates:
    """Single-writer prefix. A read is a candidate lookup, never canonical resolution."""

    def __init__(self, scope: str, authorized: Callable[[SourceMessage], bool]):
        if not scope:
            raise ValueError("Missing candidate scope")
        self._scope = scope
        self._authorized = authorized
        self._entries: tuple[tuple[SourceMessage, CandidateLayer], ...] = ()

    def _check(self, message: SourceMessage | None = None) -> None:
        if message is not None and (message.scope != self._scope or self._authorized(message) is not True):
            raise PermissionError("Unauthorized candidate source")
        if any(self._authorized(m) is not True for m, _ in self._entries):
            raise PermissionError("Candidate prefix no longer authorized")

    def fork(self) -> GroundedCandidates:
        self._check()
        branch = GroundedCandidates(self._scope, self._authorized)
        branch._entries = self._entries
        return branch

    def layers(self) -> tuple[CandidateLayer, ...]:
        self._check()
        return tuple(layer for _, layer in self._entries)

    def lookup(self, message: SourceMessage) -> tuple[CandidateRead, ...]:
        self._check(message)
        reads = []
        for old, layer in self._entries:
            if message.observed_at < old.observed_at:
                raise ValueError("Cannot read future candidate history")
            mentions = tuple(m for m in layer.mentions if m.span.quote.strip() and m.span.quote in message.text)
            selected = {m.member_id for m in mentions}
            claims = tuple(c for c in layer.claims if selected.intersection((c.subject, c.target, c.speaker)))
            observations = tuple(e for e in layer.observations if any(
                span.quote.strip() and span.quote in message.text for span in e.spans
            ))
            if mentions or observations:
                members = selected.union(c.proposal.member_id for c in claims)
                terms = tuple(use for use in layer.vocabulary if use.member_id in members)
                reads.append(CandidateRead(layer.source, mentions, claims, observations, terms))
        return tuple(reads)

    def preview(self, message: SourceMessage, control: ExtractionResult, *,
                supported: frozenset[str] = frozenset(), recovered: bool = False,
                aliases: tuple[EntityProposal, ...] = ()) -> CandidateProjection:
        prior = self.lookup(message)
        validate_source(message, control)
        if any((m.source_id, m.revision) == (message.source_id, message.revision) for m, _ in self._entries):
            raise ValueError("Duplicate candidate delivery")
        if recovered and (control.relationships or supported):
            raise ValueError("Recovered mentions cannot supply relationships")
        if not supported.issubset(row.member_id for row in control.relationships
                                  if row.qualification == "unverified" and row.disposition == "review"):
            raise ValueError("Invalid advisory member")
        result = _project(message, control, prior, supported, recovered=recovered, aliases=aliases)
        self._check(message)
        return result

    def advance(self, message: SourceMessage, control: ExtractionResult, *,
                supported: frozenset[str] = frozenset(), recovered: bool = False,
                aliases: tuple[EntityProposal, ...] = ()) -> CandidateProjection:
        projection = self.preview(message, control, supported=supported, recovered=recovered, aliases=aliases)
        self._entries += ((message, projection.layer),)
        return projection

"""Independent, detached guidance views over a single source catalogue."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from itertools import combinations

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    EntityReference,
    ExtractionResult,
    SourceMessage,
)
from memorii.core.semantic_ingestion.context_prompts import Normalization, SchemaHint, Verification
from memorii.core.semantic_ingestion.context_review import (
    ReviewBatch,
    _operands,
    _row,
    prepare_review,
    validate_decisions,
)
from memorii.core.semantic_ingestion.relationship_candidates import Catalogue, _context, _eligible, _link_key, _ordinal
from memorii.core.semantic_ingestion.relationship_evidence import Bounds, bounds, literal_span
from memorii.core.semantic_ingestion.relationship_occurrences import read_only_slots
from memorii.core.semantic_ingestion.relationship_prompts import PAIR_LIMIT
from memorii.core.semantic_ingestion.statement_extraction import MentionSuggestion, _check_catalogue

_Pair = tuple[int, int]
_Head = tuple[int, int, tuple[int, ...]]


def retain_suggestions(catalogue: Catalogue, suggestions: tuple[MentionSuggestion, ...]) -> Catalogue:
    """Append only unused literal slots. The expanded entity view stays frozen."""
    _check_catalogue(suggestions)
    spans = []
    for item in suggestions:
        span = literal_span(catalogue.message.text, item.quote, item.occurrence)
        if span is None:
            raise ValueError("suggestion does not match source")
        spans.append(span)
    added, omitted = read_only_slots(
        catalogue.message, catalogue.expanded, catalogue.slots, suggestions=tuple(spans),
    )
    return replace(catalogue, slots=catalogue.slots + added, aliases=catalogue.aliases + added,
                   overflow=catalogue.overflow + omitted)


def _paths(sentence: SyntaxSentence, length: int) -> dict[int, tuple[int, ...]]:
    if not sentence.tokens:
        raise ValueError("missing dependency tokens")
    parents: dict[int, int] = {}
    for token in sentence.tokens:
        if (any(type(value) is not int for value in (token.id, token.head, token.start, token.end))
                or not 1 <= token.id <= len(sentence.tokens) or token.id in parents
                or not 0 <= token.start < token.end <= length):
            raise ValueError("invalid dependency token")
        parents[token.id] = token.head
    paths: dict[int, tuple[int, ...]] = {0: ()}
    for identifier in parents:
        pending: dict[int, None] = {}
        current = identifier
        while current not in paths:
            if current in pending or current not in parents:
                raise ValueError("invalid dependency path")
            pending[current] = None
            current = parents[current]
        for node in reversed(pending):
            paths[node] = (*paths[parents[node]], node)
    return paths


def _heads(catalogue: Catalogue, sentences: tuple[SyntaxSentence, ...]) -> dict[int, _Head]:
    if not sentences:
        raise ValueError("missing dependency syntax")
    heads: dict[int, _Head] = {}
    for offset, sentence in enumerate(sentences):
        paths = _paths(sentence, len(catalogue.message.text))
        for token in sentence.tokens:
            path = paths[token.id]
            key = (len(path), offset, path)
            for index, slot in enumerate(catalogue.slots, 1):
                if (token.start < slot.span.end and slot.span.start < token.end
                        and (index not in heads or key < heads[index])):
                    heads[index] = key
    return heads


def _connected(primary: ExtractionResult) -> set[tuple[Bounds, Bounds]]:
    positions: dict[EntityReference, set[Bounds]] = defaultdict(set)
    for entity in primary.entities:
        if entity.reference is not None:
            positions[entity.reference].add(bounds(entity.span))
    connected = set()
    for row in primary.relationships:
        if isinstance(row.object, EntityReference):
            subjects, objects = positions[row.subject], positions[row.object]
            if len(subjects) == len(objects) == 1:
                left, right = next(iter(subjects)), next(iter(objects))
                connected.add((min(left, right), max(left, right)))
    return connected


def suggest_pairs(catalogue: Catalogue, sentences: tuple[SyntaxSentence, ...]) -> tuple[_Pair, ...]:
    """Rank unordered one-based control slots using only the prepared syntax."""
    heads = _heads(catalogue, sentences)
    connected = _connected(catalogue.typed)
    spans = {i: bounds(slot.span) for i, slot in enumerate(catalogue.slots, 1)}

    def coordinates(pair: _Pair) -> tuple[Bounds, Bounds]:
        x, y = spans[pair[0]], spans[pair[1]]
        return min(x, y), max(x, y)

    def rank(pair: _Pair) -> tuple[int, int, int, int, Bounds, Bounds]:
        depth, sentence, path = heads[pair[0]]
        other_depth, other_sentence, other_path = heads[pair[1]]
        common = 0
        if sentence == other_sentence:
            for left, right in zip(path, other_path, strict=False):
                if left != right:
                    break
                common += 1
        x, y = coordinates(pair)
        return (abs(sentence - other_sentence), depth + other_depth - 2 * common,
                max(0, y[0] - x[1]), abs(sum(x) - sum(y)), x, y)

    pairs = sorted((pair for pair in combinations(sorted(heads), 2)
                    if coordinates(pair) not in connected), key=rank)
    # A pair first appears in the earlier of its two partner queues. Stable
    # sorting by that round preserves the ranking within each round's union.
    counts: Counter[int] = Counter()
    rounds: dict[_Pair, int] = {}
    for pair in pairs:
        rounds[pair] = min(counts[pair[0]], counts[pair[1]])
        counts.update(pair)
    return tuple(sorted(pairs, key=rounds.__getitem__)[:PAIR_LIMIT])


def _claims(text: str, view: ExtractionResult, offsets: tuple[int, ...]) -> list[dict[str, object]]:
    rows = []
    for index, offset in enumerate(offsets, 1):
        row = view.relationships[offset]
        operands = _operands(row, view.entities, text)
        if operands is None:
            raise ValueError("refinement lost its binding")
        wire = _row(index, row, operands, text)
        wire.update(subject_occurrence=_ordinal(text, operands[0].span),
                    object_occurrence=_ordinal(text, operands[1].span))
        rows.append(wire)
    return rows


def _check_duplicates(view: ExtractionResult, changed: tuple[int, ...]) -> None:
    # Pre-existing duplicates are outside the edit. Check collisions with all
    # fixed rows, including any rows restored by the verifier.
    keys = {_link_key(row) for i, row in enumerate(view.relationships) if i not in changed}
    for offset in changed:
        key = _link_key(view.relationships[offset])
        if key in keys:
            raise ValueError("duplicate relationship after refinement")
        keys.add(key)


@dataclass(frozen=True)
class PredicateEdits:
    message: SourceMessage
    typed: ExtractionResult
    normalized: ExtractionResult
    changed: tuple[int, ...]

    def observation(self) -> dict[str, object]:
        text = self.message.text
        return {"source_text": text, "relationships": _claims(text, self.normalized, self.changed)}

    def screen(self, answer: Verification) -> ExtractionResult:
        validate_decisions(answer, tuple(self.normalized.relationships[i].span.quote for i in self.changed))
        supported = tuple(self.changed[item.index - 1] for item in answer.decisions if item.verdict == "supported")
        rows = list(self.typed.relationships)
        for offset in supported:
            rows[offset] = self.normalized.relationships[offset]
        effective = self.typed.model_copy(deep=True, update={"relationships": tuple(rows)})
        _check_duplicates(effective, supported)
        return effective


@dataclass(frozen=True)
class RefinementBatch:
    review: ReviewBatch

    @property
    def empty(self) -> bool:
        return self.review.empty

    @property
    def entities(self) -> tuple[int, ...]:
        return self.review.entities

    @property
    def relationships(self) -> tuple[int, ...]:
        return self.review.relationships

    def observation(self) -> dict[str, object]:
        text, view = self.review.message.text, self.review.original
        entities = []
        for index, offset in enumerate(self.entities, 1):
            entity = view.entities[offset]
            entities.append({"index": index, "quote": entity.span.quote,
                             "occurrence": _ordinal(text, entity.span), "type_label": entity.proposed_type})
        return {"source_text": text, "entities": entities, "context": _context(self.review.hints),
                "relationships": _claims(text, view, self.relationships)}

    def normalize(self, answer: Normalization) -> PredicateEdits:
        if any(item.reverse for item in answer.relationships):
            raise ValueError("refinement forbids reversal")
        result = self.review.normalize(answer)
        changed = tuple(i for i in self.relationships
                        if result.normalized.relationships[i].predicate != result.typed.relationships[i].predicate)
        _check_duplicates(result.normalized, changed)
        return PredicateEdits(self.review.message, result.typed, result.normalized, changed)


def prepare_refinement(message: SourceMessage, screened: ExtractionResult, hints: tuple[SchemaHint, ...],
                       aliases: tuple[EntityProposal, ...]) -> RefinementBatch:
    review = prepare_review(message, screened, hints)
    eligible = set(_eligible(screened, message.text).values())
    detached = tuple(alias.reference for alias in aliases)

    def editable_mention(entity: EntityProposal) -> bool:
        return (entity.reference not in detached and entity.existence.status != "disputed"
                and entity.type_assessment.status != "disputed"
                and all((e.scope, e.source_id, e.revision, e.digest, e.span) ==
                        (message.scope, message.source_id, message.revision, message.digest, entity.span)
                        for e in entity.evidence))

    entities = tuple(i for i in review.entities if i in eligible and editable_mention(screened.entities[i]))
    editable = tuple(screened.entities[i].reference for i in entities)
    relationships = []
    for i in review.relationships:
        row = screened.relationships[i]
        if (row.subject in editable and row.object in editable
                and (row.attributed_to is None or row.attributed_to in editable)
                and row.basis != "inferred" and row.assessment.prior_status != "disputed"):
            relationships.append(i)
    return RefinementBatch(replace(review, entities=entities, relationships=tuple(relationships)))

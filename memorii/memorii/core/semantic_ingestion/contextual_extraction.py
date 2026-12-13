"""Source-local descriptors and sparse requests. Neither produces verified graph effects."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    ExtractionResult,
    SourceEvidence,
    SourceMessage,
)
from memorii.core.semantic_ingestion.context_prompts import (
    EntityNormalization,
    Normalization,
    RelationshipNormalization,
)
from memorii.core.semantic_ingestion.extraction_coverage import PAGE_BUDGETS, Pair, TypeSuggestion
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_guidance import prepare_refinement
from memorii.core.semantic_ingestion.relationship_pairs import eligible_subset
from memorii.core.semantic_ingestion.relationship_prompts import PAIR_LIMIT
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateBatch


@dataclass(frozen=True)
class Descriptor:
    member: str
    original: str | None
    label: str
    offsets: tuple[Pair, ...]


@dataclass(frozen=True)
class Agenda:
    pairs: tuple[Pair, ...]
    directions: frozenset[Pair]
    considered: int
    compact_count: int

    def pages(self) -> tuple[tuple[Pair, ...], ...]:
        return tuple(self.pairs[i:i + PAIR_LIMIT] for i in range(0, len(self.pairs), PAIR_LIMIT))


@dataclass(frozen=True)
class ContextView:
    exploratory: ExtractionResult
    operand_trial: ExtractionResult
    typed: ExtractionResult
    selected: tuple[str, ...]
    descriptors: tuple[Descriptor, ...]
    agenda: Agenda


def _head(sentences: tuple[SyntaxSentence, ...], span: Pair) -> tuple[int, SyntaxToken, tuple[SyntaxToken, ...]] | None:
    start, end = span
    for index, sentence in enumerate(sentences):
        tokens = tuple(t for t in sentence.tokens if t.start < end and t.end > start)
        if not tokens:
            continue
        if tokens[0].start != start or tokens[-1].end != end:
            return None
        members = {t.id for t in tokens}
        roots = [t for t in tokens if t.head not in members]
        return (index, roots[0], tokens) if len(roots) == 1 else None
    return None


def _describe(entity: EntityProposal, analysis: StanzaCandidateBatch) -> Descriptor | None:
    span = entity.span
    parsed = _head(analysis.sentences, (span.start, span.end))
    if parsed is None:
        return None
    index, head, tokens = parsed
    if head.upos != "NOUN" or any(n.start <= head.start and head.end <= n.end
                                  for n in analysis.sentences[index].names):
        return None
    words = tuple(t for t in tokens if t == head or (t.head == head.id and t.upos == "NOUN"))
    if (any(not t.lemma.isalpha() for t in words)
            or any(a.id + 1 != b.id for a, b in zip(words[:-1], words[1:], strict=True))):
        return None
    label = "_".join(t.lemma.casefold() for t in words)
    if len(label) > 160 or label == entity.proposed_type:
        return None
    return Descriptor(entity.member_id, entity.proposed_type, label, tuple((t.start, t.end) for t in words))


def _agenda(message: SourceMessage, screened: ExtractionResult, slots: tuple[Pair, ...],
            analysis: StanzaCandidateBatch, retained: tuple[SourceEvidence, ...]) -> Agenda:
    if len(slots) > 64:
        raise ValueError("pair slot limit exceeded")
    counts = Counter(slots)
    spans = {i: s for i, s in enumerate(slots, 1)
             if counts[s] == 1 and 0 <= s[0] < s[1] <= len(message.text) and message.text[slice(*s)].strip()}
    ordered = sorted(spans, key=spans.__getitem__)
    rank: dict[Pair, int] = {}

    def connect(left: int, right: int, tier: int) -> None:
        if left != right:
            pair = min(left, right), max(left, right)
            rank[pair] = min(rank.get(pair, tier), tier)

    # Bounded neighborhoods around each occurrence, including sentence boundaries.
    heads: dict[Pair, list[int]] = defaultdict(list)
    parents: dict[Pair, list[int]] = defaultdict(list)
    focus: Counter[int] = Counter()
    roots, central = [], []
    trees = [{t.id: t.head for t in sentence.tokens} for sentence in analysis.sentences]
    for position, slot in enumerate(ordered):
        for other in ordered[position + 1:position + 4]:
            connect(slot, other, 3)
        parsed = _head(analysis.sentences, spans[slot])
        if parsed:
            sentence, root, _ = parsed
            if root.head == 0:
                roots.append(slot)
            # Include the clause head and participants within two dependency edges.
            tree = trees[sentence]
            parent = root.head
            if not parent or not tree[parent] or not tree[tree[parent]]:
                central.append(slot)
            heads[sentence, root.id].append(slot)
            if root.head:
                parents[sentence, root.head].append(slot)
            if root.upos == "PROPN":
                focus[slot] += 1
    for token, children in parents.items():
        for slot in children:
            for other in heads[token][:3] + children[:4]:
                connect(slot, other, 1)

    for evidence in retained:
        roles = evidence.business_statement.roles if evidence.business_statement else evidence.roles
        matched = []
        for role in roles:
            a, b = role.span.start, role.span.end
            hits = [i for i in ordered if spans[i][0] < b and a < spans[i][1]]
            if hits:
                best = min(hits, key=lambda i: abs(spans[i][0] - a) + abs(spans[i][1] - b))
                focus[best] += 2
                matched.append(best)
        for i, slot in enumerate(matched):
            for other in matched[i + 1:i + 5]:
                connect(slot, other, 0)
    for row in screened.relationships:
        members = [i for i in ordered if row.span.start <= spans[i][0] and spans[i][1] <= row.span.end]
        for pos, slot in enumerate(members):
            for other in members[pos + 1:pos + 5]:
                connect(slot, other, 1)
    # A leading discourse topic may govern a list, even when the parser splits it.
    # Use the earliest non-nested span and keep a separate salience budget.
    if ordered:
        topic = min(ordered, key=lambda i: (spans[i][0], -spans[i][1]))
        for slot in ordered:
            connect(topic, slot, 2)
    for anchor, _ in focus.most_common(2):
        for slot in ordered:
            connect(anchor, slot, 2)

    # Optional continuation. Keep the compact ordering intact and only use spare
    # capacity for wider neighborhoods and links between central clause participants.
    for pos, slot in enumerate(ordered):
        for other in ordered[pos + 4:pos + 6]:
            connect(slot, other, 4)
    for slot in roots[:3]:
        for other in central:
            connect(slot, other, 4)

    eligible = eligible_subset(message, screened, slots, tuple(rank))

    def priority(pair: Pair) -> tuple[int, int, int, Pair]:
        i, j = pair
        a, b = spans[i], spans[j]
        return rank[pair], -(focus[i] + focus[j]), max(0, max(a[0], b[0]) - min(a[1], b[1])), pair

    pairs = tuple(sorted({(min(a, b), max(a, b)) for a, b in eligible}, key=priority)
                  [:PAIR_LIMIT * max(PAGE_BUDGETS)])
    directions = frozenset(d for a, b in pairs for d in ((a, b), (b, a)) if d in eligible)
    return Agenda(pairs, directions, len(rank), sum(rank[pair] < 4 for pair in pairs))


def project_context(
    message: SourceMessage, control: ExtractionResult, participant: ExtractionResult,
    *, slots: tuple[Pair, ...], analysis: StanzaCandidateBatch, fingerprint: str,
    prior: tuple[TypeSuggestion, ...], conflicts: frozenset[str], aliases: tuple[EntityProposal, ...],
    retained: tuple[SourceEvidence, ...], prior_terms: frozenset[str],
) -> ContextView:
    validate_source(message, control)
    validate_source(message, participant)
    if (analysis.source_digest != message.digest or analysis.language != message.language
            or not fingerprint or analysis.analyzer_fingerprint != fingerprint):
        raise ValueError("Unbound local syntax")
    if any(e not in control.source_evidence for e in retained):
        raise ValueError("Unknown retained evidence")
    if (len(control.entities) != len(participant.entities)
            or any(a.model_copy(update={"proposed_type": b.proposed_type}) != b
                   for a, b in zip(control.entities, participant.entities, strict=True))):
        raise ValueError("Different participant occurrences")
    review = prepare_refinement(message, participant, (), aliases)
    changes = {}
    for i, (entity, reason) in enumerate(zip(participant.entities, prior, strict=True)):
        if entity.member_id != reason.member:
            raise ValueError("Participant reasoning belongs to a different member")
        if (i in review.entities and reason.reason == "no_prior_name" and entity.member_id not in conflicts
                and (candidate := _describe(entity, analysis)) is not None):
            changes[i] = candidate

    def apply(edits: dict[int, Descriptor]) -> ExtractionResult:
        answer = Normalization(
            entities=[EntityNormalization(index=n, label=edits[i].label if i in edits else None)
                      for n, i in enumerate(review.entities, 1)],
            relationships=[RelationshipNormalization(index=n, label=None, reverse=False)
                           for n in range(1, len(review.relationships) + 1)],
        )
        return review.normalize(answer).typed

    # An occurrence alone is a weak type signal. Require another use of the term
    # as a type, or an independently interpreted operand with the same wording.
    operands = tuple(role.span for e in retained
                     for role in (e.business_statement.roles if e.business_statement else e.roles))
    selected = {}
    for i, suggestion in changes.items():
        span = participant.entities[i].span
        complete = (span.start == suggestion.offsets[0][0] and span.end == suggestion.offsets[-1][1]
                    and all(message.text[a:b].isalpha() for a, b in suggestion.offsets))
        if complete and (suggestion.label in prior_terms or span in operands):
            selected[i] = suggestion
    # A field value can name an instance without describing its type.
    witnessed = {i: suggestion for i, suggestion in selected.items() if suggestion.label in prior_terms}
    return ContextView(apply(changes), apply(selected), apply(witnessed),
                       tuple(s.member for s in witnessed.values()), tuple(changes.values()),
                       _agenda(message, control, slots, analysis, retained))

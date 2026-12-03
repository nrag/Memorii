"""Compare the standalone rule extractor and a local parser on frozen examples."""

from dataclasses import dataclass
from datetime import UTC, datetime

from extract import Category, Item
from memorii.core.memory_evolution.extraction import EnglishRuleMemoryExtractor
from memorii.core.memory_evolution.models import EvidenceSpan, SourceObservation, SourceType


TIMESTAMP = datetime(2026, 12, 3, tzinfo=UTC)


@dataclass(frozen=True)
class Example:
    identifier: str
    language: str
    text: str


@dataclass
class Counts:
    correct: int = 0
    extra: int = 0
    missing: int = 0

    def add(self, expected: set, actual: set) -> None:
        self.correct += len(expected & actual)
        self.extra += len(actual - expected)
        self.missing += len(expected - actual)

    def describe(self) -> str:
        precision = self.correct + self.extra
        recall = self.correct + self.missing
        if not recall:
            return f"{self.extra} extra, no expected items"
        if not precision:
            return f"0 proposals, 0/{recall} recall"
        return f"{self.correct}/{precision} precision, {self.correct}/{recall} recall"


def from_quote(category: Category, values: tuple[str, ...], quote: str, text: str) -> Item:
    start = text.find(quote)
    if not quote or start < 0 or text.find(quote, start + 1) != -1:
        raise ValueError(f"Quote must occur exactly once in its source: {quote!r}")
    return Item(category, values, start, start + len(quote))


def baseline_span(category: Category, values: tuple[str, ...], spans: list[EvidenceSpan], text: str) -> set[Item]:
    items = set()
    for span in spans:
        start, end = span.char_start, span.char_end
        if start is None or end is None or text[start:end] != span.quote:
            raise ValueError(f"Baseline spans must bind to the original source: {span.quote!r}")
        end = start + len(span.quote.rstrip(" \n.?!"))
        items.add(Item(category, values, start, end))
    return items


def baseline(extractor: EnglishRuleMemoryExtractor, example: Example) -> set[Item]:
    proposal = extractor.extract([
        SourceObservation(
            source_id=example.identifier, source_type=SourceType.USER,
            timestamp=TIMESTAMP, text=example.text, language=example.language,
        )
    ])
    names = {entity.entity_id: entity.mention_text for entity in proposal.entities}
    items = set()
    for entity in proposal.entities:
        values = (entity.entity_type.value, entity.mention_text)
        items.update(baseline_span("mentions", values, entity.evidence_spans, example.text))
    for claim in proposal.claims:
        predicate = claim.claim_key.predicate_id
        subject = names[claim.claim_key.subject_entity_id]
        if predicate in {"deadline", "project_deadline"}:
            items.add(from_quote("times", ("deadline", subject, claim.object_value), claim.object_value, example.text))
        else:
            value = names[claim.object_entity_id] if claim.object_entity_id else claim.object_value
            items.update(baseline_span("relations", (predicate, subject, value), claim.evidence_spans, example.text))
    for action in proposal.actions:
        targets = ", ".join(names[target] for target in action.target_entity_ids)
        actor = names[action.actor_entity_id] if action.actor_entity_id else ""
        items.update(baseline_span("actions", (action.status, actor, targets), action.evidence_spans, example.text))
    return items

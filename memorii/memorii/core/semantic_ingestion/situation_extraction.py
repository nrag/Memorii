"""Detached flat and situation-first extraction on the same source evidence contract."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    ProviderDispatchBounds,
    ReadContext,
    SourceDiagnostics,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt, ReviewClient
from memorii.core.semantic_ingestion.context_prompts import _decode
from memorii.core.semantic_ingestion.context_review import _label
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_candidates import Discovery, prepare_catalogue
from memorii.core.semantic_ingestion.relationship_evidence import contains, literal_span
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueReply,
    FlatGraph,
    Link,
    LinkReply,
    ScalarSlot,
    SituationGraph,
    Vocabulary,
)


def parse_vocabulary(response: str) -> Vocabulary:
    guide = Vocabulary.model_validate(_decode(response))
    names = {item.name for item in guide.concepts}
    if len({name.casefold() for name in names}) != len(guide.concepts):
        raise ValueError("Ambiguous concept names")
    for item in guide.concepts:
        for name in (item.name, item.meaning, *item.fields):
            _label(name)
    for role in guide.roles:
        if role.subject not in names or role.object not in names:
            raise ValueError("Role uses an undeclared concept")
        _label(role.predicate)
        _label(role.meaning)
    return guide


@dataclass(frozen=True)
class BoundProperty:
    owner: int
    field: str
    value: SourceSpan
    evidence: SourceSpan
    polarity: str
    modality: str
    attribution: int | None


@dataclass(frozen=True)
class BoundGraph:
    discovery: Discovery
    properties: tuple[BoundProperty, ...]
    rejected: tuple[str, ...]
    # Original one-based position to bound slot. A rejected row must never shift a reference.
    positions: tuple[int | None, ...]
    groups: tuple[tuple[int, int, int], ...]


def _project(answer: FlatGraph | SituationGraph) -> tuple[list[Link], list[tuple[int, ScalarSlot]]]:
    if isinstance(answer, FlatGraph):
        return answer.relationships, [(p.subject, p) for p in answer.properties]
    links = []
    properties = []
    for situation in answer.situations:
        focus = situation.focus
        for role in situation.roles:
            subject, target = (role.participant, focus) if role.reverse else (focus, role.participant)
            links.append(Link(subject=subject, object=target, predicate=role.predicate,
                              evidence=role.evidence, occurrence=role.occurrence,
                              polarity=role.polarity, modality=role.modality, attribution=role.attribution))
        properties.extend((focus, item) for item in situation.properties)
    if len(links) > 48 or len(properties) > 48:
        raise ValueError("Situation reply exceeds the flat graph budget")
    return links, properties


def _bind(message: SourceMessage, answer: FlatGraph | SituationGraph) -> BoundGraph:
    base = ExtractionResult(
        source=SourceReference.from_message(message),
        read_context=ReadContext(scope=message.scope, status="unavailable", reason="detached_trial"),
        extractor_policy="direct_situation_trial", outcome="partial",
        source_diagnostics=SourceDiagnostics(origin="luna"),
        provider_dispatch_bounds=ProviderDispatchBounds(lower=1, upper=1),
    )
    text = message.text
    catalogue = prepare_catalogue(message, base, (), ()).bind(CatalogueReply(mentions=answer.mentions))
    by_span = {entity.span: index for index, entity in enumerate(catalogue.expanded.entities, 1)}
    positions = []
    for mention in answer.mentions:
        span = literal_span(text, mention.quote, mention.occurrence)
        positions.append(by_span.pop(span, None) if span is not None else None)

    def slot(index: int) -> int | None:
        return positions[index - 1] if 1 <= index <= len(positions) else None

    links, properties = _project(answer)
    rejected = list(catalogue.rejections)
    selected = []
    for index, edge in enumerate(links, 1):
        left, right = slot(edge.subject), slot(edge.object)
        speaker = slot(edge.attribution) if edge.attribution else None
        if left is None or right is None or (edge.attribution and speaker is None):
            rejected.append(f"relationship/{index}/unbound_reference")
            continue
        selected.append(edge.model_copy(update={"subject": left, "object": right, "attribution": speaker}))
    discovery = catalogue.bind(LinkReply(relationships=selected))
    validate_source(message, discovery.combined)
    bound = []
    for index, (owner, prop) in enumerate(properties, 1):
        subject = slot(owner)
        speaker = slot(prop.attribution) if prop.attribution else None
        value = literal_span(text, prop.value, prop.value_occurrence)
        proof = literal_span(text, prop.evidence, prop.occurrence)
        if (not subject or not proof or not value or not contains(proof, value)
                or not contains(proof, catalogue.slots[subject - 1].span)
                or (prop.attribution and (not speaker or not contains(proof, catalogue.slots[speaker - 1].span)))):
            rejected.append(f"property/{index}/unbound_evidence")
            continue
        try:
            _label(prop.field)
        except ValueError:
            rejected.append(f"property/{index}/invalid_label")
            continue
        bound.append(BoundProperty(subject, prop.field, value, proof, prop.polarity, prop.modality, speaker))
    groups = ()
    if isinstance(answer, SituationGraph):
        groups = tuple((s.focus, len(s.roles), len(s.properties)) for s in answer.situations)
    return BoundGraph(discovery, tuple(bound), tuple(rejected), tuple(positions), groups)


@dataclass(frozen=True)
class SituationExtractor:
    """One source per call. The optional vocabulary is advice, never evidence or a closed enum."""

    domain: str
    joint: bool
    vocabulary: Vocabulary | None = None

    @property
    def stage(self) -> str:
        return "joint" if self.joint else "flat"

    def observation(self, message: SourceMessage) -> dict[str, object]:
        if not self.domain.strip() or sha256(message.text.encode()).hexdigest() != message.digest:
            raise ValueError("Invalid domain or source digest")
        return {"domain": self.domain, "source_text": message.text,
                "vocabulary": self.vocabulary.model_dump(mode="json") if self.vocabulary else None}

    def bind(self, message: SourceMessage, response: str) -> BoundGraph:
        model = SituationGraph if self.joint else FlatGraph
        return _bind(message, model.model_validate(_decode(response)))

    def extract(self, message: SourceMessage, client: ReviewClient, attempt: ReviewAttempt) -> BoundGraph | None:
        if attempt.stage != self.stage or attempt.dispatched:
            raise ValueError("Expected a fresh extraction attempt for this arm")
        return client.request(attempt, self.observation(message), lambda text: self.bind(message, text))

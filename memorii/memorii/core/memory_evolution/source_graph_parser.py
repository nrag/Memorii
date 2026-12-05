"""Source-local graph proposals from named entities and Universal Dependencies."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from memorii.core.memory_evolution.language import primary_language
from memorii.core.memory_evolution.language_support.registry import DEFAULT_EXTRACTION_LANGUAGE_REGISTRY
from memorii.core.memory_evolution.language_support.source_graph_rules import (
    EventState,
    SourceEntityKind,
    SourcePredicate,
)
from memorii.core.memory_evolution.models import SourceObservation
from memorii.core.memory_evolution.source_graph import (
    SourceGraphEntity,
    SourceGraphProposal,
    SourceGraphRelationship,
    SourceGraphSpan,
)
from memorii.core.memory_evolution.stanza_native_syntax import (
    NamedSpan,
    SyntaxAnalyzer,
    SyntaxSentence,
    SyntaxToken,
    stanza_document_syntax,
)
from memorii.domain.enums import SourceModality


@dataclass(frozen=True)
class LanguageVocabulary:
    project: str
    team: str
    service: str
    document: str
    organization: str
    ownership: str
    review: str
    operate: str
    dependency: str
    membership: str
    applies: str
    deadline: str
    issue: str
    scope_stop: str
    plan: str
    action: str
    light_action: str
    counterparty: str
    service_target: str
    event_noun: str
    temporal: str
    time_modifier: str


_VOCABULARIES = {
    "en": LanguageVocabulary(
        "project", "team", "service", "document invoice", "vendor",
        "own owner", "reviewer", "operate", "depend rely", "member part", "applicable apply",
        "deadline due", "issue", "not never if would unverified offer whether",
        "will assign schedule", "call handle take draft review restart send approve meet contact file",
        "handle take", "call contact", "restart",
        "call handoff", "today tomorrow yesterday monday tuesday wednesday thursday friday saturday sunday morning",
        "next this last",
    ),
    "es": LanguageVocabulary(
        "proyecto", "equipo", "servicio", "documento factura", "proveedor",
        "responsable cargo", "revisor revisora", "operar", "depender", "miembro parte", "aplicar aplicable",
        "plazo límite vencer", "emitir", "no nunca si sin citar ofrecer preguntar",
        "encargar tocar asignar programar", "llamar encargar redactar revisar reiniciar enviar aprobar reunir contactar registrar",
        "encargar", "llamar contactar llamada", "reiniciar",
        "llamada traspaso", "hoy mañana ayer lunes martes miércoles jueves viernes sábado domingo",
        "próximo este anterior",
    ),
}
_NAMED_TYPES: dict[str, SourceEntityKind] = {"PERSON": "person", "PER": "person", "ORG": "organization"}
_AFFIRMATIVE = {SourceModality.ASSERTION, SourceModality.TOOL_RESULT, SourceModality.CORRECTION}
_ENDPOINT_CITATIONS = {"assigned_to", "performed_by", "counterparty", "target", "issued_by"}


def project_predicate_terms(language: str, predicate: str) -> frozenset[str]:
    """Return lexical predicate evidence from the selected parser language pack."""
    vocabulary = _VOCABULARIES.get(primary_language(language))
    if vocabulary is None:
        return frozenset()
    terms = {"owner": vocabulary.ownership, "deadline": vocabulary.deadline}.get(predicate, "")
    return frozenset(terms.split())


def _span(text: str, start: int, end: int) -> SourceGraphSpan:
    if not 0 <= start < end <= len(text):
        raise ValueError("Parser returned a span outside the exact source")
    return SourceGraphSpan(text=text[start:end], start=start, end=end)


def _entity(span: SourceGraphSpan, kind: SourceEntityKind, state: EventState | None = None) -> SourceGraphEntity:
    return SourceGraphEntity(id=f"e{span.start}-{span.end}", type=kind, mention=span, state=state)


def _relationship(
    text: str, predicate: SourcePredicate, head: SourceGraphEntity, tail: SourceGraphEntity, clause: SourceGraphSpan
) -> SourceGraphRelationship:
    evidence = clause
    if predicate in _ENDPOINT_CITATIONS:
        evidence = _span(text, min(head.mention.start, tail.mention.start), max(head.mention.end, tail.mention.end))
    return SourceGraphRelationship(predicate=predicate, subject_id=head.id, object_id=tail.id, evidence=evidence)


def _proper_names(words: tuple[SyntaxToken, ...]) -> Iterable[NamedSpan]:
    group: list[SyntaxToken] = []
    for word in words:
        if word.upos == "PROPN":
            group.append(word)
        elif group:
            yield NamedSpan(group[0].start, group[-1].end, "")
            group = []
    if group:
        yield NamedSpan(group[0].start, group[-1].end, "")


def _domain_entities(
    text: str, sentence: SyntaxSentence, vocabulary: LanguageVocabulary, prior: dict[str, set[SourceEntityKind]]
) -> dict[str, SourceGraphEntity]:
    proper = tuple(_proper_names(sentence.tokens))
    normalized_names = []
    for name in sentence.names:
        enclosing = next((span for span in proper if span.start <= name.start < name.end <= span.end), None)
        if enclosing is not None and sum(
            entity.start < enclosing.end and enclosing.start < entity.end for entity in sentence.names
        ) == 1:
            name = NamedSpan(enclosing.start, enclosing.end, name.label)
        normalized_names.append(name)
    names = (*normalized_names, *proper)
    keywords: dict[str, SourceEntityKind] = {}
    domain_types: tuple[SourceEntityKind, ...] = ("project", "team", "service", "document", "organization")
    for kind in domain_types:
        keywords.update({word: kind for word in getattr(vocabulary, kind).split()})
    previous_end = -1
    entities: dict[str, SourceGraphEntity] = {}
    for name in sorted(names, key=lambda item: (item.start, -item.end, not item.label)):
        if name.start < previous_end or name.label in {"DATE", "TIME"}:
            continue
        covered = [word for word in sentence.tokens if name.start <= word.start and word.end <= name.end]
        if not covered:
            continue
        while len(covered) > 1 and (covered[0].lemma in keywords or covered[0].upos in {"DET", "ADP"}):
            covered.pop(0)
        while len(covered) > 1 and covered[-1].lemma in keywords:
            covered.pop()
        start, end = covered[0].start, covered[-1].end
        if len(covered) == 1 and covered[0].lemma in keywords:
            continue
        covered_ids = {word.id for word in covered}
        first, last = min(covered_ids), max(covered_ids)
        anchor_kinds = {
            keywords[word.lemma] for word in sentence.tokens
            if word.lemma in keywords and word.id not in covered_ids
            and ((word.id == first - 1 or word.id == last + 1)
                 or (word.head in covered_ids and word.role in {"appos", "compound", "flat"})
                 or any(item.head == word.id and item.role in {"appos", "compound", "flat", "nmod"} for item in covered))
        }
        span = _span(text, start, end)
        known = prior.get(span.text.casefold(), set())
        kind = next(iter(anchor_kinds)) if len(anchor_kinds) == 1 else None
        if not anchor_kinds:
            kind = _NAMED_TYPES.get(name.label)
        if not anchor_kinds and len(known) == 1:
            kind = next(iter(known))
        if kind is not None:
            entity = _entity(span, kind)
            entities[entity.id] = entity
            previous_end = name.end
    return entities


def _time_spans(text: str, sentence: SyntaxSentence, vocabulary: LanguageVocabulary) -> tuple[SourceGraphSpan, ...]:
    offsets = {(name.start, name.end) for name in sentence.names if name.label in {"DATE", "TIME"}}
    tokens = sentence.tokens
    for index, word in enumerate(tokens):
        raw = text[word.start:word.end]
        if _is_iso_date(raw):
            try:
                date.fromisoformat(raw)
            except ValueError:
                continue
            offsets.add((word.start, word.end))
        elif word.lemma in vocabulary.temporal.split():
            previous = tokens[index - 1] if index else None
            start = previous.start if previous and previous.lemma in vocabulary.time_modifier.split() else word.start
            offsets.add((start, word.end))
    spans = []
    for start, end in sorted(offsets, key=lambda bounds: (bounds[0], -bounds[1])):
        if any(span.start <= start and end <= span.end for span in spans):
            continue
        span = _span(text, start, end)
        if _is_iso_date(span.text):
            try:
                date.fromisoformat(span.text)
            except ValueError:
                continue
        spans.append(span)
    return tuple(spans)


def _is_iso_date(raw: str) -> bool:
    return len(raw) == 10 and raw[4] == raw[7] == "-" and raw[:4].isdigit()


def _unique(entities: Iterable[SourceGraphEntity], kind: SourceEntityKind) -> SourceGraphEntity | None:
    matches = tuple(entity for entity in entities if entity.type == kind)
    return matches[0] if len(matches) == 1 else None


def _static_relationships(
    text: str, clause: SourceGraphSpan, entities: dict[str, SourceGraphEntity],
    sentence: SyntaxSentence, vocabulary: LanguageVocabulary,
) -> Iterable[SourceGraphRelationship]:
    cues: tuple[tuple[SourcePredicate, SourceEntityKind, SourceEntityKind, str], ...] = (
        ("owner", "project", "person", vocabulary.ownership),
        ("reviewer", "project", "person", vocabulary.review),
        ("operator", "service", "team", vocabulary.operate),
        ("member_of", "person", "team", vocabulary.membership),
        ("applies_to", "document", "project", vocabulary.applies),
        ("deadline", "project", "time_expression", vocabulary.deadline),
        ("issued_by", "document", "organization", vocabulary.issue),
        ("issued_on", "document", "time_expression", vocabulary.issue),
    )
    for predicate, subject_kind, object_kind, words in cues:
        anchors = [token for token in sentence.tokens if token.lemma in words.split()]
        if not anchors:
            continue
        head, tail = _unique(entities.values(), subject_kind), _unique(entities.values(), object_kind)
        if head is not None and tail is not None and any(
            _static_role_evidence(predicate, head, tail, anchor, sentence) for anchor in anchors
        ):
            yield _relationship(text, predicate, head, tail, clause)


def _static_role_evidence(
    predicate: SourcePredicate, head: SourceGraphEntity, tail: SourceGraphEntity,
    anchor: SyntaxToken, sentence: SyntaxSentence,
) -> bool:
    if anchor.upos == "VERB" and predicate in {"owner", "operator", "issued_by"}:
        passive = any(word.head == anchor.id and word.relation == "nsubj:pass" for word in sentence.tokens)
        actor_roles = frozenset({"obl:agent"}) if passive else frozenset({"nsubj", "csubj"})
        target_roles = frozenset({"nsubj:pass"}) if passive else frozenset({"obj", "iobj"})
        return _role_evidence(tail, anchor, sentence, actor_roles) and _role_evidence(head, anchor, sentence, target_roles)
    return _role_evidence(head, anchor, sentence) and _role_evidence(tail, anchor, sentence)


def _role_evidence(
    entity: SourceGraphEntity, anchor: SyntaxToken, sentence: SyntaxSentence,
    required: frozenset[str] | None = None,
) -> bool:
    tokens = {word.id: word for word in sentence.tokens}
    modifiers = {"flat", "compound", "appos", "nmod"}
    roles = {"nsubj", "csubj", "obj", "iobj", "obl", "nmod", "advmod"}
    for token in tokens.values():
        if not entity.mention.start <= token.start < token.end <= entity.mention.end:
            continue
        current = token
        for _ in range(3):
            if required is None and (current.id == anchor.id or anchor.head == current.id):
                return True
            if current.head == anchor.id and (
                current.relation in required if required is not None else current.role in roles | modifiers
            ):
                return True
            if required is None and anchor.upos != "VERB" and current.head == anchor.head and current.role in roles:
                return True
            parent = tokens.get(current.head)
            if parent is None or current.role not in modifiers:
                break
            current = parent
    return False


def _event(
    text: str, sentence: SyntaxSentence, vocabulary: LanguageVocabulary, lemmas: frozenset[str],
    times: tuple[SourceGraphSpan, ...],
) -> tuple[SourceGraphEntity, SyntaxToken] | None:
    words = sentence.tokens
    verbs = [word for word in words if word.upos == "VERB" and word.lemma in vocabulary.action.split()]
    nouns = [word for word in words if word.upos == "NOUN" and word.lemma in vocabulary.event_noun.split()]
    candidates = verbs or nouns
    if len(candidates) != 1:
        return None
    trigger = candidates[0]
    if not lemmas.isdisjoint(vocabulary.plan.split()) or "Tense=Fut" in trigger.features:
        state: EventState = "planned"
    elif "Tense=Past" in trigger.features or any("Tense=Past" in word.features for word in words if word.upos == "VERB"):
        state = "completed"
    else:
        return None
    surface = nouns[0] if len(nouns) == 1 and trigger.lemma in vocabulary.light_action.split() else trigger
    event_words = [surface]
    root_roles = {"obj", "compound", "obl", "nmod", "expl"}
    phrase_roles = {"det", "amod", "compound", "flat", "nmod", "case", "appos", "nummod"}
    temporal = set(vocabulary.temporal.split())
    visited = {surface.id}
    for parent in event_words:
        roles = root_roles if parent == surface else phrase_roles
        for word in words:
            is_time = word.lemma in temporal or any(word.start < span.end and span.start < word.end for span in times)
            if word.id not in visited and word.head == parent.id and word.role in roles and not is_time:
                event_words.append(word)
                visited.add(word.id)
    start = min(word.start for word in event_words)
    end = max(word.end for word in event_words)
    return _entity(_span(text, start, end), "event", state), trigger


def extract_parser_source_graph(
    observation: SourceObservation,
    analyze: SyntaxAnalyzer,
    *,
    vocabularies: Mapping[str, LanguageVocabulary] = _VOCABULARIES,
) -> SourceGraphProposal:
    """Generate a candidate graph without an LLM or sentence-pattern matching."""
    language = primary_language(observation.language)
    model_language = {"eng": "en", "spa": "es"}.get(language, language)
    vocabulary = vocabularies.get(model_language)
    if vocabulary is None:
        return SourceGraphProposal(source_id=observation.source_id, language=language, status="unsupported_language")
    capability = DEFAULT_EXTRACTION_LANGUAGE_REGISTRY.resolve(model_language)
    text = observation.text
    entities: dict[str, SourceGraphEntity] = {}
    relationships = []
    prior: dict[str, set[SourceEntityKind]] = {}
    for sentence in analyze(text, model_language):
        words = tuple(word for word in sentence.tokens if word.upos != "PUNCT")
        if not words:
            continue
        clause = _span(text, words[0].start, words[-1].end)
        local = _domain_entities(text, sentence, vocabulary, prior)
        lemmas = frozenset(word.lemma for word in words)
        modality = capability.detect_modality(clause.text) if capability is not None else None
        withhold = (
            observation.modality not in _AFFIRMATIVE or (modality is not None and modality not in _AFFIRMATIVE)
            or not lemmas.isdisjoint(vocabulary.scope_stop.split())
            or any(char in text[sentence.tokens[0].start:sentence.tokens[-1].end] for char in '"“”«»?¿')
            or any(word.features & {"Mood=Cnd", "Polarity=Neg"} for word in words)
        )
        if not withhold:
            times = _time_spans(text, sentence, vocabulary)
            for span in times:
                temporal = _entity(span, "time_expression")
                local.setdefault(temporal.id, temporal)
            relationships.extend(_static_relationships(text, clause, local, sentence, vocabulary))
            proposed_event = _event(text, sentence, vocabulary, lemmas, times)
            if proposed_event is not None and proposed_event[0].id not in local:
                event, trigger = proposed_event
                local[event.id] = event
                planned = event.state == "planned"
                roles: list[tuple[SourceEntityKind, SourcePredicate]] = [
                    ("person", "assigned_to" if planned else "performed_by"),
                    ("time_expression", "scheduled_for" if planned else "occurred_at"),
                ]
                if trigger.lemma in vocabulary.counterparty.split():
                    roles.append(("organization", "counterparty"))
                if trigger.lemma in vocabulary.service_target.split():
                    roles.append(("service", "target"))
                for kind, predicate in roles:
                    target = _unique(local.values(), kind)
                    if target is not None and _role_evidence(target, trigger, sentence):
                        relationships.append(_relationship(text, predicate, event, target, clause))
            if not lemmas.isdisjoint(vocabulary.dependency.split()):
                services = [node for node in local.values() if node.type == "service"]
                if len(services) == 2:
                    anchors = {word.id for word in words if word.lemma in vocabulary.dependency.split()}
                    subject_tokens = {word.id for word in words if word.role == "nsubj" and word.head in anchors}
                    subjects = [
                        node for node in services
                        if any(word.id in subject_tokens or word.head in subject_tokens
                               for word in words if node.mention.start <= word.start and word.end <= node.mention.end)
                    ]
                    if len(subjects) == 1:
                        target = next(node for node in services if node != subjects[0])
                        relationships.append(_relationship(text, "depends_on", subjects[0], target, clause))
        for node in local.values():
            entities.setdefault(node.id, node)
            if node.type in {"project", "service", "team", "document"}:
                prior.setdefault(node.mention.text.casefold(), set()).add(node.type)
    return SourceGraphProposal(
        source_id=observation.source_id, language=language, status="proposed" if entities else "abstained",
        entities=tuple(sorted(entities.values(), key=lambda node: (node.mention.start, node.mention.end))),
        relationships=tuple(dict.fromkeys(relationships)),
    )

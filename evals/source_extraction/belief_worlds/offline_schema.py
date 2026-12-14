"""Induce terminology from earlier source-local observations. All edits are detached trials."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_review import _operands
from memorii.core.semantic_ingestion.grounded_candidates import _term, validate_source
from memorii.core.semantic_ingestion.relationship_candidates import _eligible
from memorii.core.semantic_ingestion.relationship_evidence import bounds, contains
from memorii.core.semantic_ingestion.semantic_typing import _direct


@dataclass(frozen=True)
class Sample:
    result: ExtractionResult
    supported: frozenset[str]
    properties: tuple[dict, ...]


@dataclass(frozen=True)
class Witness:
    source: SourceReference
    span: SourceSpan


Term = tuple[str, ...]
Vocabulary = dict[Term, tuple[Witness, Witness]]


def _key(name: str) -> str:
    return _term(name).casefold()


def _pair(rows: list[Witness]) -> tuple[Witness, Witness] | None:
    for a, b in combinations(rows, 2):
        x, y = a.source, b.source
        if (x.actor_id != y.actor_id and x.source_id != y.source_id and x.origin and y.origin
                and x.origin.origin_id != y.origin.origin_id):
            return a, b
    return None


def _surface(span: SourceSpan, sentences: tuple[SyntaxSentence, ...]) -> str | None:
    # Exact full surface only. Never pool pronouns or infer identity from a shared name.
    tokens = [t for sentence in sentences for t in sentence.tokens if span.start <= t.start and t.end <= span.end]
    if tokens and any(t.upos in {"PROPN", "NOUN"} for t in tokens):
        return span.quote.casefold()
    return None


class SchemaHistory:
    """Store source witnesses, never treating repeated samples of one message as corroboration."""

    def __init__(self) -> None:
        self._uses: dict[Term, list[Witness]] = defaultdict(list)
        self._seen: set[str] = set()

    def prior(self, message: SourceMessage) -> Vocabulary:
        out = {}
        for term, rows in self._uses.items():
            prior = [w for w in rows if w.source.scope == message.scope and w.source.language == message.language
                     and w.source.observed_at < message.observed_at and w.source.source_id != message.source_id
                     and w.source.origin and message.origin
                     and w.source.origin.origin_id != message.origin.origin_id]
            if support := _pair(prior):
                out[term] = support
        return out

    def candidate_counts(self) -> dict[str, int]:
        """Include single origins only in diagnostics, never the reusable vocabulary."""
        return dict(Counter(key[0] for key in self._uses))

    def learn(self, message: SourceMessage, syntax: tuple[SyntaxSentence, ...], samples: tuple[Sample, ...]) -> None:
        source = SourceReference.from_message(message)
        if not _direct(source):
            return
        if message.source_id in self._seen:
            raise ValueError("Repeated history source")
        observations: dict[Term, SourceSpan] = {}
        for sentence in syntax:
            for token in sentence.tokens:
                if token.upos == "NOUN" and token.lemma.isalpha():
                    observations["head", token.lemma.casefold()] = SourceSpan(
                        start=token.start, end=token.end, quote=message.text[token.start:token.end],
                    )
        for sample in samples:
            result = sample.result
            validate_source(message, result)
            names = {}
            for entity in result.entities:
                if entity.proposed_type is None:
                    continue
                term = _key(entity.proposed_type)
                names[entity.reference] = term
                observations["class", term] = entity.span
                if surface := _surface(entity.span, syntax):
                    observations["surface", surface, term] = entity.span
            for edge in result.relationships:
                if (edge.member_id not in sample.supported or edge.basis != "direct"
                        or edge.polarity != "positive" or edge.modality != "asserted"
                        or not _operands(edge, result.entities, message.text)):
                    continue
                predicate = _key(edge.predicate)
                observations["predicate", predicate] = edge.span
                if edge.subject in names and edge.object in names:
                    observations["role", names[edge.subject], predicate, names[edge.object]] = edge.span
            for prop in sample.properties:
                if (prop["modality"], prop["polarity"], prop["attribution"]) != ("asserted", "positive", None):
                    continue
                owner = prop["owner"]
                if type(owner) is not int or not 1 <= owner <= len(result.entities):
                    raise ValueError("Unbound property owner")
                entity = result.entities[owner - 1]
                proof, value = (SourceSpan.model_validate(prop[key]) for key in ("evidence", "value"))
                if (not contains(proof, entity.span) or not contains(proof, value)
                        or any(message.text[s.start:s.end] != s.quote for s in (proof, value))):
                    raise ValueError("Unbound scalar property")
                if entity.reference in names:
                    observations["field", names[entity.reference], _key(prop["field"])] = proof
        self._seen.add(message.source_id)
        for key, span in observations.items():
            self._uses[key].append(Witness(source, span))


Similarity = Callable[[str, str], float | None]


def nearest(name: str, terms: set[str], similarity: Similarity) -> tuple[str, float] | None:
    """Prefer abstention to resolving a tie between related terms."""
    if name.casefold() in terms:
        return None
    scores = sorted(((score, term) for term in sorted(terms)
                     if (score := similarity(name, term)) is not None), reverse=True)
    if not scores or scores[0][0] < 0.70 or (len(scores) > 1 and scores[0][0] - scores[1][0] < 0.10):
        return None
    return scores[0][1], scores[0][0]


def project(message: SourceMessage, result: ExtractionResult, syntax: tuple[SyntaxSentence, ...],
            prior: Vocabulary, *, history: bool, similarity: Similarity | None) -> tuple[ExtractionResult, list[dict]]:
    validate_source(message, result)
    entities, links = list(result.entities), list(result.relationships)
    changes = []
    if not _direct(result.source):
        return result, changes
    for i in _eligible(result, message.text).values():
        entity = entities[i]
        if entity.type_assessment.status != "insufficient" or entity.existence.status == "disputed":
            continue
        surface = _surface(entity.span, syntax)
        choices = {k[2]: witnesses for k, witnesses in prior.items() if k[:2] == ("surface", surface)}
        name = entity.proposed_type
        term = _term(name) if name and similarity else name
        sources = ()
        if history and len(choices) == 1:
            selected, pair = next(iter(choices.items()))
            term = selected
            sources = tuple(w.source.source_id for w in pair)
        if name != term:
            entities[i] = entity.model_copy(update={"proposed_type": term})
            changes.append({"member": entity.member_id, "span": bounds(entity.span), "before": name,
                            "after": term, "witnesses": sources})
        if similarity and term:
            match = nearest(term, {k[1] for k in prior if k[0] in ("head", "class")}, similarity)
            if match:
                changes.append({"member": entity.member_id, "review_only": match[0],
                                "before": term, "similarity": match[1]})
    if similarity:
        for i, link in enumerate(links):
            if not _operands(link, result.entities, message.text):
                continue
            name = _term(link.predicate)
            if name != link.predicate:
                links[i] = link.model_copy(update={"predicate": name})
                changes.append({"member": link.member_id, "before": link.predicate, "after": name})
            match = nearest(name, {k[1] for k in prior if k[0] == "predicate"}, similarity)
            if match:
                changes.append({"member": link.member_id, "review_only": match[0],
                                "before": name, "similarity": match[1]})
    view = result.model_copy(update={"entities": tuple(entities), "relationships": tuple(links)})
    validate_source(message, view)
    return view, changes


def simulate_neighbors(message: SourceMessage, view: ExtractionResult, edits: list[dict]) -> ExtractionResult:
    """Estimate the risk of trusting vector suggestions. Never feed this into history or verification."""
    advice = {edit["member"]: edit["review_only"] for edit in edits if "review_only" in edit}
    entities = list(view.entities)
    for index in _eligible(view, message.text).values():
        entity = entities[index]
        if entity.member_id in advice:
            if entity.type_assessment.status != "insufficient" or entity.existence.status == "disputed":
                raise ValueError("Protected entity suggested for alignment")
            entities[index] = entity.model_copy(update={"proposed_type": advice.pop(entity.member_id)})
    links = list(view.relationships)
    for index, edge in enumerate(links):
        if edge.member_id in advice and _operands(edge, view.entities, message.text):
            links[index] = edge.model_copy(update={"predicate": advice.pop(edge.member_id)})
    if advice:
        raise ValueError("Unknown or protected semantic suggestion")
    result = view.model_copy(update={"entities": tuple(entities), "relationships": tuple(links)})
    validate_source(message, result)
    return result

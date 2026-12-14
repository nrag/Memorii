"""Detached occurrence and semantic proposals from unassisted, source-local readings."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence
from memorii.core.semantic_ingestion.belief_entity_business_evidence import (
    declared_operand_type,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    RelationshipProposal,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_prompts import (
    EntityNormalization,
    Normalization,
    RelationshipNormalization,
)
from memorii.core.semantic_ingestion.context_review import _operands
from memorii.core.semantic_ingestion.grounded_candidates import _term, validate_source
from memorii.core.semantic_ingestion.relationship_candidates import (
    _ordinal,
    prepare_catalogue,
)
from memorii.core.semantic_ingestion.relationship_evidence import bounds, contains
from memorii.core.semantic_ingestion.relationship_guidance import prepare_refinement
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
    Link,
    LinkReply,
)
from memorii.core.semantic_ingestion.semantic_typing import _direct

from .offline_schema import Sample, Witness, _pair


@dataclass(frozen=True)
class Readings:
    flat: tuple[Sample, ...]
    situations: tuple[Sample, ...]

    def validate(self, source: SourceMessage) -> None:
        for sample in (*self.flat, *self.situations):
            validate_source(source, sample.result)
            if not sample.supported <= {r.member_id for r in sample.result.relationships}:
                raise ValueError("Unbound screening decision")


def _span(text: str, start: int, end: int) -> SourceSpan:
    return SourceSpan(start=start, end=end, quote=text[start:end])


def _core(text: str, span: SourceSpan, syntax: tuple[SyntaxSentence, ...]) -> SourceSpan:
    # Only remove an attached determiner. Never collapse two nominal heads or copy a reference.
    for sentence in syntax:
        tokens = [t for t in sentence.tokens if span.start <= t.start and t.end <= span.end]
        if (len(tokens) > 1 and tokens[0].start == span.start and tokens[-1].end == span.end
                and tokens[0].role == "det" and tokens[0].head in {t.id for t in tokens[1:]}
                and tokens[0].end <= tokens[1].start and not text[tokens[0].end:tokens[1].start].strip()
                and any(t.upos in {"NOUN", "PROPN"} for t in tokens[1:])):
            return _span(text, tokens[1].start, span.end)
    return span


def _unique(values: set[str]) -> str | None:
    return next(iter(values)) if len(values) == 1 else None


def _mentions(message: SourceMessage, base: ExtractionResult, syntax: tuple[SyntaxSentence, ...],
              readings: Readings, *, selective: bool) -> tuple[ExtractionResult, dict]:
    observed = tuple(e.span for e in base.entities)
    evidence: dict[SourceSpan, set[str]] = defaultdict(set)
    exact: dict[SourceSpan, set[str]] = defaultdict(set)
    types: dict[SourceSpan, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for family, samples in (("flat", readings.flat), ("situations", readings.situations)):
        for sample in samples:
            for entity in sample.result.entities:
                core = _core(message.text, entity.span, syntax)
                evidence[core].add(family)
                exact[entity.span].add(family)
                if entity.proposed_type:
                    types[core][_term(entity.proposed_type).casefold()].add(family)
    for parent in observed:
        core = _core(message.text, parent, syntax)
        if core != parent:
            evidence[core].add("boundary")
    for sentence in syntax:
        for name in sentence.names:
            evidence[_span(message.text, name.start, name.end)].add("named")
    for obs in base.source_evidence:
        if obs.business_statement:
            for role in obs.business_statement.roles:
                if name := declared_operand_type(role):
                    evidence[role.span].add("field")
                    types[role.span][name].add("field")
        for binding in obs.roles:
            evidence[binding.span].add("role")

    proposals, trace = [], []
    for span in sorted((s for s in evidence if s not in observed), key=bounds):
        if not any(contains(p, span) or contains(span, p) for p in observed):
            continue
        reasons = evidence[span]
        if not (reasons & {"boundary", "field", "role"} or len(reasons) >= 2):
            continue
        # Applying one boundary operation to multiple readings is still just one signal.
        if selective and (not reasons & {"named", "field", "role", "boundary"} or not exact[span]):
            continue
        ordinal = _ordinal(message.text, span)
        if not ordinal or len(span.quote) > 1024:
            raise ValueError("Unrepresentable occurrence")
        label = _unique({key for key, sources in types[span].items() if len(sources) > 1 or "field" in sources})
        proposals.append(CatalogueMention(quote=span.quote, occurrence=ordinal, label=label))
        trace.append({"span": bounds(span), "signals": sorted(reasons), "exact_readings": sorted(exact[span]),
                      "type": label})
    batch = prepare_catalogue(message, base, (), ())
    formed = batch.bind(CatalogueReply(mentions=proposals[:64]))
    validate_source(message, formed.expanded)
    return formed.expanded, {"suggested": trace, "omitted": max(0, len(trace)-64),
                              "rejections": formed.rejections, "added": len(formed.expanded.entities)-len(base.entities)}


@dataclass(frozen=True)
class Context:
    left: SourceSpan
    right: SourceSpan
    clause: SourceSpan
    polarity: str
    modality: str
    speaker: SourceSpan | None


Signature = tuple[str, str, str]


def _signature(message: SourceMessage, view: ExtractionResult, row: RelationshipProposal) -> Signature | None:
    pair = _operands(row, view.entities, message.text)
    if not pair or row.polarity != "positive" or row.modality != "asserted":
        return None
    left, right = pair[0].proposed_type, pair[1].proposed_type
    if not left or not right:
        return None
    return _term(left).casefold(), _term(row.predicate).casefold(), _term(right).casefold()


@dataclass(frozen=True)
class Paraphrase:
    signature: Signature
    alternative: str
    witness: Witness


class PredicateHistory:
    """Align two renderings of one grounded assertion, then seek replication elsewhere."""

    def __init__(self) -> None:
        self.examples: list[Paraphrase] = []

    def learn(self, message: SourceMessage, readings: Readings) -> None:
        readings.validate(message)
        grouped: dict[tuple[Context, str, str], dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        for family, samples in (("flat", readings.flat), ("situations", readings.situations)):
            for sample in samples:
                if (not _direct(sample.result.source) or not message.origin
                        or message.origin.source_class != message.source_class):
                    continue
                for row in sample.result.relationships:
                    ctx = _context(message, sample.result, row)
                    sig = _signature(message, sample.result, row)
                    if ctx and sig and row.member_id in sample.supported:
                        grouped[ctx, sig[0], sig[2]][sig[1]].add(family)
        for (ctx, left, right), names in grouped.items():
            preferred = _unique({name for name, families in names.items() if len(families) == 2})
            if preferred and len(names) == 2:
                other, = names.keys() - {preferred}
                self.examples.append(Paraphrase((left, other, right), preferred,
                                                Witness(readings.flat[0].result.source, ctx.clause)))

    def lookup(self, message: SourceMessage, view: ExtractionResult, row: RelationshipProposal,
               proposed: str) -> list[str]:
        signature = _signature(message, view, row)
        if not signature or not message.origin:
            return []
        prior = [p for p in self.examples if p.signature == signature and p.witness.source.origin
                 and p.witness.source.scope == message.scope and p.witness.source.language == message.language
                 and p.witness.source.observed_at < message.observed_at
                 and p.witness.source.source_id != message.source_id
                 and p.witness.source.origin.origin_id != message.origin.origin_id]
        if {p.alternative for p in prior} != {proposed.casefold()}:
            return []
        pair = _pair([p.witness for p in prior])
        return [p.source.source_id for p in pair] if pair else []


def _context(message: SourceMessage, view: ExtractionResult, row: RelationshipProposal) -> Context | None:
    pair = _operands(row, view.entities, message.text)
    if not pair or row.qualifiers or row.interval.precision != "unknown" or row.basis != "direct" or row.attributed_to:
        return None
    return Context(pair[0].span, pair[1].span, row.span, row.polarity, row.modality, row.attribution_span)


def _nominations(message: SourceMessage, readings: Readings) -> dict[Context, RelationshipProposal]:
    # Two renderings are advice about terminology, never independent factual witnesses.
    votes: dict[Context, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    rows = {}
    for family, samples in (("flat", readings.flat), ("situations", readings.situations)):
        for sample in samples:
            for row in sample.result.relationships:
                ctx = _context(message, sample.result, row)
                if ctx and row.member_id in sample.supported:
                    name = _term(row.predicate).casefold()
                    votes[ctx][name].add(family)
                    rows[ctx, name] = row
    result = {}
    for ctx, names in votes.items():
        agreed = _unique({name for name, families in names.items() if len(families) == 2})
        if agreed and len(names) == 1:
            result[ctx] = rows[ctx, agreed]
    return result


def _anchored_forms(message: SourceMessage, syntax: tuple[SyntaxSentence, ...],
                    clause: SourceSpan, predicate: str) -> tuple[str, ...] | None:
    """Do not infer equivalence from two claims merely sharing their endpoints."""
    names: dict[str, set[str]] = defaultdict(set)
    for sentence in syntax:
        for token in sentence.tokens:
            if (token.upos == "VERB" and clause.start <= token.start < token.end <= clause.end
                    and token.lemma.isalpha()):
                lemma = token.lemma.casefold()
                names[message.text[token.start:token.end].casefold()].add(lemma)
                names[lemma].add(lemma)
    terms = _term(predicate).casefold().split("_")
    anchors = [_unique(names[term]) for term in terms if term in names]
    if len(anchors) != 1 or not anchors[0]:
        return None
    return tuple(anchors[0] if term in names else term for term in terms)


def _normalize(message: SourceMessage, view: ExtractionResult, readings: Readings,
               syntax: tuple[SyntaxSentence, ...], history: PredicateHistory) -> tuple[ExtractionResult, dict]:
    choices = _nominations(message, readings)
    batch = prepare_refinement(message, view, (), ())
    contexts = [_context(message, view, row) for row in view.relationships]
    counts = Counter(contexts)
    edits, unresolved, witnesses = {}, [], {}
    for i in batch.relationships:
        ctx = contexts[i]
        if ctx and counts[ctx] == 1 and ctx in choices:
            name = _term(choices[ctx].predicate)
            original = view.relationships[i]
            if name.casefold() != original.predicate.casefold():
                known = _anchored_forms(message, syntax, ctx.clause, original.predicate)
                prior = history.lookup(message, view, original, name)
                if prior or known and known == _anchored_forms(message, syntax, ctx.clause, name):
                    edits[i] = name
                    witnesses[i] = prior
                else:
                    unresolved.append({"member": original.member_id, "original": original.predicate, "alternative": name})
    normalized = batch.normalize(Normalization(
        entities=[EntityNormalization(index=j, label=None) for j in range(1, len(batch.entities)+1)],
        relationships=[RelationshipNormalization(index=j, label=edits.get(i), reverse=False)
                       for j, i in enumerate(batch.relationships, 1)],
    )).normalized

    # A corroborated missing role must bind on its own. Never redirect an old edge to a nested span.
    catalogue = prepare_catalogue(message, normalized, (), ()).bind(CatalogueReply(mentions=[]))
    editable = {view.entities[i].member_id for i in batch.entities}
    slots = {s.span: i for i, s in enumerate(catalogue.slots, 1) if s.member_id in editable}
    links = []
    for ctx, row in choices.items():
        if ctx in counts or ctx.left not in slots or ctx.right not in slots:
            continue
        if any(c and (c.left, c.right) in ((ctx.left, ctx.right), (ctx.right, ctx.left)) for c in contexts):
            continue
        ordinal = _ordinal(message.text, ctx.clause)
        if not ordinal:
            raise ValueError("Unbound clause")
        links.append(Link(subject=slots[ctx.left], object=slots[ctx.right], predicate=_term(row.predicate),
                          evidence=ctx.clause.quote, occurrence=ordinal, polarity=row.polarity,
                          modality=row.modality, attribution=None))
    trial = catalogue.bind(LinkReply(relationships=links[:48]))
    validate_source(message, trial.combined)
    return trial.combined, {
        "agreed_contexts": len(choices), "unresolved_equivalence": unresolved, "edits": [
            {"member": view.relationships[i].member_id, "original": view.relationships[i].predicate, "proposed": name,
             "witnesses": witnesses[i]}
            for i, name in edits.items()],
        "added": [{"member": x.member_id, "predicate": x.predicate, "citation": bounds(x.span),
                   "subject": x.subject.entity_id, "object": x.object.model_dump(mode="json"),
                   "polarity": x.polarity, "modality": x.modality} for x in trial.new_links],
        "omitted": max(0, len(links)-48),
        "rejections": trial.rejections,
    }


@dataclass(frozen=True)
class Variants:
    mentions: ExtractionResult
    selective: ExtractionResult
    meanings: ExtractionResult
    combined: ExtractionResult
    details: dict


class OccurrenceTrial:
    def __init__(self) -> None:
        self.history = PredicateHistory()

    def extract(self, message: SourceMessage, base: ExtractionResult, syntax: tuple[SyntaxSentence, ...],
                readings: Readings) -> Variants:
        validate_source(message, base)
        readings.validate(message)
        if not _direct(base.source) or not message.origin or message.origin.source_class != message.source_class:
            return Variants(base, base, base, base, {"abstained": "indirect_source"})
        mentions, spans = _mentions(message, base, syntax, readings, selective=False)
        selective, focused = _mentions(message, base, syntax, readings, selective=True)
        meanings, roles = _normalize(message, base, readings, syntax, self.history)
        combined, both = _normalize(message, selective, readings, syntax, self.history)
        return Variants(mentions, selective, meanings, combined, {
            "mentions": spans, "selective": focused, "meanings": roles, "combined": both,
        })

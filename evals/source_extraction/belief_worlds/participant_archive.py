"""Offline controls from source-only proposals. These cannot predict the new model's votes."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    ExtractionResult,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.grounded_candidates import _term, validate_source
from memorii.core.semantic_ingestion.participant_typing import ContextualTyping
from memorii.core.semantic_ingestion.relationship_candidates import _ordinal
from memorii.core.semantic_ingestion.relationship_evidence import bounds, contains
from memorii.core.semantic_ingestion.relationship_prompts import (
    ContextualTypingDecision,
    ContextualTypingReply,
    DiscoveredParticipant,
    DiscoveredProposition,
    ParticipantDiscoveryReply,
)
from memorii.core.semantic_ingestion.schema_population import BusinessSchema

from .candidate_inputs import _read
from .offline_comparison import _pinned, _sample


def _occurrence(message: SourceMessage, span: SourceSpan) -> int:
    position = _ordinal(message.text, span)
    if position is None:
        raise ValueError("Archive contains a nonliteral occurrence")
    return position


@dataclass(frozen=True)
class Proxy:
    discovery: str
    votes: dict[SourceSpan, tuple[str, SourceSpan]]

    def decisions(self, plan: ContextualTyping) -> str:
        choices = {c.name: i for i, c in enumerate(plan.classes, 1)}
        rows = []
        for i, span in enumerate(plan.mentions, 1):
            if span in self.votes:
                label, proof = self.votes[span]
                rows.append(ContextualTypingDecision(
                    index=i, choice=choices[label], evidence=proof.quote,
                    occurrence=_occurrence(plan.message, proof)))
            else:
                rows.append(ContextualTypingDecision(index=i, choice=None, evidence=None, occurrence=None))
        return ContextualTypingReply(decisions=rows).model_dump_json()


def _proxy(message: SourceMessage, views: tuple[ExtractionResult, ...], schema: BusinessSchema) -> Proxy:
    # Recover participants of literal proposals and independently repeated isolated mentions.
    # Do not consult reviewed mentions, classification decisions or graph answers.
    presence: dict[SourceSpan, set[int]] = defaultdict(set)
    types: dict[SourceSpan, set[str]] = defaultdict(set)
    roles: dict[SourceSpan, list[tuple[SourceSpan, str, bool]]] = defaultdict(list)
    for origin, view in enumerate(views):
        validate_source(message, view)
        local: dict[EntityReference, set[SourceSpan]] = defaultdict(set)
        for e in view.entities:
            presence[e.span].add(origin)
            if e.proposed_type:
                types[e.span].add(_term(e.proposed_type).casefold())
            if e.reference is not None:
                local[e.reference].add(e.span)
        for link in view.relationships:
            if not isinstance(link.object, EntityReference):
                continue
            for ref, outgoing in ((link.subject, True), (link.object, False)):
                for span in local[ref]:
                    if contains(link.span, span):
                        roles[span].append((link.span, link.predicate, outgoing))

    signatures: dict[tuple[str, bool], set[str]] = defaultdict(set)
    for name, obj in schema.objects.items():
        for field, targets in obj.references.items():
            signatures[_term(field).casefold(), True].add(name)
            signatures[_term(field).casefold(), False].update(targets)
    names = {_term(name).casefold(): name for name in schema.objects}
    votes = {}
    groups: dict[SourceSpan, list[DiscoveredParticipant]] = defaultdict(list)
    for span in sorted(presence, key=bounds):
        hints = roles[span]
        # An exact prior name or a uniquely compatible directed field can nominate a type.
        evidence = {names[n]: span for n in types[span] if n in names}
        for proof, predicate, outgoing in hints:
            possible = signatures[_term(predicate).casefold(), outgoing]
            if len(possible) == 1:
                evidence[next(iter(possible))] = proof
        if len(evidence) == 1:
            votes[span] = next(iter(evidence.items()))
        if not hints and len(presence[span]) < 2:
            continue
        proof, role, _ = min(hints, key=lambda h: len(h[0].quote), default=(span, "participant", False))
        label = next(iter(types[span])) if len(types[span]) == 1 else None
        groups[proof].append(DiscoveredParticipant(
            quote=span.quote, occurrence=_occurrence(message, span), role=role, label=label))
    propositions = [DiscoveredProposition(evidence=p.quote, occurrence=_occurrence(message, p),
                                          participants=group[i:i + 16])
                    for p, group in groups.items() for i in range(0, len(group), 16)]
    return Proxy(ParticipantDiscoveryReply(propositions=propositions).model_dump_json(), votes)


def archived(base: Path, messages: dict[str, SourceMessage], baseline: dict[str, ExtractionResult],
             flat: dict[str, ExtractionResult], digest: str, schema: BusinessSchema) -> dict[str, Proxy]:
    saved = _read(_pinned(base / "direct-situations.wa536zyf/comparison.json", digest))
    if saved["sources"] != {k: m.digest for k, m in messages.items()}:
        raise ValueError("Different discovery sources")
    return {k: _proxy(m, (baseline[k], flat[k], _sample(m, saved["cases"][k]["joint"]).result), schema)
            for k, m in messages.items()}

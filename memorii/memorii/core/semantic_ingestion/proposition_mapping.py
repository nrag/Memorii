"""Source-local assertion mapping. Prior references are proposals, never committed merges."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .belief_entity_contracts import SourceSpan
from .context_prompts import _decode
from .participant_typing import _position
from .relationship_evidence import contains, literal_span
from .relationship_prompts import (
    FieldReference,
    FieldValue,
    PopulationReply,
    PropositionMappingReply,
)
from .schema_population import SchemaPopulation


@dataclass(frozen=True)
class Proposition:
    proof: SourceSpan
    participants: tuple[tuple[SourceSpan, str], ...]


@dataclass(frozen=True)
class PriorCandidate:
    quote: str
    label: str
    speaker: int
    predicates: tuple[str, ...]


@dataclass(frozen=True)
class MappedProposals:
    population: PopulationReply
    references: tuple[int, ...]
    values: tuple[int, ...]
    rejected: tuple[tuple[int, str], ...]
    # Pairs index the current catalogue and the scoped prior view respectively.
    identities: tuple[tuple[int, int], ...]
    value_edits: tuple[tuple[int, int, int], ...]


def cited_value(source: str, value: FieldValue) -> tuple[SourceSpan, int] | None:
    """Keep a valid occurrence or recover a unique literal inside the original proof."""
    proof = literal_span(source, value.evidence, value.occurrence)
    if proof is None or not value.value.strip():
        return None
    found = []
    for i, match in enumerate(re.finditer(re.escape(value.value), source), 1):
        start, end = match.span()
        if start < proof.start or end > proof.end:
            continue
        if value.value.isdecimal() and (source[max(0, start - 1):start].isdecimal()
                                        or source[end:end + 1].isdecimal()):
            continue
        candidate = SourceSpan(start=start, end=end, quote=match.group()), i
        if i == value.value_occurrence:
            return candidate
        found.append(candidate)
    return found[0] if len(found) == 1 else None


@dataclass(frozen=True)
class PropositionMapping:
    compiler: SchemaPopulation
    propositions: tuple[Proposition, ...]
    speaker: int
    prior: tuple[PriorCandidate, ...]

    def observation(self) -> dict[str, object]:
        message = self.compiler.message
        propositions = []
        for i, p in enumerate(self.propositions, 1):
            if any(not contains(p.proof, span) for span, _ in p.participants):
                raise ValueError("Participant outside proposition")
            propositions.append({
                "index": i, "evidence": p.proof.quote, "occurrence": _position(message, p.proof),
                "participants": [{"quote": s.quote, "occurrence": _position(message, s), "role": role}
                                 for s, role in p.participants],
            })
        return {**self.compiler.observation(), "speaker": self.speaker, "propositions": propositions,
                "prior": [{"index": i, "quote": p.quote, "label": p.label, "speaker": p.speaker,
                           "predicates": list(p.predicates)} for i, p in enumerate(self.prior, 1)]}

    def bind(self, text: str) -> MappedProposals:
        data = PropositionMappingReply.model_validate(_decode(text))
        unresolved = [p.proposition for p in data.unresolved]
        mapped = {p.proposition for p in (*data.references, *data.values)}
        if sorted([*mapped, *unresolved]) != list(range(1, len(self.propositions) + 1)):
            raise ValueError("Every proposition needs a mapping or one explicit abstention")
        slots = self.compiler._empty().catalogue.slots
        source = self.compiler.message.text
        identities: dict[int, int] = {}
        for match in data.identities:
            if match.mention in identities or match.mention > len(slots) or match.prior > len(self.prior):
                raise ValueError("Invalid or repeated identity choice")
            local = slots[match.mention - 1]
            proof = literal_span(source, match.evidence, match.occurrence)
            if (not proof or not contains(proof, local.span) or proof.quote.strip() == local.span.quote.strip()
                    or local.proposed_type != self.prior[match.prior - 1].label):
                raise ValueError("Identity requires a compatible, cited local mention")
            identities[match.mention] = match.prior

        rejected: list[tuple[int, str]] = []

        def aligned(index: int, evidence: str, occurrence: int, operands: tuple[SourceSpan, ...]) -> bool:
            seed = literal_span(source, evidence, occurrence)
            statement = self.propositions[index - 1].proof
            if seed is None or not (seed.start < statement.end and statement.start < seed.end):
                rejected.append((index, "unbound_proposition_evidence"))
                return False
            if not any(contains(statement, operand) for operand in operands):
                rejected.append((index, "no_participant_in_proposition"))
                return False
            return True

        refs = [r for r in data.references if aligned(
            r.proposition, r.evidence, r.occurrence,
            tuple(slots[i - 1].span for i in (r.owner, r.target) if i <= len(slots)))]
        # A property may refer back to an earlier owner. Its literal value must occur
        # in this proposition, and the final bound proof must still contain both.
        values = []
        edits = []
        for number, value in enumerate(data.values, 1):
            literal = cited_value(source, value)
            if literal is None:
                rejected.append((value.proposition, "unbound_or_ambiguous_value"))
                continue
            span, occurrence = literal
            if aligned(value.proposition, value.evidence, value.occurrence, (span,)):
                if occurrence != value.value_occurrence:
                    edits.append((number, value.value_occurrence, occurrence))
                values.append(value.model_copy(update={"value_occurrence": occurrence}))
        # The source binder must still check slots, both endpoints, speaker and literal values.
        reply = PopulationReply(
            references=[FieldReference.model_validate(r.model_dump(exclude={"proposition"})) for r in refs],
            values=[FieldValue.model_validate(v.model_dump(exclude={"proposition"})) for v in values],
        )
        return MappedProposals(reply, tuple(r.proposition for r in refs), tuple(v.proposition for v in values),
                               tuple(rejected), tuple(identities.items()), tuple(edits))

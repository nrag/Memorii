"""Offline-only projection of frozen source proposals onto discovered propositions."""
from __future__ import annotations

from collections import Counter

from memorii.core.semantic_ingestion.participant_typing import _position
from memorii.core.semantic_ingestion.proposition_mapping import (
    PropositionMapping,
    cited_value,
)
from memorii.core.semantic_ingestion.relationship_evidence import contains, literal_span
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    FieldValue,
    PropositionMappingReply,
)

from .proposition_archive import Inputs


def project(inputs: Inputs, plan: PropositionMapping) -> tuple[PropositionMappingReply, dict[str, int]]:
    reply = inputs.offline_reply
    if reply is None or inputs.original.message != plan.compiler.message:
        raise ValueError("Projection requires a pinned same-source response")
    current = plan.compiler
    text = current.message.text
    slots = current._empty().catalogue.slots
    positions = {}
    for i, old in enumerate(inputs.original._empty().catalogue.slots, 1):
        exact = [j for j, e in enumerate(slots, 1) if e.proposed_type == old.proposed_type and e.span == old.span]
        matching = exact or [j for j, e in enumerate(slots, 1)
                             if e.proposed_type == old.proposed_type and contains(old.span, e.span)]
        if len(matching) == 1:
            positions[i] = matching[0]
    offered = {field: i for i, field in enumerate(current.fields, 1)}
    losses: Counter[str] = Counter()
    covered = set()

    def assign(row: FieldReference | FieldValue) -> list[dict]:
        field = inputs.original._slot(row.owner, row.slot)
        seed = literal_span(text, row.evidence, row.occurrence)
        names = ["owner"]
        if isinstance(row, FieldReference):
            names.append("target")
        if row.attribution is not None:
            names.append("attribution")
        if field not in offered or any(getattr(row, name) not in positions for name in names):
            losses["missing_operand_or_slot"] += 1
            return []
        if seed is None:
            losses["nonliteral_evidence"] += 1
            return []
        updates = {name: positions[getattr(row, name)] for name in names}
        arguments = [slots[index - 1].span for name, index in updates.items() if name != "attribution"]
        if isinstance(row, FieldValue):
            value = cited_value(text, row)
            if value is None:
                losses["unbound_or_ambiguous_value"] += 1
                return []
            arguments = [value[0]]
        options = []
        for i, p in enumerate(plan.propositions, 1):
            overlap = min(seed.end, p.proof.end) - max(seed.start, p.proof.start)
            count = sum(contains(p.proof, a) for a in arguments)
            if overlap > 0 and count:
                options.append(((count, overlap, -len(p.proof.quote)), i))
        if not options:
            losses["no_grounded_proposition"] += 1
            return []
        _, chosen = max(options)
        covered.add(chosen)
        return [{**row.model_dump(), **updates, "proposition": chosen, "slot": offered[field]}]

    refs = [r for field in reply.references for r in assign(field)]
    values = [r for value in reply.values for r in assign(value)]
    abstentions = [{"proposition": i, "reason": "insufficient"}
                   for i in range(1, len(plan.propositions) + 1) if i not in covered]
    # Nominate only when the same typed quote and a common incident predicate
    # support a single prior occurrence. These suggestions carry no authority.
    identities = []
    for i, slot in enumerate(slots, 1):
        names = {current.fields[r["slot"] - 1].name for r in refs if i in (r["owner"], r["target"])}
        candidates = [j for j, prev in enumerate(plan.prior, 1) if prev.quote == slot.span.quote
                      and prev.label == slot.proposed_type]
        proofs = [p.proof for p in plan.propositions if p.proof != slot.span and contains(p.proof, slot.span)]
        if len(candidates) == 1 and proofs and names.intersection(plan.prior[candidates[0] - 1].predicates):
            proof = min(proofs, key=lambda s: len(s.quote))
            identities.append({"mention": i, "prior": candidates[0], "evidence": proof.quote,
                               "occurrence": _position(current.message, proof)})
    return PropositionMappingReply.model_validate({
        "references": refs, "values": values, "unresolved": abstentions, "identities": identities}), dict(losses)

"""Detached interventions on a predicted, source-local catalogue. No scoring inputs."""

from __future__ import annotations

from dataclasses import replace

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
from memorii.core.semantic_ingestion.context_prompts import _decode
from memorii.core.semantic_ingestion.mention_grouping import MentionGrouping
from memorii.core.semantic_ingestion.proposition_mapping import cited_value
from memorii.core.semantic_ingestion.referent_fields import FieldExamination
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldValue,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import SchemaPopulation

from .diagnostic_requests import DirectDiagnostic, Result
from .population_binding import _accepted
from .referent_recovery import PAGE_SIZE

GROUP = "group_mentions"


def grouping_request(plan: MentionGrouping) -> DirectDiagnostic:
    def bind(raw: str) -> Result:
        return Result(plan.bind(raw), None, {"reply": _decode(raw)})

    return DirectDiagnostic(plan.message, GROUP, plan.observation(), bind)


def missing_pages(compiler: SchemaPopulation, joint: PopulationReply, bound: Result) -> list[FieldExamination]:
    """Ask about every still open directed triple, including siblings of a bound target."""
    accepted = _accepted(bound)
    occupied = {(r.owner, r.slot, r.target) for i, r in enumerate(joint.references, 1)
                if ("reference", i) in accepted}
    missing = []
    for page in FieldExamination.pages(compiler):
        for q in page.questions:
            targets = tuple(t for t in q.targets if (q.owner, q.slot, t) not in occupied)
            if targets:
                missing.append(replace(q, targets=targets))
    return [FieldExamination(compiler, tuple(missing[i:i + PAGE_SIZE]))
            for i in range(0, len(missing), PAGE_SIZE)]


def scalar_plan(compiler: SchemaPopulation) -> SchemaPopulation:
    return replace(compiler, fields=tuple(f for f in compiler.fields if f.scalar is not None))


def value_request(compiler: SchemaPopulation, view: ExtractionResult) -> DirectDiagnostic:
    """Show only scalar slots. Translate their ordinals back before normal evidence binding."""
    reduced = scalar_plan(compiler)
    slots = {field: i for i, field in enumerate(compiler.fields, 1)}

    def bind(raw: str) -> Result:
        reply = PopulationReply.model_validate(_decode(raw))
        if reply.references:
            raise ValueError("Relationships outside scalar request")
        values: list[FieldValue] = []
        rejected = []
        edits = []
        for i, row in enumerate(reply.values, 1):
            field = reduced._slot(row.owner, row.slot)
            if field is None:
                rejected.append([i, "invalid_scalar_owner_or_slot"])
                continue
            proof = cited_value(compiler.message.text, row)
            if proof is None:
                rejected.append([i, "unbound_or_ambiguous_value"])
                continue
            _, occurrence = proof
            if occurrence != row.value_occurrence:
                edits.append([i, row.value_occurrence, occurrence])
            values.append(row.model_copy(update={"slot": slots[field], "value_occurrence": occurrence}))
        return Result(view, None, {"reply": reply.model_dump(), "values": [v.model_dump() for v in values],
                                   "rejected": rejected, "occurrence_edits": edits})

    return DirectDiagnostic(compiler.message, "populate", reduced.observation(), bind)

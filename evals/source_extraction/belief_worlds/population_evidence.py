"""Extend literal citations on detached schema proposals without inferring meaning."""

from __future__ import annotations

from typing import TypeVar

from memorii.core.semantic_ingestion.belief_entity_contracts import SourceSpan
from memorii.core.semantic_ingestion.relationship_evidence import contains, literal_span
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    FieldValue,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    SchemaPopulation,
    _valid_value,
)

from .offline_evidence import Window, construct

_Row = TypeVar("_Row", FieldReference, FieldValue)


def expand(text: str, operands: tuple[SourceSpan, ...], seed: SourceSpan) -> Window:
    """Keep the entire original quote and the selected occurrences, including any speaker."""
    window = construct(text, (), operands, seed, envelope=True)
    if window.interval and window.interval[1] - window.interval[0] > 4096:
        return Window("evidence_too_long")
    return window


def repair(compiler: SchemaPopulation, reply: PopulationReply) -> PopulationReply:
    """Propose only citation changes. Callers must rebind the result with SchemaPopulation.bind."""
    text = compiler.message.text

    def mention(index: int) -> SourceSpan | None:
        if not 1 <= index <= len(compiler.mentions):
            return None
        item = compiler.mentions[index - 1]
        return literal_span(text, item.quote, item.occurrence)

    def extend(row: _Row) -> _Row:
        seed = literal_span(text, row.evidence, row.occurrence)
        owner = mention(row.owner)
        if seed is None or owner is None or row.slot < 1:
            return row
        field = compiler._slot(row.owner, row.slot)
        if field is None:
            return row
        if isinstance(row, FieldReference):
            other = mention(row.target)
            if other is None or compiler.mentions[row.target - 1].label not in field.targets:
                return row
        else:
            if field.scalar is None or not _valid_value(field.scalar, row.normalized):
                return row
            other = literal_span(text, row.value, row.value_occurrence)
            if other is None:
                return row
        operands: tuple[SourceSpan, ...] = (owner, other)
        if row.attribution is not None:
            speaker = mention(row.attribution)
            if speaker is None:
                return row
            operands += (speaker,)
        if all(contains(seed, part) for part in operands):
            return row
        window = expand(text, operands, seed)
        if window.interval is None or window.occurrence is None:
            return row
        start, end = window.interval
        return row.model_copy(update={"evidence": text[start:end], "occurrence": window.occurrence})

    return PopulationReply(references=[extend(row) for row in reply.references],
                           values=[extend(row) for row in reply.values])

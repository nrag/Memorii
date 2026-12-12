"""Untrusted wire contracts for a source-local meaning reading.

A reading is not evidence of authority or a qualified assertion. Validation of
its source binding is deliberately separate from transport parsing.
"""

from __future__ import annotations

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.semantic_ingestion.belief_entity_contracts import Basis, Modality, Polarity

_Name = Annotated[str, Field(min_length=1, max_length=160)]
_Quote = Annotated[str, Field(min_length=1, max_length=4096)]


class _Wire(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class MeaningAnchor(_Wire):
    quote: _Quote
    context: Annotated[str, Field(max_length=4096)]


class MeaningMention(_Wire):
    anchor: MeaningAnchor
    name: _Name | None
    definition: _Name | None


class MeaningLiteral(_Wire):
    kind: Literal["date", "datetime", "label", "integer"]
    value: _Name
    anchor: MeaningAnchor


class MeaningStatement(_Wire):
    assertion: MeaningAnchor
    cue: MeaningAnchor
    subject: int = Field(ge=0, lt=64)
    object_mention: int | None = Field(ge=0, lt=64)
    object_literal: MeaningLiteral | None
    name: _Name
    definition: _Name
    polarity: Polarity
    modality: Modality
    basis: Basis
    attributed_to: int | None = Field(ge=0, lt=64)
    temporal: tuple[MeaningAnchor, ...] = Field(max_length=8)
    qualifiers: tuple[MeaningAnchor, ...] = Field(max_length=8)
    occurrence: MeaningAnchor | None
    state: MeaningAnchor | None


class MeaningRole(_Wire):
    name: _Name
    definition: _Name
    kind: _Name
    participants: tuple[int, ...] = Field(min_length=1, max_length=8)
    grounding: tuple[MeaningAnchor, ...] = Field(min_length=1, max_length=8)


class MeaningAction(_Wire):
    assertion: MeaningAnchor
    occurrence: MeaningAnchor
    state: MeaningAnchor | None
    branch: MeaningAnchor | None
    name: _Name
    definition: _Name
    roles: tuple[MeaningRole, ...] = Field(min_length=1, max_length=8)
    temporal: tuple[MeaningAnchor, ...] = Field(max_length=8)
    qualifiers: tuple[MeaningAnchor, ...] = Field(max_length=8)


class MeaningIncomplete(_Wire):
    anchor: MeaningAnchor
    reason: _Name


class MeaningRead(_Wire):
    mentions: tuple[MeaningMention, ...] = Field(max_length=64)
    statements: tuple[MeaningStatement, ...] = Field(max_length=32)
    actions: tuple[MeaningAction, ...] = Field(max_length=32)
    incomplete: tuple[MeaningIncomplete, ...] = Field(max_length=32)


class MeaningSpan(_Wire):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: _Quote


class MeaningPairQualifiers(_Wire):
    polarity: Polarity | None
    modality: Modality | None
    basis: Basis | None
    attribution: MeaningSpan | None
    temporal: tuple[MeaningSpan, ...] = Field(max_length=8)
    qualifiers: tuple[MeaningSpan, ...] = Field(max_length=8)
    occurrence: MeaningSpan | None
    state: MeaningSpan | None
    producer_state: _Name | None


class MeaningPairRole(_Wire):
    ordinal: int = Field(ge=0, lt=8)
    producer_name: _Name
    suggested_name: _Name
    definition: _Name
    kind: _Name
    participants: tuple[MeaningSpan, ...] = Field(min_length=1, max_length=8)
    grounding: tuple[MeaningSpan, ...] = Field(min_length=1, max_length=8)


class MeaningPair(_Wire):
    ordinal: int = Field(ge=0, lt=96)
    kind: Literal["mention", "statement", "action"]
    citation: MeaningSpan | None
    cue: MeaningSpan | None
    operands: tuple[MeaningSpan, ...] = Field(max_length=8)
    literal_kind: _Name | None
    qualifiers: MeaningPairQualifiers
    producer_name: _Name
    suggested_name: _Name
    definition: _Name
    roles: tuple[MeaningPairRole, ...] = Field(max_length=8)


class MeaningRoleComparison(_Wire):
    ordinal: int = Field(ge=0, lt=8)
    producer_implies: Literal["yes", "no", "unknown"]
    reading_implies: Literal["yes", "no", "unknown"]
    distinct: Literal["yes", "no", "unknown"]


class MeaningComparison(_Wire):
    ordinal: int = Field(ge=0, lt=96)
    source_support: Literal["yes", "no", "unknown"]
    producer_implies: Literal["yes", "no", "unknown"]
    reading_implies: Literal["yes", "no", "unknown"]
    reverse_support: Literal["yes", "no", "unknown", "inapplicable"]
    roles: tuple[MeaningRoleComparison, ...] = Field(max_length=8)


class MeaningComparisons(_Wire):
    comparisons: tuple[MeaningComparison, ...] = Field(max_length=96)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def parse_read(raw: str) -> MeaningRead:
    # Preserve JSON-mode strict tuple parsing while detecting duplicate object keys.
    json.loads(raw, object_pairs_hook=_unique_object)
    return MeaningRead.model_validate_json(raw)


def parse_comparisons(raw: str) -> MeaningComparisons:
    json.loads(raw, object_pairs_hook=_unique_object)
    return MeaningComparisons.model_validate_json(raw)


def bind_anchor(text: str, anchor: MeaningAnchor) -> tuple[int, int]:
    context = anchor.context or text
    start = 0 if not anchor.context else text.find(context)
    if start < 0 or anchor.context and text.find(context, start + 1) >= 0:
        raise ValueError("context is absent or ambiguous")
    relative = context.find(anchor.quote)
    if relative < 0 or context.find(anchor.quote, relative + 1) >= 0:
        raise ValueError("quote is absent or ambiguous in context")
    start += relative
    return start, start + len(anchor.quote)


def validate_read(text: str, reading: MeaningRead) -> None:
    if len(text) > 4096 or len(reading.statements) + len(reading.actions) > 32:
        raise ValueError("reading exceeds receipt limits")
    mentions = [bind_anchor(text, row.anchor) for row in reading.mentions]
    if len(mentions) != len(set(mentions)):
        raise ValueError("duplicate mention occurrence")
    if any((row.name is None) != (row.definition is None) for row in reading.mentions):
        raise ValueError("mention name and definition must be paired")

    def contained(anchor: MeaningAnchor, outer: tuple[int, int]) -> None:
        start, end = bind_anchor(text, anchor)
        if not outer[0] <= start < end <= outer[1]:
            raise ValueError("role evidence lies outside assertion")

    statement_occurrences: set[tuple[object, ...]] = set()
    for row in reading.statements:
        assertion = bind_anchor(text, row.assertion)
        if (row.object_mention is None) == (row.object_literal is None):
            raise ValueError("statement needs exactly one target")
        indices = [row.subject, *([] if row.object_mention is None else [row.object_mention]),
                   *([] if row.attributed_to is None else [row.attributed_to])]
        if any(index >= len(mentions) for index in indices):
            raise ValueError("mention index outside reading")
        if any(not assertion[0] <= mentions[index][0] < mentions[index][1] <= assertion[1] for index in indices):
            raise ValueError("statement participant outside assertion")
        anchors = [row.cue, *row.temporal, *row.qualifiers]
        anchors.extend(item for item in (row.occurrence, row.state) if item is not None)
        if row.object_literal is not None:
            if row.object_literal.value != row.object_literal.anchor.quote:
                raise ValueError("literal value is not source-exact")
            anchors.append(row.object_literal.anchor)
        for anchor in anchors:
            contained(anchor, assertion)
        occurrence_key = (assertion, bind_anchor(text, row.cue), row.subject, row.object_mention,
                          row.object_literal, row.polarity, row.modality, row.basis, row.attributed_to,
                          tuple(bind_anchor(text, anchor) for anchor in row.temporal),
                          tuple(bind_anchor(text, anchor) for anchor in row.qualifiers),
                          bind_anchor(text, row.occurrence) if row.occurrence else None,
                          bind_anchor(text, row.state) if row.state else None)
        if occurrence_key in statement_occurrences:
            raise ValueError("duplicate statement occurrence")
        statement_occurrences.add(occurrence_key)
    action_occurrences: set[tuple[int, int]] = set()
    for row in reading.actions:
        assertion = bind_anchor(text, row.assertion)
        occurrence = bind_anchor(text, row.occurrence)
        if occurrence in action_occurrences:
            raise ValueError("duplicate action occurrence")
        action_occurrences.add(occurrence)
        anchors = [row.occurrence, *row.temporal, *row.qualifiers]
        anchors.extend(item for item in (row.state, row.branch) if item is not None)
        for role in row.roles:
            if any(index >= len(mentions) for index in role.participants):
                raise ValueError("action participant outside reading")
            if len(role.participants) != len(role.grounding):
                raise ValueError("action role grounding is incomplete")
            for index, anchor in zip(role.participants, role.grounding, strict=True):
                span = bind_anchor(text, anchor)
                if not span[0] <= mentions[index][0] < mentions[index][1] <= span[1]:
                    raise ValueError("role grounding does not contain its participant")
            anchors.extend(role.grounding)
        for anchor in anchors:
            contained(anchor, assertion)
    for row in reading.incomplete:
        bind_anchor(text, row.anchor)

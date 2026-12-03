"""Keyless entity and relationship proposals from bounded source-language frames."""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date
from functools import lru_cache
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.language import primary_language
from memorii.core.memory_evolution.language_support import source_graph_english, source_graph_spanish
from memorii.core.memory_evolution.language_support.source_graph_rules import (
    EventState,
    Frame,
    SourceEntityKind,
    SourcePredicate,
)
from memorii.core.memory_evolution.models import SourceObservation
from memorii.domain.enums import SourceModality

_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+|(?=\n|$))")
_QUOTATION = re.compile(
    r'“[^”]*(?:”|$)|«[^»]*(?:»|$)|"[^"]*(?:"|$)|(?<!\w)‘[^’]*(?:’|$)'
    r"|(?<!\w)'(?!\s)(?:[^']|'(?=\w))*(?:'(?!\w)|$)"
)
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_AFFIRMATIVE = frozenset({SourceModality.ASSERTION, SourceModality.CORRECTION, SourceModality.TOOL_RESULT})
_ENDPOINT_CITATIONS = frozenset({"assigned_to", "performed_by", "counterparty", "target", "issued_by"})


class SourceGraphSpan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(min_length=1)
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.end - self.start != len(self.text):
            raise ValueError("Source span coordinates must cover its exact text length")
        return self


class SourceGraphEntity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    type: SourceEntityKind
    mention: SourceGraphSpan
    state: EventState | None = None

    @model_validator(mode="after")
    def validate_state(self) -> Self:
        if self.state is not None and self.type != "event":
            raise ValueError("Only events have action state")
        return self


class SourceGraphRelationship(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    predicate: SourcePredicate
    subject_id: str
    object_id: str
    evidence: SourceGraphSpan


class SourceGraphProposal(BaseModel):
    """Note-local source interpretation before any write, trust, or identity decision."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str
    language: str
    status: Literal["proposed", "abstained", "unsupported_language"]
    entities: tuple[SourceGraphEntity, ...] = ()
    relationships: tuple[SourceGraphRelationship, ...] = ()

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        by_id = {entity.id: entity for entity in self.entities}
        if len(by_id) != len(self.entities):
            raise ValueError("Source graph entity IDs must be unique within one observation")
        if (self.status == "proposed") != bool(self.entities):
            raise ValueError("A proposal status must agree with its entity inventory")
        for relationship in self.relationships:
            endpoints = (by_id.get(relationship.subject_id), by_id.get(relationship.object_id))
            if any(
                endpoint is None
                or endpoint.mention.start < relationship.evidence.start
                or endpoint.mention.end > relationship.evidence.end
                for endpoint in endpoints
            ):
                raise ValueError("Relationship evidence must cover both source-local endpoints")
        return self


@lru_cache
def _language_frames(language: str) -> tuple[tuple[Frame, ...], re.Pattern[str]] | None:
    if language in {"en", "eng"}:
        return source_graph_english.FRAMES, re.compile(source_graph_english.NON_ASSERTION)
    if language in {"es", "spa"}:
        return source_graph_spanish.FRAMES, re.compile(source_graph_spanish.NON_ASSERTION)
    return None


def _sentences(text: str) -> Iterator[tuple[int, str, bool, bool]]:
    for match in _SENTENCE.finditer(text):
        raw = match[0]
        trimmed = raw.lstrip(" \t\r¿¡")
        source = trimmed.rstrip(" \t\r.!?")
        if source:
            question = "?" in raw or "¿" in raw
            ends_sentence = raw.endswith((".", "!", "?"))
            yield match.start() + len(raw) - len(trimmed), source, question, ends_sentence


def _role_entities(frame: Frame, match: re.Match[str], offset: int) -> dict[str, SourceGraphEntity]:
    roles: dict[str, SourceGraphEntity] = {}
    for group, entity_type in frame.roles:
        start, end = match.span(group)
        if start == -1 or start == end:
            continue
        quote = match[group]
        if entity_type == "time_expression" and _ISO_DATE.fullmatch(quote):
            try:
                date.fromisoformat(quote)
            except ValueError:
                continue
        start += offset
        end += offset
        roles[group] = SourceGraphEntity(
            id=f"e{start}-{end}", type=entity_type,
            mention=SourceGraphSpan(text=quote, start=start, end=end),
            state=frame.event_state if entity_type == "event" else None,
        )
    return roles


def _add_match(
    *,
    frame: Frame,
    match: re.Match[str],
    offset: int,
    text: str,
    allow_relationships: bool,
    entities: dict[str, SourceGraphEntity],
    relationships: list[SourceGraphRelationship],
) -> None:
    roles = _role_entities(frame, match, offset)
    for role, entity in tuple(roles.items()):
        withheld_event = not allow_relationships and entity.type in {"event", "time_expression"}
        conflict = entity.id in entities and entities[entity.id] != entity
        if withheld_event or conflict:
            del roles[role]
        else:
            entities[entity.id] = entity
    if not allow_relationships:
        return
    for predicate, subject_role, object_role in frame.relationships:
        subject, obj = roles.get(subject_role), roles.get(object_role)
        if subject is None or obj is None or subject.id == obj.id:
            continue
        if predicate in _ENDPOINT_CITATIONS:
            start = min(subject.mention.start, obj.mention.start)
            end = max(subject.mention.end, obj.mention.end)
        else:
            start, end = offset + match.start(), offset + match.end()
        edge = SourceGraphRelationship(
            predicate=predicate, subject_id=subject.id, object_id=obj.id,
            evidence=SourceGraphSpan(text=text[start:end], start=start, end=end),
        )
        if edge not in relationships:
            relationships.append(edge)


def extract_source_graph(observation: SourceObservation) -> SourceGraphProposal:
    """Read source-local candidates offline. No provider, store, or graph writer is called."""
    language = primary_language(observation.language)
    pack = _language_frames(language)
    if pack is None:
        return SourceGraphProposal(source_id=observation.source_id, language=language, status="unsupported_language")

    frames, non_assertion = pack
    text = observation.text
    quotations = tuple(_QUOTATION.finditer(text))
    entities: dict[str, SourceGraphEntity] = {}
    relationships: list[SourceGraphRelationship] = []
    inherited_scope = False
    for offset, sentence, question, ends_sentence in _sentences(text):
        quoted = any(quote.start() < offset + len(sentence) and quote.end() > offset for quote in quotations)
        scoped = inherited_scope or question or quoted or non_assertion.search(sentence) is not None
        affirmative = observation.modality in _AFFIRMATIVE and not scoped
        inherited_scope = (scoped or sentence.endswith(":")) and not ends_sentence
        for frame in frames:
            if not frame.fragment and (match := frame.regex.fullmatch(sentence)) is not None:
                _add_match(
                    frame=frame, match=match, offset=offset, text=text, allow_relationships=affirmative,
                    entities=entities, relationships=relationships,
                )
                if frame.relationships:
                    break
        for frame in frames:
            if frame.fragment:
                for match in frame.regex.finditer(sentence):
                    _add_match(
                        frame=frame, match=match, offset=offset, text=text, allow_relationships=False,
                        entities=entities, relationships=relationships,
                    )

    return SourceGraphProposal(
        source_id=observation.source_id, language=language,
        status="proposed" if entities else "abstained",
        entities=tuple(sorted(entities.values(), key=lambda entity: (entity.mention.start, entity.mention.end))),
        relationships=tuple(relationships),
    )

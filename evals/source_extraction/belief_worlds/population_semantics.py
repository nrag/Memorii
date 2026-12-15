"""Detached edits to already bound fields, with no grade or verifier access."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import TypeVar

from icu import DateFormatSymbols, Locale, TimeZone, TimeZoneNames  # pyright: ignore[reportAttributeAccessIssue]
from memorii.core.memory_evolution.stanza_native_syntax import (
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.relationship_evidence import contains, literal_span
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    FieldValue,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import Scalar, SchemaPopulation

from .population_evidence import expand

_Item = TypeVar("_Item", FieldReference, FieldValue)


def _literal(text: str, quote: str, occurrence: int) -> SourceSpan:
    span = literal_span(text, quote, occurrence)
    if span is None:
        raise ValueError("Expected a previously bound source literal")
    return span


def _author(message: SourceMessage) -> str | None:
    if message.origin and message.origin.actor_id == message.actor_id:
        return message.actor_id
    return None


@dataclass(frozen=True)
class Voice:
    narrator: frozenset[int]
    forwarded: SourceSpan | None = None
    speaker: int | None = None


def _quotes(text: str) -> list[int]:
    # Apostrophes inside words do not delimit reported speech.
    return [i for i, ch in enumerate(text)
            if (unicodedata.category(ch) in {"Pi", "Pf"} or ch in "\"'「」『』")
            and not (ch in "'’" and i and i+1 < len(text) and text[i-1].isalnum() and text[i+1].isalnum())]


def _voice(message: SourceMessage, spans: tuple[SourceSpan, ...], tokens: tuple[SyntaxToken, ...],
           history: tuple[SourceMessage, ...]) -> Voice:
    empty = Voice(frozenset())
    text = message.text
    marks = _quotes(text)
    if not marks:
        if not _author(message):
            return empty
        first = {(t.start, t.end) for t in tokens if t.upos == "PRON"
                 and {"Person=1", "Number=Sing"} <= t.features and "Poss=Yes" not in t.features}
        return Voice(frozenset(i for i, span in enumerate(spans, 1) if (span.start, span.end) in first))
    # A short quotation or an ambiguous earlier author is insufficient.
    if (len(marks) != 2 or not message.origin or not message.actor_id
            or message.actor_id == message.origin.actor_id):
        return empty
    left, right = marks
    if (text[left], text[right]) not in {('"', '"'), ("'", "'"), ("“", "”"), ("‘", "’"),
                                         ("«", "»"), ("「", "」"), ("『", "』")}:
        return empty
    body = text[left+1:right]
    earlier = [m for m in history if m.scope == message.scope and m.observed_at < message.observed_at
               and m.source_id != message.source_id and m.text == body and m.origin == message.origin]
    if len(earlier) != 1 or not (author := _author(earlier[0])) or author == message.actor_id:
        return empty
    # A literal byline is corroboration for a local proposal only. Never merge identities.
    names = [i for i, span in enumerate(spans, 1) if span.end <= left
             and any(t.upos == "PROPN" and span.start <= t.start and t.end <= span.end for t in tokens)]
    if len(names) != 1 or spans[names[0]-1].quote.casefold() != author.casefold():
        return empty
    return Voice(frozenset(), SourceSpan(start=left+1, end=right, quote=body), names[0])


def reframe(compiler: SchemaPopulation, reply: PopulationReply, sentences: tuple[SyntaxSentence, ...],
            history: tuple[SourceMessage, ...]) -> PopulationReply:
    """Keep the envelope sender on the source. Only embedded speech needs a second speaker."""
    text = compiler.message.text
    spans = tuple(_literal(text, m.quote, m.occurrence) for m in compiler.mentions)
    voice = _voice(compiler.message, spans, tuple(t for s in sentences for t in s.tokens), history)

    def edit(row: _Item) -> _Item:
        proof = _literal(text, row.evidence, row.occurrence)
        if row.attribution in voice.narrator and row.modality not in {"reported", "quoted"}:
            return row.model_copy(update={"attribution": None})
        if (voice.forwarded is None or voice.speaker is None or row.attribution is not None
                or not contains(voice.forwarded, proof)):
            return row
        other = spans[row.target-1] if isinstance(row, FieldReference) else _literal(
            text, row.value, row.value_occurrence)
        window = expand(text, (spans[row.owner-1], other, spans[voice.speaker-1]), proof)
        if window.interval is None or window.occurrence is None:
            return row
        start, end = window.interval
        return row.model_copy(update={
            "attribution": voice.speaker, "modality": "quoted" if row.modality == "asserted" else row.modality,
            "evidence": text[start:end], "occurrence": window.occurrence,
        })

    return PopulationReply(references=[edit(item) for item in reply.references],
                           values=[edit(item) for item in reply.values])


def _zone_label(message: SourceMessage) -> str | None:
    if not message.timezone or not message.language:
        return None
    zone = TimeZone.createTimeZone(message.timezone)
    if zone.getID() != message.timezone:
        return None
    locale = Locale(message.language)
    generic = zone.getDisplayName(False, TimeZone.LONG_GENERIC, locale)
    # Use the shared regional name, never the observation's seasonal offset on another date.
    standard, daylight = (zone.getDisplayName(dst, TimeZone.LONG, locale).split() for dst in (False, True))
    stem = []
    for name, regular, summer in zip(generic.split(), standard, daylight):
        if name != regular or name != summer:
            break
        stem.append(name)
    # Some locales begin with a generic word shared by every zone. Keep the full
    # localized name unless the common stem also names the regional metazone.
    meta = TimeZoneNames.createInstance(locale).getMetaZoneID(message.timezone, message.observed_at.timestamp())
    if stem and meta and meta.split("_")[-len(stem):] == stem:
        return " ".join(stem)
    return generic


def _clock(raw: str, normalized: str, language: str) -> bool:
    """Demand independent agreement of a literal clock and model-supplied 24-hour time."""
    try:
        clock = time.fromisoformat(normalized)
    except ValueError:
        return False
    if clock.tzinfo is not None or clock.isoformat(timespec="minutes") != normalized:
        return False
    if raw in {normalized, f"{clock.hour}:{clock.minute:02d}"}:
        return True
    periods = DateFormatSymbols(Locale(language)).getAmPmStrings()
    if len(periods) != 2:
        return False
    marker = "".join(c for c in periods[clock.hour // 12].casefold() if c.isalnum())
    hour = str(clock.hour % 12 or 12)
    prefixes = [f"{hour}:{clock.minute:02d}"]
    if not clock.minute:
        prefixes.append(hour)
    return bool(marker) and any(raw.startswith(p) and raw[len(p):].strip().casefold().replace(".", "") == marker
                                for p in prefixes)


def _typed_literal(kind: Scalar, raw: str) -> str | int | None:
    """Only complete, unambiguous literals. Never infer missing units, year or UTC offset."""
    if kind == "integer" and raw.removeprefix("-").isdecimal():
        return int(raw)
    try:
        if kind == "date" and len(raw) == 10 and raw[4] == raw[7] == "-":
            return date.fromisoformat(raw).isoformat()
        if kind == "date_time" and "T" in raw:
            instant = datetime.fromisoformat(raw)
            if instant.utcoffset() is not None:
                return instant.isoformat()
    except ValueError:
        # A non-ISO literal remains a source quote and receives no normalization.
        return None
    return None


def normalize(compiler: SchemaPopulation, reply: PopulationReply,
              sentences: tuple[SyntaxSentence, ...]) -> PopulationReply:
    """Propose display forms for descriptive text and zone-bound local times only."""
    source = compiler.message
    zone = _zone_label(source)
    spans = tuple(_literal(source.text, m.quote, m.occurrence) for m in compiler.mentions)

    def edit(row: FieldValue) -> FieldValue:
        slot = compiler._slot(row.owner, row.slot)
        if slot is None or slot.scalar is None:
            raise ValueError("Unbound scalar slot")
        if row.normalized is None and (value := _typed_literal(slot.scalar, row.value)) is not None:
            return row.model_copy(update={"normalized": value})
        if (slot.scalar == "local_time" and zone and source.language and isinstance(row.normalized, str)
                and _clock(row.value, row.normalized, source.language)):
            return row.model_copy(update={"normalized": f"{row.normalized} {zone}"})
        if slot.scalar != "text" or row.normalized not in (None, row.value) or not row.value.islower():
            return row
        span = _literal(source.text, row.value, row.value_occurrence)
        if span in spans or any(n.start < span.end and span.start < n.end for s in sentences for n in s.names):
            return row
        tokens = [t for s in sentences for t in s.tokens if t.start < span.end and span.start < t.end]
        # Without enumeration metadata, leave nouns, names, IDs and free-form phrases literal.
        if (len(tokens) != 1 or tokens[0].start != span.start or tokens[0].end != span.end
                or tokens[0].upos not in {"ADJ", "ADV", "VERB"} or not row.value.isalpha()):
            return row
        return row.model_copy(update={"normalized": row.value[:1].upper() + row.value[1:]})

    return PopulationReply(references=reply.references, values=[edit(row) for row in reply.values])

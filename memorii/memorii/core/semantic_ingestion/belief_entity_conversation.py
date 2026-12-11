"""Verify enrolled statements with explicit keys and source-bound values."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator
from datetime import date, datetime, time
from hashlib import sha256
from itertools import chain, pairwise
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    BeliefPolicy,
    EvidenceReference,
    QualificationPack,
    ScalarValue,
    SourceEntity,
    SourceMessage,
    SourceRelationship,
    SourceSpan,
)

_SENTENCE_BOUNDARY = re.compile(r"[.!?]+(?=\s|$)")
_CLOCK_ABBREVIATION = re.compile(r"\b[ap]\.m\.$", re.IGNORECASE)
_LOWERCASE_CONTINUATION = re.compile(r"\s*[a-z]")
_QUOTATION = re.compile(r'''["“”«»„]|(?<!\w)['‘’]|['‘’](?!\w)''')
_NONFACTUAL_CONTEXT = re.compile(
    r"\b(?:example|hypothetical|illustrative|mock|pretend|suppose|assume|simulation|test only|for discussion|"
    r"draft|for review|tentative|proposed|provisional|unconfirmed|pending|subject to confirmation|not confirmed|"
    r"customer request|requested|conditional|if|unless|whether|depending on|"
    r"reported|claimed|said|according to|actually|revised|retracted|cancelled|canceled|not true|incorrect)\b",
    re.IGNORECASE,
)
_UNCOMMITTED = re.compile(
    r"[?!]|\b(?:if|unless|whether|perhaps|maybe|supposedly|might|could|would|should|can|must|will|"
    r"not|never|no|hypothetical|pretend|draft|allegedly)\b|\bmay\b(?! [0-9])|n['’]t\b|\baccording to\b",
    re.IGNORECASE,
)
_KEY = re.compile(r"[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16})+(?: revision [1-9][0-9]{0,8})?")
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = (
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
    "december",
)
_DATE = re.compile(r"([a-z]+),? ([a-z]+) ([0-9]{1,2})(?:,? ([0-9]{4}))?", re.IGNORECASE)
_TIME = re.compile(r"([0-9]{1,2})(?::([0-9]{2}))? ([ap])\.?m\.?", re.IGNORECASE)
_MAX_UPCOMING_DAYS = 31


def _sentences(text: str) -> Iterator[SourceSpan]:
    if _QUOTATION.search(text) or _NONFACTUAL_CONTEXT.search(text):
        return
    first = 0
    boundaries = (match.end() for match in _SENTENCE_BOUNDARY.finditer(text))
    for last in chain(boundaries, (len(text),)):
        if (_CLOCK_ABBREVIATION.search(text[max(first, last - 4):last])
                and _LOWERCASE_CONTINUATION.match(text, last)):
            continue
        sentence = text[first:last]
        normalized = sentence.strip()
        if normalized and not _UNCOMMITTED.search(normalized):
            start = first + len(sentence) - len(sentence.lstrip())
            yield SourceSpan(start=start, end=start + len(normalized), quote=normalized)
        first = last


def _date_part(label: str, names: tuple[str, ...]) -> int | None:
    return next((index for index, name in enumerate(names) if label.lower() in (name, name[:3])), None)


def _qualified_days(day_text: str, observed: date) -> tuple[date, ...]:
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day_text):
        try:
            return (date.fromisoformat(day_text),)
        except ValueError:
            return ()
    day_match = _DATE.fullmatch(day_text)
    if day_match is None:
        return ()
    weekday_text, month_text, number, explicit_year = day_match.groups()
    weekday = _date_part(weekday_text, _WEEKDAYS)
    month = _date_part(month_text, _MONTHS)
    if weekday is None or month is None:
        return ()
    years = (int(explicit_year),) if explicit_year else (observed.year, observed.year + 1)
    result = []
    for year in years:
        try:
            day = date(year, month + 1, int(number))
        except ValueError:
            continue
        if day.weekday() == weekday:
            result.append(day)
    return tuple(result)


def _qualified_clock(time_text: str) -> time | None:
    if re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", time_text):
        return time.fromisoformat(time_text)
    time_match = _TIME.fullmatch(time_text)
    if time_match is None:
        return None
    hours, minutes, period = time_match.groups()
    hour, minute = int(hours), int(minutes or "0")
    if not 1 <= hour <= 12 or minute > 59:
        return None
    return time(hour % 12 + (12 if period.lower() == "p" else 0), minute)


def qualified_delivery_datetime(message: SourceMessage, day_text: str, time_text: str) -> datetime | None:
    clock = _qualified_clock(time_text)
    if clock is None or message.timezone is None:
        return None
    try:
        zone = ZoneInfo(message.timezone)
    except (ValueError, ZoneInfoNotFoundError):
        return None
    observation = message.observed_at.astimezone(zone)
    candidates = []
    for day in _qualified_days(day_text, observation.date()):
        if not 0 <= (day - observation.date()).days <= _MAX_UPCOMING_DAYS:
            continue
        local = datetime.combine(day, clock, tzinfo=zone)
        if local.timestamp() >= observation.timestamp() and local.utcoffset() == local.replace(fold=1).utcoffset():
            candidates.append(local)
    return candidates[0] if len(candidates) == 1 else None


def qualify_conversation_facts(
    message: SourceMessage, pack: QualificationPack, policy: BeliefPolicy,
) -> tuple[tuple[SourceEntity, ...], tuple[SourceRelationship, ...]]:
    """Derive authorized facts from complete sentences, independently of proposals."""
    evidence = EvidenceReference(
        evidence_id=f"conversation:{message.source_id}", scope=message.scope, source_id=message.source_id,
        revision=message.revision, digest=message.digest, source_class=message.source_class,
        actor_id=message.actor_id, origin=message.origin,
    )
    rules = tuple(
        rule for rule in pack.conversation if rule.language == message.language
        and (authority := policy.for_key(message.scope, rule.predicate)) is not None
        and authority.record_actors and authority.allows_record(evidence)
    )
    if not rules or sha256(message.text.encode("utf-8")).hexdigest() != message.digest:
        return (), ()

    candidates: dict[tuple[str, str], list[tuple[SourceEntity, SourceRelationship]]] = defaultdict(list)
    for clause in _sentences(message.text):
        for rule in rules:
            match = re.fullmatch(rule.pattern, clause.quote)
            if match is None:
                continue
            subject_bounds, value_bounds = match.span(rule.subject_group), match.span(rule.value_group)
            date_bounds = match.span(rule.date_group) if rule.date_group is not None else None
            bounds = sorted((subject_bounds, value_bounds, date_bounds) if date_bounds is not None else (
                subject_bounds, value_bounds,
            ))
            if any(start < 0 or start >= end for start, end in bounds) or any(
                left[1] > right[0] for left, right in pairwise(bounds)
            ):
                continue
            key = match[rule.subject_group]
            if _KEY.fullmatch(key) is None or not any(char.isdigit() for char in key.split()[0]):
                continue

            value_text = match[rule.value_group]
            qualifiers: tuple[SourceSpan, ...] = ()
            if rule.date_group is None:
                value = ScalarValue(kind="label", value=value_text)
            else:
                date_text = match[rule.date_group]
                instant = qualified_delivery_datetime(message, date_text, value_text)
                if instant is None:
                    continue
                value = ScalarValue(kind="datetime", value=instant)
                qualifiers = tuple(
                    SourceSpan(start=clause.start + match.start(group), end=clause.start + match.end(group), quote=match[group])
                    for group in (rule.date_group, rule.value_group)
                )

            first, last = (clause.start + offset for offset in subject_bounds)
            subject = SourceEntity(
                member_id=f"conversation:{first}:{last}:{rule.subject_type}",
                span=SourceSpan(start=first, end=last, quote=key),
                proposed_type=rule.subject_type, distinguishing_key=key,
            )
            relation = SourceRelationship(
                member_id=f"conversation:{clause.start}:{first}:{rule.predicate}", span=clause,
                subject_member_id=subject.member_id, predicate=rule.predicate, object=value,
                qualifiers=qualifiers,
                qualification="qualified", reason="matched_conversation_statement",
            )
            candidates[key, rule.predicate].append((subject, relation))

    entities: dict[str, SourceEntity] = {}
    relationships = []
    for matches in candidates.values():
        if len(matches) == 1:
            subject, relation = matches[0]
            entities[subject.member_id] = subject
            relationships.append(relation)
    return tuple(entities.values()), tuple(relationships)

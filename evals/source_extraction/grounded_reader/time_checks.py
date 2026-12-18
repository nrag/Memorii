"""Enumerate literal minute-precision comparisons before asking for semantic roles."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time
from itertools import permutations
from operator import ge, gt, le, lt

from .models import Judgment, Observation, Original, Pair, Timing
from .proofs import InvalidProof, judgment

_TIMESTAMP = re.compile(
    r"(?<![\w:+-])(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2}|today|hoy)"
    r"(?:T|(?:[ ,]+(?:at |a las )?))(?P<hour>[0-9]{2}):(?P<minute>[0-9]{2})"
    # Never backtrack from a qualified time to its bare local-minute prefix.
    r"(?:\s*(?P<period>[ap])(?:\.\s*m\.?|\s*m))?+"
    r"(?:\s*(?P<offset>Z|[+-][0-9]{2}:[0-9]{2}))?+"
    r"(?![\w:+-]|[.,][0-9]|\s+(?:[+-]\s*[0-9]|[ap]\.?\s*m\b|UTC|GMT|(?-i:[A-Z]{2,5}\b)))",
    re.IGNORECASE,
)
_OPERATORS = {"before": lt, "at_or_before": le, "after": gt, "at_or_after": ge}


@dataclass(frozen=True)
class Moment:
    source: str
    literal: str
    start: int
    instant: datetime
    observable: bool
    local: bool


@dataclass(frozen=True)
class Comparison:
    event: Moment
    deadline: Moment

    def visible(self, number: int) -> Pair:
        return Pair(
            candidate=number,
            event_id=self.event.source,
            event_quote=self.event.literal,
            deadline_id=self.deadline.source,
            deadline_quote=self.deadline.literal,
        )


def _mentions(message: Original) -> list[Moment]:
    retained = datetime.fromisoformat(message.retained_at)
    source = datetime.fromisoformat(message.source_time) if message.source_time else None
    result = []
    for match in _TIMESTAMP.finditer(message.text):
        relative = match["day"].lower() in {"today", "hoy"}
        offset = match["offset"]
        if (not offset or relative) and source is None:
            continue
        try:
            day = source.date() if relative and source else date.fromisoformat(match["day"])
            hour = int(match["hour"])
            if match["period"]:
                if not 1 <= hour <= 12:
                    continue
                hour = hour % 12 + (12 if match["period"].lower() == "p" else 0)
            clock = time(hour, int(match["minute"]))
            if offset:
                if offset == "-00:00" or (len(offset) > 1 and int(offset[-2:]) >= 60):
                    continue
                instant = datetime.fromisoformat(f"{day}T{clock}{offset.upper()}")
                if relative and source and instant.utcoffset() != source.utcoffset():
                    continue
            else:
                if source is None or source.date() != day:
                    continue
                instant = datetime.combine(day, clock, tzinfo=source.tzinfo)
        except ValueError:
            continue
        # Retention can bound visibility, but it never supplies a sender's clock.
        result.append(Moment(
            message.source_id, match[0], len(message.text[:match.start()].encode()), instant,
            instant <= retained and (source is None or instant <= source), not offset or relative,
        ))
    return result


def comparisons(packet: Observation) -> tuple[Comparison, ...]:
    mentions = [m for message in packet.messages for m in _mentions(message)]
    result = []
    for event, limit in permutations(mentions, 2):
        if event.source == limit.source or not event.observable:
            continue
        if (event.local or limit.local) and (
            event.instant.date() != limit.instant.date()
            or event.instant.utcoffset() != limit.instant.utcoffset()
        ):
            continue
        result.append(Comparison(event, limit))
    return tuple(result)


def compare(
    old: Judgment, rows: tuple[Timing, ...], candidates: tuple[Comparison, ...], packet: Observation,
) -> tuple[Judgment, int] | None:
    if any(not r.explanation.strip() for r in rows):
        raise InvalidProof("missing_explanation")
    relevant = [r for r in rows if r.relation != "unrelated"]
    if not relevant:
        return None
    if len(relevant) != 1 or relevant[0].relation not in _OPERATORS:
        raise InvalidProof("ambiguous_time")
    row = relevant[0]
    pair = candidates[row.candidate - 1]
    if not (row.decisive and row.dates_unambiguous and row.same_local_clock):
        raise InvalidProof("uncertain_roles")
    if pair.event.source not in old.sources:
        raise InvalidProof("unbound_event")
    seconds = int((pair.event.instant - pair.deadline.instant).total_seconds())
    holds = _OPERATORS[row.relation](seconds, 0)
    explanation = (
        f"Event {pair.event.literal} minus deadline {pair.deadline.literal} is {seconds:+d} seconds. "
        f"The {row.relation} comparison {'holds' if holds else 'fails'}."
    )
    result = judgment(old, row.evidence, packet, "supports" if holds else "contradicts", explanation)
    if not set(old.sources) <= set(result.sources):
        raise InvalidProof("lost_support")
    for role in (pair.event, pair.deadline):
        end = role.start + len(role.literal.encode())
        if not any(
            p.source == role.source and p.start <= role.start and end <= p.end
            and len(_TIMESTAMP.findall(p.quote)) == 1
            for p in result.passages
        ):
            raise InvalidProof("unbound_time_role")
    return result, seconds

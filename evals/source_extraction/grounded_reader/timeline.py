"""Advisory cues for drafting. Only originals can be bound as proof."""

from datetime import datetime

from .models import (
    Cue,
    Event,
    Locations,
    Observation,
    Step,
    Timeline,
    TimelineObservation,
)
from .proofs import bind


def organize(packet: Observation, timeline: Timeline) -> TimelineObservation:
    messages = {m.source_id: m for m in packet.messages}
    rows: list[Cue] = []
    seen: set[tuple[str, str]] = set()
    for event in timeline.events:
        key = (event.source, event.quote)
        if key in seen or not event.parts or len(set(event.parts)) != len(event.parts) or any(
            part > len(packet.parts) for part in event.parts
        ):
            raise ValueError("Duplicate event or invalid question part")
        seen.add(key)
        bind((Step(source=event.source, quote=event.quote, premise=event.kind),), packet)
        if any(
            value is not None and (not value.strip() or value not in event.quote)
            for value in (event.subject, event.effective)
        ):
            raise ValueError("Unbound event detail")
        m = messages[event.source]
        rows.append(Cue(
            **event.model_dump(), speaker=m.speaker, recorded_at=m.retained_at,
            recorded_weekday=datetime.fromisoformat(m.retained_at).isoweekday(), source_time=m.source_time,
        ))
    rows.sort(key=lambda c: datetime.fromisoformat(c.recorded_at))
    return TimelineObservation(**packet.model_dump(), history=tuple(rows))


def locate(packet: Observation, selected: Locations) -> TimelineObservation:
    """Bind the whole original, without guessing which words convey a date or subject."""
    originals = {m.source_id: m.text for m in packet.messages}
    if any(r.source not in originals for r in selected.records):
        raise ValueError("Location outside packet")
    events = tuple(
        Event(**r.model_dump(), quote=originals[r.source], effective=None, subject=None)
        for r in selected.records
    )
    return organize(packet, Timeline(events=events))

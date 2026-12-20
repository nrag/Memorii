"""Typed direct-evaluation inputs, model proposals and provisional outputs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Verdict = Literal["supports", "contradicts", "unresolved"]
Mode = Literal["draft", "reviewed", "all", "routed"]
Stage = Literal["draft", "passages", "review", "clock", "continuity", "opposition", "timeline", "locate"]
Trial = Literal["minimal", "timeline", "combined"]
Ordinal = Annotated[int, Field(gt=0)]


class Value(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Step(Value):
    source: str
    quote: str
    premise: str


class Passage(Step):
    start: int
    end: int


class Claim(Value):
    ordinal: Ordinal
    part: Ordinal
    statement: str


class Draft(Claim):
    verdict: Verdict
    explanation: str
    gap: str
    sources: tuple[str, ...]


class Judgment(Draft):
    passages: tuple[Passage, ...]


class Chain(Value):
    ordinal: Ordinal
    evidence: tuple[Step, ...]


class Review(Chain):
    verdict: Verdict
    explanation: str
    gap: str
    draft_implies: Literal["supports", "contradicts", "unresolved", "unclear"]


class Timing(Chain):
    candidate: Ordinal
    relation: Literal["before", "at_or_before", "after", "at_or_after", "unrelated", "ambiguous"]
    decisive: bool
    dates_unambiguous: bool
    same_local_clock: bool
    explanation: str


class Transition(Step):
    parent: str | None
    effect: Literal["origin", "continues", "replaces", "revises", "establishes", "distinguishes"]


class Continuity(Value):
    ordinal: Ordinal
    steps: tuple[Transition, ...]
    current_source: str | None
    result: Literal["matches", "incompatible", "uncertain", "irrelevant"]
    explanation: str


class Opposition(Chain):
    affirmative: Literal["proven", "unproven"]
    negative: Literal["proven", "unproven"]
    gap: str
    explanation: str


class Drafts(Value):
    claims: tuple[Draft, ...]


class Chains(Value):
    claims: tuple[Chain, ...]


class Reviews(Value):
    claims: tuple[Review, ...]


class Comparisons(Value):
    choices: tuple[Timing, ...]


class Lineages(Value):
    claims: tuple[Continuity, ...]


class Challenges(Value):
    claims: tuple[Opposition, ...]


class Original(Value):
    source_id: str
    text: str
    retained_at: str
    speaker: str | None
    source_time: str | None
    channel: str | None
    language: str | None


class Navigation(Value):
    from_id: str
    to_id: str
    kind: Literal["reply", "forward", "revision"]


class Pair(Value):
    candidate: Ordinal
    event_id: str
    event_quote: str
    deadline_id: str
    deadline_quote: str


class Observation(Value):
    question: str
    reference_time: str
    language: str | None
    messages: tuple[Original, ...]
    links: tuple[Navigation, ...]
    parts: tuple[str, ...]
    statements: tuple[str, ...]
    claims: tuple[Judgment, ...]
    candidates: tuple[Pair, ...]


class Input(Value):
    observation: Observation


EventKind = Literal["report", "correction", "change", "condition", "confirmation", "denial", "other"]


class Locator(Value):
    source: str
    parts: tuple[Ordinal, ...]
    kind: EventKind


class Locations(Value):
    records: tuple[Locator, ...]


class Event(Value):
    source: str
    parts: tuple[Ordinal, ...]
    quote: str
    subject: str | None
    effective: str | None
    kind: EventKind


class Timeline(Value):
    events: tuple[Event, ...]


class Cue(Event):
    speaker: str | None
    recorded_at: str
    recorded_weekday: Ordinal
    source_time: str | None


class TimelineObservation(Observation):
    history: tuple[Cue, ...]


class TimelineInput(Value):
    observation: TimelineObservation


@dataclass(frozen=True)
class Request:
    stage: Stage
    system: str
    user: str
    schema: type[BaseModel]
    registration_digest: str
    upstream: tuple[str, ...]


class Route(Value):
    ordinal: int
    continuity: bool
    opposition: bool
    locked: bool
    proof_gap: bool
    corroboration: Verdict | None


class Check(Value):
    stage: Stage | Literal["resolution", "support"]
    ordinal: int
    decision: str
    before: Judgment
    proposal: Judgment | None = None
    removed: tuple[str, ...] = ()
    seconds: int | None = None


class Reading(Value):
    complete: bool
    failure: str | None
    judgments: tuple[Judgment, ...]
    uncovered: tuple[str, ...]
    routes: tuple[Route, ...]
    checks: tuple[Check, ...]
    provisional: Literal[True] = True


class TimelineReading(Reading):
    history: tuple[Cue, ...]

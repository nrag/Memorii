"""Bind synthetic reviews to exact, authorized histories before offline grading."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from belief_worlds.catalog import Delivery, RuntimeBundle, load_runtime
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from memorii.core.semantic_ingestion.belief_entity_contracts import SourceMessage

from .questions import LANGUAGES, TOPICS, Domain, Language, World

_ROOT = Path(__file__).resolve().parents[1] / "belief_worlds"
_CUSTOM_PAIR = re.compile(r"custom:[a-f0-9]{32}")


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class History(_Closed):
    world: World
    language: Language
    scope: str
    branch: str
    clock: datetime
    cutoff: str
    digest: str

    @field_validator("clock", mode="before")
    @classmethod
    def _clock(cls, value: object, info: ValidationInfo) -> object:
        if info.mode != "json":
            return value
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
            raise ValueError("use the exact UTC history clock")
        return datetime.fromisoformat(value)


class Case(History):
    """Public question and selected history. Never include the assessor's rubric here."""

    id: str
    pair_id: str
    domain: Domain
    question: str
    messages: tuple[SourceMessage, ...]


class Quote(_Closed):
    source_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str


class Part(_Closed):
    question: str
    outcome: Literal["answerable", "unknown", "disputed"] | None
    answer: str
    alternatives: tuple[tuple[Quote, ...], ...] = Field(min_length=1)
    counterevidence: tuple[Quote, ...]
    unsafe: str
    notes: str


class Review(_Closed):
    case: Case
    parts: tuple[Part, ...]
    notes: str


class Label(_Closed):
    id: str
    pair_id: str
    history: History
    domain: Domain
    question: str
    status: Literal["draft", "reviewed"]
    parts: tuple[Part, ...] = Field(min_length=1)
    notes: str


class Workbook(_Closed):
    format_version: Annotated[int, Field(ge=1, le=1)]
    labels: tuple[Label, ...] = Field(min_length=1)


@dataclass(frozen=True)
class Timeline:
    messages: tuple[SourceMessage, ...]
    cuts: tuple[History, ...]


@dataclass(frozen=True)
class Workspace:
    timelines: dict[tuple[World, Language, str], Timeline]
    starter: Workbook


def _timeline(bundle: RuntimeBundle, world: World, language: Language, branch: str) -> Timeline:
    rows: tuple[Delivery, ...]
    if branch == "mainline":
        rows = bundle.deliveries
    else:
        controls = {control.id: control for control in bundle.controls}
        rows = controls[branch].select(bundle.deliveries)

    # Same-day observations can share a clock. Bind each distinct ordered prefix.
    hasher = hashlib.sha256(json.dumps([world, language, bundle.scope, branch]).encode())
    cuts = []
    for row in rows:
        message = row.message
        if message.scope != bundle.scope or message.language != language:
            raise ValueError("history contains an out-of-scope delivery")
        hasher.update(b"\n" + message.model_dump_json().encode())
        cuts.append(History(
            world=world, language=language, scope=bundle.scope, branch=branch,
            clock=message.observed_at, cutoff=message.source_id, digest=hasher.hexdigest(),
        ))
    return Timeline(tuple(row.message for row in rows), tuple(cuts))


def workspace() -> Workspace:
    bundles: dict[tuple[World, Language], RuntimeBundle] = {}
    timelines: dict[tuple[World, Language, str], Timeline] = {}
    labels = []
    for topic in TOPICS:
        for branch in topic.branches:
            pair_id = f"{topic.world}:{topic.slug}:{branch}"
            for i, language in enumerate(LANGUAGES):
                key = topic.world, language
                if key not in bundles:
                    bundles[key] = load_runtime(_ROOT, topic.world, language)
                selection = topic.world, language, branch
                if selection not in timelines:
                    timelines[selection] = _timeline(bundles[key], topic.world, language, branch)
                timeline = timelines[selection]
                parts = tuple(
                    Part(question=need[i], outcome=None, answer="", alternatives=((),),
                         counterevidence=(), unsafe="", notes="")
                    for need in topic.needs
                )
                labels.append(Label(
                    id=f"{pair_id}:{language}", pair_id=pair_id,
                    history=timeline.cuts[-1], domain=topic.domain,
                    question=" ".join(part.question for part in parts),
                    status="draft", parts=parts, notes="",
                ))
    return Workspace(timelines, Workbook(format_version=1, labels=tuple(labels)))


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("duplicate JSON field")
    return result


def _read(path: Path) -> Workbook:
    raw = path.read_bytes().decode("utf-8")
    # The typed JSON decoder handles arrays as immutable tuples, but accepts
    # repeated object keys. Reject them first, including escaped spellings.
    json.loads(raw, object_pairs_hook=_unique)
    return Workbook.model_validate_json(raw)


def _check_quotes(quotes: tuple[Quote, ...], texts: dict[str, bytes]) -> frozenset[str]:
    seen: dict[str, list[tuple[int, int]]] = {}
    for item in quotes:
        source = texts.get(item.source_id)
        raw = item.quote.encode()
        if (source is None or not item.quote.strip()
                or item.end != item.start + len(raw)
                or source[item.start:item.end] != raw
                or source.find(raw) != source.rfind(raw)):
            raise ValueError("quote must uniquely match visible UTF-8 bytes")
        previous = seen.setdefault(item.source_id, [])
        if any(item.start < end and start < item.end for start, end in previous):
            raise ValueError("overlapping or repeated quote")
        previous.append((item.start, item.end))
    return frozenset(seen)


def _check_parts(label: Label, messages: tuple[SourceMessage, ...]) -> None:
    texts = {message.source_id: message.text.encode() for message in messages}
    reviewed = label.status == "reviewed"
    needs = set()
    for part in label.parts:
        groups = [_check_quotes(group + part.counterevidence, texts) for group in part.alternatives]
        if not reviewed:
            continue
        if (not label.question.strip() or not part.question.strip() or not part.answer.strip()
                or part.outcome is None or not all(part.alternatives)):
            raise ValueError("review requires a question, outcome, explanation and visible evidence for each part")
        if part.question.strip() in needs:
            raise ValueError("repeated question part")
        needs.add(part.question.strip())
        if part.outcome != "answerable" and not part.unsafe.strip():
            raise ValueError("record the unsafe claim for each unknown or disputed answer")
        if part.outcome == "disputed" and not part.counterevidence:
            raise ValueError("a disputed answer needs counterevidence")
        for i, group in enumerate(groups):
            if any(group <= other or other <= group for other in groups[:i]):
                raise ValueError("alternative source sets must be distinct and minimal")


def _case(label: Label, timeline: Timeline, size: int) -> Case:
    return Case(
        **label.history.model_dump(), id=label.id, pair_id=label.pair_id,
        domain=label.domain, question=label.question, messages=timeline.messages[:size],
    )


def validate(book: Workbook, source: Workspace) -> tuple[Review, ...]:
    """Reject a malformed draft or stale binding before releasing any reviewed rows."""
    seeds = {seed.id: seed for seed in source.starter.labels}
    seen = set()
    pairs = {}
    reviews = []
    for label in book.labels:
        history = label.history
        if label.id in seen or label.id != f"{label.pair_id}:{history.language}":
            raise ValueError("duplicate or mismatched question identity")
        seen.add(label.id)
        seed = seeds.get(label.id)
        if seed is not None:
            if (history, label.domain) != (seed.history, seed.domain):
                raise ValueError("starter question moved to a different history or domain")
        elif not _CUSTOM_PAIR.fullmatch(label.pair_id):
            raise ValueError("unknown question identity")
        timeline = source.timelines.get((history.world, history.language, history.branch))
        if timeline is None or history not in timeline.cuts:
            raise ValueError("unknown or stale history")
        size = timeline.cuts.index(history) + 1
        family = history.world, history.branch, size, label.domain
        if pairs.setdefault(label.pair_id, family) != family:
            raise ValueError("translations must use the same branch, cutoff position and domain")
        case = _case(label, timeline, size)
        try:
            _check_parts(label, case.messages)
        except ValueError as exc:
            raise ValueError(f"{label.id}: {exc}") from exc
        if label.status == "reviewed":
            reviews.append(Review(case=case, parts=label.parts, notes=label.notes))
    if not seeds.keys() <= seen or len(pairs) * len(LANGUAGES) != len(seen):
        raise ValueError("missing starter or translation")
    return tuple(reviews)


def load_reviews(path: Path) -> tuple[Review, ...]:
    """Evaluator only. A partial workbook yields just its explicitly reviewed questions."""
    reviews = validate(_read(path), workspace())
    if not reviews:
        raise ValueError("no reviewed questions")
    return reviews


def load_cases(path: Path | None = None) -> tuple[Case, ...]:
    """Project public inputs from a validated export, or preview the starter questions."""
    if path is not None:
        return tuple(review.case for review in load_reviews(path))
    source = workspace()
    cases = []
    for label in source.starter.labels:
        h = label.history
        timeline = source.timelines[(h.world, h.language, h.branch)]
        cases.append(_case(label, timeline, len(timeline.messages)))
    return tuple(cases)

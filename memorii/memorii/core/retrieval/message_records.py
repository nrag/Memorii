"""Immutable inputs to one search. Only the source owner can establish eligibility."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Literal


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def text(value: str) -> bool:
    return isinstance(value, str) and bool(value.strip()) and bool(value.encode())


def utc(value: datetime) -> bool:
    return isinstance(value, datetime) and value.utcoffset() == timedelta(0)


@dataclass(frozen=True)
class Message:
    source_id: str
    text: str
    retained_at: datetime
    speaker: str | None = None
    source_time: datetime | None = None
    channel: str | None = None
    language: str | None = None

    def __post_init__(self) -> None:
        if not text(self.source_id) or not text(self.text) or not utc(self.retained_at):
            raise ValueError("Missing source identity, original or UTC retention time")
        if any(v is not None and not text(v) for v in (self.speaker, self.channel, self.language)):
            raise ValueError("Invalid attribution")
        if self.source_time is not None and self.source_time.utcoffset() is None:
            raise ValueError("Ambiguous source time")

    @property
    def version(self) -> str:
        return digest(
            [
                self.source_id,
                self.text,
                self.retained_at.isoformat(),
                self.speaker,
                self.source_time.isoformat() if self.source_time else None,
                self.channel,
                self.language,
            ]
        )


@dataclass(frozen=True)
class Link:
    from_id: str
    to_id: str
    kind: Literal["reply", "forward", "revision"]

    def __post_init__(self) -> None:
        if self.kind not in ("reply", "forward", "revision") or self.from_id == self.to_id:
            raise ValueError("Invalid authenticated link")


@dataclass(frozen=True)
class SearchLimits:
    scan: int
    query_bytes: int
    candidates: int
    messages: int
    text_bytes: int
    hops: int
    follow_ups: int
    rewrites: int = 0

    def __post_init__(self) -> None:
        for key, value in asdict(self).items():
            if type(value) is not int or value < (0 if key in {"hops", "follow_ups", "rewrites"} else 1):
                raise ValueError("Invalid search limits")
        if self.messages > self.candidates:
            raise ValueError("Packet exceeds candidate capacity")


@dataclass(frozen=True)
class ProjectionPolicy:
    scope: str
    branch: str
    grant: str
    generator: str
    prompt_digest: str
    context_policy: str
    confidence_policy: str
    cutoff: float

    def __post_init__(self) -> None:
        if not all(text(v) for k, v in asdict(self).items() if k != "cutoff"):
            raise ValueError("Incomplete projection policy")
        if not valid_score(self.cutoff):
            raise ValueError("Missing confidence threshold")


def valid_score(number: float) -> bool:
    return type(number) in (int, float) and 0 <= number <= 1 and math.isfinite(number)


@dataclass(frozen=True)
class Occurrence:
    start: int
    end: int
    quote: str

    def matches(self, original: bytes) -> bool:
        return (
            type(self.start) is int
            and type(self.end) is int
            and 0 <= self.start < self.end <= len(original)
            and text(self.quote)
            and original[self.start : self.end] == self.quote.encode()
        )


@dataclass(frozen=True)
class Pair:
    occurrence: Occurrence
    question: str
    answer: str
    prior_versions: tuple[str, ...] = ()


@dataclass(frozen=True)
class Mention:
    occurrence: Occurrence
    proposed_type: str
    confidence: float


@dataclass(frozen=True)
class PairProposal:
    quote: str
    question: str
    answer: str
    context: tuple[str, ...]


@dataclass(frozen=True)
class MentionProposal:
    quote: str
    proposed_type: str
    confidence: int


def qualify_proposals(
    message: Message, context: tuple[Message, ...], pairs: tuple[PairProposal, ...],
    mentions: tuple[MentionProposal, ...], population: str,
) -> Projection:
    """Qualify independent discovery proposals against original bytes and visible context."""
    versions = {item.source_id: item.version for item in context}

    def occurrence(quote: str) -> Occurrence | None:
        if not text(quote):
            return None
        original, phrase = message.text.encode(), quote.encode()
        start = original.find(phrase)
        if start < 0 or start != original.rfind(phrase):
            return None
        return Occurrence(start, start + len(phrase), quote)

    accepted_pairs: list[Pair] = []
    accepted_mentions: list[Mention] = []
    rejected = 0
    for proposal in pairs:
        span = occurrence(proposal.quote)
        if (span is None or not text(proposal.question) or not text(proposal.answer)
                or len(set(proposal.context)) != len(proposal.context)
                or any(not text(ref) or ref not in versions for ref in proposal.context)):
            rejected += 1
            continue
        accepted_pairs.append(Pair(span, proposal.question, proposal.answer, tuple(versions[ref] for ref in proposal.context)))
    for proposal in mentions:
        span = occurrence(proposal.quote)
        if (span is None or not text(proposal.proposed_type) or type(proposal.confidence) is not int
                or not 0 <= proposal.confidence <= 100):
            rejected += 1
            continue
        accepted_mentions.append(Mention(span, proposal.proposed_type, proposal.confidence / 100))
    return Projection(
        message.version, population, tuple(versions.values()), (), message.retained_at,
        tuple(accepted_pairs), tuple(accepted_mentions), rejected,
    )


@dataclass(frozen=True)
class Projection:
    """The generator adapter binds inputs independently of the model's cited references."""

    version: str
    prefix: str
    context_versions: tuple[str, ...]
    upstream_versions: tuple[str, ...]
    recorded_at: datetime
    pairs: tuple[Pair, ...]
    mentions: tuple[Mention, ...]
    rejection_count: int = 0

    def __post_init__(self) -> None:
        if type(self.rejection_count) is not int or self.rejection_count < 0:
            raise ValueError("Invalid projection rejection count")


@dataclass(frozen=True)
class Hints:
    qa: str
    entities: str
    related: tuple[str, ...]


@dataclass(frozen=True)
class Index:
    policy: ProjectionPolicy
    population: str
    rows: tuple[Projection, ...]
    seal: str


def prefix(policy: ProjectionPolicy, messages: tuple[Message, ...]) -> str:
    return digest([asdict(policy), [m.version for m in messages]])


def _seal(population: str, rows: tuple[Projection, ...]) -> str:
    return digest([population, [dict(asdict(row), recorded_at=row.recorded_at.isoformat()) for row in rows]])


def publish(policy: ProjectionPolicy, messages: tuple[Message, ...], rows: tuple[Projection, ...]) -> Index:
    """One synchronous private build. Require an explicit row even for empty outputs."""
    if tuple(row.version for row in rows) != tuple(m.version for m in messages):
        raise ValueError("Partial or mixed projection build")
    population = prefix(policy, messages)
    return Index(policy, population, rows, _seal(population, rows))


def verified_hints(
    policy: ProjectionPolicy, index: Index, messages: tuple[Message, ...], links: tuple[Link, ...], cut: datetime
) -> tuple[dict[str, Hints], int]:
    if index.policy != policy or publish(policy, messages, index.rows) != index:
        raise ValueError("Projection scope, versions, policy or seal changed")
    obsolete = {link.to_id for link in links if link.kind == "revision"}
    prior: dict[str, str] = {}
    result: dict[str, Hints] = {}
    dropped = 0
    for i, (m, row) in enumerate(zip(messages, index.rows, strict=True)):
        dropped += row.rejection_count
        parents = set(row.context_versions)
        dependencies = parents.union(row.upstream_versions)
        valid = (
            utc(row.recorded_at)
            and m.retained_at <= row.recorded_at <= cut
            and row.prefix == prefix(policy, messages[: i + 1])
            and len(parents) == len(row.context_versions)
            and len(set(row.upstream_versions)) == len(row.upstream_versions)
            and dependencies <= prior.keys()
            and m.source_id not in obsolete
            and not obsolete.intersection(prior[v] for v in dependencies)
        )
        prior[m.version] = m.source_id
        if not valid:
            dropped += 1
            continue
        original = m.text.encode()
        pairs: dict[Occurrence, str] = {}
        entities: dict[Occurrence, str] = {}
        neighbors: dict[str, None] = {}
        for pair in row.pairs:
            refs = set(pair.prior_versions)
            if (
                len(refs) != len(pair.prior_versions)
                or not refs <= parents
                or not pair.occurrence.matches(original)
                or not text(pair.question)
                or not text(pair.answer)
            ):
                dropped += 1
                continue
            if pair.occurrence not in pairs:
                pairs[pair.occurrence] = f"{pair.question} {pair.answer}"
                neighbors.update(dict.fromkeys(prior[v] for v in pair.prior_versions))
        for item in row.mentions:
            if (
                not valid_score(item.confidence)
                or item.confidence < policy.cutoff
                or not text(item.proposed_type)
                or not item.occurrence.matches(original)
            ):
                dropped += 1
                continue
            # Unverified resolved names are deliberately absent from the input contract.
            entities.setdefault(item.occurrence, f"{item.occurrence.quote} {item.proposed_type}")
        result[m.source_id] = Hints(" ".join(pairs.values()), " ".join(entities.values()), tuple(neighbors))
    return result, dropped

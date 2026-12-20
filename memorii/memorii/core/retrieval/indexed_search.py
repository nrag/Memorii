"""Indexed discovery and bounded, conversation-aware original context."""

from dataclasses import dataclass
from datetime import datetime

from memorii.core.retrieval.message_records import (
    Index,
    Message,
    ProjectionPolicy,
    SearchLimits,
    text,
    utc,
    verified_hints,
)
from memorii.core.retrieval.message_search import (
    IdentifierGap,
    Scorer,
    SearchResult,
    identifier_gaps,
    search_synthetic,
)
from memorii.core.retrieval.planner import RetrievalPlanner
from memorii.domain.retrieval import RetrievalScope


@dataclass(frozen=True)
class Turn:
    message: Message
    conversation: str
    position: int


@dataclass(frozen=True)
class IndexedPacket:
    seed: SearchResult
    messages: tuple[Message, ...]
    limitations: tuple[str, ...]
    gaps: tuple[IdentifierGap, ...]
    qa_sources: int
    entity_sources: int


def validate_turns(turns: tuple[Turn, ...], reference_time: datetime) -> None:
    if not utc(reference_time) or not isinstance(turns, tuple):
        raise ValueError("Invalid snapshot or reference time")
    ids: set[str] = set()
    positions: set[tuple[str, int]] = set()
    previous: tuple[datetime, str] | None = None
    last_position: dict[str, int] = {}
    for turn in turns:
        if not isinstance(turn, Turn) or not isinstance(turn.message, Message) or not text(turn.conversation):
            raise ValueError("Incomplete turn membership")
        msg = turn.message
        order = (msg.retained_at, msg.source_id)
        if (
            type(turn.position) is not int
            or turn.position < 0
            or msg.retained_at > reference_time
            or msg.source_id in ids
            or (turn.conversation, turn.position) in positions
            or (previous is not None and order < previous)
            or turn.position <= last_position.get(turn.conversation, -1)
        ):
            raise ValueError("Unsafe, duplicate or unsorted turn")
        ids.add(msg.source_id)
        positions.add((turn.conversation, turn.position))
        previous = order
        last_position[turn.conversation] = turn.position


def expand(
    turns: tuple[Turn, ...],
    seed: SearchResult,
    query: str,
    *,
    qa_sources: int = 0,
    entity_sources: int = 0,
) -> IndexedPacket:
    by_id = {turn.message.source_id: turn for turn in turns}
    if len(by_id) != len(turns) or any(
        by_id.get(m.source_id) is None or by_id[m.source_id].message != m for m in seed.messages
    ):
        raise ValueError("Seeds do not match snapshot")
    selected = {m.source_id for m in seed.messages}
    pool = set(seed.candidates)
    if (
        len(selected) != len(seed.messages)
        or len(selected) > 12
        or len(seed.candidates) > 24
        or len(pool) != len(seed.candidates)
        or not selected <= pool <= by_id.keys()
    ):
        raise ValueError("Invalid seeds")
    size = sum(len(m.text.encode()) for m in seed.messages)
    if size > 24000:
        raise ValueError("Seeds exceed context budget")
    origins = [by_id[m.source_id] for m in seed.messages]
    candidates = [
        t
        for t in turns
        if t.message.source_id not in selected and any(t.conversation == s.conversation for s in origins)
    ]
    candidates.sort(
        key=lambda t: (
            t.message.speaker != "user",
            min(abs(t.position - s.position) for s in origins if s.conversation == t.conversation),
            t.message.retained_at,
            t.message.source_id,
        )
    )
    clipped = False
    for turn in candidates:
        length = len(turn.message.text.encode())
        if len(selected) >= 32 or size + length > 24000:
            clipped = True
            continue
        selected.add(turn.message.source_id)
        size += length
    messages = tuple(t.message for t in turns if t.message.source_id in selected)
    visible_ids = pool | selected
    visible = tuple(t.message for t in turns if t.message.source_id in visible_ids)
    gaps = tuple(identifier_gaps(query, visible, tuple(m.source_id for m in messages), seed.links))
    limitations = list(seed.limitations)
    if clipped and "context_limited" not in limitations:
        limitations.append("context_limited")
    if (gaps or not messages) and "incomplete_support" not in limitations:
        limitations.append("incomplete_support")
    order = (
        "lexical_only",
        "optional_channel_unavailable",
        "context_limited",
        "incomplete_support",
        "follow_up_exhausted",
    )
    limitations.sort(key=lambda flag: order.index(flag) if flag in order else len(order))
    return IndexedPacket(seed, messages, tuple(limitations), gaps, qa_sources, entity_sources)


def search_indexed(
    query: str,
    turns: tuple[Turn, ...],
    *,
    reference_time: datetime,
    policy: ProjectionPolicy,
    index: Index | None,
    scorer: Scorer,
    rerank: Scorer,
) -> IndexedPacket:
    validate_turns(turns, reference_time)
    if policy.cutoff < 0.95:
        raise ValueError("Entity confidence cutoff must be at least 0.95")
    messages = tuple(t.message for t in turns)
    limits = SearchLimits(1024, 4096, 24, 12, 24000, 2, 1, 4)
    plan = RetrievalPlanner().message_plan(query, RetrievalScope(task_id=policy.scope), limits)
    qa_sources = entity_sources = 0
    if index is not None:
        hints, _ = verified_hints(policy, index, messages, (), reference_time)
        prior_by_conversation: dict[str, list[str]] = {}
        for turn, row in zip(turns, index.rows, strict=True):
            prior = prior_by_conversation.setdefault(turn.conversation, [])
            if any(version not in prior[-10:] for version in (*row.context_versions, *row.upstream_versions)):
                raise ValueError("Projection context crosses conversation or preceding window")
            prior.append(turn.message.version)
        qa_sources = sum(bool(h.qa) for h in hints.values())
        entity_sources = sum(bool(h.entities) for h in hints.values())
    seed = search_synthetic(
        query,
        messages,
        reference_time=reference_time,
        limits=limits,
        mode="ranked",
        rewrites=plan.parts[: limits.rewrites],
        policy=policy,
        index=index,
        scorer=scorer,
        rerank=rerank,
        focused=True,
    )
    return expand(turns, seed, query, qa_sources=qa_sources, entity_sources=entity_sources)

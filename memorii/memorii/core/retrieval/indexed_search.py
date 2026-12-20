"""Indexed discovery and bounded, conversation-aware original context."""

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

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
    FollowUp,
    IdentifierGap,
    Round,
    Scorer,
    SearchResult,
    _admit,
    _canonical,
    _ordered,
    _replaceable,
    _Snapshot,
    identifier_gaps,
    search_synthetic,
)
from memorii.core.retrieval.planner import RetrievalPlanner, split_question
from memorii.domain.retrieval import RetrievalScope

from .conversation_ranking import ranked_context
from .evidence_selection import select, tokens


@dataclass(frozen=True)
class Turn:
    message: Message
    conversation: str
    position: int


@dataclass(frozen=True)
class SearchPlan:
    decision: Literal["satisfied", "unsupported", "search"]
    need: int
    gap: str
    query: str
    anchor: str
    source_id: str


PlanSearch = Callable[[tuple[str, ...], tuple[Message, ...]], SearchPlan | None]


def _validate_plan(plan: SearchPlan, needs: tuple[str, ...], visible: dict[str, Message], limits: SearchLimits) -> None:
    if type(plan.need) is not int or not 0 <= plan.need < len(needs):
        raise ValueError("Unknown search need")
    if plan.decision in ("satisfied", "unsupported"):
        if plan.query or plan.anchor or plan.source_id:
            raise ValueError("Unexpected follow-up fields")
        if plan.decision == "satisfied" and (plan.need or plan.gap):
            raise ValueError("Conflicting satisfaction decision")
        if plan.decision == "unsupported" and not text(plan.gap):
            raise ValueError("Missing reason for abstention")
        return
    if plan.decision != "search" or not text(plan.gap) or len(plan.query.encode()) > limits.query_bytes:
        raise ValueError("Invalid follow-up")
    if plan.source_id and plan.source_id not in visible:
        raise ValueError("Unknown anchor source")
    origin = visible[plan.source_id].text if plan.source_id else needs[0]
    proposed = tokens(plan.query)
    anchor = tokens(plan.anchor)
    if (
        not anchor
        or plan.anchor not in origin
        or plan.anchor not in plan.query
        or not anchor <= tokens(origin) & proposed
        or not proposed <= tokens(needs[0]) | tokens(origin)
        or any(proposed == tokens(q) for q in needs)
    ):
        raise ValueError("Repeated or ungrounded search")


def _follow_up(
    seed: SearchResult,
    needs: tuple[str, ...],
    snapshot: _Snapshot,
    planner: PlanSearch,
    scorer: Scorer,
    rerank: Scorer,
) -> tuple[SearchResult, str]:
    rows, limits = snapshot.rows, snapshot.limits
    visible = {key: rows[key] for key in seed.candidates}
    unavailable = ("optional_channel_unavailable", *seed.limitations)
    try:
        suggestion = planner(needs, tuple(visible.values()))
        if suggestion is None:
            return replace(seed, limitations=unavailable), "unavailable"
        _validate_plan(suggestion, needs, visible, limits)
    except ValueError:
        return replace(seed, limitations=unavailable), "invalid"
    if suggestion.decision == "satisfied":
        return seed, "satisfied"
    incomplete = tuple(dict.fromkeys((*seed.limitations, "incomplete_support")))
    if suggestion.decision == "unsupported":
        return replace(seed, limitations=incomplete), "unsupported"
    attempt = FollowUp(suggestion.need, suggestion.query, suggestion.anchor, suggestion.source_id or None)
    selected = tuple(m.source_id for m in seed.messages)
    ranks = {key: -float(i) for i, key in enumerate(visible)}
    tail = [k for k in _replaceable(ranks, selected, list(seed.hits), seed.links) if k != attempt.source_id]
    free = limits.candidates - len(visible)
    if not free and not tail:
        return replace(seed, limitations=incomplete), "protected_pool"

    # This is the only charged search. Keep the original ranking intact on failure.
    trace = Round(attempt, (), "attempted")
    exhausted = (*incomplete, "follow_up_exhausted")
    try:
        extra = snapshot.rank(attempt.query, attempt.need, scorer)
        new: dict[str, float] = {}
        _admit(tuple(h for h in extra if h.source_id not in visible), new, free + len(tail))
        if not new:
            trace = replace(trace, stop="no_new_evidence")
            return replace(seed, rounds=(trace,), limitations=exhausted), trace.stop
        displaced = tuple(tail[: max(0, len(new) - free)])
        merged = tuple(k for k in visible if k not in displaced) + tuple(new)
        values = rerank(needs[0], tuple(rows[k] for k in merged))
        if values.keys() != set(merged) or any(
            type(v) not in (float, int) or not math.isfinite(v) for v in values.values()
        ):
            raise ValueError("Invalid merged scores")
        hits = seed.hits + tuple(replace(h, via=attempt.source_id) for h in extra if h.source_id in values)
        choice = select(values, hits, rows, seed.links, len(needs), limits, "ranked", reranked=True, focused=True)
    except (ValueError, OSError):
        trace = replace(trace, stop="failed")
        return replace(seed, rounds=(trace,), limitations=("optional_channel_unavailable", *exhausted)), trace.stop
    trace = replace(trace, stop="admitted", admitted=tuple(new), displaced=displaced)
    clipped = choice.limited or displaced or "context_limited" in seed.limitations
    # Admission and reranking cannot establish that the planner's semantic gap
    # was resolved. The reader must check the originals before claiming support.
    flags = (("context_limited",) if clipped else ()) + ("incomplete_support", "follow_up_exhausted")
    return replace(
        seed,
        messages=tuple(rows[k] for k in choice.selected),
        hits=hits,
        candidates=tuple(_ordered(values)),
        limitations=flags,
        rounds=(trace,),
    ), trace.stop


@dataclass(frozen=True)
class IndexedPacket:
    seed: SearchResult
    messages: tuple[Message, ...]
    limitations: tuple[str, ...]
    gaps: tuple[IdentifierGap, ...]
    qa_sources: int
    entity_sources: int
    planning: str
    conversation_scores: tuple[tuple[str, float], ...]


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
    conversation_scores: tuple[tuple[str, float], ...],
    qa_sources: int = 0,
    entity_sources: int = 0,
    planning: str = "not_applicable",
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
    # A follow-up can displace an initial match from the planner's bounded pool.
    matched = pool | {key for r in seed.rounds for key in r.displaced}
    conversations = {by_id[key].conversation for key in matched}
    bodies = {key: t.message.text for key, t in by_id.items() if t.conversation in conversations}
    clipped = False
    if "optional_channel_unavailable" not in seed.limitations:
        scores = dict(conversation_scores)
        ranked, kept = ranked_context(bodies, scores)
        if conversation_scores != tuple((key, scores[key]) for key in ranked):
            raise ValueError("Changed conversation ranking")
        selected = set(kept)
        clipped = len(selected) < len(ranked)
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
    return IndexedPacket(
        seed, messages, tuple(limitations), gaps, qa_sources, entity_sources, planning, conversation_scores
    )


_LIMITS = SearchLimits(1024, 4096, 24, 12, 24000, 2, 1, 4)


def search_queries(query: str) -> tuple[str, ...]:
    """Ordered unique queries used for planning and replay."""
    unique = {_canonical(query): query}
    for part in split_question(query)[: _LIMITS.rewrites]:
        unique.setdefault(_canonical(part), part)
    return tuple(unique.values())


def search_indexed(
    query: str,
    turns: tuple[Turn, ...],
    *,
    reference_time: datetime,
    policy: ProjectionPolicy,
    index: Index | None,
    scorer: Scorer,
    rerank: Scorer,
    planner: PlanSearch,
) -> IndexedPacket:
    validate_turns(turns, reference_time)
    if policy.cutoff < 0.95:
        raise ValueError("Entity confidence cutoff must be at least 0.95")
    messages = tuple(t.message for t in turns)
    limits = _LIMITS
    plan = RetrievalPlanner().message_plan(query, RetrievalScope(task_id=policy.scope), limits)
    qa_sources = entity_sources = 0
    hints = {}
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
    membership = {t.message.source_id: t.conversation for t in turns}
    scores: dict[str, float] = {}

    def rerank_matches(question: str, matches: tuple[Message, ...]) -> dict[str, float]:
        groups = {membership[m.source_id] for m in matches}
        pending = tuple(t.message for t in turns if t.conversation in groups and t.message.source_id not in scores)
        if pending:
            values = rerank(question, pending)
            ranked_context({m.source_id: m.text for m in pending}, values)
            scores.update(values)
        return {m.source_id: scores[m.source_id] for m in matches}

    seed = search_synthetic(
        query,
        messages,
        reference_time=reference_time,
        limits=replace(limits, follow_ups=0),
        mode="ranked",
        rewrites=plan.parts[: limits.rewrites],
        policy=policy,
        index=index,
        scorer=scorer,
        rerank=rerank_matches,
        focused=True,
    )
    status = "not_applicable"
    if messages and "optional_channel_unavailable" not in seed.limitations:
        # The initial scan cannot spend the planner's round on a literal lookup.
        seed = replace(seed, limitations=tuple(f for f in seed.limitations if f != "follow_up_exhausted"))
        snapshot = _Snapshot({m.source_id: m for m in messages}, hints, (), True, limits)
        seed, status = _follow_up(seed, search_queries(query), snapshot, planner, scorer, rerank_matches)
    ranking = tuple((key, scores[key]) for key in _ordered(scores))
    return expand(
        turns,
        seed,
        query,
        conversation_scores=ranking,
        qa_sources=qa_sources,
        entity_sources=entity_sources,
        planning=status,
    )

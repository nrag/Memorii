"""Conversation windows are discovery documents. Only their members can be evidence."""

import math
from dataclasses import dataclass
from datetime import datetime

from .indexed_search import Turn, validate_turns
from .message_records import Message, digest
from .message_search import _ordered

WIDTH = 3
STRIDE = 2
DEPTH = 12
OFFSET = 10


@dataclass(frozen=True)
class Window:
    document: Message
    members: tuple[str, ...]


def windows(turns: tuple[Turn, ...], clock: datetime) -> tuple[Window, ...]:
    validate_turns(turns, clock)
    groups: dict[str, list[Turn]] = {}
    for turn in turns:
        groups.setdefault(turn.conversation, []).append(turn)
    result = []
    for conversation, group in groups.items():
        for start in range(0, len(group) - 1, STRIDE):
            span = group[start : start + WIDTH]
            key = digest([conversation, [(t.position, t.message.version) for t in span]])
            body = "\n".join(t.message.text for t in span)
            document = Message(key, body, span[-1].message.retained_at)
            result.append(Window(document, tuple(t.message.source_id for t in span)))
    return tuple(result)


@dataclass(frozen=True)
class WindowRanking:
    query_digest: str
    members: tuple[tuple[str, ...], ...]


def rank_windows(population: tuple[Window, ...], query: str, scores: dict[str, float]) -> WindowRanking:
    members = {w.document.source_id: w.members for w in population}
    count = min(DEPTH, len(population))
    if (
        len(scores) != count
        or not scores.keys() <= members.keys()
        or any(type(v) is not float for v in scores.values())
        or sorted(scores.values(), reverse=True) != [1.0 / i for i in range(1, count + 1)]
    ):
        raise ValueError("Incomplete or invalid conversation ranking")
    return WindowRanking(digest(query), tuple(members[key] for key in _ordered(scores)))


def fuse(originals: dict[str, float], ranking: WindowRanking) -> dict[str, float]:
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in originals.values()):
        raise ValueError("Invalid original ranking")
    best: dict[str, int] = {}
    for rank, members in enumerate(ranking.members, 1):
        for key in members:
            best.setdefault(key, rank)
    combined = {key: 1 / (OFFSET + rank) for key, rank in best.items()}
    for rank, key in enumerate(_ordered(originals), 1):
        combined[key] = combined.get(key, 0.0) + 1 / (OFFSET + rank)
    return combined

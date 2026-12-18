"""Rank and exchange whole records within an admitted candidate set."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Literal

from .message_records import Link, Message, SearchLimits

_WORD = re.compile(r"[^\W_]+(?:[-.][^\W_]+)*")


def normalize(token: str) -> str:
    return unicodedata.normalize("NFKC", token).casefold()


def spans(value: str) -> dict[str, tuple[int, int]]:
    offsets = [0]
    for letter in value:
        offsets.append(offsets[-1] + len(letter.encode()))
    return {normalize(m[0]): (offsets[m.start()], offsets[m.end()]) for m in _WORD.finditer(value)}


def tokens(value: str) -> frozenset[str]:
    return frozenset(normalize(t) for t in _WORD.findall(value))


@dataclass(frozen=True)
class Hit:
    source_id: str
    channel: str
    rank: int
    score: float
    need: int
    ranges: tuple[tuple[int, int], ...] = ()
    via: str | None = None


class Postings:
    def __init__(self, documents: dict[str, str]) -> None:
        self.terms = {k: Counter(normalize(t) for t in _WORD.findall(v)) for k, v in documents.items() if v}
        self.frequencies = Counter(t for items in self.terms.values() for t in items)
        self.average = sum(c.total() for c in self.terms.values()) / max(1, len(self.terms)) or 1.0

    def weight(self, token: str) -> float:
        return math.log((len(self.terms) + 1) / (self.frequencies[token] + 0.5))

    def bm25(self, terms: frozenset[str]) -> dict[str, float]:
        out = {}
        for key, counts in self.terms.items():
            scale = 1.2 * (0.25 + 0.75 * counts.total() / self.average)
            score = sum(
                self.weight(t) * 2.2 * counts[t] / (counts[t] + scale) for t in sorted(terms.intersection(counts))
            )
            if score > 0:
                out[key] = score
        return out


class InsufficientBudget(ValueError):
    """No whole matching source can be released within the budget."""


@dataclass(frozen=True)
class Selection:
    selected: tuple[str, ...]
    gaps: tuple[int, ...]
    incomplete: bool
    limited: bool
    exchanges: tuple[tuple[str, str, str], ...]


SelectionMode = Literal["ranked", "joint", "complete", "isolate"]


def select(
    scores: dict[str, float],
    hits: tuple[Hit, ...],
    sources: dict[str, Message],
    links: tuple[Link, ...],
    needs: int,
    limits: SearchLimits,
    mode: SelectionMode,
    *,
    reranked: bool = False,
) -> Selection:
    if mode not in ("ranked", "joint", "complete", "isolate"):
        raise ValueError("Unknown selection policy")
    by_need: dict[str, set[int]] = defaultdict(set)
    for h in hits:
        # A nearest-neighbor list exists even when no source mentions the subject.
        if h.need >= 0 and h.source_id in scores and h.channel != "semantic":
            by_need[h.source_id].add(h.need)
    missing = set(range(needs)).difference(*(by_need[i] for i in scores))
    neighbors: dict[str, set[str]] = defaultdict(set)
    latest: dict[str, set[str]] = defaultdict(set)
    for edge in links:
        if edge.kind == "revision":
            latest[edge.to_id].add(edge.from_id)
        if edge.from_id in scores and edge.to_id in scores:
            neighbors[edge.from_id].add(edge.to_id)
            neighbors[edge.to_id].add(edge.from_id)
    # Estimate complementary coverage from this admitted set only. Require two
    # independent rare terms to suggest a neighborhood. These are never links.
    document_terms = {i: tokens(sources[i].text) for i in scores}
    frequency = Counter(t for ts in document_terms.values() for t in ts)
    matched: dict[str, set[str]] = defaultdict(set)
    for hit in hits:
        if hit.channel == "lexical" and hit.source_id in scores:
            raw = sources[hit.source_id].text.encode()
            matched[hit.source_id].update(normalize(raw[a:b].decode()) for a, b in hit.ranges)
    corroborates: dict[str, set[str]] = defaultdict(set)
    for i in scores:
        rare = {t for t in document_terms[i] if frequency[t] ** 2 <= len(scores)}
        for j in scores:
            if i != j and len(rare & document_terms[j]) >= 2:
                corroborates[i].add(j)
    importance = {t: math.log((1 + len(scores)) / (1 + f)) for t, f in frequency.items()}
    sizes = {i: len(sources[i].text.encode()) for i in scores}
    chosen: list[str] = []
    space = limits.text_bytes
    pending = set(range(needs))
    covered: set[str] = set()
    scale = max((abs(value) for value in scores.values()), default=0.0) or 1.0
    leaders: set[str] = set()
    if reranked:
        for key in sorted(scores, key=lambda i: (-scores[i], i)):
            if sizes[key] <= space:
                leaders.add(key)
            if len(leaders) == 2:
                break
    while len(chosen) < limits.messages:
        available = [i for i in scores if i not in chosen and sizes[i] <= space]
        if not available:
            break

        def priority(i: str) -> tuple[int, int, float, str]:
            connected = len(neighbors[i].intersection(chosen))
            new = len(pending.intersection(by_need[i]))
            if mode == "ranked":
                return 0, 0, -scores[i], i
            gain = sum(importance.get(t, 0.0) for t in sorted(matched[i] - covered))
            bridge = sum(scores[n] / scale for n in sorted(neighbors[i]))
            context = min(2, len(corroborates[i].intersection(chosen)))
            utility = scores[i] / scale + 0.5 * bridge + 0.16 * gain + 0.45 * min(2, connected) + 0.12 * context
            return -new, int(i not in leaders), -utility, i

        best = min(available, key=priority)
        chosen.append(best)
        space -= sizes[best]
        pending.difference_update(by_need[best])
        covered.update(matched[best])
    if scores and not chosen:
        raise InsufficientBudget("A complete source does not fit")

    exchanges: list[tuple[str, str, str]] = []
    revisions = {x for edge in links if edge.kind == "revision" for x in (edge.to_id, edge.from_id)}
    protected = revisions | {h.source_id for h in hits if h.channel == "literal"}

    # Close revisions over the whole packet, including a parent selected last.
    # Each successful round adds a protected revision. Never drop a distinct
    # question part or borrow a source from outside the admitted pool.
    def close_revisions() -> None:
        nonlocal space
        kept = set(chosen)
        while missing_revisions := {v for i in kept for v in latest[i] if v in scores and v not in kept}:
            for new in sorted(missing_revisions, key=lambda i: (-scores[i], i)):
                after = kept | {new}
                freed = space
                removals: list[str] = []
                for old in sorted(kept - revisions, key=lambda i: (scores[i], i)):
                    if len(after) <= limits.messages and freed >= sizes[new]:
                        break
                    remaining = after - {old}
                    if by_need[old].difference(*(by_need[i] for i in remaining)):
                        continue
                    after = remaining
                    freed += sizes[old]
                    removals.append(old)
                if len(after) > limits.messages or freed < sizes[new]:
                    continue
                for old in removals:
                    chosen.remove(old)
                    exchanges.append(("revision", old, new))
                chosen.append(new)
                space = freed - sizes[new]
                kept = after
                break
            else:
                break

    def exchange(reason: str) -> None:
        nonlocal space
        kept = set(chosen)
        # Completion considers bridges and replies. Isolation needs
        # positive evidence of an alternative context, not simply a missing link.
        options = [
            i
            for i in scores
            if i not in kept and (neighbors[i] & kept or (reason == "isolation" and corroborates[i] & kept))
        ]
        options.sort(key=lambda i: (-len(neighbors[i] & kept), -scores[i], i))
        for new in options:
            attached = neighbors[new] & kept
            if (
                reason == "completion"
                and len(attached) < 2
                and not any(edge.from_id == new and edge.to_id in attached and edge.kind == "reply" for edge in links)
            ):
                continue
            for old in sorted(chosen, key=lambda i: (scores[i], i)):
                if old in protected or old in attached or sizes[new] > space + sizes[old]:
                    continue
                if old in leaders and reason == "completion":
                    continue
                if reason == "isolation" and (
                    # A shared phrase can invite another read, but cannot show
                    # that a stronger original belongs to a different thread.
                    not neighbors[old]
                    or (neighbors[old] | corroborates[old]) & kept
                    or not ((neighbors[new] | corroborates[new]) & kept)
                ):
                    continue
                after = kept.difference({old}) | {new}
                if (
                    neighbors[old] & kept
                    or by_need[old].difference(*(by_need[i] for i in after))
                    or matched[old].difference(*(matched[i] for i in after))
                    or latest[new] - after
                ):
                    continue
                chosen[chosen.index(old)] = new
                space += sizes[old] - sizes[new]
                exchanges.append((reason, old, new))
                return

    if mode != "ranked":
        close_revisions()
    if mode in ("complete", "isolate"):
        exchange("completion")
    if mode == "isolate":
        exchange("isolation")
    uncovered = set(range(needs)).difference(*(by_need[i] for i in chosen))
    incomplete = bool(uncovered or any(latest[i].difference(chosen) for i in chosen))
    ordered = tuple(sorted(chosen, key=lambda i: (sources[i].retained_at, i)))
    return Selection(ordered, tuple(sorted(missing)), incomplete, len(chosen) < len(scores), tuple(exchanges))

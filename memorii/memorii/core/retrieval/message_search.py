"""Request-private search. The enrolled native path cannot accept model extensions."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from datetime import datetime

from .evidence_selection import (
    Hit,
    Postings,
    SelectionMode,
    identifiers,
    introduced_identifiers,
    normalize,
    select,
    spans,
    tokens,
)
from .evidence_selection import InsufficientBudget as InsufficientBudget
from .message_records import Hints, Index, ProjectionPolicy, text, utc, verified_hints
from .message_records import Link as Link
from .message_records import Message as Message
from .message_records import SearchLimits as SearchLimits
from .planner import split_question


@dataclass(frozen=True)
class FollowUp:
    need: int
    query: str
    anchor: str
    source_id: str | None = None


@dataclass(frozen=True)
class Round:
    attempt: FollowUp
    admitted: tuple[str, ...]
    stop: str
    displaced: tuple[str, ...] = ()


@dataclass(frozen=True)
class SearchResult:
    messages: tuple[Message, ...]
    links: tuple[Link, ...]
    limitations: tuple[str, ...]
    candidates: tuple[str, ...]
    hits: tuple[Hit, ...]
    rounds: tuple[Round, ...]
    exchanges: tuple[tuple[str, str, str], ...]
    channels: tuple[str, ...]
    discarded: int


Planner = Callable[[tuple[str, ...], tuple[int, ...], tuple[Message, ...]], FollowUp | None]
Scorer = Callable[[str, tuple[Message, ...]], dict[str, float]]


def _ordered(values: dict[str, float]) -> list[str]:
    return sorted(values, key=lambda key: (-values[key], key))


class _Snapshot:
    def __init__(
        self,
        rows: dict[str, Message],
        hints: dict[str, Hints],
        links: tuple[Link, ...],
        indexed: bool,
        limits: SearchLimits,
    ) -> None:
        self.rows = rows
        self.limits = limits
        self.lexical = Postings({i: m.text for i, m in rows.items()})
        self.channels = {
            "lexical": self.lexical,
            "metadata": Postings({i: " ".join(s for s in (m.channel, m.speaker) if s) for i, m in rows.items()}),
        }
        if indexed:
            self.channels["qa"] = Postings({i: h.qa for i, h in hints.items()})
            self.channels["entities"] = Postings({i: h.entities for i, h in hints.items()})
        self.locations = {i: spans(m.text) for i, m in rows.items()}
        self.edges: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for link in links:
            self.edges[link.to_id].append((link.kind + "_child", link.from_id))
            self.edges[link.from_id].append((link.kind + "_parent", link.to_id))
        for key, hint in hints.items():
            self.edges[key].extend(("context", other) for other in hint.related)

    def rank(self, query: str, need: int, learned: Scorer | None) -> tuple[Hit, ...]:
        terms = tokens(query)
        out = []
        scores = {name: index.bm25(terms) for name, index in self.channels.items()}
        literal = query.encode()
        scores["literal"] = {i: 1.0 for i, m in self.rows.items() if query in m.text}
        if learned is not None:
            extra = learned(query, tuple(self.rows.values()))
            if not extra.keys() <= self.rows.keys() or any(
                type(x) not in (int, float) or not math.isfinite(x) for x in extra.values()
            ):
                raise ValueError("Unbound channel score")
            scores["semantic"] = extra
        for name, ranking in scores.items():
            for rank, key in enumerate(_ordered(ranking), 1):
                ranges: tuple[tuple[int, int], ...] = ()
                if name == "lexical":
                    ranges = tuple(sorted(self.locations[key][term] for term in terms & self.locations[key].keys()))
                if name == "literal":
                    start = self.rows[key].text.encode().index(literal)
                    ranges = ((start, start + len(literal)),)
                out.append(Hit(key, name, rank, ranking[key], need, ranges))
        return tuple(out)

    def lookup_identifier(self, proposal: FollowUp) -> tuple[Hit, ...]:
        """Charged literal route. Neither approximate scores nor substrings can admit a record."""
        seed = proposal.source_id
        if seed is None or proposal.query != proposal.anchor or proposal.anchor not in identifiers(self.rows[seed].text):
            raise ValueError("Unbound identifier")
        seen = {self.rows[seed].speaker, None}
        matches = []
        for key in sorted(self.rows):
            message = self.rows[key]
            if key == seed or (offset := identifiers(message.text).get(proposal.anchor)) is None:
                continue
            start = len(message.text[:offset].encode())
            if any(kind == "forward_parent" for kind, _ in self.edges[key]):
                continue
            matches.append((message.speaker in seen, key, start))
            seen.add(message.speaker)
        return tuple(
            Hit(key, "literal", rank, 1.0, proposal.need, ((start, start + len(proposal.anchor.encode())),), via=seed)
            for rank, (_, key, start) in enumerate(sorted(matches), 1)
        )

    def connected(self, key: str) -> list[tuple[str, str]]:
        direct = sorted(self.edges[key], key=lambda x: (not x[0].startswith("revision"), x))
        content = self.lexical.terms.get(key, {})
        rare = {t for t in content if self.lexical.frequencies[t] <= 3 and len(t) > 2}
        record = self.rows[key]
        nearby = []
        for other, row in self.rows.items():
            if other == key:
                continue
            if rare.intersection(self.lexical.terms.get(other, {})):
                direct.append(("shared", other))
            if record.channel and record.channel == row.channel and record.source_time and row.source_time:
                nearby.append((abs((record.source_time - row.source_time).total_seconds()), other))
        return direct + [("neighbor", other) for _, other in sorted(nearby)[:2]]


def _expand(
    snapshot: _Snapshot, pool: dict[str, float], trace: list[Hit], visited: set[str], seeds: tuple[str, ...]
) -> None:
    frontier = _ordered({i: pool[i] for i in seeds})
    for _ in range(snapshot.limits.hops):
        next_hop = []
        for key in frontier:
            if key in visited:
                continue
            visited.add(key)
            for channel, other in snapshot.connected(key):
                if other in pool or len(pool) >= snapshot.limits.candidates:
                    continue
                pool[other] = pool[key] * 0.5
                next_hop.append(other)
                trace.append(Hit(other, channel, len(next_hop), pool[other], -1, via=key))
        frontier = next_hop
        if not frontier:
            break


def _admit(hits: tuple[Hit, ...], pool: dict[str, float], capacity: int) -> bool:
    fused: dict[str, float] = defaultdict(float)
    for h in hits:
        fused[h.source_id] += 1 / (10 + h.rank)
    clipped = False
    for key in _ordered(fused):
        if key not in pool and len(pool) >= capacity:
            clipped = True
            continue
        pool[key] = pool.get(key, 0.0) + fused[key]
    return clipped


def _focus(needs: tuple[str, ...], gaps: tuple[int, ...], visible: tuple[Message, ...]) -> FollowUp | None:
    for ordinal in gaps:
        words = spans(needs[ordinal])
        if len(words) > 1:
            start, end = max(words.values(), key=lambda pair: pair[1] - pair[0])
            anchor = needs[ordinal].encode()[start:end].decode()
            return FollowUp(ordinal, anchor, anchor)
    return None


def _canonical(query: str) -> str:
    return " ".join(normalize(query).split())


@dataclass(frozen=True)
class IdentifierGap:
    source_id: str
    identifier: str
    in_pool: bool


def identifier_gaps(
    query: str, visible: tuple[Message, ...], selected: tuple[str, ...], links: tuple[Link, ...],
) -> Iterator[IdentifierGap]:
    """Report every dangling literal bridge in the chosen originals, in rank order."""
    forwarded = {edge.from_id for edge in links if edge.kind == "forward"}
    originals = tuple(m for m in visible if m.source_id not in forwarded)
    accounts: dict[str, set[str]] = defaultdict(set)
    for message in originals:
        for code in identifiers(message.text):
            accounts[code].add(message.source_id)
    for key, codes in introduced_identifiers(query, originals).items():
        if key not in selected:
            continue
        for code in codes:
            others = accounts[code] - {key}
            if others.isdisjoint(selected):
                yield IdentifierGap(key, code, bool(others))


def _identifier_gap(
    query: str, visible: tuple[Message, ...], selected: tuple[str, ...], links: tuple[Link, ...],
) -> tuple[FollowUp | None, bool]:
    # Discovery spends its shared budget on the first unavailable bridge only.
    omitted = False
    for gap in identifier_gaps(query, visible, selected, links):
        if not gap.in_pool:
            return FollowUp(0, gap.identifier, gap.identifier, gap.source_id), omitted
        omitted = True
    return None, omitted


def _replaceable(
    ranking: dict[str, float], selected: tuple[str, ...], hits: list[Hit], links: tuple[Link, ...],
) -> list[str]:
    """Preserve the packet, dependencies, exact hits and a witness for every covered need."""
    protected = set(selected)
    for edge in links:
        if edge.kind == "revision" or edge.from_id in selected or edge.to_id in selected:
            protected.update((edge.from_id, edge.to_id))
    support: dict[str, set[int]] = defaultdict(set)
    for hit in hits:
        if hit.source_id not in ranking:
            continue
        if hit.channel == "literal":
            protected.add(hit.source_id)
            if hit.via is not None:
                protected.add(hit.via)
        if hit.covers_need:
            support[hit.source_id].add(hit.need)
    ordered = _ordered(ranking)
    covered = set().union(*(support[i] for i in selected))
    for key in ordered:
        if support[key] - covered:
            protected.add(key)
            covered.update(support[key])
    return [key for key in reversed(ordered) if key not in protected]


def _search(
    query: str,
    messages: tuple[Message, ...],
    *,
    reference_time: datetime,
    limits: SearchLimits,
    links: tuple[Link, ...],
    rewrites: tuple[str, ...],
    policy: ProjectionPolicy | None,
    index: Index | None,
    mode: SelectionMode,
    planner: Planner,
    scorer: Scorer | None,
    rerank: Scorer | None,
    focused: bool = False,
    complementary: bool = False,
) -> SearchResult:
    if type(focused) is not bool or type(complementary) is not bool:
        raise ValueError("Invalid synthetic search policy")
    if not text(query) or len(query.encode()) > limits.query_bytes or not utc(reference_time):
        raise ValueError("Invalid request or cut")
    if len(messages) > limits.scan:
        raise ValueError("Incomplete source coverage")
    rows: dict[str, Message] = {}
    for msg in messages:
        if msg.retained_at > reference_time or rows.setdefault(msg.source_id, msg) != msg:
            raise ValueError("Future message or conflicting source version")
    if len(set(links)) != len(links) or any(edge.from_id not in rows or edge.to_id not in rows for edge in links):
        raise ValueError("Unbound trusted links")
    hints: dict[str, Hints] = {}
    discarded = 0
    optional_failed = False
    if index is not None and policy is None:
        raise ValueError("Missing projection policy")
    if policy is not None:
        if index is None:
            optional_failed = True
        else:
            try:
                hints, discarded = verified_hints(policy, index, tuple(rows.values()), links, reference_time)
            except ValueError:
                optional_failed = True
    snapshot = _Snapshot(rows, hints, links, policy is not None and not optional_failed, limits)
    needs = [query]
    tried = {_canonical(query)}
    for part in rewrites:
        if not text(part) or len(part.encode()) > limits.query_bytes or len(needs) > limits.rewrites:
            optional_failed = True
            continue
        if _canonical(part) not in tried:
            needs.append(part)
            tried.add(_canonical(part))
    hits: list[Hit] = []
    for ordinal, part in enumerate(needs):
        try:
            hits.extend(snapshot.rank(part, ordinal, scorer))
        except (ValueError, OSError):
            if scorer is None:
                raise
            optional_failed = True
            scorer = None
            hits = [h for h in hits if h.channel != "semantic"]
            hits.extend(snapshot.rank(part, ordinal, None))
    pool: dict[str, float] = {}
    # Keep the original ranking intact. Reserve expansion space before admitting
    # weak tail hits, then fill any unused slots from that same ranking.
    initial = limits.candidates
    if limits.hops:
        initial = max(limits.messages, 2 * limits.candidates // 3)
    clipped = _admit(tuple(hits), pool, initial)
    visited: set[str] = set()
    attempts: list[Round] = []
    anchors: set[tuple[int, str]] = set()
    exhausted = False
    seeds = tuple(pool)
    while True:
        _expand(snapshot, pool, hits, visited, seeds)
        if initial < limits.candidates:
            tail = tuple(h for h in hits if h.source_id not in pool)
            clipped = _admit(tail, pool, limits.candidates)
            initial = limits.candidates
        ranking = pool.copy()
        if rerank is not None and pool:
            try:
                values = rerank(query, tuple(rows[key] for key in _ordered(pool)))
                if values.keys() != pool.keys() or any(
                    type(v) not in (int, float) or not math.isfinite(v) for v in values.values()
                ):
                    raise ValueError("Incomplete reranking")
                ranking = values
            except (OSError, ValueError):
                optional_failed = True
                rerank = None
        result = select(
            ranking, tuple(hits), rows, links, len(needs), limits, mode, reranked=rerank is not None,
            complementary_question=query if complementary else None, focused=focused,
        )
        reference = None
        if focused:
            visible = tuple(rows[i] for i in _ordered(ranking))
            reference, omitted = _identifier_gap(query, visible, result.selected, links)
            if omitted:
                result = replace(result, incomplete=True)
        if not result.gaps and reference is None:
            break
        if reference is not None and limits.messages < 2:
            result = replace(result, incomplete=True)
            break
        tail_ids = _replaceable(ranking, result.selected, hits, links) if reference is not None else []
        if (len(pool) == limits.candidates and not tail_ids) or len(attempts) >= limits.follow_ups:
            exhausted = True
            break
        proposal = reference or planner(tuple(needs), result.gaps, tuple(rows[key] for key in _ordered(pool)))
        if proposal is None:
            break
        anchor = _canonical(proposal.anchor)
        key = _canonical(proposal.query)
        origin = (
            rows[proposal.source_id].text if proposal.source_id in pool else query if proposal.source_id is None else ""
        )
        if (
            type(proposal.need) is not int
            or proposal.need not in ((0,) if reference is not None else result.gaps)
            or not anchor
            or proposal.anchor not in origin
            or proposal.anchor not in proposal.query
            or len(proposal.query.encode()) > limits.query_bytes
            or key in tried
            or (proposal.need, anchor) in anchors
            or not tokens(proposal.query) <= tokens(origin) | tokens(query)
        ):
            optional_failed = True
            exhausted = reference is not None
            break
        anchors.add((proposal.need, anchor))
        tried.add(key)
        attempts.append(Round(proposal, (), "attempted"))
        try:
            more = (
                snapshot.lookup_identifier(proposal)
                if reference is not None else snapshot.rank(proposal.query, proposal.need, scorer)
            )
        except (ValueError, OSError):
            optional_failed = True
            exhausted = True
            attempts[-1] = Round(proposal, (), "failed")
            break
        previous = set(pool)
        # Rediscovering the seed is not evidence for the missing connection.
        more = tuple(h for h in more if h.source_id not in previous)
        hits.extend(more)
        displaced = tuple(tail_ids[:max(0, len(more) + len(pool) - limits.candidates)])
        for old in displaced:
            del pool[old]
        clipped |= bool(displaced)
        clipped |= _admit(more, pool, limits.candidates)
        added = tuple(sorted(pool.keys() - previous))
        seeds = added if reference is None else ()
        attempts[-1] = Round(proposal, added, "admitted" if added else "no_new_evidence", displaced)
        if not added:
            exhausted = True
            break
    selected = set(result.selected)
    channels = (*snapshot.channels, "literal") + (("semantic",) if scorer else ())
    limitations = tuple(
        name
        for name, enabled in (
            ("lexical_only", "qa" not in channels and scorer is None),
            ("optional_channel_unavailable", optional_failed),
            ("context_limited", result.limited or clipped),
            ("incomplete_support", result.incomplete or exhausted),
            ("follow_up_exhausted", exhausted),
        )
        if enabled
    )
    return SearchResult(
        tuple(rows[k] for k in result.selected),
        tuple(edge for edge in links if {edge.from_id, edge.to_id} <= selected),
        limitations,
        tuple(_ordered(ranking)),
        tuple(hits),
        tuple(attempts),
        result.exchanges,
        channels,
        discarded,
    )


def search_native(
    query: str,
    messages: tuple[Message, ...],
    *,
    reference_time: datetime,
    limits: SearchLimits,
    fits: Callable[[tuple[Message, ...], tuple[str, ...]], bool] | None = None,
    parts: tuple[str, ...] | None = None,
) -> SearchResult:
    if parts is None:
        parts = split_question(query)
    result = _search(
        query,
        messages,
        reference_time=reference_time,
        limits=limits,
        links=(),
        rewrites=parts[: limits.rewrites],
        policy=None,
        index=None,
        mode="isolate",
        planner=_focus,
        scorer=None,
        rerank=None,
    )
    if fits is None or fits(result.messages, result.limitations):
        return result
    # No links are attested by this owner. Preserve the frozen selection first,
    # then try other admitted hits if metadata or escaping consumed the envelope.
    flags = tuple(
        flag
        for flag in (
            "lexical_only",
            "optional_channel_unavailable",
            "context_limited",
            "incomplete_support",
            "follow_up_exhausted",
        )
        if flag == "context_limited" or flag in result.limitations
    )
    rows = {m.source_id: m for m in messages}
    priority = {m.source_id for m in result.messages}
    included: tuple[Message, ...] = ()
    remaining = limits.text_bytes
    covered: set[int] = set()
    for key in sorted(result.candidates, key=lambda k: k not in priority):
        message = rows[key]
        size = len(message.text.encode())
        if size > remaining:
            continue
        candidate = tuple(sorted((*included, message), key=lambda m: (m.retained_at, m.source_id)))
        new = covered.union(h.need for h in result.hits if h.source_id == key and h.need >= 0)
        missing = any(h.need >= 0 and h.need not in new for h in result.hits)
        proposed = (*flags, "incomplete_support") if missing and "incomplete_support" not in flags else flags
        if fits(candidate, proposed):
            included = candidate
            remaining -= size
            covered = new
            if len(included) == limits.messages:
                break
    if not included:
        raise InsufficientBudget("No complete local frame fits")
    if any(h.need >= 0 and h.need not in covered for h in result.hits) and "incomplete_support" not in flags:
        flags = (*flags, "incomplete_support")
    return replace(result, messages=included, limitations=flags)


def search_synthetic(
    query: str,
    messages: tuple[Message, ...],
    *,
    reference_time: datetime,
    limits: SearchLimits,
    mode: SelectionMode,
    links: tuple[Link, ...] = (),
    rewrites: tuple[str, ...] = (),
    policy: ProjectionPolicy | None = None,
    index: Index | None = None,
    planner: Planner = _focus,
    scorer: Scorer | None = None,
    rerank: Scorer | None = None,
    focused: bool = False,
    complementary: bool = False,
) -> SearchResult:
    """Evaluation only. The enrolled operator has no way to select this binding."""
    return _search(
        query,
        messages,
        reference_time=reference_time,
        limits=limits,
        links=links,
        rewrites=rewrites,
        policy=policy,
        index=index,
        mode=mode,
        planner=planner,
        scorer=scorer,
        rerank=rerank,
        focused=focused,
        complementary=complementary,
    )

"""Direct retrieval from eligible originals. This module never receives reference labels."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace

from evidence_holdout import History
from evidence_reading.attempts import Journal, Luna
from evidence_reading.projections import build, registration
from grounded_reader import Reader, Reading
from memorii.core.retrieval import conversation_search as conversations
from memorii.core.retrieval.indexed_search import (
    IndexedPacket,
    Turn,
    expand,
    search_indexed,
    search_queries,
    validate_turns,
)
from memorii.core.retrieval.message_records import (
    Index,
    Message,
    ProjectionPolicy,
    digest,
    prefix,
    publish,
)
from memorii.core.retrieval.planner import split_question

from .planning import plan
from .retrieve import LIMITS, eligible, key, stamp

Backend = Callable[[str, str, tuple[Message, ...]], int | dict[str, float]]


def capture(public: History) -> tuple[Turn, ...]:
    cut = stamp(public.clock)
    membership = {
        key(s.position, i): (str(s.position), i)
        for s in public.sessions
        if stamp(s.recorded) <= cut
        for i, (_, body) in enumerate(s.turns)
        if body.strip()
    }
    turns = tuple(Turn(m, *membership[m.source_id]) for m in eligible(public))
    if (
        len(turns) > LIMITS.scan
        or len(public.question.encode()) > LIMITS.query_bytes
        or not public.question.strip()
    ):
        raise ValueError("Invalid search bounds")
    validate_turns(turns, cut)
    return turns


def snapshot(public: History, turns: tuple[Turn, ...]) -> str:
    return digest(
        [
            public.question,
            public.clock,
            [(t.message.version, t.conversation, t.position) for t in turns],
        ]
    )


def discover(
    turns: tuple[Turn, ...], policy: ProjectionPolicy, journal: Journal
) -> Index | None:
    # Each generator sees only its own preceding conversation. Rebind the
    # qualified rows to the interleaved publication without changing lineage.
    groups: dict[str, list[Message]] = defaultdict(list)
    for turn in turns:
        groups[turn.conversation].append(turn.message)
    by_version = {}
    for group in groups.values():
        generated = build(tuple(group), policy, journal)
        if generated is None:
            return None
        by_version.update((row.version, row) for row in generated.rows)
    messages = tuple(t.message for t in turns)
    rows = tuple(
        replace(by_version[m.version], prefix=prefix(policy, messages[: i + 1]))
        for i, m in enumerate(messages)
    )
    return publish(policy, messages, rows)


@dataclass(frozen=True)
class Retrieval:
    capture_id: str
    packet: IndexedPacket
    window_count: int
    rankings: tuple[conversations.WindowRanking, ...]

    def verify(self, public: History) -> tuple[Message, ...]:
        turns = capture(public)
        if snapshot(public, turns) != self.capture_id:
            raise ValueError("Changed history, clock or question")
        p = self.packet
        if (
            expand(
                turns,
                p.seed,
                public.question,
                conversation_scores=p.conversation_scores,
                qa_sources=p.qa_sources,
                entity_sources=p.entity_sources,
                planning=p.planning,
            )
            != p
        ):
            raise ValueError("Changed conversation context")
        if "optional_channel_unavailable" in p.limitations or not {
            "qa",
            "entities",
            "semantic",
        } <= set(p.seed.channels):
            raise ValueError("Incomplete retrieval cannot be graded")
        population = conversations.windows(turns, stamp(public.clock))
        by_members = {w.members: w.document.source_id for w in population}
        queries = search_queries(public.question) + tuple(
            r.attempt.query for r in p.seed.rounds
        )
        if not population:
            queries = ()
        if self.window_count != len(population) or len(queries) != len(self.rankings):
            raise ValueError("Incomplete conversation search")
        for query, ranking in zip(queries, self.rankings, strict=True):
            scores = {
                by_members[group]: 1.0 / rank
                for rank, group in enumerate(ranking.members, 1)
                if group in by_members
            }
            if conversations.rank_windows(population, query, scores) != ranking:
                raise ValueError("Changed conversation ranking")
        return p.messages

    def record(self) -> dict:
        p = self.packet
        return {
            "snapshot": self.capture_id,
            "conversation_ranking": [list(pair) for pair in p.conversation_scores],
            "conversation": {
                "windows": self.window_count,
                "rankings": [
                    [list(group) for group in r.members] for r in self.rankings
                ],
            },
            "planning": p.planning,
            "follow_ups": [
                {
                    "need": r.attempt.need,
                    "source": r.attempt.source_id,
                    "stop": r.stop,
                    "admitted": list(r.admitted),
                    "displaced": list(r.displaced),
                }
                for r in p.seed.rounds
            ],
            "channels": list(p.seed.channels)
            + (["conversation"] if self.rankings else []),
            "discarded": p.seed.discarded,
            "qa_sources": p.qa_sources,
            "entity_sources": p.entity_sources,
            "candidates": list(p.seed.candidates),
            "seeds": [m.source_id for m in p.seed.messages],
            "selected": [m.source_id for m in p.messages],
            "flags": list(p.limitations),
            "gaps": [asdict(g) for g in p.gaps],
        }


class IndexedReader:
    def __init__(self, journal: Journal, backend: Backend, window_backend: Backend):
        self.journal = journal
        self.backend = backend
        self.window_backend = window_backend

    def retrieve(self, public: History) -> Retrieval:
        turns = capture(public)
        identity = snapshot(public, turns)
        policy = ProjectionPolicy(
            "longmem-transfer",
            "public",
            identity,
            Luna.model,
            registration().registration_digest,
            "recent_ten",
            "integer_percent",
            0.95,
        )
        if turns:
            count = self.backend("build", "", tuple(t.message for t in turns))
            if type(count) is not int or count < len(turns):
                raise ValueError("Incomplete original index")
        population = conversations.windows(turns, stamp(public.clock))
        documents = tuple(w.document for w in population)
        rankings: list[conversations.WindowRanking] = []
        if documents:
            chunks = self.window_backend("build", "", documents)
            if type(chunks) is not int or chunks < len(documents):
                raise ValueError("Incomplete conversation index")
        index = discover(turns, policy, self.journal)

        def scores(
            operation: str, query: str, rows: tuple[Message, ...]
        ) -> dict[str, float]:
            if not rows:
                return {}
            values = self.backend(operation, query, rows)
            if not isinstance(values, dict) or not values.keys() <= {
                m.source_id for m in rows
            }:
                raise ValueError("Missing model rankings")
            if operation == "score" and documents:
                reply = self.window_backend("score", query, documents)
                if not isinstance(reply, dict):
                    raise ValueError("Missing conversation rankings")
                rank = conversations.rank_windows(population, query, reply)
                rankings.append(rank)
                return conversations.fuse(values, rank)
            return values

        packet = search_indexed(
            public.question,
            turns,
            reference_time=stamp(public.clock),
            policy=policy,
            index=index,
            planner=lambda needs, originals: plan(
                self.journal, identity, public.clock, needs, originals
            ),
            scorer=lambda q, rows: scores("score", q, rows),
            rerank=lambda q, rows: scores("rerank", q, rows),
        )
        return Retrieval(identity, packet, len(population), tuple(rankings))

    def read(self, public: History, result: Retrieval) -> Reading:
        originals = result.verify(public)
        return Reader(self.journal.reader(digest(result.record()))).read(
            question=public.question,
            reference_time=stamp(public.clock),
            messages=originals,
            language="en",
            parts=split_question(public.question),
            limitations=result.packet.limitations,
            identifier_gaps=result.packet.gaps,
            evidence_aware=True,
        )

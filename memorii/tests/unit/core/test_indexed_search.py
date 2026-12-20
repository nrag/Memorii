from datetime import UTC, datetime

import pytest
from memorii.core.retrieval.conversation_search import fuse, rank_windows, windows
from memorii.core.retrieval.indexed_search import (
    Turn,
    expand,
    search_indexed,
    validate_turns,
)
from memorii.core.retrieval.message_records import Message, ProjectionPolicy
from memorii.core.retrieval.message_search import SearchResult

NOW = datetime(2025, 1, 1, tzinfo=UTC)


def message(i, speaker="user", body=None):
    return Message(f"{i:03}", body or f"Message {i}", NOW, speaker=speaker)


def seed(*messages):
    return SearchResult(tuple(messages), (), (), tuple(m.source_id for m in messages), (), (), (), (), 0)


def test_validation_and_expansion():
    turns = tuple(Turn(message(i), "a", i) for i in range(40))
    validate_turns(turns, NOW)
    scores = tuple((t.message.source_id, 1.0) for t in turns)
    packet = expand(turns, seed(turns[20].message), "question", conversation_scores=scores)
    assert len(packet.messages) == 32
    assert packet.messages == tuple(sorted(packet.messages, key=lambda m: m.source_id))
    assert "context_limited" in packet.limitations
    with pytest.raises(ValueError):
        validate_turns((turns[1], turns[0]), NOW)
    with pytest.raises(ValueError):
        validate_turns((turns[0], turns[0]), NOW)


def test_expansion_conversation_and_byte_limit():
    turns = (
        Turn(message(0), "a", 0),
        Turn(message(1, body="x" * 24001), "a", 1),
        Turn(message(2), "b", 0),
        Turn(message(3), "a", 2),
    )
    scores = (("001", 0.9), ("000", 0.8), ("003", 0.1))
    packet = expand(turns, seed(turns[0].message), "question", conversation_scores=scores)
    assert packet.messages == (turns[0].message, turns[3].message)
    assert "context_limited" in packet.limitations


def test_missing_index_is_degraded():
    turns = (Turn(message(0, body="alpha"), "a", 0),)
    policy = ProjectionPolicy("scope", "branch", "grant", "gen", "prompt", "context", "confidence", 0.95)

    def scorer(_q, rows):
        return {m.source_id: 1.0 for m in rows}

    packet = search_indexed(
        "alpha",
        turns,
        reference_time=NOW,
        policy=policy,
        index=None,
        scorer=scorer,
        rerank=scorer,
        planner=lambda *_: pytest.fail("No planning on unavailable indexes"),
    )
    assert "optional_channel_unavailable" in packet.limitations
    assert (packet.qa_sources, packet.entity_sources) == (0, 0)


def test_ranked_neighbor_can_close_one_bridge_and_open_another():
    first = Turn(message(0, body="R1 points to M2"), "same", 0)
    other = Turn(message(1, body="R1 points to M2"), "different", 0)
    follow = Turn(message(2, body="R1 through M2 requires F3"), "same", 1)
    turns = (first, other, follow)
    validate_turns(turns, NOW)
    ranked = seed(first.message)
    scores = (("000", 1.0), ("002", 0.8))
    initial = expand(turns[:2], ranked, "R1", conversation_scores=scores[:1])
    assert [g.identifier for g in initial.gaps] == ["M2"]
    final = expand(turns, ranked, "R1", conversation_scores=scores)
    assert final.messages == (first.message, follow.message)
    assert [g.identifier for g in final.gaps] == ["F3"]
    assert final.limitations == ("incomplete_support",)


def test_interleaved_windows_and_best_rank_only():
    turns = tuple(Turn(message(i), str(i % 2), i // 2) for i in range(8))
    population = windows(turns, NOW)
    assert [w.members for w in population] == [
        ("000", "002", "004"),
        ("004", "006"),
        ("001", "003", "005"),
        ("005", "007"),
    ]
    scores = {w.document.source_id: 1 / i for i, w in enumerate(population, 1)}
    ranked = rank_windows(population, "question", scores)
    combined = fuse({"007": 1.0}, ranked)
    assert combined["004"] == combined["000"] == 1 / 11
    assert combined["007"] == 1 / 11 + 1 / 14
    with pytest.raises(ValueError):
        windows(turns + (turns[-1],), NOW)


def test_window_depth_and_rank_contract():
    population = windows(tuple(Turn(message(i), "one", i) for i in range(27)), NOW)
    assert len(population) == 13
    scores = {w.document.source_id: 1 / i for i, w in enumerate(population[:12], 1)}
    assert len(rank_windows(population, "query", scores).members) == 12
    key = population[0].document.source_id
    for value in (True, float("nan"), 0.5, 0.0):
        with pytest.raises(ValueError):
            rank_windows(population, "query", {**scores, key: value})
    scores["unbound"] = scores.pop(key)
    with pytest.raises(ValueError):
        rank_windows(population, "query", scores)

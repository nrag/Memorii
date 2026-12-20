"""Conversation discovery through the direct adapter with offline model sessions."""

import json
from dataclasses import replace

import pytest
from evidence_holdout import history
from evidence_reading.attempts import Journal, Receipt
from evidence_reading.run import BUDGET

from .indexed import IndexedReader
from .retrieve import eligible
from .test_indexed import respond, window_stub
from .test_planning import example, proposal
from .test_transfer import sample, stub


def conversation(session, *texts):
    row = sample()
    row["question"] = "Where is the parcel?"
    row["haystack_sessions"][1:] = [[], []]
    row["haystack_sessions"][session] = [
        {"role": "user", "content": text} for text in texts
    ]
    return history(row)


def test_window_only_hits_replace_history_and_rerank_originals(tmp_path):
    builds, scores, reranked = [], [], []

    def windows(operation, query, rows):
        if operation == "build":
            builds.append(rows)
            return len(rows) + 1  # Chunk count can exceed document count.
        assert operation == "score" and rows == builds[-1]
        scores.append(query)
        return stub(operation, query, rows[::-1])

    def messages(operation, query, rows):
        if operation == "score":
            return {}
        if operation == "rerank":
            reranked.append(rows)
        return stub(operation, query, rows)

    first = conversation(1, "Amber", "Birch", "Cloud", "Dusk")
    changed = conversation(1, "Amber", "Elm", "Cloud", "Dusk")
    singleton = conversation(2, "Frost")
    other = conversation(2, "Gale", "Haze")
    with Journal(
        tmp_path / "log", run="trial", model="fixture", budget=BUDGET, send=respond
    ) as journal:
        reader = IndexedReader(journal, messages, windows)
        for public in (first, first, singleton, other, changed):
            before = len(scores)
            result = reader.retrieve(public)
            originals = eligible(public)
            ids = [m.source_id for m in originals]
            if public == singleton:
                assert len(scores) == before
                assert result.record()["conversation"]["windows"] == 0
                result.verify(public)
                continue
            assert scores[before:] == [public.question]
            groups = [ids[2:], ids[:3]] if len(ids) == 4 else [ids]
            assert result.record()["conversation"] == {
                "windows": len(groups),
                "rankings": [groups],
            }
            assert {h.source_id for h in result.packet.seed.hits} == set(ids)
            assert {h.channel for h in result.packet.seed.hits} == {"semantic"}
            assert sorted(reranked[-1], key=lambda m: m.source_id) == list(originals)
            assert {m.source_id for m in result.verify(public)} == set(ids)
            assert "conversation" in result.record()["channels"]
            with pytest.raises(ValueError, match="conversation"):
                replace(result, rankings=()).verify(public)
    assert [[m.text for m in rows] for rows in builds] == [
        ["Amber\nBirch\nCloud", "Cloud\nDusk"],
        ["Amber\nBirch\nCloud", "Cloud\nDusk"],
        ["Gale\nHaze"],
        ["Amber\nElm\nCloud", "Cloud\nDusk"],
    ]
    assert builds[0] == builds[1]
    assert builds[0][0].source_id != builds[-1][0].source_id


def test_window_search_for_each_question_part(tmp_path):
    public = replace(conversation(1, "Amber", "Birch"), question="Where? When?")
    queries = []

    def backend(operation, query, rows):
        if operation == "score":
            queries.append(query)
        return stub(operation, query, rows)

    with Journal(
        tmp_path / "log", run="trial", model="fixture", budget=BUDGET, send=respond
    ) as journal:
        result = IndexedReader(journal, stub, backend).retrieve(public)
        result.verify(public)
        assert queries == ["Where? When?", "Where?", "When?"]
        with pytest.raises(ValueError, match="conversation"):
            replace(result, rankings=result.rankings[::-1]).verify(public)


def test_short_window_build_stops_before_discovery(tmp_path):
    def unexpected(*args):
        pytest.fail("No provider requests before the index is ready")

    with Journal(
        tmp_path / "log", run="trial", model="fixture", budget=BUDGET, send=unexpected
    ) as journal:
        direct = IndexedReader(journal, stub, lambda *_: 0)
        with pytest.raises(ValueError, match="Incomplete conversation index"):
            direct.retrieve(conversation(1, "Amber", "Birch"))


def test_far_turn_replaces_low_scoring_match_before_reading(tmp_path):
    public = conversation(1, "parcel", *(f"note {i}" for i in range(60)), "destination")
    calls = []

    def backend(operation, query, rows):
        if operation == "rerank":
            calls.append(rows)
            return {
                m.source_id: float(m.text == "destination") + i / 100
                for i, m in enumerate(rows)
            }
        return stub(operation, query, rows[:1] if operation == "score" else rows)

    with Journal(
        tmp_path / "log", run="trial", model="fixture", budget=BUDGET, send=respond
    ) as journal:
        result = IndexedReader(journal, backend, window_stub).retrieve(public)
        assert calls == [eligible(public)]
        assert len(result.packet.messages) == 32
        assert eligible(public)[-1].source_id not in result.packet.seed.candidates
        assert result.verify(public) == eligible(public)[-32:]
        with pytest.raises(ValueError, match="conversation"):
            replace(
                result,
                packet=replace(
                    result.packet,
                    conversation_scores=result.packet.conversation_scores[:-1],
                ),
            ).verify(public)


@pytest.mark.parametrize("truncate", [0, 1, None])
def test_window_ranks_required_in_each_round(tmp_path, truncate):
    public = example()
    queries = []

    def windows(operation, query, rows):
        assert len(rows) == 12
        if operation == "build":
            return len(rows)
        assert operation == "score"
        queries.append(query)
        if truncate == len(queries) - 1:
            rows = rows[:-1]
        return stub(operation, query, rows)

    def send(call, budget):
        if call.stage == "plan":
            return Receipt(json.dumps(proposal()).encode(), 1, 1, 0.0)
        return respond(call, budget)

    with Journal(
        tmp_path / "log", run="trial", model="fixture", budget=BUDGET, send=send
    ) as journal:
        result = IndexedReader(journal, stub, windows).retrieve(public)
        assert queries == [public.question] + ([] if truncate == 0 else ["Cedar total"])
        if truncate is None:
            result.verify(public)
            assert [len(r) for r in result.record()["conversation"]["rankings"]] == [
                12,
                12,
            ]
        else:
            with pytest.raises(ValueError, match="Incomplete"):
                result.verify(public)

"""Run the public composition through real validation with controlled transport."""

import json
from dataclasses import replace

import pytest
from evidence_holdout import history
from evidence_reading.attempts import Journal, Receipt
from evidence_reading.run import BUDGET
from memorii.core.retrieval.message_records import digest

from .compare import exercise
from .indexed import IndexedReader
from .measure import verify
from .standard import MODELS, READERS, Dispatch, collect_one, manifest
from .test_transfer import sample, stub


def window_stub(operation, query, rows):
    return stub(operation, query, rows if operation == "build" else rows[:12])


def respond(call, budget):
    if call.stage == "plan":
        return Receipt(
            b'{"decision":"satisfied","need":0,"gap":"","query":"","anchor":"","source_id":""}',
            1,
            1,
            0.0,
        )
    if call.stage != "hints":
        return exercise(call, budget)
    request = json.loads(call.user)
    current = request["current"]
    assert "never_show_the_key" not in call.user and "future_hidden" not in call.user
    assert len(request["context"]) <= 10
    assert all(m["source"][:5] == current["source"][:5] for m in request["context"])
    pairs, entities = [], []
    if current["original"] == "Accepted two items.":
        pairs.append(
            {
                "question": "How many parcels?",
                "answer": "Two",
                "quote": "two items",
                "context": [],
            }
        )
    if current["original"] == "Tell me more.":
        entities.extend(
            [
                {"quote": "Tell", "category": "courier", "confidence": 95},
                {"quote": "more", "category": "clerk", "confidence": 94},
            ]
        )
    return Receipt(
        json.dumps({"pairs": pairs, "entities": entities}).encode(), 1, 1, 0.0
    )


def test_independent_hits_and_model_isolation(tmp_path):
    def no_hits(op, query, rows):
        return (
            len(rows)
            if op == "build"
            else {}
            if op == "score"
            else stub(op, query, rows)
        )

    path = tmp_path / "journal"
    with Journal(path, run="trial", model="luna", budget=BUDGET, send=respond) as j:
        for query, channel in [("parcels", "qa"), ("courier", "entities")]:
            direct = IndexedReader(j, no_hits, window_stub)
            row = sample()
            row["haystack_sessions"][2][0]["content"] = "Tell me more."
            public = replace(history(row), question=query)
            p = direct.retrieve(public)
            assert (p.packet.qa_sources, p.packet.entity_sources) == (1, 1)
            assert {hit.channel for hit in p.packet.seed.hits} == {channel}
            assert len(p.verify(public)) == 1
            assert p.packet.seed.discarded == 1
            with pytest.raises(ValueError, match="Changed history"):
                p.verify(replace(public, clock="2023/07/12 (Wed) 06:01"))
    with (
        pytest.raises(ValueError, match="Changed run"),
        Journal(path, run="trial", model="terra", budget=BUDGET, send=respond),
    ):
        pytest.fail("mixed model receipts")


def test_only_future_history_never_sends_originals(tmp_path):
    public = replace(history(sample()), clock="2020/01/01 (Wed) 00:00")

    def unexpected(*args):
        pytest.fail("No eligible originals to send")

    with Journal(
        tmp_path / "empty", run="trial", model="fixture", budget=BUDGET, send=unexpected
    ) as journal:
        result = IndexedReader(journal, unexpected, unexpected).retrieve(public)
        assert result.verify(public) == ()
        assert "incomplete_support" in result.packet.limitations


def test_full_expansion_to_reader_and_grade(tmp_path):
    row = sample()
    row["haystack_sessions"][1].extend(
        {"role": "user", "content": f"Observation number {i}"} for i in range(40)
    )
    row["haystack_sessions"][2] = []
    visible = []
    for reader in ("luna", "terra"):
        folder = tmp_path / reader
        folder.mkdir()

        def observe(call, budget):
            if call.stage == "draft":
                assert (
                    "parcels" not in call.user and "never_show_the_key" not in call.user
                )
                visible.append(call.user)
            return respond(call, budget)

        with Journal(
            folder / "ledger", run="trial", model=reader, budget=BUDGET, send=observe
        ) as journal:
            direct = IndexedReader(journal, stub, window_stub)
            p = direct.retrieve(history(row))
            assert len(p.packet.messages) == 32 and len(p.packet.seed.candidates) == 24
            assert len(p.packet.seed.messages) == 12
            assert not set(p.record()["selected"]) <= set(p.packet.seed.candidates)
            with pytest.raises(ValueError, match="oversized"):
                verify(row, p.record())
            with pytest.raises(ValueError, match="Changed conversation"):
                replace(
                    p, packet=replace(p.packet, messages=p.packet.messages[:-1])
                ).verify(history(row))
            result = collect_one(direct, row, folder, 0)
            assert "grade" in result["strict"]
            assert result["retrieval"]["size"] == 32
            assert journal.totals()["reused"] == 42
    assert (
        len(visible) == 2
        and visible[0] == visible[1]
        and "Observation number 30" in visible[0]
    )


def test_missing_discovery_withholds_grades(tmp_path):
    def fail(call, budget):
        return Receipt(b"{}", 0, 0, 0.0)

    with Journal(
        tmp_path / "log", run="trial", model="fixture", budget=BUDGET, send=fail
    ) as j:
        direct = IndexedReader(j, stub, window_stub)
        with pytest.raises(RuntimeError, match="Incomplete"):
            collect_one(direct, sample(), tmp_path, 0)
        assert j.totals()["attempts"] == BUDGET.per_request
        assert not (tmp_path / "answer-000.json").exists()


def test_discovery_and_grader_stay_fixed():
    a, b = manifest("luna"), manifest("terra")
    assert Dispatch("fixture").reader.slug == a["reader"]["slug"]
    assert (
        Dispatch("fixture", "terra").reader.slug
        == b["reader"]["slug"]
        != a["reader"]["slug"]
    )
    assert {**a, "reader": b["reader"]} == b
    assert a["indexes"] == ["qa", "entities", "conversation"]


@pytest.mark.parametrize("role", ["reader", "discovery"])
def test_same_slug_version_change_blocks_resume(role, tmp_path, monkeypatch):
    path = tmp_path / "ledger"
    reader = READERS["terra"].slug
    with Journal(
        path, run=digest(manifest("terra")), model=reader, budget=BUDGET, send=respond
    ):
        pass
    registry, name = (READERS, "terra") if role == "reader" else (MODELS, "luna")
    monkeypatch.setitem(registry, name, replace(registry[name], canonical="changed"))
    with (
        pytest.raises(ValueError, match="Changed run"),
        Journal(
            path,
            run=digest(manifest("terra")),
            model=reader,
            budget=BUDGET,
            send=respond,
        ),
    ):
        pytest.fail("Version change accepted")

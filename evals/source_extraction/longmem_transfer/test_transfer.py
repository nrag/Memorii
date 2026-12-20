"""Offline transfer checks. No benchmark files, model checkpoints or credentials."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from evidence_holdout import history
from evidence_reading.attempts import Journal, Luna
from evidence_reading.run import BUDGET
from grounded_reader.models import Judgment, Passage, Reading

from .assess import assessment, check
from .compare import aggregate, collect, exercise, grade, inputs, pair
from .measure import profile, reference, verify
from .retrieve import eligible, load, rank_control as rank, sealed


def sample():
    return dict(question_id="private-tag", question="What was accepted?", question_type="single-session-user",
                answer="never_show_the_key", question_date="2023/07/12 (Wed) 06:00",
                haystack_session_ids=["same", "hidden-id", "same"],
                haystack_dates=["2023/07/12 (Wed) 09:00", "2023/07/11 (Tue) 09:00", "2023/07/10 (Mon) 09:00"],
                answer_session_ids=["hidden-id"], haystack_sessions=[
                    [dict(role="user", content="future_hidden")],
                    [dict(role="user", content="Accepted two items.", has_answer=True)],
                    [dict(role="assistant", content="Tell me what was accepted."), dict(role="assistant", content=" ")],
                ])


def stub(operation, query, messages):
    if operation == "build":
        return len(messages)
    return {m.source_id: 1/(i+1) for i, m in enumerate(messages)}


def test_cut_and_labels():
    row = sample()
    public = history(row)
    assert [m.speaker for m in eligible(public)] == ["assistant", "user"]
    assert len(eligible(history(row, references_only=True))) == 1
    item = rank(public, stub)
    assert item["gaps"] == [] and "incomplete_support" not in item["flags"]
    assert item["eligible"] == 2 and item["total"] == 4
    assert item["selected"] == ["s0002t0000", "s0001t0000"]
    assert reference(row)[:2] == ("aligned", False)
    assert profile(row, item)["selected"]["turns"]["complete"]
    assert len(verify(row, item)) == 2
    for key, value in (("selected", ["s0000t0000"]), ("candidates", []), ("snapshot", "other")):
        with pytest.raises(ValueError):
            verify(row, {**item, key: value})
    with pytest.raises(ValueError):
        history({**row, "answer_session_ids": ["same"]}, references_only=True)
    row["haystack_sessions"][2][0]["has_answer"] = True
    assert reference(row)[0] == "discordant"
    row["question_id"] += "_abs"
    assert "selected" not in profile(row, item)


def test_future_only_and_partial_reference():
    row = sample()
    row["question_date"] = "2023/07/09 (Sun) 12:00"
    item = rank(history(row), stub)
    assert item["eligible"] == 0 and reference(row)[1]
    assert inputs(row, item, "reference")[0] == ()
    assert not profile(row, item)["selected"]["sessions"]["complete"]


def test_reader_isolation_and_replay(tmp_path):
    requests = []

    def observe(call, budget):
        requests.append(call)
        return exercise(call, budget)

    row = sample()
    item = rank(history(row), stub)
    path = tmp_path / "attempts.sqlite"
    for _ in range(2):
        with Journal(path, run="trial", model=Luna.model, budget=BUDGET, send=observe) as journal:
            tree = pair(journal, "scope", history(row), inputs(row, item, "retrieved"))
            assert all(tree[k]["complete"] for k in ("baseline", "timeline"))
    assert [r.stage for r in requests] == ["draft", "timeline", "draft"]
    assert json.loads(requests[0].user)["messages"] == json.loads(requests[2].user)["messages"]
    for call in requests:
        assert not any(term in call.user for term in ("never_show_the_key", "private-tag", "hidden-id",
                                                       "future_hidden", "has_answer", "single-session-user"))


def test_seal_and_phase_check(tmp_path):
    rows = [sample()]
    ranks = [rank(history(rows[0]), stub)]
    with Journal(tmp_path/"log", run="test", model=Luna.model, budget=BUDGET, send=exercise) as journal:
        first = collect(rows, ranks, [0], journal, tmp_path, "retrieved", "test")
        collect(rows, ranks, [0], journal, tmp_path, "reference", first)
        scored = grade(rows, ranks, [0], journal, tmp_path, "test")
        assert aggregate(scored)["primary"]["retrieved"]["paired"]["n"] == 1
        p = tmp_path / "retrieved-000.json"
        p.write_text(p.read_text().replace('"complete": true', '"complete": false'))
        with pytest.raises(ValueError, match="Corrupt"):
            grade(rows, ranks, [0], journal, tmp_path, "test")


def test_bound_evidence_and_grade():
    row = sample()
    item = rank(history(row), stub)
    packet = verify(row, item)
    source = packet[1].source_id
    passage = Passage(quote="two items", start=9, end=18, source=source, premise="count")
    claim = Judgment(ordinal=1, part=1, statement="Two items.", verdict="supports", explanation="Direct report.",
                     gap="", passages=(passage,), sources=(source,))
    result = Reading(complete=True, failure=None, judgments=(claim,), uncovered=(), routes=(), checks=())
    request = assessment(row, result, packet)
    assert "never_show_the_key" in request.user and "timeline" not in request.user
    assert not check(exercise(request, BUDGET).content).correct
    with pytest.raises(ValueError):
        assessment(row, result, (replace(packet[1], text="Other message."),))
    for invalid in (b'{"correct":true}', b'{"correct":true,"correct":false}',
                    b'{"correct":true,"grounded":false,"abstained":false,"reason":""}'):
        with pytest.raises(ValueError):
            check(invalid)


def test_sealed_empty_file(tmp_path: Path):
    path = tmp_path / "one.json"
    sealed(path, {"key": "one"})
    assert load(path) == {"key": "one"}
    with pytest.raises(ValueError):
        sealed(path, {"key": "two"})


def test_unregistered_parent_cannot_exempt_a_ranking(tmp_path):
    from .device_search import provenance

    assert provenance(tmp_path) == (tmp_path/"policy.json", [])
    sealed(tmp_path/"parent.json", {"policy": "unregistered", "seals": []})
    with pytest.raises(ValueError, match="Unregistered"):
        provenance(tmp_path)


def test_oversized_candidate_keeps_full_original_and_cannot_win_a_slot():
    row = sample()
    row["haystack_sessions"][2][0]["content"] = "What was accepted? " * 1700
    seen = []

    def inspect(operation, query, messages):
        if operation == "rerank":
            seen.extend(m.text for m in messages)
        return stub(operation, query, messages)

    item = rank(history(row), inspect)
    assert row["haystack_sessions"][2][0]["content"] in seen
    assert "s0002t0000" in item["candidates"]
    assert item["selected"] == ["s0001t0000"]

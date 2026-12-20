"""Exercise real selection, prompt construction, ledgers and import with tiny local inputs."""

import json

import pytest
from evidence_holdout import history
from evidence_reading.attempts import Budget, Receipt
from grounded_reader.models import Judgment, Passage, Reading
from longmem_transfer.retrieve import capture, eligible

from . import study

BUDGET = Budget(20, 2, 1.0, 0.01, 240000, 1024, 30.0)


@pytest.fixture
def cohort(monkeypatch, tmp_path):
    row = {
        "question_id": "hidden-id",
        "question": "What did I buy?",
        "answer": "hidden-answer",
        "question_date": "2025/01/02 (Thu) 12:00",
        "haystack_dates": ["2025/01/01 (Wed) 12:00"],
        "answer_session_ids": ["hidden-session"],
        "haystack_session_ids": ["hidden-session"],
        "haystack_sessions": [[{"role": "user", "content": "I bought a piano.", "has_answer": True}]],
    }
    public = history(row)
    originals = eligible(public)
    ids = [m.source_id for m in originals]
    ranks = [{"snapshot": capture(public, originals), "selected": ids, "candidates": ids, "flags": [], "gaps": []}]
    monkeypatch.setattr(study, "dataset", lambda path: [row])
    monkeypatch.setattr(study, "rankings", lambda path: ranks)
    monkeypatch.setattr(study, "RANKING", study.digest(ranks))
    return ranks


def label(key="hidden-id", text=""):
    return {
        "question_id": key,
        "hypothesis": text,
        "autoeval_label": {"model": "gpt-4o-2024-08-06", "label": True},
    }


def test_reader_pair(tmp_path, cohort):
    calls = []

    def send(call, budget):
        calls.append(call)
        assert budget == BUDGET
        assert "hidden-" not in call.user and "has_answer" not in call.user
        assert "I bought a piano." in call.user
        return Receipt(b'{"events":[]}' if call.stage == "timeline" else b'{"claims":[]}', 1, 1, 0.001)

    run = tmp_path / "run"
    first = study.Transport("one", send)
    second = study.Transport("two", send)
    with pytest.raises(ValueError, match="distinct"):
        study.pair(tmp_path, tmp_path, run, first, first, BUDGET)
    summary = study.pair(tmp_path, tmp_path, run, first, second, BUDGET)
    assert [c.stage for c in calls] == ["timeline", "draft"] * 2
    assert calls[:2] == calls[2:]
    assert summary["baseline"] == summary["candidate"] == {"total": 1, "missing": 0, "completed_blank": 1}
    with pytest.raises(FileExistsError):
        study.pair(tmp_path, tmp_path, run, first, second, BUDGET)
    assert len(calls) == 4

    grades = tmp_path / "labels"
    grades.write_text(json.dumps(label()))
    report = study.regrade(tmp_path, run, tmp_path / "report", grades, grades)
    assert report["changes"] == {"win": 0, "loss": 0, "unchanged": 1}
    assert report["baseline"]["raw_correct"] == 1
    assert report["baseline"]["operational_correct"] == 0
    (run / "baseline.jsonl").write_text("")
    with pytest.raises(ValueError, match="Changed"):
        study.regrade(tmp_path, run, tmp_path / "changed", grades, grades)


def test_isolated_failure_and_retry(tmp_path, cohort):
    def absent(call, budget):
        return Receipt(None, 1, 0, 0)

    def unknown(call, budget):
        raise TimeoutError

    summary = study.pair(
        tmp_path,
        tmp_path,
        tmp_path / "run",
        study.Transport("one", unknown),
        study.Transport("two", absent),
        BUDGET,
    )
    assert summary["baseline"]["missing"] == summary["candidate"]["missing"] == 1
    assert summary["usage"]["baseline"]["stopped"] == "unknown_charge"
    assert summary["usage"]["candidate"]["attempts"] == BUDGET.per_request


def test_pins_before_reading(tmp_path, cohort, monkeypatch):
    path = tmp_path / "scores"
    path.write_text("invalid")
    with pytest.raises(ValueError, match="scores"):
        study.historical(tmp_path, tmp_path, path, tmp_path / "out")
    cohort[0]["snapshot"] = "wrong"
    with pytest.raises(ValueError, match="rankings"):
        study._freeze(tmp_path, tmp_path)
    monkeypatch.setattr(study, "RANKING", study.digest(cohort))
    with pytest.raises(ValueError, match="Unbound"):
        study._freeze(tmp_path, tmp_path)


def test_render_only_statements():
    passage = Passage(source="one", quote="hidden-quote", premise="hidden", start=0, end=12)
    judgments = tuple(
        Judgment(
            ordinal=i,
            part=1,
            statement=f"claim {i}",
            verdict=v,
            explanation="hidden",
            gap="",
            sources=("one",),
            passages=(passage,),
        )
        for i, v in enumerate(("supports", "contradicts", "unresolved"), 1)
    )
    reading = Reading(complete=True, failure=None, judgments=judgments, uncovered=(), routes=(), checks=())
    assert study._render(reading) == (
        "claim 1\nI deny the following claim: claim 2\nI cannot establish the following claim: claim 3"
    )


@pytest.mark.parametrize(
    "value",
    [
        "",
        "{}",
        "[]",
        json.dumps(label("foreign")),
        json.dumps(label(text="swapped")),
        json.dumps(label()).replace("true", "1"),
        json.dumps(label()).replace("true", '"true"'),
        json.dumps(label()).replace("true", 'true, "label": false'),
        json.dumps(label()).replace("gpt-4o", "different"),
        "\n".join([json.dumps(label())] * 2),
    ],
)
def test_invalid_labels(tmp_path, value):
    path = tmp_path / "labels"
    path.write_text(value)
    answer = study.Answer(ordinal=0, evidence="packet", missing=None, hypothesis="")
    with pytest.raises(ValueError):
        study._labels(path, {"hidden-id": answer})


def test_closed_arm_names():
    with pytest.raises(ValueError):
        study._files(("milestone-4",))

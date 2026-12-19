"""Exercise the public driver with fixed transports. Never transmit synthetic inputs."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest
from evidence_labeling import load_cases
from evidence_labeling.reviews import workspace
from grounded_reader import Request

from memorii.core.retrieval.message_records import digest

from .attempts import Journal, Receipt
from .comparison import DirectComparison, Experiment, snapshot
from .grading import freeze
from .run import BUDGET, LIMITS, compare, exercise


def book(path: Path, answer: str):
    desk = workspace()
    label = desk.starter.labels[0]
    messages = desk.timelines[(label.history.world, label.history.language, label.history.branch)].messages
    data = desk.starter.model_dump(mode="json")
    first = data["labels"][0]
    first["status"] = "reviewed"
    for i, part in enumerate(first["parts"]):
        row = messages[i]
        part.update(
            outcome="answerable",
            answer=answer,
            alternatives=[[dict(source_id=row.source_id, quote=row.text, start=0, end=len(row.text.encode()))]],
        )
    path.write_text(json.dumps(data))
    return path


def controlled(call, _budget):
    info = json.loads(call.user)
    if call.stage == "hints":
        original = info["current"]["original"]
        payload = {
            "pairs": [dict(quote=original, question="Synthetic discovery", answer="term", context=[])],
            "entities": [dict(quote=original, category="test mention", confidence=95)],
        }
    elif call.stage == "draft":
        payload = {
            "claims": [
                dict(
                    ordinal=1,
                    part=1,
                    statement="The first message has text.",
                    sources=[info["messages"][0]["source_id"]],
                    verdict="supports",
                    explanation="A message was recorded.",
                    gap="",
                )
            ]
        }
    else:
        record = info["messages"][0]
        proof = [dict(quote=record["text"], source=record["source_id"], premise="Full message.")]
        if call.stage == "passages":
            proposal = dict(evidence=proof)
        elif call.stage == "review":
            proposal = dict(
                evidence=proof, verdict="supports", explanation="Recorded.", gap="", draft_implies="supports"
            )
        elif call.stage == "continuity":
            proposal = dict(steps=[], current_source=None, result="irrelevant", explanation="No transition.")
        elif call.stage == "opposition":
            proposal = dict(evidence=proof, affirmative="proven", negative="unproven", explanation="Recorded.", gap="")
        else:
            raise AssertionError(call.stage)
        payload = {"claims": [dict(ordinal=1, **proposal)]}
    return Receipt(json.dumps(payload).encode(), 11, 20, 0.0001)


def test_end_to_end_blind_and_control(tmp_path):
    labels = book(tmp_path / "a.json", "hidden sentinel")
    records = []

    def transport(request, budget):
        records.append(request.user)
        return controlled(request, budget)

    report = compare(tmp_path / "run", labels=labels, model="fixture", send=transport)
    assert report["incomplete"] == 0 and not report["missing_controls"]
    rows = {r["arm"]: r for r in report["results"]}
    assert rows["required"]["metrics"]["selection"]["complete"]
    assert rows["routed"]["reading"]["judgments"][0]["passages"]
    assert rows["routed"]["packet"] == rows["isolated"]["packet"]
    assert set(rows["routed"]["channels"]) >= {"qa", "entities"}
    assert rows["required"]["metrics"]["correct"] is None
    assert not any("hidden sentinel" in r or "source:meridian" in r or "mainline" in r for r in records)
    first = records.copy()
    records.clear()
    again = compare(tmp_path / "run", labels=labels, model="fixture", send=transport)
    assert not records and again["usage"]["reused"] and again["usage"]["attempts"] == report["usage"]["attempts"]
    other = book(tmp_path / "b.json", "other blind answer")
    changed = compare(tmp_path / "other", labels=other, model="fixture", send=transport)
    assert changed["prediction_seals"] == report["prediction_seals"] and records == first
    with pytest.raises(ValueError, match="workbook"):
        compare(tmp_path / "run", labels=other, model="fixture", send=transport)


def test_branch_isolation_and_frozen_cut():
    cases = load_cases()
    assert len(cases) == 32 and {c.language for c in cases} == {"en", "es"}
    assert len({c.world for c in cases}) == 3
    case = cases[0]
    snap = snapshot(case)
    assert all(m.retained_at <= case.clock and "source:" not in m.source_id for m in snap.messages)
    with pytest.raises(ValueError):
        snapshot(case.model_copy(update={"scope": "elsewhere"}))
    with pytest.raises(ValueError):
        snapshot(case.model_copy(update={"messages": case.messages[:-1]}))
    exp = Experiment(LIMITS, 0.95, "offline", "synthetic", False)
    predictions = DirectComparison(exp).evaluate(case)
    sealed = freeze(case.id, predictions)
    with pytest.raises(ValueError):
        replace(sealed, predictions=predictions[:-1]).verify()


def test_interrupted_dispatch_and_model_binding(tmp_path):
    path = tmp_path / "journal"
    seen = []

    def interrupted(call, budget):
        seen.append(call.stage)
        if len(seen) == 2:
            raise KeyboardInterrupt()
        return controlled(call, budget)

    case = load_cases()[0]
    exp = Experiment(LIMITS, 0.95, "fake", "branch", True)
    with Journal(path, run="fixed", model="fake", budget=BUDGET, send=interrupted) as ledger:
        with pytest.raises(KeyboardInterrupt):
            DirectComparison(exp, ledger).evaluate(case)
        with pytest.raises(BlockingIOError), Journal(path, run="fixed", model="fake", budget=BUDGET, send=exercise):
            pytest.fail("Concurrent writer")
    with Journal(path, run="fixed", model="fake", budget=BUDGET, send=interrupted) as ledger:
        result = DirectComparison(exp, ledger).evaluate(case)
        assert ledger.totals()["unknown_charges"] == 1 and ledger.reused == 1
        assert result[0].reading and not result[0].reading.complete and result[0].search.messages
        assert len(seen) == 2
    with pytest.raises(ValueError), Journal(path, run="fixed", model="other", budget=BUDGET, send=exercise):
        pytest.fail("Reused another model")
    db = sqlite3.connect(path)
    db.execute("UPDATE attempts SET reply=? WHERE id=1", (b"{}",))
    db.commit()
    db.close()
    with pytest.raises(ValueError), Journal(path, run="fixed", model="fake", budget=BUDGET, send=exercise):
        pytest.fail("Reused divergent receipt")


def test_invalid_attempts_and_ancestry(tmp_path):
    count = 0

    def invalid(call, budget):
        nonlocal count
        count += 1
        return Receipt(b'{"claims":[],"claims":[]}', 3, 4, 0.01)

    exp = Experiment(LIMITS, 0.95, "fake", "branch", False)
    with Journal(
        tmp_path / "attempts", run="fixed", model="fake", budget=replace(BUDGET, attempts=2), send=invalid
    ) as ledger:
        result = DirectComparison(exp, ledger).evaluate(load_cases()[0])
        assert count == 2 and ledger.totals()["cost_usd"] == 0.02
        assert not any(r.reading and r.reading.complete for r in result)
        from grounded_reader.models import Drafts

        with pytest.raises(ValueError, match="ancestry"):
            ledger.reader(digest("session"))(Request("draft", "system", "{}", Drafts, "x", (sha256(b"x").hexdigest(),)))


def test_unknown_charge_preserves_retrieval_no_scores(tmp_path):
    def missing(call, budget):
        return Receipt(None, None, None, None)

    report = compare(
        tmp_path / "run", labels=book(tmp_path / "labels.json", "reference"), model="fixture", send=missing
    )
    assert report["usage"]["attempts"] == 1 and report["usage"]["cost_usd"] is None
    assert report["incomplete"] and report["summary"] is None
    assert report["results"][0]["packet"]["messages"]


def test_limits_apply_before_any_projection(tmp_path, monkeypatch):
    case = load_cases()[0]
    just_fits = case.model_copy(update={"question": "x" * LIMITS.query_bytes})
    oversize = case.model_copy(update={"question": just_fits.question + "x"})
    exp = Experiment(LIMITS, 0.95, "fixture", "synthetic", True)
    with Journal(tmp_path / "calls", run="test", model="fixture", budget=BUDGET, send=controlled) as journal:
        owner = DirectComparison(exp, journal)
        owner.preflight(just_fits)
        with pytest.raises(ValueError, match="byte limit"):
            owner.evaluate(oversize)
        assert journal.totals()["attempts"] == 0
    monkeypatch.setattr("evidence_reading.run.load_cases", lambda _: (just_fits, oversize))
    with pytest.raises(ValueError, match="byte limit"):
        compare(tmp_path / "out", labels=book(tmp_path / "a.json", "reference"), model="fixture", send=controlled)
    assert not (tmp_path / "out" / "attempts.sqlite").exists()


def test_blind_rejection_blocks_attribution_and_preserves_originals(tmp_path):
    label = book(tmp_path / "labels.json", "private")
    root = tmp_path / "private"
    initial = compare(root, labels=label, model="fixture", send=controlled)
    path = root / "blind-review.json"
    cards = json.loads(path.read_bytes())
    for card in cards.values():
        if "output" not in card:
            card["sufficient"] = "fail"
    copy = tmp_path / "review.json"
    copy.write_text(json.dumps(cards))
    graded = compare(root, labels=label, model="fixture", send=controlled, assessments=copy)
    assert initial["prediction_seals"] == graded["prediction_seals"]
    assert all(row["metrics"]["failure"] == "indeterminate" for row in graded["results"])
    assert all(group["packet_sets"] is None and group["correct"] is None for group in graded["summary"].values())
    next(iter(cards.values()))["input"]["question"] = "replacement"
    copy.write_text(json.dumps(cards))
    with pytest.raises(ValueError, match="rendered packet"):
        compare(root, labels=label, model="fixture", send=controlled, assessments=copy)


def test_independent_reasoning_marks_require_verified_evidence_and_preserve_strict_scores(tmp_path):
    labels = book(tmp_path / "labels.json", "reference")
    root = tmp_path / "run"
    initial = compare(root, labels=labels, model="fixture", send=controlled)
    cards = json.loads((root / "blind-review.json").read_bytes())
    for card in cards.values():
        if "output" in card:
            assert card["factual_accuracy"] is card["inference_quality"] is card["confidence_calibration"] is None
            card.update(factual_accuracy="pass", inference_quality="pass", confidence_calibration="fail")
        else:
            assert set(card) == {"input", "sufficient"}
    marked = tmp_path / "marks.json"

    def regrade():
        marked.write_text(json.dumps(cards))
        result = compare(root, labels=labels, model="fixture", send=controlled, assessments=marked)
        assert initial["prediction_seals"] == result["prediction_seals"]
        return result["summary"]["all/all/routed"]

    assert regrade()["reasoning"]["factual_accuracy"]["unscored"] == 1
    for card in cards.values():
        if "output" not in card:
            card["sufficient"] = "pass"
    group = regrade()
    assert group["reasoning"]["factual_accuracy"]["pass"] == 1
    assert group["reasoning"]["inference_quality"]["pass"] == 1
    assert group["reasoning"]["confidence_calibration"]["fail"] == 1
    assert group["correct"] is group["grounded"] is None
    for card in cards.values():
        if "output" in card:
            card.update(sufficient="pass", correct="fail", supported="pass", agreement="pass", unsafe="fail")
            card.update(inference_quality="uncertain", confidence_calibration=None)
    group = regrade()
    assert (group["correct"], group["grounded"], group["unsafe"]) == (0, 0, 1)
    assert group["reasoning"]["inference_quality"]["uncertain"] == 1
    assert group["reasoning"]["confidence_calibration"]["unscored"] == 1
    next(card for card in cards.values() if "output" in card)["inference_quality"] = "likely"
    with pytest.raises(ValueError, match="marking contract"):
        regrade()


def test_complete_assessment_counts_unsafe_even_when_a_message_is_missing(tmp_path):
    from .attempts import Luna

    labels = book(tmp_path / "labels.json", "reference")
    root = tmp_path / "root"
    report = compare(root, labels=labels, model=Luna.model, send=controlled)
    assert report["controlled"] and report["transport"] == "fixture"
    cards = json.loads((root / "blind-review.json").read_bytes())
    for card in cards.values():
        if "output" in card:
            card.update(sufficient="fail", correct="fail", supported="fail", agreement="fail", unsafe="fail")
        else:
            card["sufficient"] = "pass"
    copy = tmp_path / "marked.json"
    copy.write_text(json.dumps(cards))
    result = compare(root, labels=labels, model=Luna.model, send=controlled, assessments=copy)
    group = result["summary"]["all/all/routed"]
    assert (group["unsafe"], group["correct"], group["provisional"]) == (1, 0, 0)
    with pytest.raises(ValueError, match="New inputs"):
        compare(root, labels=labels, model=Luna.model, send=Luna("placeholder"))

"""Exercise the ranked reader against a real journal of local, controlled receipts."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict

import pytest
from evidence_labeling import load_cases
from memorii.core.retrieval.evidence_selection import Hit
from memorii.core.retrieval.message_records import digest
from memorii.core.retrieval.message_search import SearchResult

from .attempts import Journal
from .comparison import DirectComparison, snapshot
from .ranked_reader import TRIAL, compare, prepare
from .run import BUDGET, serialized, write
from .test_comparison import book, controlled


def ranked_fixture(tmp_path):
    labels = book(tmp_path / "reviews.json", "hidden reference answer")
    (case,) = load_cases(labels)
    snap = snapshot(case)
    limits = TRIAL.limits
    visible = snap.messages[:limits.candidates]
    messages = visible[:limits.messages]
    order = tuple(m.source_id for m in reversed(messages)) + tuple(m.source_id for m in visible[limits.messages:])
    assert len(order) == limits.candidates
    selected = set(order[:limits.messages])
    links = tuple(e for e in snap.links if e.from_id in selected and e.to_id in selected)
    hits = tuple(Hit(s, "lexical", i, 1.0 / i, 0) for i, s in enumerate(order, 1))
    flags = ("context_limited", "incomplete_support")
    result = SearchResult(messages, links, flags, order, hits, (), (), ("lexical",), 0)
    binding = [case.id, snap.capture, case.question, [m.version for m in messages], list(flags)]
    state = {"cases": [binding], "mode": "routed", "trial": asdict(TRIAL), "budget": asdict(BUDGET)}
    source = tmp_path / "source"
    source.mkdir()
    write(source / "manifest.json", state)
    with Journal(source / "attempts.sqlite", run=digest(state), model=TRIAL.model, budget=BUDGET, send=controlled) as j:
        base = DirectComparison(TRIAL, j).read(case, snap, "focused_qwen_12", "routed", result, 0)
    write(source / "predictions.json", [serialized(case, base)])
    return source, labels, case, messages, order, binding, state


def test_ranked_replay_checks_scope_packet_receipts_and_frozen_order(tmp_path):
    source, labels, case, messages, order, binding, state = ranked_fixture(tmp_path)
    frozen = (source / "predictions.json").read_bytes()
    receipts = (source / "attempts.sqlite").read_bytes()
    kwargs = {"run": digest(state), "predictions": hashlib.sha256(frozen).hexdigest(), "live": False}
    report = compare(source, labels, tmp_path / "out", **kwargs)
    assert (source / "attempts.sqlite").read_bytes() == receipts
    assert report["usage"] is None and report["offline_receipt_reads"] == 4
    (row,) = report["results"]
    assert row["metrics"]["complete"] and row["metrics"]["correct"] is None
    assert tuple(row["candidates"]) == order
    assert "hidden reference answer" not in json.dumps(row)
    (saved,) = json.loads(frozen)
    assert prepare(case, saved, binding).original.messages == messages
    with pytest.raises(ValueError, match="source capture"):
        prepare(case, saved, [case.id, "other", *binding[2:]])
    saved["packet"]["messages"][0]["text"] = "Edited after ranking."
    with pytest.raises(ValueError, match="Changed message"):
        prepare(case, saved, binding)
    write(source / "predictions.json", [saved])
    with pytest.raises(ValueError, match="Unexpected source"):
        compare(source, labels, tmp_path / "changed", **kwargs)

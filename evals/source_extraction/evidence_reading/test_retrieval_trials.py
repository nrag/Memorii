"""Paired retrieval stays separate from the downstream reader and evidence rubric."""

import hashlib
import json
from contextlib import contextmanager
from dataclasses import asdict, replace

import pytest
from evidence_labeling import load_cases
from memorii.core.retrieval.message_records import digest

from . import comparison, retrieval_trials
from .attempts import Journal
from .comparison import DirectComparison, Experiment, snapshot
from .run import BUDGET, LIMITS, exercise, serialized, write
from .test_comparison import book


def test_search_matrix_uses_whole_packets_and_reuses_equal_queries(monkeypatch):
    calls = []
    policies = []
    search = comparison.search_synthetic

    def trace(*args, **kwargs):
        policies.append((kwargs["focused"], kwargs["complementary"], kwargs["limits"].messages))
        return search(*args, **kwargs)

    monkeypatch.setattr(comparison, "search_synthetic", trace)
    case = load_cases()[0]
    exp = Experiment(LIMITS, 0.95, "fixture", "development", False)
    direct = DirectComparison(exp)

    def scorer(query, rows):
        calls.append((query, tuple(row.version for row in rows)))
        return {m.source_id: 1.0 / i for i, m in enumerate(rows, 1)}

    result = direct.retrieval_trials(case, scorer=scorer, rerank=scorer)
    assert len(calls) == len(set(calls))
    assert len({p.arm for p in result}) == 8
    assert {len(p.search.messages) for p in result} == {6, 12}
    for pred, policy in zip(result, policies, strict=True):
        name, count = pred.arm.split("_")
        assert policy == (name in {"focused", "combined"}, name in {"complementary", "combined"}, int(count))
        assert pred.reading is None
        assert len(pred.search.messages) == int(pred.arm.split("_")[-1])
        assert set(pred.search.messages) <= set(snapshot(case).messages)
        assert len(pred.search.candidates) <= LIMITS.candidates
        assert len(pred.search.rounds) <= LIMITS.follow_ups
    with pytest.raises(ValueError, match="Degraded"):
        direct.retrieval_trials(case, rerank=lambda *_: {})
    with pytest.raises(ValueError, match="six-message"):
        DirectComparison(replace(exp, limits=replace(LIMITS, messages=4))).retrieval_trials(case)


def test_paired_replay_never_dispatches_and_freezes_before_grading(tmp_path, monkeypatch):
    source = tmp_path / "prior"
    source.mkdir()
    labels = book(tmp_path / "book.json", "private reference")
    (case,) = load_cases(labels)
    exp = Experiment(LIMITS, 0.95, "fixture", "development", True)
    manifest = {
        "protocol_version": 1,
        "backend": "postgres",
        "transport": "openrouter",
        "experiment": asdict(exp),
        "budget": asdict(BUDGET),
        "cases": [[case.id, snapshot(case).capture, case.question]],
    }
    write(source / "manifest.json", manifest)
    write(source / "labels.sha256", hashlib.sha256(labels.read_bytes()).hexdigest())
    path = source / "attempts.sqlite"

    class Local:
        @staticmethod
        def score(query, rows):
            assert "private reference" not in query
            return {m.source_id: 1 / n for n, m in enumerate(rows, 1)}

        rerank = score

    @contextmanager
    def session():
        yield Local()

    monkeypatch.setattr(retrieval_trials, "backend", session)
    with Journal(path, run=digest(manifest), model=exp.model, budget=BUDGET, send=exercise) as journal:
        direct = DirectComparison(exp, journal)
        rows = direct.evaluate(case, scorer=Local.score, rerank=Local.rerank)
        write(source / "predictions.json", [serialized(case, row) for row in rows])
    before = path.read_bytes()
    out = tmp_path / "trial"
    load = retrieval_trials.load_reviews

    def judge(workbook):
        assert len(json.loads((out / "predictions.json").read_bytes())) == 8
        return load(workbook)

    monkeypatch.setattr(retrieval_trials, "load_reviews", judge)
    data = retrieval_trials.compare(source, labels, out)
    assert not data["baseline_changes"]
    assert len(data["results"]) == 8
    assert all(row["metrics"]["correct"] is None for row in data["results"])
    assert path.read_bytes() == before
    with pytest.raises(FileExistsError):
        retrieval_trials.compare(source, labels, out)
    changed = case.model_copy(update={"question": "Different question?"})
    with pytest.raises(ValueError, match="history"), retrieval_trials.replay(source, (changed,)):
        pytest.fail("Changed snapshot accepted")
    path.unlink()
    with Journal(path, run=digest(manifest), model=exp.model, budget=BUDGET, send=exercise):
        pass
    with pytest.raises(ValueError, match="Missing saved discovery"), retrieval_trials.replay(source, (case,)):
        pytest.fail("Missing receipt accepted")

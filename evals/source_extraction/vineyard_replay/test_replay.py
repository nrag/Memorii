"""Check the replay boundary independently of live answer quality."""

import json

import pytest

from .__main__ import run
from .grading import grade, measure


def test_frozen_replay(tmp_path):
    out = tmp_path / "local"
    run(out, False)
    results = json.loads((out / "comparison.json").read_bytes())
    assert results["summary"]["prototype_focused"]["complete"] == 26
    assert results["summary"]["previous_indexed"]["complete"] == 23
    rows = results["questions"]
    assert len(rows) == 30
    assert {r["branch"] for r in rows.values()} == {"card", "desk"}
    for row in rows.values():
        assert {"entities", "qa"} <= set(row["arms"]["indexed"]["channels"])
        assert not {"entities", "qa"}.intersection(row["arms"]["raw"]["channels"])
    path = out / "retrieved.json"
    assert b'"proofs"' not in path.read_bytes()
    with pytest.raises(FileExistsError):
        run(out, False)
    path.write_text("{}")
    with pytest.raises(ValueError, match="Changed replay artifact"):
        grade(path, results["seal"])


def test_do_not_combine_alternatives():
    result = measure([[1, 2], [3, 4]], [1, 4])
    assert result == {"complete": False, "precision": 0.5, "recall": 0.5, "missing": [2]}

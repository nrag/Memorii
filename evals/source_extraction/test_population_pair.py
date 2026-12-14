"""Direct schema comparison through controlled HTTP. No paid calls or credentials."""
from __future__ import annotations

import json
from collections import Counter
from copy import deepcopy
from unittest.mock import Mock

import pytest
from belief_worlds import population_pair as pair
from belief_worlds.diagnostic_requests import evidence
from belief_worlds.discovery_session import _digest
from test_schema_population import _cohort, _local, _schema, controlled


@pytest.fixture(scope="module")
def cohort():
    return _cohort()


@pytest.fixture(autouse=True)
def isolate(cohort, monkeypatch):
    _local(monkeypatch, cohort)
    monkeypatch.setattr(pair, "_private_key", lambda: pytest.fail("Unexpected live credential access"))


def test_one_extraction_per_source_with_both_binders_and_only_distinct_reviews(tmp_path, cohort):
    calls = []
    path = pair.run(tmp_path, opener=controlled(cohort.labels, calls, expand=False))
    assert not path.stat().st_mode & 0o077 and not path.parent.stat().st_mode & 0o077
    report = json.loads(path.read_bytes())
    assert report["status"] == "complete" and report["mode"] == "controlled"
    assert len(calls) == report["cost"]["dispatches"]
    assert report["cost"]["input_tokens"] == len(calls) * 17
    assert report["cost"]["output_tokens"] == len(calls) * 12
    assert report["cost"]["cost_usd"] == pytest.approx(len(calls) * 0.001)
    assert report["by_stage"]["populate"]["dispatches"] == 27
    assert report["by_stage"]["verify"]["dispatches"] == len(calls) - 27
    assert all(a["arm"] == "shared" for a in report["attempts"] if a["stage"] == "populate")
    assert [c for c in calls if "fields" in c] == [
        r.observation for r in pair.trial._batch(cohort, _schema()).values()
    ]

    requests = pair.trial._batch(cohort, _schema())
    seen = Counter()
    expected_checks = []
    for key, row in report["cases"].items():
        audit = row["shared"]
        assert _digest(audit["reply"]) == audit["reply_sha256"]
        expected = deepcopy(audit["reply"])
        for edit in audit["edits"]:
            item = expected[edit["kind"] + "s"][edit["ordinal"]-1]
            item.update(evidence=edit["evidence"], occurrence=edit["occurrence"])
        checks = []
        for arm, reply in (("original", audit["reply"]), ("expanded", expected)):
            assert row[arm]["reply_sha256"] == audit["reply_sha256"]
            direct = requests[key].bind(json.dumps(reply))
            assert direct.discovery is not None
            for name, value in evidence(direct).items():
                assert _digest(row[arm][name]) == _digest(value)
            if direct.discovery.new_links:
                checks.append(direct.discovery.observation())
        if len(checks) == 2 and checks[0] == checks[1]:
            seen["shared"] += 1
            checks.pop()
        elif len(checks) == 2:
            seen["different"] += 1
        expected_checks.extend(checks)
    assert seen["shared"] and seen["different"]
    assert [c for c in calls if "relationships" in c] == expected_checks
    original, expanded = (report["arms"][n] for n in pair.ARMS)
    assert original["stages"]["bound"]["metrics"]["directed_matches"] == 141
    assert original["scalars"]["matches"] == 54
    assert expanded["scalars"]["matches"] > original["scalars"]["matches"]
    assert report["paired"]["bound"]["compared"] == list(cohort.messages)
    assert report["paired"]["screened"]["excluded"] == []
    assert any(v["values"]["added"] for v in report["paired"]["scalars"].values())
    for arm in (original, expanded):
        assert not arm["live_targets_met"]
        assert arm["stages"]["screened"]["metrics"]["directed_matches"] == 0
        assert arm["scalars"]["counts"]["expected"] == 90
        assert arm["graph"]["measured"] == 26 and arm["graph"]["checks_measured"] == 12
        snapshots = arm["graph"]["snapshots"]
        a, b = list(cohort.messages)[-2:]
        for current, sibling in ((a, b), (b, a)):
            assert snapshots[current]["deliveries"] == 26
            assert sibling not in {p["source"] for p in snapshots[current]["properties"]}
            assert sibling not in {n["citation"]["source_id"] for n in snapshots[current]["entities"]}


def test_incomplete_verification_and_malformed_extraction_are_separate_gaps(tmp_path, cohort, monkeypatch):
    # Stop after three independent requests to exercise both gaps without a second full run.
    requests = pair.trial._batch(cohort, _schema())
    keys = list(requests)[:3]
    monkeypatch.setattr(pair.trial, "_batch", lambda *_: {k: requests[k] for k in keys})
    calls = []

    def vary(source, obs, answer):
        if source == keys[0]:
            answer["references"] = []
        elif source == keys[1]:
            answer["values"] = [{"malformed": "discard this invalid output"}]
        else:
            for ref in answer["references"]:
                ref.update(evidence=obs["source_text"], occurrence=1)

    opener = controlled(cohort.labels, calls, mutate=vary, bad_call=4)
    with pytest.raises(SystemExit, match="Partial"):
        pair.run(tmp_path, opener=opener)
    raw = next(tmp_path.glob("population-pair-controlled.*/comparison.json")).read_text()
    assert "discard this invalid output" not in raw
    report = json.loads(raw)
    assert report["status"] == "partial" and report["cost"]["dispatches"] == len(calls) == 4
    assert report["paired"]["bound"]["compared"] == [keys[0], keys[2]]
    assert report["paired"]["screened"]["compared"] == [keys[0]]
    assert "shared" not in report["cases"][keys[1]]
    assert report["cases"][keys[1]]["extraction"] == "malformed"
    for arm in pair.ARMS:
        assert report["cases"][keys[0]][arm]["verification"] == "no_candidates"
        assert report["cases"][keys[2]][arm]["verification"] == "malformed"
        assert report["arms"][arm]["graph"]["accuracy"] is None
        assert report["arms"][arm]["screened_graph"]["false_clearances"] is None


def test_private_preflight_and_transport_failure(tmp_path, cohort):
    with pytest.raises(ValueError, match="inject"):
        pair.run(tmp_path, live=True, opener=Mock())
    offline = json.loads(pair.run(tmp_path).read_bytes())
    assert offline["status"] == "offline_complete" and offline["cost"]["dispatches"] == 0
    assert len(offline["inputs"]) == 27 and not offline["cases"]
    failed = Mock()
    failed.open.side_effect = TimeoutError("no response")
    with pytest.raises(SystemExit, match="Partial"):
        pair.run(tmp_path, opener=failed)
    report = json.loads(next(tmp_path.glob("population-pair-controlled.*/comparison.json")).read_bytes())
    assert failed.open.call_count == report["cost"]["dispatches"] == 1
    assert report["cost"]["cost_usd"] is None
    assert report["attempts"][0]["reason"] == "transport_error"
    assert report["paired"]["bound"]["excluded"] == list(cohort.messages)
    assert report["paired"]["screened"]["excluded"] == list(cohort.messages)

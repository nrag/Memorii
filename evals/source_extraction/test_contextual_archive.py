"""Synthetic receipts only. No private archive or provider access is needed."""

from __future__ import annotations

import json
from dataclasses import replace
from hashlib import sha256

import pytest
from belief_worlds import contextual_archive as archive
from belief_worlds import participant_comparison as runner
from belief_worlds.diagnostic_archive import score
from memorii.core.semantic_ingestion.participant_typing import (
    ContextualTyping,
    ParticipantDiscovery,
)
from memorii.core.semantic_ingestion.schema_population import BusinessSchema
from test_participant_typing import _reply
from test_schema_population import _cohort


@pytest.fixture(scope="module")
def fixture():
    cohort = _cohort()
    key, message = next(iter(cohort.messages.items()))
    schema = BusinessSchema.parse(runner.SCHEMA.read_text(encoding="utf-8"))
    discovery = ParticipantDiscovery(message)
    original = discovery.bind(json.dumps(_reply(message.text, (message.text[:4], 1, "old"),
                                                 (message.text[:5], 1, None), (message.text[:6], 1, "old")))).view
    cohort = replace(cohort, messages={key: message}, baseline={key: original})
    alternative = discovery.bind(json.dumps(_reply(message.text, (message.text[:7], 1, "other"))))
    inputs = runner._preflight(cohort, schema)
    page = {"input_digest": inputs[key]["discovery"], "outcome": "completed", "receipts": alternative.receipts}
    case = {"discovery": {"pages": [page]}}
    runner._record_view(case, "retained", original)
    runner._record_view(case, "discovery", alternative.view)
    arms = {}
    for arm, source, hints in (("typing", original, ()), ("combined", alternative.view, runner._hints(message, page))):
        plan, = ContextualTyping.pages(message, source, schema, hints)
        rows = [{"index": 1, "choice": 1, "evidence": message.text, "occurrence": 1}]
        if arm == "typing":
            rows.extend([{"index": 2, "choice": None, "evidence": None, "occurrence": None},
                         {"index": 3, "choice": 1, "evidence": message.text[:4], "occurrence": 1}])
        bound = plan.bind(json.dumps({"decisions": rows}))
        case[arm] = {"pages": [{"input_digest": runner._digest(plan.observation()), "outcome": "completed",
                                "receipts": bound.receipts}]}
        runner._record_view(case, arm, bound.view)
        arms[arm] = score(cohort.labels, cohort.messages, {key: bound.view})
        arms[arm]["endpoints"] = runner._coverage(cohort.labels, arms[arm]["cases"])
    report = {
        "mode": "live", "status": "complete", "model": runner.MODEL.slug,
        "archives": cohort.pins, "labels_sha256": cohort.labels["sha256"], "sources": {key: message.digest},
        "schema_sha256": sha256(runner.SCHEMA.read_bytes()).hexdigest(), "inputs": inputs,
        "cases": {key: case}, "arms": arms, "baseline_receipt": "synthetic", "frozen_metrics": {},
        "prompts": {s: runner.relationship_contract(s).registration_digest for s in (runner.DISCOVERY, runner.TYPING)},
    }
    return cohort, schema, json.dumps(report).encode()


@pytest.fixture
def saved(tmp_path, fixture, monkeypatch):
    cohort, schema, data = fixture
    path = tmp_path / archive._REPORT
    path.parent.mkdir()
    path.write_bytes(data)
    monkeypatch.setattr(archive, "REPORT_SHA256", sha256(data).hexdigest())
    monkeypatch.setattr(archive, "_baseline", lambda *_: {"receipt_sha256": "synthetic", "E0": {"metrics": {}}})
    return cohort, schema, path


def test_replay_preserves_distinct_occurrences_and_abstentions(tmp_path, saved):
    cohort, schema, path = saved
    key, = cohort.messages
    baseline = archive.load_typed(tmp_path, cohort, schema)[key]
    supplement = archive.load_supplement(tmp_path, cohort, schema)[key]
    assert [e.span for e in baseline.entities] == [e.span for e in cohort.baseline[key].entities]
    assert [e.proposed_type for e in baseline.entities] == [min(schema.objects), None, None]
    assert [e.span.end for e in supplement.entities] == [7]
    assert not baseline.relationships and not supplement.relationships
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="modified"):
        archive.load_typed(tmp_path, cohort, schema)


@pytest.mark.parametrize("failure", ["source", "input", "missing_page", "predictions", "score", "discovery"])
def test_rejects_stale_or_incomplete_archive(tmp_path, saved, failure, monkeypatch):
    cohort, schema, path = saved
    report = json.loads(path.read_bytes())
    key, = cohort.messages
    case = report["cases"][key]
    if failure == "source":
        report["sources"][key] = "changed"
    elif failure == "input":
        report["inputs"][key]["typing"][0] = case["typing"]["pages"][0]["input_digest"] = "changed"
    elif failure == "missing_page":
        report["inputs"][key]["typing"] = case["typing"]["pages"] = []
    elif failure == "predictions":
        case["typing"]["mentions"][2]["label"] = "old"
    elif failure == "score":
        report["arms"]["typing"]["metrics"]["typed_matches"] = -1
    else:
        case["discovery"]["pages"][0]["input_digest"] = "changed"
    data = json.dumps(report).encode()
    path.write_bytes(data)
    monkeypatch.setattr(archive, "REPORT_SHA256", sha256(data).hexdigest())
    if failure == "discovery":
        assert archive.load_typed(tmp_path, cohort, schema)
        with pytest.raises(ValueError, match="discovery"):
            archive.load_supplement(tmp_path, cohort, schema)
    else:
        with pytest.raises(ValueError):
            archive.load_typed(tmp_path, cohort, schema)

"""Paired arm isolation and exact replay on a simulated journal."""

import hashlib
import json
from dataclasses import asdict

import pytest
from memorii.core.retrieval.message_records import digest

from .attempts import Journal, Receipt
from .comparison import DirectComparison
from .ranked_reader import TRIAL, prepare
from .reader_trials import ARMS, compare
from .run import BUDGET, serialized, write
from .test_comparison import controlled
from .test_ranked_reader import ranked_fixture


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prior(tmp_path):
    root, labels, case, _, _, binding, original = ranked_fixture(tmp_path)
    row, = json.loads((root / "predictions.json").read_bytes())
    p = prepare(case, row, binding)
    folder = tmp_path / "prior"
    folder.mkdir()
    settings = {
        "source": digest(original), "predictions": file_hash(root / "predictions.json"),
        "workbook": file_hash(labels), "trial": original["trial"], "budget": original["budget"],
        "live": True, "support": [{"id": case.id, "limitations": p.search.limitations, "gaps": [asdict(g) for g in p.gaps]}],
    }
    write(folder / "manifest.json", settings)
    with Journal(folder / "attempts.sqlite", run=digest(settings), model=TRIAL.model, budget=BUDGET, send=controlled) as j:
        item = DirectComparison(TRIAL, j).read(
            case, p.snap, "evidence_aware", "routed", p.search, 0, evidence_aware=True, identifier_gaps=p.gaps,
        )
    write(folder / "predictions.json", [serialized(case, item)])
    return {
        "source": root, "baseline": folder, "labels": labels, "out": tmp_path / "comparison",
        "run": digest(settings), "predictions": file_hash(folder / "predictions.json"),
    }


@pytest.mark.parametrize("malformed", [False, True])
def test_replay_and_shared_receipts(monkeypatch, tmp_path, malformed):
    options = prior(tmp_path)
    ledger = options["baseline"] / "attempts.sqlite"
    before = file_hash(ledger)
    control = compare(**{**options, "out": tmp_path / "offline"}, live=False)
    assert control["offline_receipt_reads"] == 2 and control["usage"] is None
    sent = []

    def transport(request, budget):
        sent.append(request.stage)
        assert "hidden reference answer" not in request.user
        packet = json.loads(request.user)
        source = packet["messages"][0]
        cue = {"parts": [1], "source": source["source_id"], "kind": "report"}
        if request.stage == "locate":
            return Receipt(json.dumps({"records": [cue]}).encode(), 10, 10, 0.0001)
        if request.stage != "timeline":
            return controlled(request, budget)
        events = [{**cue, "subject": None, "effective": None, "quote": source["text"]}]
        return Receipt(b'{}' if malformed else json.dumps({"events": events}).encode(), 10, 10, 0.0001)

    monkeypatch.setattr("evidence_reading.__main__._keychain_secret", lambda: "fixture")
    monkeypatch.setattr("evidence_reading.reader_trials.Luna", lambda _: transport)
    report = compare(**options, live=True)
    assert [r["arm"] for r in report["results"]] == ["evidence_aware", *ARMS]
    assert report["complete"] is not malformed
    assert all(("metrics" in r) is not malformed for r in report["results"])
    assert sent.count("timeline") == (2 if malformed else 1)
    assert report["usage"]["attempts"] == len(sent)
    assert report["results"][0]["seal"] == control["results"][0]["seal"]
    sent.clear()
    assert compare(**options, live=True)["complete"] is not malformed
    assert not sent and file_hash(ledger) == before
    with pytest.raises(ValueError, match="Changed trial"):
        compare(**{**options, "predictions": "mismatched"}, live=True)
    assert not sent
    if not malformed:
        assert report["results"][2]["reading"]["history"] == report["results"][3]["reading"]["history"]
        assert len(report["results"][2]["reading"]["history"]) == 1
        return
    retry = {
        **options, "out": tmp_path / "recovery", "recover": options["out"], "recover_run": report["run"],
    }
    with pytest.raises(ValueError, match="Changed parent"):
        compare(**{**retry, "recover_run": "different"}, live=True)
    assert not sent
    recovered = compare(**retry, live=True)
    assert recovered["complete"] and sent.count("locate") == 1 and "timeline" not in sent
    assert sent.count("draft") == 2
    assert recovered["parent_usage"]["attempts"] == report["usage"]["attempts"]
    assert recovered["results"][1]["seal"] == report["results"][1]["seal"]
    assert [row["arm"] for row in recovered["locator_trials"]] == ["timeline", "combined"]
    assert recovered["results"][2]["reading"]["history"][0]["subject"] is None
    sent.clear()
    assert compare(**retry, live=True)["complete"] and not sent

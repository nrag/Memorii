"""Compare reader-only trials on a verified, frozen top-twelve baseline."""

from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from evidence_labeling import load_cases, load_reviews
from grounded_reader.models import Trial
from memorii.core.retrieval.message_records import digest

from .attempts import Journal, Luna
from .comparison import DirectComparison, Prediction
from .grading import freeze, score
from .ranked_reader import TRIAL, RankedPacket, _sha, prepare
from .retrieval_trials import _unavailable
from .run import BUDGET, implementation, serialized, write

ARMS: tuple[Trial, ...] = ("minimal", "timeline", "combined")


def _read(
    run: DirectComparison, p: RankedPacket, trial: Trial | None, *, use_locations: bool = False,
) -> Prediction:
    return run.read(
        p.case, p.snap, trial or "evidence_aware", "routed", p.search, 0,
        evidence_aware=True, identifier_gaps=p.gaps, trial=trial, use_locations=use_locations,
    )


def replay(source: Path, baseline: Path, labels: Path, *, run: str, predictions: str):
    """Reconstruct selected originals and reproduce every prior judgment without egress."""
    manifest = json.loads((baseline / "manifest.json").read_bytes())
    original = json.loads((source / "manifest.json").read_bytes())
    if (
        digest(manifest) != run or _sha(baseline / "predictions.json") != predictions
        or not manifest["live"] or manifest["workbook"] != _sha(labels)
        or digest(original) != manifest["source"] or _sha(source / "predictions.json") != manifest["predictions"]
        or original["mode"] != "routed" or original["trial"] != manifest["trial"] or manifest["trial"] != asdict(TRIAL)
        or original["budget"] != manifest["budget"] or manifest["budget"] != asdict(BUDGET)
    ):
        raise ValueError("Changed trial, workbook, ranking or baseline")
    rankings = json.loads((source / "predictions.json").read_bytes())
    packets = [
        prepare(case, ranking, binding)
        for case, ranking, binding in zip(load_cases(labels), rankings, original["cases"], strict=True)
    ]
    if not packets or len({p.case.id for p in packets}) != len(packets):
        raise ValueError("Empty or duplicate cohort")
    prior = json.loads((baseline / "predictions.json").read_bytes())
    controls: list[Prediction] = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "replay.sqlite"
        shutil.copy(baseline / "attempts.sqlite", path)
        with Journal(path, run=run, model=TRIAL.model, budget=BUDGET, send=_unavailable) as journal:
            direct = DirectComparison(TRIAL, journal)
            for p, saved, support in zip(packets, prior, manifest["support"], strict=True):
                if support != {
                    "id": p.case.id, "limitations": list(p.search.limitations), "gaps": [asdict(g) for g in p.gaps],
                }:
                    raise ValueError("Changed claim dependencies")
                item = _read(direct, p, None)
                if item.reading is None or not item.reading.complete or item.sealed() != saved["seal"]:
                    raise ValueError("Baseline replay failed")
                # Keep the historical timing separate from receipt replay time.
                row = serialized(p.case, item)
                row["reader_seconds"] = saved["reader_seconds"]
                if json.loads(json.dumps(row)) != saved:
                    raise ValueError("Changed baseline payload")
                controls.append(item)
            if journal.stopped:
                raise ValueError("Incomplete historical journal")
            return packets, controls, prior, journal.totals()["reused"]


def _reconstruct(
    folder: Path, identity: str, state: dict, packets: list[RankedPacket], controls: list[Prediction],
) -> tuple[dict[tuple[str, Trial], Prediction], dict]:
    """Reproduce the first trial without dispatch. Only exhausted timeline calls are eligible."""
    previous = json.loads((folder / "manifest.json").read_bytes())
    if digest(previous) != identity or digest({**previous, "implementation": state["implementation"]}) != digest(state):
        raise ValueError("Changed parent comparison")
    saved = json.loads((folder / "predictions.json").read_bytes())
    completed: dict[tuple[str, Trial], Prediction] = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "trial.sqlite"
        shutil.copy(folder / "attempts.sqlite", path)
        with Journal(path, run=identity, model=TRIAL.model, budget=BUDGET, send=_unavailable) as journal:
            direct = DirectComparison(TRIAL, journal)
            for p, original, group in zip(packets, controls, saved, strict=True):
                if group[0]["seal"] != original.sealed():
                    raise ValueError("Changed parent control")
                for arm, row in zip(ARMS, group[1:], strict=True):
                    item = _read(direct, p, arm)
                    if row["seal"] != item.sealed() or item.reading is None:
                        raise ValueError("Changed parent trial")
                    if item.reading.complete:
                        completed[p.case.id, arm] = replace(item, reader_seconds=row["reader_seconds"])
                    elif item.reading.failure != "timeline_unavailable" or arm == "minimal":
                        raise ValueError("Only an unavailable timeline permits a locator trial")
            if journal.stopped or len(completed) == len(ARMS) * len(packets):
                raise ValueError("No eligible timeline recovery")
            usage = journal.totals()
            usage["offline_receipt_reads"] = usage.pop("reused")
            return completed, usage


def compare(
    source: Path, baseline: Path, labels: Path, out: Path, *, run: str, predictions: str, live: bool,
    recover: Path | None = None, recover_run: str | None = None,
) -> dict:
    state = {
        "control": run, "predictions": predictions, "workbook": _sha(labels), "implementation": implementation(),
        "trial": asdict(TRIAL), "budget": asdict(BUDGET), "arms": ARMS, "live": live,
    }
    packets, controls, prior, reads = replay(source, baseline, labels, run=run, predictions=predictions)
    completed: dict[tuple[str, Trial], Prediction] = {}
    budget = BUDGET
    recovered = []
    previous_usage = None
    if recover is not None or recover_run is not None:
        if not live or recover is None or not recover_run:
            raise ValueError("Recovery needs a live trial, parent folder and run digest")
        completed, previous_usage = _reconstruct(recover, recover_run, state, packets, controls)
        budget = replace(
            BUDGET, attempts=BUDGET.attempts - previous_usage["attempts"],
            total_usd=BUDGET.total_usd - previous_usage["known_usd"],
        )
        state.update(parent=recover_run, parent_usage=previous_usage, budget=asdict(budget))
    identity = digest(state)
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    manifest = out / "manifest.json"
    if manifest.exists():
        if digest(json.loads(manifest.read_bytes())) != identity:
            raise ValueError("Incompatible output directory")
    elif any(out.iterdir()):
        raise ValueError("Expected an empty output directory")
    else:
        write(manifest, state)
    print(f"Verified {len(packets)} control answers from {reads} receipts.", flush=True)
    groups: list[tuple[Prediction, ...]] = [(item,) for item in controls]
    usage = None
    if live:
        from .__main__ import _keychain_secret

        with Journal(
            out / "attempts.sqlite", run=identity, model=TRIAL.model, budget=budget, send=Luna(_keychain_secret()),
        ) as journal:
            direct = DirectComparison(TRIAL, journal)
            for index, p in enumerate(packets):
                for arm in ARMS:
                    if journal.stopped:
                        raise ValueError("Journal stopped: " + journal.stopped)
                    item = completed.get((p.case.id, arm))
                    if item is None:
                        item = _read(direct, p, arm, use_locations=recover is not None)
                        if recover is not None:
                            recovered.append({"id": p.case.id, "arm": arm, "stage": "locate"})
                    if item.reading is None:
                        raise ValueError("Missing direct reading")
                    groups[index] += (item,)
                    write(out / f"answer-{index+1:02d}-{arm}.json", serialized(p.case, item))
                    print(index+1, arm, item.reading.failure or "complete", journal.totals()["attempts"], flush=True)
            usage = journal.totals()
    if implementation() != state["implementation"] or _sha(labels) != state["workbook"]:
        raise ValueError("Inputs changed during trial")
    frozen = [freeze(p.case.id, rows) for p, rows in zip(packets, groups, strict=True)]
    rows = [
        [saved, *(serialized(p.case, item) for item in f.predictions[1:])]
        for p, f, saved in zip(packets, frozen, prior, strict=True)
    ]
    write(out / "predictions.json", rows)
    complete = all(row["reading"]["complete"] for group in rows for row in group)
    if complete:
        for group, f, review in zip(rows, frozen, load_reviews(labels), strict=True):
            marks = score(review, f, {})
            for row in group:
                row["metrics"] = marks[row["arm"]]
    report = {
        "run": identity, "live": live, "complete": complete, "model": TRIAL.model, "questions": len(packets),
        "results": [row for group in rows for row in group], "usage": usage, "offline_receipt_reads": reads,
        "parent_usage": previous_usage, "locator_trials": recovered,
    }
    write(out / "comparison.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "baseline", "labels", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--run", required=True, help="Digest of the saved evidence-aware run")
    parser.add_argument("--predictions", required=True, help="SHA-256 of its ungraded predictions file")
    parser.add_argument("--live", action="store_true", help="Use the dedicated evaluation Keychain item")
    parser.add_argument("--recover", type=Path, help="Original incomplete trial folder, preserved unchanged")
    parser.add_argument("--recover-run", help="Original trial digest for a separate locator comparison")
    args = parser.parse_args()
    report = compare(**vars(args))
    print(args.out / "comparison.json", report["usage"] or "Offline control only")
    if not report["complete"]:
        raise SystemExit("Incomplete trials. No scores issued.")


if __name__ == "__main__":
    main()

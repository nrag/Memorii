"""Offline paired retrieval on previously authorized, synthetic discovery receipts."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import NoReturn

from evidence_labeling import Case, load_cases, load_reviews
from memorii.core.retrieval.message_records import digest

from .attempts import Budget, Call, Journal
from .comparison import DirectComparison, Experiment, snapshot
from .grading import Frozen, freeze, score
from .postgres import backend
from .run import BUDGET, LIMITS, implementation, serialized, write


def _unavailable(call: Call, budget: Budget) -> NoReturn:
    raise ValueError("Missing saved discovery receipt. Offline replay cannot contact a provider")


@contextmanager
def replay(source: Path, cases: tuple[Case, ...]) -> Iterator[DirectComparison]:
    """Requalify the exact requests on a private copy. Never continue the source run."""
    manifest = json.loads((source / "manifest.json").read_bytes())
    settings = Experiment(LIMITS, 0.95, manifest["experiment"]["model"], "development", True)
    if (
        manifest["protocol_version"] != 1
        or manifest["backend"] != "postgres"
        or manifest["transport"] != "openrouter"
        or manifest["experiment"] != asdict(settings)
        or manifest["budget"] != asdict(BUDGET)
        or manifest["cases"] != [[case.id, snapshot(case).capture, case.question] for case in cases]
    ):
        raise ValueError("Changed retrieval trial, history or model settings")
    with TemporaryDirectory() as directory:
        copy = Path(directory) / "offline.sqlite"
        shutil.copyfile(source / "attempts.sqlite", copy)
        copy.chmod(0o600)
        with Journal(copy, run=digest(manifest), model=settings.model, budget=BUDGET, send=_unavailable) as journal:
            if journal.stopped:
                raise ValueError("Unresolved source journal")
            direct = DirectComparison(settings, journal)
            for case in cases:
                snap = direct.preflight(case)
                if direct._discovery(case, snap)[1] is None:
                    raise ValueError("Missing saved index")
            yield direct


def totals(rows: list[dict]) -> dict:
    output = {}
    for group in ("all", "language", "world"):
        for label in sorted({row.get(group, "all") for row in rows}):
            for arm in sorted({row["arm"] for row in rows}):
                items = [r for r in rows if r.get(group, "all") == label and r["arm"] == arm]
                selections = [r["metrics"]["selection"] for r in items]
                output[f"{label}/{arm}"] = {
                    "questions": len(items),
                    "pools": sum(r["metrics"]["candidates"]["complete"] for r in items),
                    "complete": sum(s["complete"] for s in selections),
                    "matched": sum(s["matched"] for s in selections),
                    "required": sum(s["required"] for s in selections),
                    "selected": sum(s["supplied"] for s in selections),
                    "rounds": sum(len(r["rounds"]) for r in items),
                    "bytes": sum(len(m["text"].encode()) for r in items for m in r["packet"]["messages"]),
                }
    return output


def compare(source: Path, labels: Path, out: Path) -> dict:
    started = monotonic()
    binding = hashlib.sha256(labels.read_bytes()).hexdigest()
    if json.loads((source / "labels.sha256").read_bytes()) != binding:
        raise ValueError("Source workbook mismatch")
    cases = load_cases(labels)
    groups: dict[str, list[Case]] = defaultdict(list)
    for case in cases:
        groups[snapshot(case).capture].append(case)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    manifest = {
        "source": digest(json.loads((source / "manifest.json").read_bytes())),
        "labels": binding,
        "implementation": implementation(),
        "settings": asdict(LIMITS),
        "packets": [6, 12],
        "reader": False,
    }
    write(out / "manifest.json", manifest)
    frozen: dict[str, Frozen] = {}
    with replay(source, cases) as direct:
        for group in groups.values():
            # A PG session can be reused only inside the very same captured population.
            with backend() as session:
                for case in group:
                    rows = direct.retrieval_trials(case, scorer=session.score, rerank=session.rerank)
                    frozen[case.id] = freeze(case.id, rows)
                    write(out / f"case-{len(frozen):03}.json", [serialized(case, row) for row in rows])
                    print(f"{len(frozen)}/{len(cases)}  {case.id}", flush=True)
    if manifest["implementation"] != implementation():
        raise ValueError("Changed implementation during replay")
    predictions = [serialized(c, row) for c in cases for row in frozen[c.id].predictions]
    write(out / "predictions.json", predictions)
    # No reference evidence or previous winners are available to the planner.
    if hashlib.sha256(labels.read_bytes()).hexdigest() != binding:
        raise ValueError("Changed evidence workbook")
    reviews = load_reviews(labels)
    if tuple(r.case for r in reviews) != cases:
        raise ValueError("Changed cases during replay")
    grades = {review.case.id: score(review, frozen[review.case.id], {}) for review in reviews}
    old = {r["id"]: r for r in json.loads((source / "predictions.json").read_bytes()) if r["arm"] == "routed"}
    changed = [
        row["id"] for row in predictions if row["arm"] == "baseline_6"
        and any(digest(row[k]) != digest(old[row["id"]][k]) for k in ("candidates", "packet"))
    ]
    results = [dict(row, metrics=grades[row["id"]][row["arm"]]) for row in predictions]
    report = {
        "manifest": manifest, "seconds": monotonic() - started, "baseline_changes": changed,
        "summary": totals(results), "results": results,
    }
    write(out / "comparison.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = compare(args.source, args.labels, args.out)
    print("Baseline differences", data["baseline_changes"])
    for name, group in data["summary"].items():
        if name.startswith("all/"):
            print(name, group)
    print("Saved", args.out / "comparison.json")


if __name__ == "__main__":
    main()

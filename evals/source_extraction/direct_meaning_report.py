"""Export the direct trial separately from the original per-message extraction trace."""

from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path

from run_belief_world_evals import _write


def trial_summary(report: dict) -> dict:
    """Retain only aggregate results, exact pins and anonymous diagnostics."""
    if report["mode"] != "extraction_only" or "meaning_trial" not in report:
        raise ValueError("Expected a direct meaning trial")
    local = report["meaning_trial"]
    cases = report["cases"]
    if (len(cases) != local["messages"] or len(cases) != report["counts"]["messages"]
            or [case["position"] for case in local["cases"]] != list(range(len(cases)))):
        raise ValueError("Incomplete direct trial")
    return {
        "report_version": report["report_version"],
        "mode": report["mode"],
        "entrypoint": report["entrypoint"],
        "backend": report["backend"],
        "model": report["model"],
        "language": report["language"],
        "prior": report["prior"],
        "identity": report["identity"],
        "export_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "counts": report["counts"],
        "phase_counts": dict(Counter(case["phase"] for case in cases)),
        "score": {key: report["score"][key] for key in ("expected", "matched", "passed")},
        "reviewed_score": {key: report["reviewed_score"][key]
                           for key in ("entities", "relationships", "properties", "tasks")},
        "meaning_trial": local,
    }


def save_trial_summary(output: Path, report: dict) -> None:
    _write(output, trial_summary(report))

"""Measure coverage and screening on the same frozen primary results."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .context_comparison import _pair, _raw, _total, _traceability
from .context_run import CATALOGUE_STAGES, CATALOGUE_VIEWS, attempt_cost
from .statement_comparison import compare_profiles


def _views(report: dict) -> dict:
    context = report["context"]
    raw = _raw(report)
    keys = list(raw["strict"]["cases"])
    if list(context["cases"]) != keys or set(context["projections"]) != set(CATALOGUE_VIEWS):
        raise ValueError("Different discovery cohorts")
    views = {"raw": raw}
    for name, depth in zip(CATALOGUE_VIEWS, (1, 1, 2, 3), strict=True):
        projection = context["projections"][name]
        expected = []
        for key, case in context["cases"].items():
            attempts = case["attempts"]
            if [row["stage"] for row in attempts] != list(CATALOGUE_STAGES):
                raise ValueError("Missing discovery attempts")
            completed = all(a["outcome"] in ("completed", "no_candidates") for a in attempts[:depth])
            if completed != (name in case["proposals"]):
                raise ValueError("Missing or unearned candidate view")
            if completed:
                expected.append(key)
        if (projection["available"] != expected or list(projection["strict"]["cases"]) != keys
                or list(projection["per_message_precision"]) != keys
                or any(projection["precision"][field] != projection["strict"][field]
                       or projection["strict"][field]["expected"] != raw["strict"][field]["expected"]
                       for field in ("entities", "relationships"))):
            raise ValueError("Inconsistent discovery scores")
        views[name] = {**projection, "available": [key for key in expected if key in raw["available"]]}
    return views


def _binding_summary(cases: dict[str, dict]) -> dict:
    issues: Counter[str] = Counter()
    proposed = rejected = used = 0
    traces = {}
    for key, case in cases.items():
        trace = case["binding_trace"]
        traces[key] = trace
        rows = trace["rows"] if trace is not None else None
        if (rows is not None) != ("combined" in case["proposals"]):
            raise ValueError("Missing or unearned binding receipts")
        if rows is None or trace is None:
            continue
        reasons = [r["reasons"][0] for r in rows if r["reasons"]]
        indices = [r["review_index"] for r in rows if not r["reasons"]]
        if (reasons != list(case["rejections"]["links"])
                or indices != list(range(1, case["new_links"] + 1))
                or any(r["ordinal"] != i or (r["reasons"] and r["review_index"] is not None)
                       for i, r in enumerate(rows, 1))):
            raise ValueError("Inconsistent binding receipts")
        proposed += len(rows)
        rejected += len(reasons)
        issues.update(reason for row in rows for reason in row["reasons"])
        used += sum(bool(set(trace["read_only"]).intersection((r["subject"], r["object"], r["attribution"])))
                    for r in rows if not r["reasons"])
    return {"proposed": proposed, "rejected": rejected, "bound": proposed - rejected,
            "all_rejection_reasons": dict(issues), "bound_using_read_only": used, "cases": traces}


def compare_relationships(report: dict, controls: dict) -> dict:
    result = compare_profiles(("catalogue",), (report,))
    if result["reasons"] or report["prior"] != "incremental_in_memory":
        raise ValueError("Incompatible discovery receipts " + ", ".join(result["reasons"]))
    shared = report["discovery"]["shared"]
    if ((controls["model"], controls["code"], controls["registration"]) !=
            (shared["model"], shared["code"], shared["arms"]["verify"][0])
            or set(controls["cases"]) != {"en", "es"}):
        raise ValueError("Incompatible verifier controls")
    context = report["context"]
    cases = list(context["cases"].values())
    attempts = [item for case in cases for item in case["attempts"]]
    review_cost = attempt_cost(attempts)
    if (any(attempt_cost([item for item in attempts if item["stage"] == stage]) != context["cost"][stage]
            for stage in CATALOGUE_STAGES)
            or report["counts"]["review_dispatches"] != review_cost["dispatches"]
            or attempt_cost([case["attempt"] for case in controls["cases"].values()]) != controls["cost"]):
        raise ValueError("Inconsistent secondary call counts")
    views = _views(report)
    arm = result["arms"]["catalogue"]
    arm["review_cost"] = context["cost"]
    arm["binding"] = _binding_summary(context["cases"])
    arm["all_calls"] = _total([arm["cost"], review_cost])
    arm["review_outcomes"] = dict(Counter(a["stage"] + "/" + a["outcome"] for a in attempts))
    arm["review_reasons"] = dict(Counter(a["stage"] + "/" + a["reason"] for a in attempts if a["reason"]))
    arm["binding_rejections"] = dict(Counter(
        stage + "/" + reason for case in cases for stage, reasons in case["rejections"].items() for reason in reasons
    ))
    arm["verification"] = dict(Counter(row["verdict"] for case in cases for row in case["decisions"]))
    arm["added_links"] = sum(case["new_links"] for case in cases)
    arm["unreviewed_links"] = arm["added_links"] - sum(arm["verification"].values())
    arm["origins"] = dict(Counter(row["result"]["source_diagnostics"]["origin"] or "unknown"
                                 for row in report["cases"]))
    for field in ("elapsed_p50_ms", "elapsed_p95_ms"):
        arm["total_" + field] = context[field]
    for name, view in views.items():
        arm[name + "_metrics"] = view["precision"]
        arm[name + "_available"] = len(view["available"])
    result["projections"] = {
        f"{before}_to_{after}": _pair(views[before], views[after])
        for before, after in zip(("raw", "typed", "expanded", "combined"), CATALOGUE_VIEWS, strict=True)
    }
    result["projections"]["raw_to_screened"] = _pair(views["raw"], views["screened"])
    result["all_calls"] = _total([arm["all_calls"], controls["cost"]])
    result["controls"] = controls
    result["controls_passed"] = all(
        case["attempt"]["outcome"] == "completed" and case["positive"] == "supported"
        and case["negative"] in ("unsupported", "contradicted") for case in controls["cases"].values()
    )
    graph = context["replay"]
    arm["graph"] = {key: graph[key] for key in ("comparison", "construction", "reconstruction")}
    arm["provisional"] = _traceability(graph["reconstruction"], context["provisional"]["opening"])
    arm["provisional"]["earlier_literal_hits"] = sum(c["provisional"]["prior_candidates"] for c in cases)
    arm["read_hits"] = sum(c["graph"]["read_hits"] for c in cases)
    result["independent_checks_passed"] = (
        report["score"]["passed"] and graph["construction"]["status"] == "passed"
        and graph["reconstruction"]["passed"]
    )
    result["status"] = "measured" if (
        result["independent_checks_passed"] and result["controls_passed"] and arm["added_links"] > 0
        and all(pair["status"] == "measured" for pair in result["projections"].values())
    ) else "inconclusive"
    result["decision"] = "keep_control"
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    result = compare_relationships(
        json.loads((directory / "catalogue.json").read_bytes()),
        json.loads((directory / "controls.json").read_bytes()),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

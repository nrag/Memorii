"""Measure coverage and screening on the same frozen primary results."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .context_comparison import _pair, _raw, _total, _traceability
from .context_run import (
    CATALOGUE_STAGES,
    CATALOGUE_VIEWS,
    EXPERIMENT_ARMS,
    GUIDANCE_ARMS,
    attempt_cost,
)
from .experiment_comparison import measure_experiment
from .guidance_comparison import (
    check_links,
    endpoint_diagnostics,
    measure_variant,
    validate_precision,
    validate_primary_cost,
    validate_projection,
)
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
        views[name] = validate_projection(projection, keys, expected, raw)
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
    profile = report["discovery"]["profile"]
    if profile not in ("catalogue", "guidance", "experiments"):
        raise ValueError("Expected a relationship discovery experiment")
    result = compare_profiles((profile,), (report,))
    if result["reasons"] or report["prior"] != "incremental_in_memory":
        raise ValueError("Incompatible discovery receipts " + ", ".join(result["reasons"]))
    shared = report["discovery"]["shared"]
    if ((controls["model"], controls["code"], controls["registration"]) !=
            (shared["model"], shared["code"], shared["arms"]["verify"][0])
            or set(controls["cases"]) != {"en", "es"}):
        raise ValueError("Incompatible verifier controls")
    context = report["context"]
    variants = context.get("variants", {})
    expected_arms = {"catalogue": {}, "guidance": GUIDANCE_ARMS, "experiments": EXPERIMENT_ARMS}
    if set(variants) != set(expected_arms[profile]):
        raise ValueError("Missing or unexpected guidance arms or experiments")
    cases = list(context["cases"].values())
    attempts = [item for case in cases for item in case["attempts"]]
    review_cost = attempt_cost(attempts)
    extra = [attempt for v in variants.values() for c in v["cases"].values() for attempt in c["attempts"]]
    if (any(attempt_cost([item for item in attempts if item["stage"] == stage]) != context["cost"][stage]
            for stage in CATALOGUE_STAGES)
            or report["counts"]["review_dispatches"] != review_cost["dispatches"] + attempt_cost(extra)["dispatches"]
            or attempt_cost([case["attempt"] for case in controls["cases"].values()]) != controls["cost"]):
        raise ValueError("Inconsistent secondary call counts")
    views = _views(report)
    validate_precision(views["raw"])
    validate_primary_cost(report)
    arm = result["arms"].pop(profile)
    result["arms"]["catalogue"] = arm
    for case in cases:
        check_links(case, case["proposals"].get("expanded"))
    arm["review_cost"] = context["cost"]
    arm["binding"] = _binding_summary(context["cases"])
    arm["all_calls"] = _total([arm["cost"], review_cost])
    arm["dispatch_bounds"] = {
        key: bound + review_cost["dispatches"] for key, bound in report["counts"]["primary_attempt_bounds"].items()
    }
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
        (result if variants else arm)["total_" + field] = context[field]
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
    if variants:
        checks = result["controls_passed"] and result["independent_checks_passed"]
        arm["endpoints"] = endpoint_diagnostics(context["cases"], views["raw"]["strict"])
        for name, variant in variants.items():
            if profile == "experiments":
                measured = measure_experiment(name, variant, report, views, checks)
            else:
                measured = measure_variant(name, variant, context["cases"], views, checks)
            if name in ("retained", "guided", "propositions"):
                measured["binding"] = _binding_summary(variant["cases"])
            result["arms"][name] = measured
            if any(pair["status"] != "measured" for pair in measured["comparisons"].values()):
                result["status"] = "inconclusive"
        result["all_calls"] = _total([result["all_calls"], attempt_cost(extra)])
        result["dispatch_bounds"] = {
            key: bound + controls["cost"]["dispatches"]
            for key, bound in report["counts"]["live_provider_attempt_bounds"].items()
        }
        result["run_id"] = report["discovery"]["run_id"]
        result["selection_sha256"] = report["discovery"]["selection_sha256"]
        result["shared_sha256"] = report["discovery"]["shared_sha256"]
    result["decision"] = "keep_control"
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    reports = [directory / f"{p}.json" for p in ("catalogue", "guidance", "experiments") if (directory / f"{p}.json").is_file()]
    if len(reports) != 1:
        parser.error("Expected one extraction report in the comparison directory")
    report = json.loads(reports[0].read_bytes())
    if report["discovery"]["profile"] != reports[0].stem:
        parser.error("Extraction report does not match the selected profile")
    result = compare_relationships(
        report,
        json.loads((directory / "controls.json").read_bytes()),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

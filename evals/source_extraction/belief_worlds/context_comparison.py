"""Pair direct-class results without re-extracting any messages."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .context_run import VIEWS, attempt_cost
from .statement_comparison import _changes, compare_profiles

PROFILES = ("observe", "expanded", "phrases", "incremental")


def _total(costs: list[dict]) -> dict:
    return {field: sum(row[field] for row in costs) if all(type(row[field]) is int for row in costs) else None
            for field in ("dispatches", "input_tokens", "output_tokens")}


def _paired_metrics(view: dict, keys: list[str]) -> dict:
    counts = Counter()
    for key in keys:
        counts.update(view["per_message_precision"][key])
    result: dict[str, object] = {"messages": len(keys)}
    for kind in ("typed", "directed"):
        matched, predicted = counts[kind + "_matches"], counts[kind + "_predictions"]
        result[kind + "_matches"] = matched
        result[kind + "_predictions"] = predicted
        result[kind + "_precision"] = matched / predicted if predicted else None
        result[kind + "_extras"] = predicted - matched
    for name, hits in (("entities", {"matched"}), ("relationships", {"matched", "citation_differs"})):
        rows = [row for key in keys for row in view["strict"]["cases"][key][name]]
        result[name] = {"expected": len(rows), "matched": sum(row["verdict"] in hits for row in rows)}
    return result


def _raw(report: dict) -> dict:
    discovery = report["discovery"]
    summary = discovery["summary"]
    keys = [key for key, case in summary["cases"].items() if case["complete"] and case["origin"] == "luna"]
    return {"available": keys, "strict": summary["strict"], "precision": summary["precision"],
            "per_message_precision": discovery["per_message_precision"]}


def _pair(left: dict, right: dict) -> dict:
    keys = [key for key in left["available"] if key in right["available"]]
    paired = {name: _paired_metrics(view, keys) for name, view in (("left", left), ("right", right))}
    changes = {}
    for key in keys:
        changes[key] = _changes(left["strict"]["cases"][key], right["strict"]["cases"][key])
    reasons = []
    if len(keys) != len(left["strict"]["cases"]):
        reasons.append("partial_review_or_mixed_origin")
    for metric in ("typed_precision", "directed_precision"):
        a, b = paired["left"][metric], paired["right"][metric]
        if a is None or b is None:
            reasons.append("unknown_" + metric)
        elif b < a:
            reasons.append("regressed_" + metric)
    delta = {
        name: {direction: sum(len(row[name][direction]) for row in changes.values())
               for direction in ("added", "lost")}
        for name in ("mentions", "entities", "relationships", "citations", "qualified_citations")
    }
    regressions = [name for name, counts in delta.items() if counts["lost"] > counts["added"]]
    return {
        "completed_luna": keys, "delta": delta, "per_message": changes,
        "paired_metrics": paired,
        "unavailable": {side: [key for key in view["strict"]["cases"] if key not in view["available"]]
                        for side, view in (("left", left), ("right", right))},
        "status": "inconclusive" if reasons else "measured",
        "screen_failures": reasons + ["regressed_" + name for name in regressions],
    }


def _traceability(reconstruction: dict, opening: dict) -> dict:
    """An indexed source component need not establish identity or prove a graph row."""
    ids = set(opening["evidence_ids"])
    if (ids != {item["occurrence_id"] for item in opening["source_evidence"]}
            or len(ids) != len(opening["source_evidence"])):
        raise ValueError("Inconsistent provisional evidence index")
    rows = []
    for row in reconstruction["rows"]:
        if not row["safe_withhold"]:
            continue
        components = row["components"]
        missing = []
        for name in components:
            evidence = reconstruction["evidence"].get(name)
            if not evidence or evidence["status"] != "matched" or evidence["occurrence_id"] not in ids:
                missing.append(name)
        rows.append({
            "section": row["section"], "key": row["key"], "components": components,
            "missing": missing, "indexed": bool(components) and not missing,
        })
    return {"withheld": len(rows), "all_components_indexed": sum(row["indexed"] for row in rows), "rows": rows}


def _views(report: dict) -> dict:
    summary = report["discovery"]["summary"]
    context = report["context"]
    keys = list(summary["cases"])
    if list(context["cases"]) != keys or set(context["projections"]) != set(VIEWS):
        raise ValueError("Context cohort mismatch")
    available = [key for key, case in summary["cases"].items() if case["complete"] and case["origin"] == "luna"]
    views = {"raw": _raw(report)}
    for view in VIEWS:
        row = context["projections"][view]
        expected = []
        for key, case in context["cases"].items():
            attempts = case["attempts"]
            if [a["stage"] for a in attempts] != ["normalize", "verify"]:
                raise ValueError("Missing review attempts")
            required = attempts if view == "supported" else attempts[:1]
            if all(a["outcome"] in ("completed", "no_candidates") for a in required):
                expected.append(key)
        if (expected != row["available"] or list(row["strict"]["cases"]) != keys
                or any(row["precision"][field] != row["strict"][field]
                       or row["strict"][field]["expected"] != summary["strict"][field]["expected"]
                       for field in ("entities", "relationships"))):
            raise ValueError("Invalid projection evidence")
        views[view] = {**row, "available": [key for key in expected if key in available]}
    return views


def compare_context(reports: tuple[dict, ...], controls: dict) -> dict:
    result = compare_profiles(PROFILES, reports)
    if result["reasons"]:
        raise ValueError("Incompatible receipts " + ", ".join(result["reasons"]))
    pins = reports[0]["discovery"]["shared"]
    if ((controls["model"], controls["code"], controls["registration"]) !=
            (pins["model"], pins["code"], pins["arms"]["verify"][0])
            or set(controls["cases"]) != {"en", "es"}):
        raise ValueError("Incompatible verifier controls")
    controls_ok = all(
        row["positive"] == "supported" and row["negative"] in ("unsupported", "contradicted")
        and row["attempt"]["outcome"] == "completed"
        for row in controls["cases"].values()
    )
    result["controls"] = controls
    result["controls_passed"] = controls_ok
    result["decision"] = "keep_control"
    result["projections"] = {}
    views = {}
    costs = [controls["cost"]]
    for profile, report in zip(PROFILES, reports, strict=True):
        arm = result["arms"][profile]
        arm_costs = [arm["cost"]]
        arm["rejections"] = dict(Counter(a["rejection_reason"] for t in report["discovery"]["traces"].values()
                                         for a in t["attempts"] if a.get("rejection_reason")))
        if profile in ("phrases", "incremental"):
            context = report["context"]
            views[profile] = _views(report)
            for key, view in views[profile].items():
                arm[key + "_metrics"] = view["precision"]
                arm[key + "_available"] = len(view["available"])
            for key in ("elapsed_p50_ms", "elapsed_p95_ms"):
                arm["total_" + key] = context[key]
            arm["review_cost"] = context["cost"]
            attempts = [a for case in context["cases"].values() for a in case["attempts"]]
            arm["review_outcomes"] = dict(Counter(a["stage"] + "/" + a["outcome"] for a in attempts))
            arm_costs.append(attempt_cost(attempts))
            for before, after in zip(("raw", "typed", "normalized"), VIEWS, strict=True):
                result["projections"][f"{profile}_{before}_to_{after}"] = _pair(
                    views[profile][before], views[profile][after],
                )
            if profile == "incremental":
                graph = context["replay"]
                arm["graph"] = {k: graph[k] for k in ("comparison", "construction", "reconstruction")}
                arm["provisional"] = _traceability(graph["reconstruction"], context["provisional"]["opening"])
                arm["provisional"]["earlier_literal_hits"] = sum(
                    case["provisional"]["prior_candidates"] for case in context["cases"].values()
                )
                arm["read_hits"] = sum(case["graph"]["read_hits"] for case in context["cases"].values())
                arm["messages_with_hints"] = sum(case["hint_count"] > 0 for case in context["cases"].values())
        arm["all_calls"] = _total(arm_costs)
        costs.extend(arm_costs)
    for i, name in enumerate(("observe_to_expanded", "expanded_to_phrases", "phrases_to_incremental")):
        result["comparisons"][name]["paired"] = _pair(_raw(reports[i]), _raw(reports[i + 1]))
    for stage in ("raw", *VIEWS):
        result["projections"]["feedback_" + stage] = _pair(views["phrases"][stage], views["incremental"][stage])
    result["all_calls"] = _total(costs)
    result["independent_checks_passed"] = (
        all(row["score"]["passed"] for row in reports)
        and reports[-1]["context"]["replay"]["reconstruction"]["passed"]
    )
    result["status"] = "measured" if (
        all(c["status"] == "conclusive" for c in result["comparisons"].values())
        and all(c["status"] == "measured" for c in result["projections"].values())
        and not controls["missing"]
    ) else "inconclusive"
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    reports = tuple(json.loads((directory / f"{name}.json").read_bytes()) for name in PROFILES)
    result = compare_context(reports, json.loads((directory / "controls.json").read_bytes()))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

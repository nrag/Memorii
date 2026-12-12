"""Compare frozen direct statement extraction receipts without provider calls."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from itertools import pairwise
from pathlib import Path

from belief_worlds.discovery import _qualified_inventory
from belief_worlds.discovery_session import (
    _digest,
    implementation_digest,
    prompt_identities,
)
from memorii.tools.identity_hygiene import scan_vineyard_report_identity

_PROFILES = ("observe", "expanded", "suggested", "events")
_COHORT_SIZE = 27
_HEX = re.compile(r"[0-9a-f]{64}\Z")


def _hex(value: object) -> bool:
    return isinstance(value, str) and _HEX.fullmatch(value) is not None


def _changes(left: dict, right: dict) -> dict:
    changes = {}
    for name, field, hits in (
        ("mentions", "entities", {"matched", "wrong_or_missing_type"}),
        ("entities", "entities", {"matched"}),
        ("relationships", "relationships", {"matched", "citation_differs"}),
        ("citations", "relationships", {"matched"}),
    ):
        before, after = left[field], right[field]
        if len(before) != len(after):
            raise ValueError("Different strict score denominators")
        a = {i for i, row in enumerate(before) if row["verdict"] in hits}
        b = {i for i, row in enumerate(after) if row["verdict"] in hits}
        changes[name] = {"added": sorted(b - a), "lost": sorted(a - b)}
    a = {
        i
        for i, row in enumerate(left["relationships"])
        if row.get("exact_citation_qualified")
    }
    b = {
        i
        for i, row in enumerate(right["relationships"])
        if row.get("exact_citation_qualified")
    }
    changes["qualified_citations"] = {"added": sorted(b - a), "lost": sorted(a - b)}
    return changes


def _directional(left: dict, right: dict) -> dict | None:
    metrics = [case["stages"]["bound"].get("metrics") for case in (left, right)]
    if any(
        not isinstance(item, dict) or not isinstance(item.get("edges"), list)
        for item in metrics
    ):
        return None
    edges = [item["edges"] for item in metrics]
    if len(edges[0]) != len(edges[1]):
        raise ValueError("Different directional denominators")
    result = {"expected": len(edges[0])}
    for field in ("both_mentions", "covering", "semantic", "reverse_only"):
        before = {i for i, row in enumerate(edges[0]) if row[field] is True}
        after = {i for i, row in enumerate(edges[1]) if row[field] is True}
        result[field] = {
            "added": sorted(after - before),
            "lost": sorted(before - after),
        }
    return result


def _proof_screen(
    left: dict, right: dict, keys: list[str], receipts: list[dict]
) -> list[str]:
    failures = []
    scores = [item["score"] for item in (left, right)]
    if any(
        not s.get("passed")
        or s.get("unexpected_business_statements") != []
        or type(s.get("expected")) is not int
        or s["expected"] <= 0
        or len(s["checks"]) != s["expected"]
        or not all(c["matched"] for c in s["checks"].values())
        for s in scores
    ):
        failures.append("independent_proof_checks")
    if scores[0]["checks"] != scores[1]["checks"]:
        failures.append("independent_proof_check_identity")
    for key in keys:
        inventories = [
            _qualified_inventory(
                receipts[i][key], report["discovery"]["selection_sha256"]
            )
            for i, report in enumerate((left, right))
        ]
        if None in inventories:
            failures.append("proof_custody:" + key)
        elif inventories[0] != inventories[1]:
            failures.append("qualified_or_authority_changes:" + key)
    return failures


def _screen(left: dict, right: dict, keys: list[str]) -> list[str]:
    failures = []
    summaries = [report["discovery"]["summary"] for report in (left, right)]
    metrics = [summary["precision"] for summary in summaries]
    for section, names in (
        ("entities", ("exact_span", "exact_span_and_type")),
        (
            "relationships",
            (
                "exact_direction_and_semantics",
                "exact_citation",
                "exact_citation_and_qualified",
            ),
        ),
    ):
        for name in names:
            if metrics[1][section][name] < metrics[0][section][name]:
                failures.append("regression:" + name)
    for name in ("typed_precision", "directed_precision"):
        if (
            metrics[0][name] is None
            or metrics[1][name] is None
            or metrics[1][name] < metrics[0][name]
        ):
            failures.append("unavailable_or_regressed:" + name)
    totals = []
    for summary in summaries:
        bound = [summary["cases"][key]["stages"]["bound"]["metrics"] for key in keys]
        totals.append(
            (
                sum(m["pair_matches"] for m in bound),
                sum(m["pair_predictions"] for m in bound),
                sum(m["covering_pairs"] for m in bound),
            )
        )
    if (
        not totals[0][1]
        or not totals[1][1]
        or totals[1][0] / totals[1][1] < totals[0][0] / totals[0][1]
    ):
        failures.append("unavailable_or_regressed:pair_precision")
    if (
        totals[1][2] <= totals[0][2]
        or metrics[1]["relationships"]["exact_direction_and_semantics"]
        <= metrics[0]["relationships"]["exact_direction_and_semantics"]
    ):
        failures.append("required_improvement")
    return failures


def compare_statements(
    observe: dict, expanded: dict, suggested: dict, events: dict
) -> dict:
    """Screen four arm-bound receipts; no decision promotes an experiment."""
    return compare_profiles(_PROFILES, (observe, expanded, suggested, events))


def compare_profiles(profiles: tuple[str, ...], reports: tuple[dict, ...]) -> dict:
    """Check the registered primary protocols and their shared evidence."""
    from memorii.core.semantic_ingestion.belief_entity_discovery import (
        statement_budget,
        statement_ref,
        statement_selection,
    )

    observe = reports[0]
    reasons = []
    arms = {}
    try:
        identities = prompt_identities()
        pins = observe["discovery"]["shared"]
        shared = _digest(pins)
        base = pins["base_selection"]
        if (
            not _hex(base)
            or not _hex(pins["ordered_sources"])
            or not _hex(pins["code"])
        ):
            reasons.append("shared_metadata")
        if pins["code"] != implementation_digest():
            reasons.append("code")
        if (
            _digest(pins["arms"]) != _digest(identities)
            or pins["thresholds"] != "strict_discovery:v1"
        ):
            reasons.append("unrecognized_inputs")
        run_ids = []
        cohorts = []
        receipts = []
        for profile, report in zip(profiles, reports, strict=True):
            discovery = report["discovery"]
            identity = report["identity"]
            summary = discovery["summary"]
            traces = discovery["traces"]
            incomplete = Counter(
                attempt["incomplete_reason"]
                for trace in traces.values()
                for attempt in trace["attempts"]
                if attempt.get("incomplete_reason") is not None
            )
            arms[profile] = {
                "incomplete_reasons": dict(incomplete),
                "native_hint_calls": sum(
                    trace["native_hint_calls"] for trace in traces.values()
                ),
                "suggestions": sum(
                    trace["suggestion_count"] for trace in traces.values()
                ),
                "dispatch_bounds": report["counts"]["live_provider_attempt_bounds"],
                "score": report["score"],
                "reviewed_score": report["reviewed_score"],
                **{
                    field: summary.get(field)
                    for field in (
                        "complete",
                        "precision",
                        "stages",
                        "first_losses",
                        "cost",
                    )
                },
            }
            if scan_vineyard_report_identity(report):
                reasons.append("receipt_identity")
            if discovery["profile"] != profile:
                reasons.append("profile")
            if (
                report.get("backend") != "live"
                or report.get("mode") != "extraction_only"
                or report.get("world") != "vineyard"
                or report.get("language") != "en"
            ):
                reasons.append("report_mode")
            if discovery["shared"] != pins or discovery["shared_sha256"] != shared:
                reasons.append("shared_metadata")
            common = {
                k: v
                for k, v in identity.items()
                if k not in ("luna_prompt_registration_sha256", "luna_examples_sha256")
            }
            reg, examples = identities[profile]
            if (
                common != pins["inputs"]
                or report["model"] != pins["model"]
                or (
                    identity.get("luna_prompt_registration_sha256"),
                    identity.get("luna_examples_sha256"),
                )
                != (reg, examples)
            ):
                reasons.append("report_identity")
            tokens, timeout = statement_budget(profile)
            if discovery.get("budget") != {
                "max_output_tokens": tokens,
                "timeout_seconds": timeout,
            }:
                reasons.append("budget")
            selection = (
                base
                if profile == "observe"
                else statement_selection(base, profile, reg, examples)
            )
            if discovery["selection_sha256"] != selection or not _hex(selection):
                reasons.append("selection_sha256")
            if discovery.get("codec") != statement_ref(profile):
                reasons.append("codec")
            run_ids.append(discovery["run_id"])
            keys = list(summary["cases"])
            cohort = list(discovery["traces"])
            rows = report["cases"]
            receipt = {row["delivery"]: row["result"] for row in rows}
            if (
                len(keys) != _COHORT_SIZE
                or keys != cohort
                or keys != list(receipt)
                or len(rows) != len(receipt)
                or list(report["reviewed_score"]["cases"]) != keys
            ):
                reasons.append("cohort")
            if summary["strict"] != report["reviewed_score"] or not report["score"]:
                reasons.append("missing_or_inconsistent_strict_scores")
            cohorts.append(keys)
            receipts.append(receipt)
        if any(not isinstance(r, str) or not r for r in run_ids) or len(
            set(run_ids)
        ) != len(profiles):
            reasons.append("run_id")
        if any(keys != cohorts[0] for keys in cohorts[1:]):
            reasons.append("cohort")
        if not reasons:
            for key in cohorts[0]:
                sources = [receipt[key].get("source") for receipt in receipts]
                if sources[0] is None or any(
                    source != sources[0] for source in sources[1:]
                ):
                    reasons.append("source_identity")
                    continue
                for report in reports:
                    trace = report["discovery"]["traces"][key]
                    if (
                        trace.get("reason") == "observation_missing"
                        and trace["complete"] is False
                    ):
                        continue
                    if (
                        not _hex(sources[0].get("digest"))
                        or trace["source_sha256"] != sources[0]["digest"]
                    ):
                        reasons.append("source_identity")
                    case = report["discovery"]["summary"]["cases"][key]
                    if (
                        trace["origin"] != case["origin"]
                        or trace["complete"] != case["complete"]
                    ):
                        reasons.append("trace_mismatch")
    except (KeyError, TypeError, ValueError, IndexError):
        reasons.append("missing_or_invalid_evidence")

    comparisons = {}
    if not reasons:
        for i, (before, after) in enumerate(pairwise(profiles)):
            left, right = reports[i : i + 2]
            summaries = [r["discovery"]["summary"] for r in (left, right)]
            cases = [s["cases"] for s in summaries]
            complete = all(s.get("complete") is True for s in summaries) and all(
                cases[j][key].get("complete") is True
                for j in (0, 1)
                for key in cohorts[0]
            )
            luna = all(
                cases[j][key].get("origin") == "luna"
                for j in (0, 1)
                for key in cohorts[0]
            )
            paired = [
                key
                for key in cohorts[0]
                if all(
                    cases[j][key].get("complete") is True
                    and cases[j][key].get("origin") == "luna"
                    for j in (0, 1)
                )
            ]
            result = {
                "status": "conclusive" if complete and luna else "inconclusive",
                "completed_luna": paired,
                "denominators": {
                    "messages": len(paired),
                    "entities": 0,
                    "relationships": 0,
                },
                "per_message": {},
                "screen_failures": [],
                "decision": "keep_control",
            }
            try:
                for key in paired:
                    lcase, rcase = (
                        r["reviewed_score"]["cases"][key] for r in (left, right)
                    )
                    changes = _changes(lcase, rcase)
                    result["denominators"]["entities"] += len(lcase["entities"])
                    result["denominators"]["relationships"] += len(
                        lcase["relationships"]
                    )
                    result["per_message"][key] = {
                        "strict_changes": changes,
                        "directional_changes": _directional(
                            cases[0][key], cases[1][key]
                        ),
                        "stages": [cases[j][key]["stages"] for j in (0, 1)],
                        "first_losses": [cases[j][key]["first_losses"] for j in (0, 1)],
                    }
                # Verify proof custody even when the full comparison is inconclusive.
                failures = _proof_screen(left, right, cohorts[0], receipts[i : i + 2])
                if complete and luna:
                    failures.extend(_screen(left, right, cohorts[0]))
                result["screen_failures"] = list(dict.fromkeys(failures))
                if complete and luna and not failures:
                    result["decision"] = "further_testing"
            except (KeyError, TypeError, ValueError, IndexError):
                result["status"] = "inconclusive"
                result["screen_failures"] = ["missing_or_invalid_evidence"]
            comparisons[f"{before}_to_{after}"] = result
    return {
        "decision": "further_testing"
        if comparisons
        and all(c["decision"] == "further_testing" for c in comparisons.values())
        else "keep_control",
        "reasons": list(dict.fromkeys(reasons)),
        "arms": arms,
        "comparisons": comparisons,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    reports = [
        json.loads((args.directory / f"{profile}.json").read_text(encoding="utf-8"))
        for profile in _PROFILES
    ]
    result = compare_statements(*reports)
    if result["reasons"]:
        raise SystemExit(
            "Incompatible statement receipts " + ", ".join(result["reasons"])
        )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

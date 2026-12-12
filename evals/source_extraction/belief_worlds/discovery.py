"""Detached diagnostics for frozen direct-source discovery receipts."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

from belief_worlds.discovery_session import _digest, prompt_identities
from belief_worlds.meaning_trial import _maximum_matching, _measure
from belief_worlds.reviewed_extraction_scoring import score_reviewed_extraction

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult, SourceMessage
from memorii.core.semantic_ingestion.belief_entity_discovery import selection_digest

_STAGES = ("received", "selected", "converted", "bound", "verified", "proof", "returned")
_PRODUCER = ("received", "selected", "converted", "bound", "verified", "returned")


def _span(value: object) -> tuple[int, int] | None:
    if (
        isinstance(value, (list, tuple))
        and len(value) == 2
        and all(type(item) is int for item in value)
        and 0 <= value[0] < value[1]
    ):
        return value[0], value[1]
    return None


def _expected(label: dict) -> tuple[list[tuple[int, int]], list[dict]]:
    entities = label["expected"]["entities"]
    mentions = {item["id"]: (item["mention"]["start"], item["mention"]["end"]) for item in entities}
    edges = [
        {
            "subject": mentions[item["subject_id"]],
            "object": mentions[item["object_id"]],
            "label": item["predicate"],
            "polarity": item.get("polarity", "positive"),
            "modality": item.get("commitment", "asserted"),
            "attribution": mentions.get(item.get("attributed_to_id")),
            "span": (item["evidence"]["start"], item["evidence"]["end"]),
        }
        for item in label["expected"]["relationships"]
    ]
    return list(mentions.values()), edges


def _cover(row: dict, edge: dict, reverse: bool = False) -> bool:
    subject, target, span = _span(row.get("subject")), _span(row.get("object")), _span(row.get("span"))
    if reverse:
        subject, target = target, subject
    return (
        subject == edge["subject"]
        and target == edge["object"]
        and span is not None
        and span[0] <= min(subject[0], target[0])
        and span[1] >= max(subject[1], target[1])
    )


def _differences(row: dict, edge: dict) -> list[str]:
    differences = []
    if (row.get("label") or "").casefold() != edge["label"].casefold():
        differences.append("name")
    if row.get("polarity") != edge["polarity"] or row.get("modality") != edge["modality"]:
        differences.append("force")
    if _span(row.get("attribution")) != edge["attribution"]:
        differences.append("attribution")
    if _span(row.get("span")) != edge["span"]:
        differences.append("citation")
    return differences


def _stage(stage: dict, mentions: list[tuple[int, int]], edges: list[dict], text: str) -> dict:
    status = stage.get("status", "unavailable")
    rows = stage.get("rows", [])
    if status != "observed" or not isinstance(rows, list):
        return {"status": status, "reason": stage.get("reason"), "metrics": None}
    valid_mentions = {
        _span(row.get("span"))
        for row in rows
        if row.get("kind") == "mention"
        and _span(row.get("span")) is not None
        and _span(row.get("span"))[1] <= len(text)
    }
    relationships = [row for row in rows if row.get("kind") == "relationship"]
    # Distinct predictions, including covering assertion, are matched at most once.
    predictions = {}
    for row in relationships:
        key = (_span(row.get("subject")), _span(row.get("object")), _span(row.get("span")))
        if all(key):
            predictions.setdefault(key, {i for i, edge in enumerate(edges) if _cover(row, edge)})
    matched = _maximum_matching(predictions.values())
    ambiguous_mentions = any(row.get("kind") == "mention" and _span(row.get("span")) is None for row in rows)
    ambiguous_relations = any(
        row.get("kind") == "relationship"
        and any(_span(row.get(field)) is None for field in ("span", "subject", "object"))
        for row in rows
    )
    edge_rows = []
    for edge in edges:
        candidates = [row for row in relationships if _cover(row, edge)]
        differences = [_differences(row, edge) for row in candidates]
        edge_rows.append(
            {
                "both_mentions": edge["subject"] in valid_mentions and edge["object"] in valid_mentions,
                "covering": bool(candidates),
                "ambiguous": not candidates and (ambiguous_mentions or ambiguous_relations),
                "reverse_only": not candidates and any(_cover(row, edge, True) for row in relationships),
                "semantic": any(not set(diff) - {"citation"} for diff in differences),
                "differences": differences,
                "keys": [row.get("key") for row in candidates],
            }
        )
    return {
        "status": status,
        "reason": stage.get("reason"),
        "metrics": {
            "expected_mentions": len(mentions),
            "exact_mentions": sum(item in valid_mentions for item in mentions),
            "expected_pairs": len(edges),
            "both_mentions": sum(item["both_mentions"] for item in edge_rows),
            "covering_pairs": sum(item["covering"] for item in edge_rows),
            "reverse_only": sum(item["reverse_only"] for item in edge_rows),
            "semantic_pairs": sum(item["semantic"] for item in edge_rows),
            "pair_predictions": len(predictions),
            "pair_matches": matched,
            "pair_precision": matched / len(predictions) if predictions else None,
            "edges": edge_rows,
        },
    }


def _first_losses(stages: dict, edges: list[dict], origin: str | None) -> list[dict]:
    chain = [name for name in _PRODUCER if name != "selected" or origin == "stanza"]
    outcomes = []
    for index, _ in enumerate(edges):
        previous = None
        outcome = {"stage": None, "reason": "unavailable_lineage"}
        for name in chain:
            stage = stages[name]
            if stage["metrics"] is None:
                break
            row = stage["metrics"]["edges"][index]
            keys = row["keys"]
            if len(keys) > 1 or any(key is None for key in keys):
                break
            if previous is not None and keys:
                raw = next((item for item in stage["rows"] if item.get("key") == keys[0]), None)
                if raw is None or raw.get("parents") != [previous]:
                    break
            if not keys:
                if row["ambiguous"]:
                    break
                reason = "absent_participant" if not row["both_mentions"] else "no_directed_proposal"
                if name == "bound":
                    reason = "invalid_binding"
                elif previous is not None:
                    reason = {
                        "converted": "conversion_rejected",
                        "selected": "not_selected",
                        "verified": "qualification_removed",
                        "returned": "not_returned",
                    }[name]
                outcome = {"stage": name, "reason": reason}
                break
            previous = keys[0]
        else:
            if previous is not None:
                final = next((r for r in stages["returned"]["rows"] if r["key"] == previous), None)
                if final is not None:
                    differences = _differences(final, edges[index])
                    if differences:
                        reason = "name_only" if differences == ["name"] else "semantic_or_citation_difference"
                    else:
                        reason = "survived" if final.get("qualification") == "qualified" else "proof_gap"
                    outcome = {"stage": "returned", "reason": reason, "differences": differences}
        outcomes.append(outcome)
    return outcomes


def _percentile(values: list[float], quantile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(quantile * len(ordered)) - 1)]


def _native_opportunity(stages: dict, edges: list[dict], text: str) -> dict:
    names = ("received", "selected", "converted")
    rows = {name: [row for row in stages[name]["rows"] if row.get("origin") == "stanza"] for name in names}
    spans = {
        _span(row.get("span"))
        for group in rows.values()
        for row in group
        if row.get("kind") == "mention"
        and _span(row.get("span")) is not None
        and _span(row.get("span"))[1] <= len(text)
    }
    complete = len(spans) <= 128 and all(stages[name]["status"] == "observed" for name in names)
    result = {
        "complete": complete,
        "spans": len(spans),
        "ordered_pairs": None,
        "reachable_expected": None,
        "received_directed": None,
        "selected_directed": None,
        "removed_by_selection": None,
    }
    if not complete:
        return result
    received = {
        i
        for i, edge in enumerate(edges)
        if any(row.get("kind") == "relationship" and _cover(row, edge) for row in rows["received"])
    }
    selected = {
        i
        for i, edge in enumerate(edges)
        if any(row.get("kind") == "relationship" and _cover(row, edge) for row in rows["selected"])
    }
    result.update(
        ordered_pairs=len(spans) * (len(spans) - 1),
        reachable_expected=sum(edge["subject"] in spans and edge["object"] in spans for edge in edges),
        received_directed=len(received),
        selected_directed=len(selected),
        removed_by_selection=len(received - selected),
    )
    return result


def discovery_summary(
    review: dict, messages: dict[str, SourceMessage], results: dict[str, ExtractionResult], traces: dict[str, dict]
) -> dict:
    """Score detached observations without changing either strict scorer or result."""
    strict = score_reviewed_extraction(review, messages, results)
    precision = _measure(review, messages, results)
    if traces.keys() != messages.keys():
        raise ValueError("Discovery requires one trace for each reviewed source")
    cases = {}
    for label in review["messages"]:
        key = label["id"]
        trace = traces[key]
        mentions, edges = _expected(label)
        stages = {}
        terminal = trace.get("producer", trace.get("origin"))
        batch = trace.get("batch")

        def belongs(row, terminal=terminal, batch=batch):
            return row.get("origin") == terminal and (
                batch is None or row.get("key", "").startswith(f"{terminal}:{batch}:")
            )

        for name in _STAGES:
            raw = trace.get("stages", {}).get(name, {"status": "unavailable", "reason": "missing_stage"})
            rows = raw.get("rows", [])
            if name in {"received", "selected", "converted", "bound", "verified"}:
                rows = [row for row in rows if belongs(row)]
            elif name == "proof":
                rows = [row for row in rows if row.get("origin") == "proof"]
            stage = _stage({**raw, "rows": rows}, mentions, edges, messages[key].text)
            if stage["metrics"] is not None:
                expected = label["expected"]["entities"]
                typed = {
                    (_span(row["span"]), (row.get("label") or "").casefold())
                    for row in rows
                    if row["kind"] == "mention"
                }
                stage["metrics"]["typed_mentions"] = sum(
                    (span, entity["type"].casefold()) in typed for span, entity in zip(mentions, expected, strict=True)
                )
                stage["metrics"]["exact_citations"] = sum(
                    any(not diff for diff in pair["differences"]) for pair in stage["metrics"]["edges"]
                )
            stage["rows"] = rows
            stages[name] = stage
        opportunity = _native_opportunity(stages, edges, messages[key].text)
        # Follow only the selected batch. Independent proof may re-use either endpoint.
        final = stages["returned"]
        producer_rows = [row for row in final["rows"] if belongs(row)]
        producer_return = _stage({**final, "rows": producer_rows}, mentions, edges, messages[key].text)
        producer_return["rows"] = producer_rows
        losses = _first_losses({**stages, "returned": producer_return}, edges, terminal)
        for stage in stages.values():
            del stage["rows"]
        cases[key] = {
            "origin": trace.get("origin"),
            "complete": trace.get("complete") is True,
            "stages": stages,
            "first_losses": losses,
            "native_opportunity": opportunity,
        }
    attempts = [attempt for trace in traces.values() for attempt in trace.get("attempts", [])]
    dispatched = [item for item in attempts if item.get("dispatched") is True]
    elapsed = [
        trace["elapsed_ms"]
        for trace in traces.values()
        if isinstance(trace.get("elapsed_ms"), (int, float))
        and not isinstance(trace["elapsed_ms"], bool)
        and math.isfinite(trace["elapsed_ms"])
        and trace["elapsed_ms"] >= 0
    ]
    tokens = {
        kind: (
            sum(item[kind] for item in dispatched)
            if all(type(item.get(kind)) is int and item[kind] >= 0 for item in dispatched)
            else None
        )
        for kind in ("input_tokens", "output_tokens")
    }
    totals = {}
    for stage in _STAGES:
        measured = [c["stages"][stage]["metrics"] for c in cases.values() if c["stages"][stage]["metrics"] is not None]
        metrics = Counter()
        for result in measured:
            metrics.update({name: count for name, count in result.items() if type(count) is int})
        totals[stage] = {
            "observed_messages": len(measured),
            **metrics,
            "pair_precision": metrics["pair_matches"] / metrics["pair_predictions"]
            if metrics["pair_predictions"]
            else None,
        }
    return {
        "cases": cases,
        "strict": strict,
        "precision": precision,
        "stages": totals,
        "first_losses": dict(Counter(loss["reason"] for case in cases.values() for loss in case["first_losses"])),
        "complete": all(
            case["complete"]
            and all(
                stage["status"] == "observed"
                for name, stage in case["stages"].items()
                if name != "selected" or case["origin"] == "stanza"
            )
            for case in cases.values()
        ),
        "cost": {
            "attempts": len(attempts),
            "dispatches": len(dispatched),
            "native_calls": sum(trace.get("native_calls", 0) for trace in traces.values()),
            "native_proof_calls": sum(trace.get("native_proof_calls", 0) for trace in traces.values()),
            **tokens,
            "elapsed_count": len(elapsed),
            "elapsed_p50_ms": _percentile(elapsed, 0.5),
            "elapsed_p95_ms": _percentile(elapsed, 0.95),
        },
    }


def _qualified_inventory(result: dict, selection: str) -> list[str] | None:
    """Project local references to source coordinates before comparing authority."""
    if not isinstance(result.get("entities"), list) or not isinstance(result.get("relationships"), list):
        return None
    references = {}
    for entity in result["entities"]:
        reference, span = entity.get("reference"), entity.get("span")
        if reference is not None:
            key = json.dumps(reference, sort_keys=True)
            if key in references and references[key] != span:
                return None
            references[key] = span

    def normalize(value):
        if isinstance(value, list):
            return [normalize(item) for item in value]
        if isinstance(value, dict):
            if set(value) == {"kind", "entity_id"} and value.get("kind") in {"local", "canonical"}:
                key = json.dumps(value, sort_keys=True)
                if key not in references:
                    raise ValueError("unresolved reference")
                return {"source_span": references[key]} if value["kind"] == "local" else value
            return {key: normalize(item) for key, item in value.items() if key != "member_id"}
        return value

    try:

        def projection(row):
            # Proof is issued for this arm. Compare its content only after checking that binding.
            projected = normalize(row)
            for field in ("conversation_proof", "versioned_slot_proof"):
                proof = projected.get(field)
                if proof is not None and (
                    not isinstance(proof, dict) or proof.pop("selection_digest", None) != selection
                ):
                    raise ValueError("Proof does not belong to the selected arm")
            return projected

        return sorted(
            json.dumps(projection(row), sort_keys=True)
            for row in result["relationships"]
            if row.get("qualification") == "qualified"
        )
    except ValueError:
        return None


def compare_discovery(control: dict, indexed: dict) -> dict:
    """Screen matching frozen live receipts for further experiments; never promote."""
    reasons = []
    left, right = control.get("discovery", {}), indexed.get("discovery", {})
    if left.get("profile") != "observe" or right.get("profile") != "indexed":
        reasons.append("profile")
    digest_pattern = r"[0-9a-f]{64}"
    shared = left.get("shared_sha256")
    if not isinstance(shared, str) or not re.fullmatch(digest_pattern, shared) or shared != right.get("shared_sha256"):
        reasons.append("shared_sha256")
    original, selected = left.get("selection_sha256"), right.get("selection_sha256")
    identities = [report.get("identity", {}) for report in (control, indexed)]
    for identity in identities:
        for key in ("luna_prompt_registration_sha256", "luna_examples_sha256"):
            if not isinstance(identity.get(key), str) or not re.fullmatch(digest_pattern, identity[key]):
                reasons.append("prompt_identity")
    pins = left.get("shared")
    if not isinstance(pins, dict) or pins != right.get("shared") or _digest(pins) != shared:
        reasons.append("shared_metadata")
    else:
        arms = prompt_identities()
        if (
            _digest(pins.get("arms")) != _digest(arms)
            or pins.get("base_selection") != original
            or pins.get("thresholds") != "strict_discovery:v1"
        ):
            reasons.append("unrecognized_inputs")
        for report, arm, info in zip((control, indexed), ("observe", "indexed"), identities, strict=True):
            common = {
                k: v for k, v in info.items() if k not in ("luna_prompt_registration_sha256", "luna_examples_sha256")
            }
            if (
                common != pins.get("inputs")
                or report.get("model") != pins.get("model")
                or (info.get("luna_prompt_registration_sha256"), info.get("luna_examples_sha256")) != arms[arm]
            ):
                reasons.append("report_identity")
    registration = identities[1].get("luna_prompt_registration_sha256")
    if (
        not isinstance(original, str)
        or not re.fullmatch(digest_pattern, original)
        or not isinstance(selected, str)
        or not re.fullmatch(digest_pattern, selected)
        or not isinstance(registration, str)
        or not re.fullmatch(digest_pattern, registration)
    ):
        reasons.append("selection_sha256")
    else:
        expected = selection_digest(original, registration)

        if selected != expected or selected == original:
            reasons.append("selection_sha256")
    if identities[1].get("luna_examples_sha256") != sha256(b"[]").hexdigest():
        reasons.append("indexed_examples")
    if not left.get("run_id") or not right.get("run_id") or left.get("run_id") == right.get("run_id"):
        reasons.append("run_id")
    if control.get("backend") != "live" or indexed.get("backend") != "live":
        reasons.append("live_backend")
    summaries = (left.get("summary", {}), right.get("summary", {}))
    if any(not item.get("complete") for item in summaries):
        reasons.append("incomplete")
    cases = [item.get("cases", {}) for item in summaries]
    if not cases[0] or list(cases[0]) != list(cases[1]):
        reasons.append("cohort")
    if any(case.get("origin") != "luna" for group in cases for case in group.values()):
        reasons.append("mixed_or_nonlive_origin")
    for report, summary in zip((control, indexed), summaries, strict=True):
        if (
            not report.get("score")
            or not report.get("reviewed_score")
            or summary.get("strict") != report.get("reviewed_score")
        ):
            reasons.append("missing_or_inconsistent_strict_scores")
    deltas = {}
    failures = []
    if not reasons:
        try:
            receipts = [{item["delivery"]: item["result"] for item in report["cases"]} for report in (control, indexed)]
            if any(len(report["cases"]) != len(cases[0]) for report in (control, indexed)):
                raise ValueError("receipt cardinality")
            if any(list(receipt) != list(cases[0]) for receipt in receipts):
                raise ValueError("receipt cohort")
            checks = [report["score"] for report in (control, indexed)]
            if any(
                not item.get("passed")
                or item.get("unexpected_business_statements") != []
                or item["expected"] <= 0
                or len(item["checks"]) != item["expected"]
                or not all(check["matched"] for check in item["checks"].values())
                for item in checks
            ):
                failures.append("independent_proof_checks")
            if checks[0]["checks"] != checks[1]["checks"]:
                failures.append("independent_proof_check_identity")
            for key in cases[0]:
                if receipts[0][key].get("source") != receipts[1][key].get("source"):
                    reasons.append("source_identity")
                inventories = [
                    _qualified_inventory(receipts[0][key], original),
                    _qualified_inventory(receipts[1][key], selected),
                ]
                if None in inventories or inventories[0] != inventories[1]:
                    failures.append("qualified_or_authority_changes:" + key)
                lcase = control["reviewed_score"]["cases"][key]
                rcase = indexed["reviewed_score"]["cases"][key]
                changes = {}
                for kind, hits in (
                    ("mentions", {"matched", "wrong_or_missing_type"}),
                    ("entities", {"matched"}),
                    ("relationships", {"matched", "citation_differs"}),
                    ("citations", {"matched"}),
                ):
                    field = "entities" if kind in ("entities", "mentions") else "relationships"
                    if len(lcase[field]) != len(rcase[field]):
                        raise ValueError("review cohort")
                    before = {i for i, row in enumerate(lcase[field]) if row["verdict"] in hits}
                    after = {i for i, row in enumerate(rcase[field]) if row["verdict"] in hits}
                    changes[kind] = {"added": sorted(after - before), "lost": sorted(before - after)}
                qualified = [
                    {i for i, row in enumerate(case["relationships"]) if row.get("exact_citation_qualified")}
                    for case in (lcase, rcase)
                ]
                changes["qualified_citations"] = {
                    "added": sorted(qualified[1] - qualified[0]),
                    "lost": sorted(qualified[0] - qualified[1]),
                }
                deltas[key] = changes
            metrics = [item["precision"] for item in summaries]
            for section, names in (
                ("entities", ("exact_span", "exact_span_and_type")),
                ("relationships", ("exact_direction_and_semantics", "exact_citation", "exact_citation_and_qualified")),
            ):
                for name in names:
                    if metrics[1][section][name] < metrics[0][section][name]:
                        failures.append("regression:" + name)
            for name in ("typed_precision", "directed_precision"):
                if metrics[0][name] is None or metrics[1][name] is None or metrics[1][name] < metrics[0][name]:
                    failures.append("unavailable_or_regressed:" + name)
            for stage in ("bound",):
                stage_metrics = [[case["stages"][stage]["metrics"] for case in group.values()] for group in cases]
                totals = [
                    (sum(item["pair_matches"] for item in group), sum(item["pair_predictions"] for item in group))
                    for group in stage_metrics
                ]
                if not totals[0][1] or not totals[1][1] or totals[1][0] / totals[1][1] < totals[0][0] / totals[0][1]:
                    failures.append("unavailable_or_regressed:pair_precision")
            old_bound = sum(case["stages"]["bound"]["metrics"]["covering_pairs"] for case in cases[0].values())
            new_bound = sum(case["stages"]["bound"]["metrics"]["covering_pairs"] for case in cases[1].values())
            if (
                new_bound <= old_bound
                or metrics[1]["relationships"]["exact_direction_and_semantics"]
                <= metrics[0]["relationships"]["exact_direction_and_semantics"]
            ):
                failures.append("required_improvement")
        except (KeyError, TypeError, ValueError):
            reasons.append("missing_or_invalid_evidence")
    return {
        "comparable": not reasons,
        "reasons": list(dict.fromkeys(reasons)),
        "per_message": deltas,
        "arms": {
            profile: {field: summary.get(field) for field in ("precision", "stages", "first_losses", "cost")}
            for profile, summary in zip(("observe", "indexed"), summaries, strict=True)
        },
        "decision": "further_testing" if not reasons and not failures else "keep_control",
        "screen_failures": list(dict.fromkeys(failures)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("indexed", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            compare_discovery(json.loads(args.control.read_text()), json.loads(args.indexed.read_text())),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()

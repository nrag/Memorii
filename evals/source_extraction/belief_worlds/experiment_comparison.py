"""Validate detached direct experiments and isolate their contributions after extraction."""

from __future__ import annotations

import math
from collections import Counter

from memorii.core.semantic_ingestion.relationship_prompts import FrameReply

from .context_comparison import _pair
from .context_run import EXPERIMENT_ARMS, attempt_cost
from .guidance_comparison import check_links, validate_projection

_OK = {"completed", "no_candidates"}
_VOTES = {"supported", "unsupported", "contradicted", "insufficient"}


def _check_attempts(case: dict, stages: tuple[str, ...]) -> None:
    if tuple(a["stage"] for a in case["attempts"]) != stages:
        raise ValueError("Missing or reordered experiment attempts")
    for item in case["attempts"]:
        sent, outcome = item["dispatched"], item["outcome"]
        if (type(sent) is not bool or not math.isfinite(item["elapsed_seconds"]) or item["elapsed_seconds"] < 0
                or outcome not in _OK | {"reused_control", "malformed", "dependency_unavailable",
                                         "incomplete", "denied", "unavailable"}
                or (outcome in {"completed", "malformed", "incomplete"} and not sent)
                or (outcome in {"dependency_unavailable", "no_candidates", "reused_control"} and sent)
                or any(n is not None and (not sent or type(n) is not int or n < 0)
                       for n in (item["input_tokens"], item["output_tokens"]))):
            raise ValueError("Invalid experiment dispatch receipt")


def _typing(case: dict, base: dict) -> Counter:
    original = base["proposals"].get("screened")
    outcome = case["attempts"][0]["outcome"]
    changed = case["proposals"].get("typed")
    if ((original is None) != (outcome == "dependency_unavailable")
            or set(case["proposals"]) != ({"typed"} if outcome in _OK else set())
            or case["decisions"] or case["new_links"] or case["binding_trace"] or case["reused_control"]):
        raise ValueError("Unearned type review")
    counts: Counter = Counter()
    if changed is not None:
        if original is None or original["relationships"] != changed["relationships"]:
            raise ValueError("Type review rewrote relationships")
        for left, right in zip(original["entities"], changed["entities"], strict=True):
            if left != right:
                if outcome != "completed" or {**left, "proposed_type": right["proposed_type"]} != right:
                    raise ValueError("Type review changed more than a type")
                counts["type_edits"] += 1
    return counts


def _partition(case: dict, base: dict) -> str | None:
    original = base["proposals"]["expanded"]["relationships"]
    combined = base["proposals"]["combined"]["relationships"]
    added = combined[len(original):]
    cut = (len(added) + 1) // 2
    expected = set()
    completed = 0
    for batch, attempt in zip((added[:cut], added[cut:]), case["attempts"], strict=True):
        if attempt["outcome"] == "completed":
            completed += 1
            expected.update(link["member_id"] for link in batch)
        elif attempt["outcome"] in {"dependency_unavailable", "no_candidates", "reused_control"}:
            raise ValueError("Missing verifier partition")
    votes = {row["member_id"]: row["verdict"] for row in case["decisions"]}
    if (len(added) != case["new_links"] or len(votes) != len(case["decisions"])
            or set(votes) != expected or set(votes.values()) - _VOTES):
        raise ValueError("Partition votes do not identify the reviewed claims")
    view = (None, "partial", "screened")[completed]
    kept = original + [row for row in added if votes.get(row["member_id"]) == "supported"]
    if view and case["proposals"].get(view, {}).get("relationships") != kept:
        raise ValueError("Unreviewed or unsupported link in verifier recovery")
    return view


def _recovery(case: dict, base: dict, raw: dict, trace: dict) -> Counter:
    current, original = case["proposals"], base["proposals"]
    terminal = trace["attempts"][-1] if trace["attempts"] else {}
    diagnostics = raw["source_diagnostics"]
    adapter = (terminal.get("rejection_reason") == "adapter" and terminal["dispatched"]
               and terminal["outcome"] == "rejected" and not diagnostics["fallback_attempted"]
               and diagnostics["reason"] == "malformed_provider_response")
    expected = set()
    counts: Counter = Counter()
    accepted = (diagnostics["origin"] == "luna" and raw["outcome"] not in ("unavailable", "source_only")
                and terminal.get("outcome") == "accepted")
    if (accepted and "mentions" not in current) or ("mentions" in current and not (accepted or adapter)):
        raise ValueError("Missing or unearned mention recovery")
    if "mentions" in current:
        mentions = current["mentions"]
        n = len(raw["entities"])
        if (mentions["entities"][:n] != raw["entities"] or mentions["relationships"] != raw["relationships"]
                or (not adapter and (diagnostics["origin"] != "luna" or len(mentions["entities"]) != n))):
            raise ValueError("Recovery changed source proposals or added unauthorized mentions")
        if adapter:
            counts["adapter_projections"] += 1
            counts["recovered_mentions"] += len(mentions["entities"]) - n
        expected.add("mentions")
    counts["adapter_failures"] += int(adapter)
    verifier = base["attempts"][-1]
    split = (base["new_links"] >= 2 and "combined" in original and verifier["dispatched"]
             and verifier["outcome"] == "incomplete" and verifier["reason"] == "max_output_tokens")
    if case["reused_control"] != ("screened" in original):
        raise ValueError("Invalid recovery reuse")
    if split:
        counts["split_messages"] += 1
        view = _partition(case, base)
        if view:
            counts[view + "_recovered"] += 1
            expected.add(view)
        counts["unreviewed_links"] += case["new_links"] - len(case["decisions"])
    elif case["reused_control"]:
        if (current.get("screened") != original["screened"] or case["decisions"] != base["decisions"]
                or case["new_links"] != base["new_links"]
                or any(a["outcome"] != "reused_control" for a in case["attempts"])):
            raise ValueError("Recovery differs from the reused control")
        expected.add("screened")
    elif case["new_links"] or case["decisions"] or any(
        a["outcome"] != "dependency_unavailable" for a in case["attempts"]
    ):
        raise ValueError("Unrequested recovery verification")
    if set(current) != expected:
        raise ValueError("Unearned recovery projection")
    return counts


def _participants(case: dict, gold: dict) -> Counter:
    """Require both exact occurrences in one frame. Never join across frames."""
    trace = case["binding_trace"]
    slots = {tuple(span): i for i, span in enumerate(trace["slots"], 1)} if trace else {}
    by_id = {e["id"]: slots.get((e["mention"]["start"], e["mention"]["end"])) for e in gold["entities"]}
    expected = [(by_id[r["subject_id"]], by_id[r["object_id"]]) for r in gold["relationships"]]
    frames = FrameReply.model_validate({"frames": case["frames"]}).frames
    groups = [{p.index for p in frame.participants} for frame in frames]
    if any(len(group) != len(frame.participants) or max(group) > len(slots)
           for group, frame in zip(groups, frames, strict=True)):
        raise ValueError("Invalid participant receipt")
    rows = (trace["rows"] or ()) if trace else ()
    for row, index in zip(rows, case["frame_indices"], strict=True):
        members = {row["subject"], row["object"], row["attribution"]} - {None}
        if (type(index) is not int or not 1 <= index <= len(groups) or not members <= groups[index - 1]
                or row["occurrence"] != frames[index - 1].occurrence):
            raise ValueError("Projection does not belong to its frame")
    directed = {(r["subject"], r["object"]) for r in rows if not r["reasons"]}
    return Counter(
        expected=len(expected), frames=len(groups), roles=sum(map(len, groups)),
        selectable=sum(bool(a and b and a != b) for a, b in expected),
        same_frame=sum(a != b and any(a in g and b in g for g in groups) for a, b in expected),
        bound_direction=sum(pair in directed for pair in expected),
    )


def _propositions(case: dict, base: dict, gold: dict) -> Counter:
    original = base["proposals"].get("expanded")
    stages = [a["outcome"] for a in case["attempts"]]
    trace = case["binding_trace"]
    if ((original is None) != (trace is None) or case["reused_control"]
            or (trace and any(trace[k] != base["binding_trace"][k] for k in ("slots", "read_only", "overflow")))):
        raise ValueError("Proposition catalogue changed")
    ready = original is not None
    if ready and ((len(trace["slots"]) < 2) != (stages[0] == "no_candidates")):
        raise ValueError("Inconsistent frame candidate count")
    for index, stage in enumerate(stages):
        if ready == (stage == "dependency_unavailable"):
            raise ValueError("Invalid proposition stage dependency")
        ready = ready and stage in _OK
        if index == 0 and not ready and case["frames"]:
            raise ValueError("Unbound participants")
        candidates = case["frames"] if index == 1 else case["new_links"]
        if index and ready and ((stage == "no_candidates") != (not candidates)):
            raise ValueError("Inconsistent proposition candidates")
        if index and ready != (("combined" if index == 1 else "screened") in case["proposals"]):
            raise ValueError("Unearned proposition view")
    check_links(case, original)
    return _participants(case, gold)


def _diagnostic(before: dict, after: dict, keys: list[str]) -> dict:
    # Recovered messages lack a completed comparison arm. Do not alter the shared Luna filter.
    pair = _pair({**before, "available": keys}, {**after, "available": keys})
    return {"messages": keys, "delta": pair["delta"], "per_message": pair["per_message"],
            "metrics": pair["paired_metrics"]}


def measure_experiment(name: str, variant: dict, report: dict, views: dict, checks: bool) -> dict:
    stages, names = EXPERIMENT_ARMS[name]
    cases, control = variant["cases"], report["context"]["cases"]
    if (list(cases) != list(control) or set(variant["projections"]) != set(names)
            or set(variant["cost"]) != set(stages)):
        raise ValueError("Different experiment cohort or stages")
    raw = {row["delivery"]: row["result"] for row in report["cases"]}
    totals: Counter = Counter()
    adapter_keys = []
    for key, case in cases.items():
        _check_attempts(case, stages)
        if case["pairs"] or set(case["proposals"]) - set(names):
            raise ValueError("Unexpected experiment projection")
        if name == "typing":
            totals.update(_typing(case, control[key]))
        elif name == "propositions":
            totals.update(_propositions(case, control[key], views["raw"]["strict"]["cases"][key]))
        else:
            counts = _recovery(case, control[key], raw[key], report["discovery"]["traces"][key])
            if counts["adapter_projections"]:
                adapter_keys.append(key)
            totals.update(counts)
    attempts = [a for case in cases.values() for a in case["attempts"]]
    if any(attempt_cost([a for a in attempts if a["stage"] == stage]) != cost
           for stage, cost in variant["cost"].items()):
        raise ValueError("Inconsistent experiment costs")
    result = {
        "incremental_cost": attempt_cost(attempts), "stages": variant["cost"],
        "outcomes": dict(Counter(a["stage"] + "/" + a["outcome"] for a in attempts)),
        "reasons": dict(Counter(a["stage"] + "/" + a["reason"] for a in attempts if a["reason"])),
        "verification": dict(Counter(d["verdict"] for c in cases.values() if not c["reused_control"]
                                     for d in c["decisions"])),
        "rejections": dict(Counter(stage + "/" + reason for case in cases.values()
                                   for stage, reasons in case["rejections"].items() for reason in reasons)),
        "reused_control": sum(case["reused_control"] for case in cases.values()),
        "diagnostics": dict(totals), "comparisons": {}, "eligible_gain": False,
    }
    scored = {}
    available = {}
    for field in names:
        expected = [key for key, case in cases.items() if field in case["proposals"]]
        available[field] = expected
        view = validate_projection(variant["projections"][field], list(control), expected, views["raw"])
        scored[field] = view
        result[field + "_metrics"] = view["precision"]
        result[field + "_available"] = len(expected)
        if field != "partial":
            reference = {"typed": "screened", "mentions": "raw"}.get(field, field)
            result["comparisons"][field] = _pair(views[reference], view)
    if name == "recovery":
        recovered = [key for key in available["screened"] if not cases[key]["reused_control"]]
        result["adapter_recovery"] = _diagnostic(views["raw"], scored["mentions"], adapter_keys)
        result["new_screens"] = _diagnostic(views["combined"], scored["screened"], recovered)
        result["partial_screens"] = available["partial"]
    if name == "propositions":
        only = variant["new_links_only"]
        if set(only) != set(names):
            raise ValueError("Missing new-link scores")
        added = {}
        for field in names:
            added[field] = validate_projection(only[field], list(control), available[field], views["raw"])
            for key in cases:
                expected_count = (cases[key]["new_links"] if field == "combined" else
                                  sum(d["verdict"] == "supported" for d in cases[key]["decisions"]))
                actual = added[field]["strict"]["cases"][key]["produced_entity_relationships"]
                if actual != expected_count:
                    raise ValueError("Projected score includes missing or inherited links")
        result["new_links_only"] = {field: view["precision"] for field, view in added.items()}
        result["verification_change"] = _pair(added["combined"], added["screened"])
        result["unreviewed_links"] = sum(c["new_links"] - len(c["decisions"]) for c in cases.values())
    result["checks_passed"] = checks
    return result

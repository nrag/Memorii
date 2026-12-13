"""Audit the independent direct-class arms after the shared predictions have frozen."""

from __future__ import annotations

from collections import Counter

from memorii.core.semantic_ingestion.relationship_prompts import PAIR_LIMIT

from .context_comparison import _pair
from .context_run import GUIDANCE_ARMS, attempt_cost

_SUCCESS = ("completed", "no_candidates", "reused_control")


def paired_change(left: dict, right: dict, checks_passed: bool) -> dict:
    pair = _pair(left, right)
    failures = list(pair["screen_failures"])
    if not checks_passed:
        failures.append("independent_or_verifier_checks")
    delta = pair["delta"]
    failures.extend("lost_" + kind for kind, change in delta.items() if change["lost"])
    if not any(delta[kind]["added"] for kind in ("relationships", "citations")):
        failures.append("no_directed_or_exact_gain")
    return {**pair, "eligible_gain": not failures, "disqualifiers": failures}


def _target_rows(case: dict) -> tuple[list[tuple[int, int]], list[tuple[str, str]]]:
    spans = [(row["mention"]["start"], row["mention"]["end"]) for row in case["entities"]]
    return spans, [(row["subject_id"], row["object_id"]) for row in case["relationships"]]


def endpoint_diagnostics(cases: dict, strict: dict) -> dict:
    """Count expected rows and actual unordered suggestions separately from scored predictions."""
    counts: Counter[str] = Counter()
    per_message = {}
    for key, case in cases.items():
        trace = case["binding_trace"]
        gold = strict["cases"][key]
        spans, edges = _target_rows(gold)
        counts["expected"] += len(edges)
        if trace is None:
            continue
        slots = {tuple(span): i for i, span in enumerate(trace["slots"], 1)}
        if len(slots) != len(trace["slots"]) or len(slots) > 64:
            raise ValueError("Invalid mention catalogue")
        by_id = {row["id"]: slots.get(span) for row, span in zip(gold["entities"], spans, strict=True)}
        hints = {tuple(sorted(pair)) for pair in case.get("pairs", ())}
        available, suggested = [], []
        for index, (source, target) in enumerate(edges):
            a, b = by_id[source], by_id[target]
            if a and b and a != b:
                available.append(index)
                if tuple(sorted((a, b))) in hints:
                    suggested.append(index)
        counts.update(selectable=len(available), suggested=len(suggested), pairs=len(hints))
        bound = set()
        for row in trace["rows"] or ():
            pair = tuple(sorted((row["subject"], row["object"])))
            origin = "suggested" if pair in hints else "other"
            counts["proposed_" + origin] += 1
            if not row["reasons"]:
                counts["bound_" + origin] += 1
                bound.add(pair)
        counts["distinct_suggested_pairs_bound"] += len(bound & hints)
        per_message[key] = {"selectable_rows": available, "suggested_rows": suggested}
    return {"counts": {name: counts[name] for name in (
        "expected", "selectable", "pairs", "suggested", "proposed_suggested", "bound_suggested",
        "proposed_other", "bound_other", "distinct_suggested_pairs_bound",
    )}, "cases": per_message}


def _verdicts(case: dict, ids: list[str]) -> dict[str, str]:
    decisions = case["decisions"]
    votes = {item["member_id"]: item["verdict"] for item in decisions}
    if (case["new_links"] != len(ids) or len(decisions) != len(votes)
            or set(votes) != (set(ids) if "screened" in case["proposals"] else set())
            or set(votes.values()) - {"supported", "unsupported", "contradicted", "insufficient"}):
        raise ValueError("Inconsistent verification decisions")
    return votes


def check_links(case: dict, expanded: dict | None) -> None:
    proposals = case["proposals"]
    if "combined" not in proposals:
        _verdicts(case, [])
        return
    if expanded is None:
        raise ValueError("Missing catalogue dependency")
    original = expanded["relationships"]
    combined = proposals["combined"]["relationships"]
    if combined[:len(original)] != original:
        raise ValueError("Discovery modified primary relationships")
    votes = _verdicts(case, [row["member_id"] for row in combined[len(original):]])
    if "screened" in proposals:
        kept = [row for row in combined if votes.get(row["member_id"], "supported") == "supported"]
        if kept != proposals["screened"]["relationships"]:
            raise ValueError("Screened relationships disagree with verification")


def _edits(case: dict, original: dict | None) -> Counter:
    views = case["proposals"]
    if "typed" not in views:
        _verdicts(case, [])
        return Counter()
    typed, changed = views["typed"], views["normalized"]
    if original is None or typed["relationships"] != original["relationships"] or changed["entities"] != typed["entities"]:
        raise ValueError("Refinement changed the wrong view")
    types = 0
    for old, new in zip(original["entities"], typed["entities"], strict=True):
        if {**old, "proposed_type": new["proposed_type"]} != new:
            raise ValueError("Refinement changed a mention")
        types += old != new
    ids = []
    before, after = typed["relationships"], changed["relationships"]
    for old, new in zip(before, after, strict=True):
        if {**old, "predicate": new["predicate"]} != new:
            raise ValueError("Refinement changed a relationship beyond its label")
        if old != new:
            ids.append(new["member_id"])
    votes = _verdicts(case, ids)
    if "screened" in views:
        effective = [new if votes.get(old["member_id"]) == "supported" else old
                     for old, new in zip(before, after, strict=True)]
        if views["screened"] != {"entities": typed["entities"], "relationships": effective}:
            raise ValueError("Unverified label in screened refinement")
    return Counter(types=types, predicates=len(ids), supported=list(votes.values()).count("supported"),
                   reverted=sum(v != "supported" for v in votes.values()), unverified=len(ids) - len(votes))


def _catalogue_delta(name: str, case: dict, base: dict) -> Counter:
    trace, original = case["binding_trace"], base["binding_trace"]
    pairs = case["pairs"]
    if trace is None:
        if pairs or case["reused_control"] or case["proposals"]:
            raise ValueError("Missing discovery trace")
        return Counter()
    if original is None:
        raise ValueError("Missing shared catalogue")
    slots, count = trace["slots"], len(original["slots"])
    added = len(slots) - count
    omitted = trace["overflow"] - original["overflow"]
    if (slots[:count] != original["slots"] or omitted < 0
            or list(trace["read_only"]) != [*original["read_only"], *range(count + 1, len(slots) + 1)]
            or (name == "guided" and (added or omitted)) or (name == "retained" and pairs)
            or len(pairs) > PAIR_LIMIT or len({tuple(sorted(pair)) for pair in pairs}) != len(pairs)
            or any(len(pair) != 2 or pair[0] == pair[1] or any(
                type(i) is not int or not 1 <= i <= count for i in pair) for pair in pairs)):
        raise ValueError("Invalid guidance catalogue or pair indices")
    if case["reused_control"]:
        if added or pairs or any(case[k] != base[k] for k in ("new_links", "decisions")):
            raise ValueError("Invalid control reuse")
        if trace["rows"] != original["rows"] or any(
                case["proposals"][k] != base["proposals"].get(k) for k in ("combined", "screened")):
            raise ValueError("Reused control has different projections")
    return Counter(added=added, omitted=omitted)


def _availability(name: str, case: dict, base: dict) -> None:
    stages, names = GUIDANCE_ARMS[name]
    attempts = case["attempts"]
    if tuple(a["stage"] for a in attempts) != stages:
        raise ValueError("Missing or reordered guidance attempts")
    first, verify = attempts
    reused = case["reused_control"]
    dependency = "screened" if name == "refined" else "expanded"
    if (reused and name == "refined" or any(
            (a["outcome"] == "reused_control") != reused
            or (a["outcome"] == "completed" and not a["dispatched"])
            or (a["outcome"] in ("dependency_unavailable", "reused_control", "no_candidates") and a["dispatched"])
            for a in attempts)
            or dependency not in base["proposals"] and any(
                a["outcome"] != "dependency_unavailable" for a in attempts)
            or first["outcome"] not in _SUCCESS and verify["outcome"] != "dependency_unavailable"
            or verify["outcome"] == "no_candidates" and case["new_links"]
            or verify["dispatched"] and not case["new_links"]):
        raise ValueError("Inconsistent guidance dependency or dispatch")
    expected = set(names[:-1]) if first["outcome"] in _SUCCESS else set()
    if verify["outcome"] in _SUCCESS:
        expected.add("screened")
    if set(case["proposals"]) != expected:
        raise ValueError("Missing or unearned guidance projection")


def validate_precision(view: dict) -> None:
    totals = view["precision"]
    for kind in ("typed", "directed"):
        matched = predicted = 0
        for key, row in view["per_message_precision"].items():
            hits, count = row[kind + "_matches"], row[kind + "_predictions"]
            if (type(hits) is not int or type(count) is not int or not 0 <= hits <= count
                    or key not in view["strict"]["cases"]):
                raise ValueError("Invalid per-message precision counts")
            matched += hits
            predicted += count
        if (matched != totals[kind + "_matches"] or predicted != totals[kind + "_predictions"]
                or totals[kind + "_precision"] != (matched / predicted if predicted else None)
                or totals[kind + "_extras"] != predicted - matched):
            raise ValueError("Inconsistent total precision counts")


def validate_primary_cost(report: dict) -> None:
    discovery = report["discovery"]
    rows = []
    for case in report["cases"]:
        trace = discovery["traces"][case["delivery"]]
        recorded = trace["attempts"]
        if ([{k: row[k] for k in ("ordinal", "dispatched", "outcome")} for row in recorded]
                != case["result"]["source_diagnostics"]["dispatches"]
                or any(type(row["dispatched"]) is not bool or row["ordinal"] != i
                       for i, row in enumerate(recorded, 1))):
            raise ValueError("Inconsistent primary dispatch records")
        rows.extend(recorded)
    sent = [row for row in rows if row["dispatched"]]
    cost = discovery["summary"]["cost"]
    expected: dict[str, int | None] = {"attempts": len(rows), "dispatches": len(sent)}
    for field in ("input_tokens", "output_tokens"):
        known = all(type(row[field]) is int and row[field] >= 0 for row in sent)
        expected[field] = sum(row[field] for row in sent) if known else None
    counts = report["counts"]
    bounds = counts["primary_attempt_bounds"]
    if (any(cost[key] != value for key, value in expected.items())
            or bounds != counts["transport_attempt_bounds"] or not bounds["lower"] <= len(sent) <= bounds["upper"]
            or counts["live_provider_attempt_bounds"] != {
                k: bounds[k] + counts["review_dispatches"] for k in ("lower", "upper")
            }):
        raise ValueError("Inconsistent primary costs or bounds")


def validate_projection(projection: dict, keys: list[str], expected: list[str], raw: dict) -> dict:
    if (projection["available"] != expected or list(projection["strict"]["cases"]) != keys
            or list(projection["per_message_precision"]) != keys
            or any(projection["precision"][field] != projection["strict"][field]
                   or projection["strict"][field]["expected"] != raw["strict"][field]["expected"]
                   for field in ("entities", "relationships"))):
        raise ValueError("Inconsistent discovery scores")
    validate_precision(projection)
    for key in keys:
        target = raw["strict"]["cases"][key]
        candidate = projection["strict"]["cases"][key]
        for kind, fields in (("entities", ("id", "mention", "expected_type")),
                             ("relationships", ("subject_id", "predicate", "object_id", "evidence"))):
            for before, after in zip(target[kind], candidate[kind], strict=True):
                if any(before[k] != after[k] for k in fields):
                    raise ValueError("Changed expected rows")
    return {**projection, "available": [key for key in expected if key in raw["available"]]}


def measure_variant(name: str, variant: dict, control: dict, views: dict, checks: bool) -> dict:
    stages, names = GUIDANCE_ARMS[name]
    cases = variant["cases"]
    if (list(cases) != list(control) or set(variant["projections"]) != set(names)
            or set(variant["cost"]) != set(stages)):
        raise ValueError("Different guidance cohort or stages")
    summary: Counter[str] = Counter()
    for key, case in cases.items():
        base = control[key]
        _availability(name, case, base)
        if name == "refined":
            if case["binding_trace"] or case["pairs"]:
                raise ValueError("Refinement cannot use an alternative catalogue")
            summary.update(_edits(case, base["proposals"].get("screened")))
        else:
            check_links(case, base["proposals"].get("expanded"))
            summary.update(_catalogue_delta(name, case, base))
    attempts = [a for c in cases.values() for a in c["attempts"]]
    if any(variant["cost"][stage] != attempt_cost([a for a in attempts if a["stage"] == stage])
           for stage in stages):
        raise ValueError("Inconsistent guidance costs")
    result = {
        "incremental_cost": attempt_cost(attempts), "stages": variant["cost"],
        "outcomes": dict(Counter(a["stage"] + "/" + a["outcome"] for a in attempts)),
        "reasons": dict(Counter(a["stage"] + "/" + a["reason"] for a in attempts if a["reason"])),
        "verification": dict(Counter(d["verdict"] for c in cases.values() for d in c["decisions"])),
        "reused_control": sum(c["reused_control"] for c in cases.values()),
        "edits" if name == "refined" else "retention": dict(summary),
        "comparisons": {},
    }
    if name != "refined":
        result["endpoints"] = endpoint_diagnostics(cases, views["raw"]["strict"])
        result["pairs"] = {k: v["pairs"] for k, v in cases.items() if v["pairs"]}
    for view in names:
        target = variant["projections"][view]
        expected = [k for k, case in cases.items() if view in case["proposals"]]
        validated = validate_projection(target, list(control), expected, views["raw"])
        reference = "screened" if name == "refined" else view
        result[view + "_metrics"] = validated["precision"]
        result[view + "_available"] = len(validated["available"])
        result["comparisons"][view] = paired_change(views[reference], validated, checks)
    result["eligible_gain"] = result["comparisons"]["screened"]["eligible_gain"]
    return result

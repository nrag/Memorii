"""Independent object-pair discovery and verifier diagnostics on frozen full occurrences."""
from __future__ import annotations

from . import object_pairs, review_pages
from .contextual_mentions import BASE, catalogue
from .contextual_population import _verification_key
from .contextual_scores import summarize
from .diagnostic_requests import evidence
from .discovery_session import _digest
from .object_archive import Control
from .object_trial import _publish
from .occurrence_archive import FrozenObjects
from .occurrence_population import LITERAL, LOCAL, _bind, answer_fields
from .participant_comparison import _record_view
from .population_graph import Question
from .proposition_archive import Inputs
from .referent_comparison import Trial
from .referent_recovery import encode
from .review_archive import History

CONTROL, PRIOR = "control", "prior_supplement"
PAIRS, SMALL, SINGLE, TYPED = "entity_pairs", "small_batches", "single_claim", "typed"
SIZES = {SMALL: 3, SINGLE: 1, TYPED: None}
FROZEN = {BASE: LITERAL, CONTROL: BASE, PRIOR: LOCAL}
ARMS = (*FROZEN, PAIRS, *SIZES)


def _pairs(runner: Trial, plan: Inputs, frozen: FrozenObjects, history: History, known: dict[str, Control]) -> None:
    key = plan.original.message.source_id
    row = runner.report["cases"][key][PAIRS]
    baseline = history.literal
    selection = object_pairs.select(plan.original, plan.propositions, frozen.groups, baseline.reply,
                                    baseline.pair[1], row.setdefault("selection", {}))
    archived = history.supplemental.reply.references[len(baseline.reply.references):]
    proposal = answer_fields(runner, PAIRS, plan, baseline.reply, selection, archived, row.setdefault("coverage", {}))
    if proposal is None:
        row["extraction"] = "incomplete"
        return
    first, fixed, receipt = _bind(plan.original, runner.schema, proposal)
    graph = fixed.discovery
    original = baseline.pair[1].discovery
    if graph is None or original is None or graph.new_links[:len(original.new_links)] != original.new_links:
        raise ValueError("Supplement displaced an existing claim")
    signature = _verification_key(graph)
    match = next((a for a, prior in known.items() if signature == prior.key), None)
    row["identical_to"] = match
    _publish(runner, key, PAIRS, (first, fixed), receipt, known[match] if match else baseline)


def _review(runner: Trial, key: str, arm: str, control: Control) -> None:
    first, fixed = control.pair
    graph = fixed.discovery
    if graph is None or _verification_key(graph) != control.key:
        raise ValueError("Expected the exact original ordered review batch")
    size = SIZES[arm]
    if not graph.new_links or (size is not None and len(graph.new_links) <= size):
        _publish(runner, key, arm, control.pair, control.repair, control)
        return
    schema = runner.schema if arm == TYPED else None
    pages = review_pages.prepare(graph, size=size, schema=schema)
    row = runner.report["cases"][key][arm]
    row.update(repair=control.repair, extraction="complete", original=evidence(first),
               repaired=evidence(fixed), parent_digest=control.key, pages=[])
    runner.stages["original"][arm][key] = first.view
    runner.stages["repaired"][arm][key] = fixed.view
    responses = []
    for page in pages:
        request = page.request
        audit = {"digest": page.digest, "claims_digest": _verification_key(page.graph),
                 "stage": request.stage, "input_digest": _digest(request.observation),
                 "observation": request.observation, "members": [r.member_id for r in page.graph.new_links]}
        row["pages"].append(audit)
        if runner.report["mode"] == "offline":
            continue
        result = runner.request(request, [arm], audit, page.graph)
        if result is not None:
            audit.update(result.details)
            responses.append(review_pages.Response(page.digest, encode(result.details["reply"])))
    if len(responses) != len(pages):
        row["verification"] = "requires_live_review" if runner.report["mode"] == "offline" else "incomplete"
        return
    result = review_pages.screen(graph, tuple(responses), size=size, schema=schema)
    row.update(verification="completed",
               decisions=[{"member_id": graph.new_links[d.index - 1].member_id, "verdict": d.verdict}
                          for d in result.decisions])
    runner.stages["screened"][arm][key] = result.screened


def execute(runner: Trial, plans: dict[str, Inputs], controls: dict[str, Control],
            frozen: dict[str, FrozenObjects], saved: dict[str, History]) -> None:
    for index, (key, plan) in enumerate(plans.items(), 1):
        rows = runner.report["cases"][key] = {a: {} for a in ARMS}
        for arm in ARMS:
            runner.mentions[arm][key] = plan.selected
            _record_view(rows, arm, plan.selected)
        history = saved[key]
        known = {BASE: history.literal, CONTROL: controls[key], PRIOR: history.supplemental}
        for arm, control in known.items():
            _publish(runner, key, arm, control.pair, control.repair, control)
        _pairs(runner, plan, frozen[key], history, known)
        for arm in SIZES:
            _review(runner, key, arm, history.literal)
        for stage in runner.stages.values():
            for views in stage.values():
                if key in views and catalogue(plan.original.message, views[key]) != plan.original.mentions:
                    raise ValueError("Trial changed the original literal catalogue")
        if not runner.log.preview:
            print(f"{index}/{len(plans)} {key} | " + " | ".join(
                f"{a} {rows[a].get('verification', 'incomplete')}" for a in (PAIRS, *SIZES)), flush=True)


def _offline(runner: Trial, questions: list[Question]) -> None:
    report = runner.report
    stages = {s: {a: rows[a] for a in FROZEN} for s, rows in runner.stages.items()}
    summarize(runner.cohort, {a: runner.mentions[a] for a in FROZEN}, stages, questions, report)
    arms = (BASE, PAIRS, *SIZES)
    candidate = {"cases": report["cases"], "attempts": []}
    inputs = {s: {a: rows[a] for a in arms} for s, rows in runner.stages.items() if s != "screened"}
    summarize(runner.cohort, {a: runner.mentions[a] for a in arms}, inputs, questions, candidate)
    for arm in arms[1:]:
        report["arms"][arm] = candidate["arms"][arm]
        report["arms"][arm]["screening"] = {
            "status": "withheld_until_live",
            "changed_batches": [k for k, rows in report["cases"].items()
                                if rows[arm].get("verification") == "requires_live_review"],
        }
        for name, paired in candidate["paired"].items():
            report["paired"][name][arm] = paired[arm]
    if candidate["status"] != "complete":
        report["status"] = "partial"


def finish(runner: Trial, questions: list[Question], expected: dict) -> None:
    report = runner.report
    if report["mode"] == "offline":
        _offline(runner, questions)
    else:
        summarize(runner.cohort, runner.mentions, runner.stages, questions, report)
    for arm, previous in FROZEN.items():
        if _digest(report["arms"][arm]["stages"]) != expected[previous]:
            raise ValueError(f"Frozen scores changed for {arm}")
    for arm in SIZES:
        for stage in ("original", "repaired"):
            if report["arms"][arm]["stages"][stage] != report["arms"][BASE]["stages"][stage]:
                raise ValueError("Verification experiment changed the proposed graph")
    unique = set()
    totals = {}
    cases = report["cases"]
    for arm in SIZES:
        pages = [(k, page) for k, rows in cases.items() for page in rows[arm].get("pages", [])]
        unique.update((k, p["stage"], p["input_digest"], p["claims_digest"]) for k, p in pages)
        totals[arm] = {"requests": len(pages), "claims": sum(len(p["members"]) for _, p in pages)}
    report["request_plan"] = {
        "verification": totals, "distinct_baseline_reviews": len(unique),
        "field_pages": sum(rows[PAIRS]["coverage"]["planned_pages"] for rows in cases.values()),
        "pair_reviews": "dependent on new field answers",
    }
    print("Changed verifier requests", len(unique), "| field pages", report["request_plan"]["field_pages"],
          "| additional review depends on field answers", flush=True)

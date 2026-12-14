"""E0-E6 direct diagnostics. Default to receipt replay with no network access."""
from __future__ import annotations

import argparse
import tempfile
from collections import Counter
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt, TrialOutput
from memorii.core.semantic_ingestion.context_prompts import context_contract
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkFactory,
)
from memorii.core.semantic_ingestion.relationship_prompts import (
    DIAGNOSTIC_STAGES,
    relationship_contract,
)
from run_belief_extractor_evals import _live_key

from .context_run import attempt_cost
from .diagnostic_archive import Cohort, load, offline, score
from .diagnostic_history import Prefix
from .diagnostic_inputs import qualification_summary
from .diagnostic_requests import (
    ARMS,
    DirectDiagnostic,
    evidence,
    fixed_request,
    history_request,
)
from .discovery_session import _digest, implementation_digest
from .situation_comparison import Session, _labels, _messages, _record
from .statement_comparison import _changes
from .type_comparison import _save

DEFAULT_DIRECTORY = Path("/private/tmp/memorii-vineyard-replay")
Views = dict[str, dict[str, ExtractionResult]]
SUPPLIED = {
    "E0": "saved retained extraction, no intervention",
    "E1": "mention spans",
    "E2": "mention spans and types",
    "E3": "mention spans, types and unordered pairs",
    "E4": "mention spans, types, directed claims, force and attribution without quotes",
    "E5": "earlier reviewed entity and relationship graph only",
    "E6": "earlier source-bound E6 proposals only, unverified",
}


def registrations() -> dict[str, str]:
    return {**{k: relationship_contract(k).registration_digest for k in ("types", "guided", *DIAGNOSTIC_STAGES)},
            "verify": context_contract("verify").registration_digest}


def _execute(request: DirectDiagnostic, session: Session, report: dict, arm: str,
             bound: Views, screened: Views, *, verifier: Session | None = None) -> bool:
    message = request.message
    key = message.source_id
    case = report["cases"][key][arm]
    case.update(stage=request.stage, input_digest=_digest(request.observation))
    attempt = ReviewAttempt(request.stage)
    result = request.extract(session.client(attempt.stage, message), attempt)
    stop = _record(report["attempts"], attempt, arm, key)
    case["extraction"] = attempt.outcome
    if result is None:
        return stop
    bound[arm][key] = result.view
    case.update(evidence(result))
    graph = result.discovery
    if graph is None:
        return False
    verify = ReviewAttempt("verify")
    trial = TrialOutput()
    trial.verify_changes((verifier or session).client("verify", message), verify,
                         tuple(r.member_id for r in graph.new_links), graph.observation, graph.screen)
    case["verification"] = verify.outcome
    if "screened" in trial.views:
        screened[arm][key] = trial.views["screened"]
        case["decisions"] = [d.model_dump(mode="json") for d in trial.decisions]
    return _record(report["attempts"], verify, arm, key)


def _loop(cohort: Cohort, session: Session, report: dict, path: Path, bound: Views, screened: Views) -> None:
    reviewed = Prefix.empty(cohort.messages, reviewed=True)
    generated = Prefix.empty(cohort.messages, reviewed=False)
    gap = None
    for index, (key, message) in enumerate(cohort.messages.items()):
        branch = index >= cohort.opening
        left, right = (reviewed.fork(), generated.fork()) if branch else (reviewed, generated)
        cases = report["cases"][key] = {}
        # Rotate within a message. Only E6's own bound predictions ever enter its next graph.
        start = index % len(ARMS)
        for arm in ARMS[start:] + ARMS[:start]:
            case = cases[arm] = {}
            if arm == "E6" and gap is not None:
                case.update(extraction="prior_unavailable", first_missing=gap)
                continue
            if arm in ("E5", "E6"):
                prior = left if arm == "E5" else right
                case["prior"] = prior.receipt()
                request = history_request(message, prior, cohort.domain)
            else:
                request = fixed_request(arm, cohort.reviews[key])
            stop = _execute(request, session, report, arm, bound, screened)
            if stop:
                _save(path, report)
                return
        reviewed_next = left.reviewed(cohort.reviews[key])
        if key in bound["E6"]:
            generated_next = right.predicted(message, bound["E6"][key])
            cases["E6"]["after"] = generated_next.receipt()
            if not branch:
                generated = generated_next
        elif gap is None and not branch:
            gap = key
        if not branch:
            reviewed = reviewed_next
        _save(path, report)
        complete = sum(key in views for views in bound.values())
        sent = sum(a["dispatched"] for a in report["attempts"])
        print(f"{index+1}/{len(cohort.messages)} {key} | {complete}/6 predictions | {sent} calls", flush=True)


def _paired(cohort: Cohort, views: Views, a: str, b: str) -> dict:
    common = [k for k in cohort.messages if k in views[a] and k in views[b]]
    scores = {arm: score(cohort.labels, cohort.messages, {k: views[arm][k] for k in common}) for arm in (a, b)}
    changes = {k: _changes(scores[a]["cases"][k], scores[b]["cases"][k]) for k in common}
    return {"compared": common, "excluded": scores[a]["excluded"],
            "metrics": {k: v.get("metrics") for k, v in scores.items()}, "changes": changes}


def _finish(cohort: Cohort, report: dict, bound: Views, screened: Views) -> None:
    report["cost"] = attempt_cost(report["attempts"])
    report["by_arm"] = {arm: attempt_cost([a for a in report["attempts"] if a["arm"] == arm]) for arm in ARMS}
    report["stages"] = {
        stage: {arm: score(cohort.labels, cohort.messages, view) for arm, view in arms.items()}
        for stage, arms in (("bound", bound), ("screened", screened))
    }
    report["paired"] = {
        stage: {f"{a}_to_{b}": _paired(cohort, arms, a, b) for a, b in (("E2", "E3"), ("E5", "E6"))}
        for stage, arms in (("bound", bound), ("screened", screened))
    }
    report["before_binding"] = {
        arm: dict(sum((Counter(rows[arm]["before_binding"]) for rows in report["cases"].values()
                       if "before_binding" in rows.get(arm, {})), Counter())) for arm in ("E2", "E3")
    }
    report["E4_qualification"] = qualification_summary(
        {k: rows["E4"]["qualification"] for k, rows in report["cases"].items() if "qualification" in rows.get("E4", {})}
    )
    report["status"] = "partial" if any(
        arm["excluded"] for stage in report["stages"].values() for arm in stage.values()
    ) else "complete"


def _show(report: dict) -> None:
    initial = report["offline"]["E0"]["metrics"]
    print(f"E0 saved | {initial['typed_matches']} typed | {initial['directed_matches']} directed")
    for name, row in report["offline"]["conditional_on_saved_outputs"]["E0"].items():
        print(f"  {name} | {row['matches']}/{row['eligible']}")
    print("E4 supplied citation control", report["offline"]["E4_with_supplied_citations"]["qualification"])
    for stage, scores in report.get("stages", {}).items():
        for arm, view in scores.items():
            if "metrics" not in view:
                print(arm, stage, "unmeasured")
                continue
            m = view["metrics"]
            parts = [arm, stage, f"{len(view['compared'])} messages"]
            if arm in ("E1", "E5", "E6"):
                parts.append(f"{m['typed_matches']}/{m['entities']['expected']} typed")
            if arm != "E1":
                if arm != "E4":
                    parts.append(f"{m['directed_matches']}/{m['relationships']['expected']} directed")
                parts.append(f"{m['relationships']['exact_citation']}/{m['relationships']['expected']} citations")
            print(" | ".join(parts))
    if "E4_qualification" in report:
        print("E4 selected citations", report["E4_qualification"])
    print(f"{report['status']} | {report['cost']['dispatches']} new calls")


def run(base: Path, *, live: bool = False, sdk: OpenAIResponsesSdkFactory | None = None) -> Path:
    if live and sdk is not None:
        raise ValueError("Controlled transport cannot be used for a live run")
    version, prompts = implementation_digest(), registrations()
    cohort = load(base)
    report: dict = {
        "mode": "live" if live else "offline" if sdk is None else "controlled",
        "status": "in_progress", "model": cohort.model, "entrypoint": "DirectDiagnostic.extract",
        "domain": cohort.domain, "implementation": version, "prompts": prompts,
        "sources": {k: m.digest for k, m in cohort.messages.items()},
        "labels_sha256": cohort.labels["sha256"], "archives": cohort.pins, "supplied": SUPPLIED,
        "offline": offline(cohort), "attempts": [], "cases": {},
    }
    output = Path(tempfile.mkdtemp(prefix=f"diagnostics-{report['mode']}.", dir=base)) / "comparison.json"
    print("Report path", output, flush=True)
    _save(output, report)
    if live or sdk is not None:
        print(f"{cohort.model} | {len(cohort.messages)} sources | up to {len(cohort.messages)*11} calls", flush=True)
        session = Session(cohort.model, prompts, _live_key() if live else "controlled", sdk)
        bound: Views = {arm: {} for arm in ARMS}
        screened: Views = {arm: {} for arm in ARMS if arm != "E1"}
        _loop(cohort, session, report, output, bound, screened)
        _finish(cohort, report, bound, screened)
    else:
        report.update(status="offline_complete", pending_live=list(ARMS), cost=attempt_cost([]))
    if (version != implementation_digest() or prompts != registrations()
            or cohort.messages != _messages() or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Diagnostic inputs changed during the run")
    _save(output, report)
    _show(report)
    print("Report saved to", output, flush=True)
    if report["status"] == "partial":
        raise SystemExit("Partial diagnostic. Inspect excluded messages and attempt reasons in the report.")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--live", action="store_true", help="Run E1-E6 with the pinned Luna model")
    args = parser.parse_args()
    run(args.directory, live=args.live)


if __name__ == "__main__":
    main()

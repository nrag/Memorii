"""Compare the original binder with literal evidence expansion on one shared Luna reply."""
from __future__ import annotations

import argparse
import tempfile
from dataclasses import replace
from pathlib import Path
from urllib.request import OpenerDirector

from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt, TrialOutput
from memorii.core.semantic_ingestion.context_prompts import context_contract
from memorii.core.semantic_ingestion.relationship_prompts import relationship_contract
from memorii.core.semantic_ingestion.schema_population import BusinessSchema
from run_belief_world_jury import _private_key

from . import population_trial as trial
from .candidate_inputs import _read
from .diagnostic_archive import Cohort
from .diagnostic_requests import DirectDiagnostic, Result, evidence
from .diagnostic_runner import DEFAULT_DIRECTORY, Views, _paired
from .discovery_session import _digest, implementation_digest
from .extraction_openrouter import (
    EXTRACTION_EFFORT,
    VERIFICATION_EFFORT,
    Gateway,
    portable_schema,
)
from .model_comparison import _cost
from .population_binding import bind_pair
from .population_graph import Question, check_questions
from .situation_comparison import Session, _labels, _messages, _record
from .type_comparison import _save

ARMS = ("original", "expanded")


def _record_call(report: dict, attempt: ReviewAttempt, gateway: Gateway, arm: str, source: str) -> bool:
    stop = _record(report["attempts"], attempt, arm, source)
    row = report["attempts"][-1]
    row["model"] = gateway.model.slug
    if attempt.dispatched:
        receipt, = gateway.receipts
        gateway.receipts.clear()
        row["gateway"] = receipt
        if "error" in receipt:
            row["reason"] = receipt["error"]
    elif gateway.receipts:
        raise ValueError("Unexpected gateway receipt without a dispatch")
    return stop


def _extract(request: DirectDiagnostic, schema: BusinessSchema, session: Session, gateway: Gateway,
             report: dict, bound: Views) -> tuple[dict[str, Result], bool]:
    source = request.message.source_id
    digest = _digest(request.observation)
    if request.past or request.stage != "populate" or digest != report["inputs"][source]:
        raise ValueError("Unexpected schema population request")
    case: dict = {"input_digest": digest}
    report["cases"][source] = case
    results: dict[str, Result] = {}

    def bind(text: str) -> Result:
        original, expanded, audit = bind_pair(request, schema, text)
        results.update(original=original, expanded=expanded)
        case["shared"] = audit
        return original

    attempt = ReviewAttempt(request.stage)
    result = replace(request, bind=bind).extract(session.client(request.stage, request.message), attempt)
    stop = _record_call(report, attempt, gateway, "shared", source)
    case["extraction"] = attempt.outcome
    if result is None:
        return {}, stop
    for arm, output in results.items():
        bound[arm][source] = output.view
        case[arm] = {
            "stage": request.stage, "input_digest": digest, "reply_sha256": case["shared"]["reply_sha256"],
            "extraction": attempt.outcome, **evidence(output),
        }
    return results, stop


def _screen(results: dict[str, Result], request: DirectDiagnostic, session: Session, gateway: Gateway,
            report: dict, screened: Views, path: Path, *, arms: tuple[str, str] = ARMS) -> bool:
    source = request.message.source_id
    case = report["cases"][source]
    # A changed batch must never inherit a decision, even for an overlapping member ID.
    shared = results[arms[0]].view == results[arms[1]].view
    for arm in arms:
        graph = results[arm].discovery
        if graph is None:
            raise ValueError("Expected bound schema relationships")
        check = ReviewAttempt("verify")
        outcome = TrialOutput()
        outcome.verify_changes(session.client("verify", request.message), check,
                               tuple(r.member_id for r in graph.new_links), graph.observation, graph.screen)
        owner = "shared" if shared else arm
        stop = _record_call(report, check, gateway, owner, source)
        for side in (arms if shared else (arm,)):
            case[side].update(verification=check.outcome, verification_owner=owner)
            if "screened" in outcome.views:
                screened[side][source] = outcome.views["screened"]
                case[side]["decisions"] = [d.model_dump(mode="json") for d in outcome.decisions]
        _save(path, report)
        if stop or shared:
            return stop
    return False


def _loop(batch: dict[str, DirectDiagnostic], schema: BusinessSchema, key: str, opener: OpenerDirector | None,
          report: dict, path: Path, bound: Views, screened: Views) -> None:
    gateway = Gateway(trial.MODEL, EXTRACTION_EFFORT, opener)
    checker = Gateway(trial.MODEL, VERIFICATION_EFFORT, opener)
    producer = Session(trial.MODEL.slug, report["prompts"], key, gateway)
    verifier = Session(trial.MODEL.slug, report["prompts"], key, checker)
    for index, (source, request) in enumerate(batch.items(), 1):
        if request.message.source_id != source:
            raise ValueError("Wrong source in comparison batch")
        start = len(report["attempts"])
        results, stop = _extract(request, schema, producer, gateway, report, bound)
        # Keep the shared typed proposals even if the subsequent verifier is interrupted.
        _save(path, report)
        if results and not stop:
            stop = _screen(results, request, verifier, checker, report, screened, path)
        case = report["cases"][source]
        statuses = [f"{a['arm']} {a['stage']} {a['reason'] or a['outcome']}"
                    for a in report["attempts"][start:]]
        for arm in results:
            statuses.append(f"{arm} {len(case[arm]['relationships'])} links, {len(case[arm]['properties'])} values")
        print(f"{index}/{len(batch)} {source} | {' | '.join(statuses)}", flush=True)
        if stop:
            break


def _field_changes(before: dict, after: dict) -> dict:
    if before.keys() != after.keys():
        raise ValueError("Scalar cohorts do not match")
    changes = {}
    for key, original in before.items():
        left, right = original["values"], after[key]["values"]
        if len(left) != len(right):
            raise ValueError("Different scalar denominators")
        changes[key] = {}
        for name, hits in (("values", {"matched", "citation_differs"}), ("citations", {"matched"})):
            a, b = ({i for i, row in enumerate(rows) if row["verdict"] in hits} for rows in (left, right))
            changes[key][name] = {"added": sorted(b - a), "lost": sorted(a - b)}
    return changes


def _finish(report: dict, cohort: Cohort, questions: list[Question], bound: Views, screened: Views) -> None:
    attempts = report["attempts"]
    report["cost"] = _cost(attempts)
    report["by_stage"] = {s: _cost([a for a in attempts if a["stage"] == s]) for s in ("populate", "verify")}
    arms = report["arms"] = {}
    for arm in ARMS:
        # Project each side into the original evaluator. Billing belongs only to the shared run.
        data = {"cases": {k: {trial.ARM: report["cases"][k][arm]} for k in bound[arm]},
                "attempts": attempts, "assisted_control": report["assisted_control"], "mode": report["mode"]}
        trial._metrics(data, cohort, questions, bound[arm], screened[arm])
        arms[arm] = {k: v for k, v in data.items()
                     if k not in {"cases", "attempts", "assisted_control", "mode", "cost", "by_stage"}}
    report["paired"] = {
        "bound": _paired(cohort, bound, *ARMS), "screened": _paired(cohort, screened, *ARMS),
        "scalars": _field_changes(*(arms[arm]["scalars"]["cases"] for arm in ARMS)),
    }
    report["status"] = "complete" if all(a["status"] == "complete" for a in arms.values()) else "partial"


def _show(report: dict) -> None:
    for stage in ("bound", "screened"):
        group = report["paired"][stage]
        print(f"{stage} on {len(group['compared'])} shared messages")
        for name, m in group["metrics"].items():
            if m:
                links = m["relationships"]
                print(f"  {name} | {m['directed_matches']}/{links['expected']} correct | "
                      f"{m['directed_predictions']} proposed | {links['exact_citation']} exact citations")
    for name, arm in report["arms"].items():
        scalar, graph = arm["scalars"], arm["graph"]
        print(f"{name} | {scalar['matches']}/{scalar['counts'].get('expected', 0)} values | "
              f"{scalar['exact_citations']} exact citations | {graph['correct']}/{graph['expected']} graph answers "
              f"({graph['measured']} measured) | false clearances {graph['false_clearances']}")
    costs = report["cost"]
    print(f"{report['status']} | {costs['dispatches']} calls | {costs['input_tokens']} input tokens | "
          f"{costs['output_tokens']} output tokens | USD {costs['cost_usd']}")


def run(base: Path, *, live: bool = False, opener: OpenerDirector | None = None) -> Path:
    if live and opener is not None:
        raise ValueError("Live runs cannot inject a transport")
    mode = "live" if live else "offline" if opener is None else "controlled"
    version, assets = implementation_digest(), trial._inputs()
    print("Checking archived controls and both binding paths...", flush=True)
    cohort = trial.load(base)
    baseline = trial._baseline(base, cohort)
    control = trial._control(base, cohort, baseline)
    schema = BusinessSchema.parse(trial.SCHEMA.read_text())
    batch = trial._batch(cohort, schema)
    for request in batch.values():
        bind_pair(request, schema, '{"references":[],"values":[]}')
    questions = [Question.model_validate(x) for x in _read(trial.QUESTIONS.read_bytes())["questions"]]
    check_questions(questions, schema, cohort)
    contracts = {"populate": relationship_contract("populate"), "verify": context_contract("verify")}
    report: dict = {
        "mode": mode, "status": "in_progress", "entrypoint": "DirectDiagnostic.extract",
        "implementation": version, "assets": assets, "model": trial.MODEL.slug, "gateway": "OpenRouter",
        "prompts": {k: v.registration_digest for k, v in contracts.items()},
        "wire_schemas": {k: _digest(portable_schema(v.output_schema)) for k, v in contracts.items()},
        "archives": cohort.pins, "offline": baseline, "assisted_control": control,
        "supplied": ["schema", "typed occurrences"], "scalar_verification": "source binding only",
        "sources": {k: m.digest for k, m in cohort.messages.items()}, "labels_sha256": cohort.labels["sha256"],
        "inputs": {k: _digest(r.observation) for k, r in batch.items()},
        "extraction_effort": EXTRACTION_EFFORT, "verification_effort": VERIFICATION_EFFORT,
        "attempts": [], "cases": {},
    }
    print(f"{mode} | {trial.MODEL.slug} | {len(batch)} messages | "
          f"{len(batch)} shared extractions + up to {2*len(batch)} verifier calls in live mode", flush=True)
    path = Path(tempfile.mkdtemp(prefix=f"population-pair-{mode}.", dir=base)) / "comparison.json"
    print("Report path", path, flush=True)
    if live or opener is not None:
        key = _private_key() if live else "controlled"
        if not key or not key.isascii() or not key.isprintable() or any(ch.isspace() for ch in key):
            raise ValueError("Enter only the OpenRouter key without whitespace")
        bound: Views = {arm: {} for arm in ARMS}
        screened: Views = {arm: {} for arm in ARMS}
        _save(path, report)
        _loop(batch, schema, key, opener, report, path, bound, screened)
        _finish(report, cohort, questions, bound, screened)
    else:
        report.update(status="offline_complete", cost=_cost([]))
    if (version != implementation_digest() or assets != trial._inputs()
            or cohort.messages != _messages() or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Inputs changed during the run")
    _save(path, report)
    if "arms" in report:
        _show(report)
    else:
        print("Offline preflight complete | zero provider calls")
    print("Report saved to", path, flush=True)
    if report["status"] == "partial":
        raise SystemExit("Partial comparison. Inspect the saved attempt reasons and exclusions.")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--live", action="store_true", help="Call Luna with a private OpenRouter key")
    args = parser.parse_args()
    try:
        run(args.directory, live=args.live)
    except ValueError as error:
        raise SystemExit(str(error)) from None

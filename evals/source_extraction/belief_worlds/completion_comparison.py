"""Direct Luna completion on the frozen repaired controls. Default to an offline archive proxy."""

from __future__ import annotations

import argparse
import tempfile
from collections import Counter
from pathlib import Path
from urllib.request import OpenerDirector

from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt
from memorii.core.semantic_ingestion.context_prompts import context_contract
from memorii.core.semantic_ingestion.relationship_prompts import (
    PopulationReply,
    relationship_contract,
)
from memorii.core.semantic_ingestion.schema_population import BusinessSchema
from run_belief_world_jury import _private_key

from . import population_trial as trial
from .candidate_inputs import ROOT, _read
from .diagnostic_archive import Cohort, load
from .diagnostic_requests import Result, evidence
from .diagnostic_runner import DEFAULT_DIRECTORY, Views, _paired
from .discovery_session import _digest, implementation_digest
from .extraction_openrouter import (
    EXTRACTION_EFFORT,
    VERIFICATION_EFFORT,
    Gateway,
    portable_schema,
)
from .model_comparison import _cost
from .offline_comparison import _pinned, _sample
from .population_diagnostics import ARCHIVE, _controls, _rebind
from .population_graph import Question, check_questions, graph_report
from .population_pair import _record_call, _screen
from .population_replay import PIN, View, _measure, _restore
from .relationship_completion import STAGE, Completion
from .situation_comparison import Session, _labels, _messages
from .syntax_comparison import _baseline
from .type_comparison import _save

SYNTAX = ROOT / "completion_syntax_archive.json"
CONTROL = "repaired"


def _archive(base: Path, pin: dict) -> dict:
    saved = _read(_pinned(base / pin["comparison"], pin["sha256"]))
    if "producer" in pin and saved["implementation"] != pin["producer"]:
        raise ValueError("Different archived implementation")
    return saved


def _proxy(previous: dict, saved: dict, plans: dict[str, Completion]) -> dict[str, PopulationReply]:
    if (previous["mode"] != "live" or previous["status"] != "complete"
            or list(previous["cases"]) != list(plans)
            or any(previous[k] != saved[k] for k in (
                "inputs", "sources", "assets", "archives", "labels_sha256", "prompts", "model"))):
        raise ValueError("Prior population used different inputs")
    replies = {}
    for k, plan in plans.items():
        case = previous["cases"][k][trial.ARM]
        if case["input_digest"] != _digest(plan.request.observation):
            raise ValueError("Prior request differs from the replay")
        sample = _sample(plan.request.message, case)
        reply = _restore(plan.compiler, sample.result, case["properties"])
        rebound = _rebind(plan.request, reply)
        if (rebound.view.entities != plan.control.view.entities
                or rebound.view.relationships != sample.result.relationships
                or rebound.details["properties"] != case["properties"]):
            raise ValueError("Earlier response failed to reproduce")
        replies[k] = reply
    return replies


def _coverage(cohort: Cohort, plans: dict[str, Completion], control: dict) -> dict:
    # Scoring only. No label or score is passed to the planner, binder or renderer.
    counts: Counter = Counter()
    for message in cohort.labels["messages"]:
        k = message["id"]
        plan = plans[k]
        offered = {(p.owner, p.target): {plan.compiler.fields[s-1].name for s in p.slots}
                   for page in plan.pages for p in page}
        expected = message["expected"]
        ordered = sorted(expected["entities"], key=lambda e: (e["mention"]["start"], e["mention"]["end"]))
        positions = {e["id"]: i for i, e in enumerate(ordered, 1)}
        for edge, row in zip(expected["relationships"], control["cases"][k]["relationships"], strict=True):
            if row["verdict"] == "missing_relationship":
                pair = positions[edge["subject_id"]], positions[edge["object_id"]]
                counts["missing"] += 1
                counts["offered"] += int(edge["predicate"] in offered.get(pair, set()))
        counts.update(pairs=len(offered), fields=sum(map(len, offered.values())), pages=len(plan.pages),
                      sources_with_pairs=int(bool(plan.pages)))
    return dict(counts)


def _pages(plan: Completion) -> list[dict]:
    pages = []
    for i in range(len(plan.pages)):
        probe = plan.diagnostic(i)
        probe.check()
        pages.append({"input_digest": _digest(probe.observation), "pairs": probe.observation["pairs"]})
    return pages


def _preflight(base: Path, report: dict) -> tuple[Cohort, list[Question], dict[str, Completion]]:
    pins = report["archives"]
    saved = _archive(base, pins["paired"])
    syntax = _archive(base, pins["syntax"])
    cohort = load(base)
    if (saved["offline"] != _baseline(base, cohort) or syntax["sources"] != saved["sources"]
            or list(syntax["parser"]["inputs"]) != list(cohort.messages)):
        raise ValueError("Control or syntax source mismatch")
    schema = BusinessSchema.parse(trial.SCHEMA.read_text())
    questions = [Question.model_validate(q) for q in _read(trial.QUESTIONS.read_bytes())["questions"]]
    check_questions(questions, schema, cohort)
    batch = trial._batch(cohort, schema)
    baseline = _controls(saved, cohort, batch, schema, questions)
    plans = {}
    for k, request in batch.items():
        plan = plans[k] = Completion.prepare(request, schema, baseline[k], syntax["parser"]["inputs"][k]["hints"])
        report["cases"][k] = {"pages": _pages(plan), CONTROL: evidence(baseline[k]),
                              "control_reply_sha256": saved["cases"][k]["shared"]["reply_sha256"]}
    original = saved["arms"]["expanded"]
    report.update(sources=saved["sources"], inputs=saved["inputs"], labels_sha256=saved["labels_sha256"],
                  coverage=_coverage(cohort, plans, original["stages"]["bound"]),
                  frozen_metrics=original["stages"]["bound"]["metrics"])
    return cohort, questions, plans


def _loop(plans: dict[str, Completion], report: dict, path: Path, arm: str, bound: Views, screened: Views,
          proxy: dict[str, PopulationReply] | None, opener: OpenerDirector | None) -> None:
    gateway = Gateway(trial.MODEL, EXTRACTION_EFFORT, opener)
    checker = Gateway(trial.MODEL, VERIFICATION_EFFORT, opener)
    key = _private_key() if report["mode"] == "live" else "controlled"
    if not key or not key.isascii() or not key.isprintable() or any(ch.isspace() for ch in key):
        raise ValueError("Enter only the OpenRouter key without whitespace")
    producer = Session(trial.MODEL.slug, report["prompts"], key, gateway)
    verifier = Session(trial.MODEL.slug, report["prompts"], key, checker)
    for index, (source, plan) in enumerate(plans.items(), 1):
        case = report["cases"][source]
        results: list[Result] = []
        for i, page in enumerate(case["pages"]):
            request = plan.diagnostic(i)
            if _digest(request.observation) != page["input_digest"] or request.message.source_id != source:
                raise ValueError("Completion request changed")
            if proxy is not None:
                result = request.bind(plan.archived_choices(i, proxy[source]).model_dump_json())
                page["outcome"] = "archive_proxy"
            else:
                attempt = ReviewAttempt(STAGE)
                result = request.extract(producer.client(STAGE, request.message), attempt)
                stop = _record_call(report, attempt, gateway, arm, source)
                report["attempts"][-1].update(page=i+1, input_digest=page["input_digest"])
                page["outcome"] = attempt.outcome
                if result is None:
                    page["reason"] = attempt.reason
                    _save(path, report)
                    print(f"{index}/{len(plans)} {source} | page {i+1} {attempt.outcome} {attempt.reason}", flush=True)
                    if stop:
                        return
                    break
            results.append(result)
            page["binding"] = evidence(result)
            if proxy is None:
                _save(path, report)
        if len(results) != len(plan.pages):
            continue
        if len(plan.seed.references) + sum(len(r.view.relationships) for r in results) > 48:
            case["excluded"] = "population_reference_limit"
            _save(path, report)
            print(f"{index}/{len(plans)} {source} | reference limit exceeded", flush=True)
            continue
        candidate = plan.merge(results)
        bound[arm][source] = candidate.view
        case[arm] = evidence(candidate)
        if proxy is None:
            _save(path, report)
            if _screen({CONTROL: plan.control, arm: candidate}, plan.request, verifier, checker, report,
                       screened, path, arms=(CONTROL, arm)):
                return
        print(f"{index}/{len(plans)} {source} | {len(plan.pages)} pages | "
              f"{len(plan.seed.references)} -> {len(candidate.view.relationships)} bound", flush=True)


def _finish(report: dict, cohort: Cohort, questions: list[Question], arm: str, bound: Views, screened: Views) -> None:
    attempts = report["attempts"]
    totals: Counter = Counter()
    for case in report["cases"].values():
        for page in case["pages"]:
            if "binding" in page:
                binding = page["binding"]
                totals.update(proposed=len(binding["answer"]["references"]),
                              abstained=len(binding["answer"]["abstain"]),
                              bound=len(binding["relationships"]),
                              evidence_edits=len(binding["repair"]["edits"]))
                totals.update(reason for row in binding["binding"]["rows"] for reason in row["reasons"])
            else:
                totals["unmeasured_pairs"] += len(page["pairs"])
    report["page_results"] = dict(totals)
    report["cost"] = _cost(attempts)
    report["by_stage"] = {s: _cost([a for a in attempts if a["stage"] == s]) for s in (STAGE, "verify")}
    report["paired"] = {"bound": _paired(cohort, bound, CONTROL, arm)}
    report["arms"] = {}
    for name, views in bound.items():
        fields = {k: report["cases"][k][name]["properties"] for k in views}
        data = _measure(cohort, {k: View(v, fields[k]) for k, v in views.items()}, questions)
        report["arms"][name] = data
        if report["mode"] != "offline":
            data["verification"] = _paired(cohort, {"bound": views, "screened": screened[name]}, "bound", "screened")
            data["screened_graph"] = graph_report(cohort, screened[name], fields, questions)
    if report["mode"] != "offline":
        report["paired"]["screened"] = _paired(cohort, screened, CONTROL, arm)
    if report["arms"][CONTROL]["links"]["metrics"] != report["frozen_metrics"]:
        raise ValueError("Repaired control changed")
    report["status"] = "partial" if any(x["excluded"] for x in report["paired"].values()) else "complete"


def _show(report: dict) -> None:
    print("Completion decisions", report["page_results"])
    for stage, paired in report["paired"].items():
        print(f"{stage} | {len(paired['compared'])} paired | excluded {paired['excluded']}")
        for name, m in paired["metrics"].items():
            if m:
                print(f"  {name} | {m['directed_matches']}/{m['relationships']['expected']} correct | "
                      f"{m['directed_predictions']} predictions | {m['relationships']['exact_citation']} exact")
    for name, row in report["arms"].items():
        g = row["graph"]
        print(f"{name} | {g['correct']}/{g['expected']} graph answers ({g['measured']} measured) | "
              f"false clearances {g['false_clearances']}")
    cost = report["cost"]
    print(f"{report['status']} | {cost['dispatches']} calls | {cost['input_tokens']} input tokens | "
          f"{cost['output_tokens']} output tokens | USD {cost['cost_usd']}")


def run(base: Path, *, live: bool = False, opener: OpenerDirector | None = None) -> Path:
    if live and opener is not None:
        raise ValueError("Live runs cannot inject a transport")
    mode = "live" if live else "controlled" if opener is not None else "offline"
    arm = "archive_proxy" if mode == "offline" else "completion"
    pins = {"paired": _read(ARCHIVE.read_bytes()), "syntax": _read(SYNTAX.read_bytes())}
    if mode == "offline":
        pins["proxy"] = _read(PIN.read_bytes())
    contracts = {STAGE: relationship_contract(STAGE), "verify": context_contract("verify")}
    report: dict = {
        "mode": mode, "status": "in_progress", "entrypoint": "DirectDiagnostic.extract",
        "implementation": implementation_digest(), "assets": trial._inputs(), "archives": pins,
        "model": trial.MODEL.slug, "gateway": "OpenRouter",
        "extraction_effort": EXTRACTION_EFFORT, "verification_effort": VERIFICATION_EFFORT,
        "prompts": {k: v.registration_digest for k, v in contracts.items()},
        "wire_schemas": {k: _digest(portable_schema(v.output_schema)) for k, v in contracts.items()},
        "scope": "Supplied typed mentions and schema. Offline reuses earlier proposals, with no completion votes.",
        "attempts": [], "cases": {},
    }
    print("Replaying the pinned repaired control and checking completion requests...", flush=True)
    cohort, questions, plans = _preflight(base, report)
    proxy = _proxy(_archive(base, pins["proxy"]), _archive(base, pins["paired"]), plans) if mode == "offline" else None
    print(f"{mode} | {len(plans)} messages | {report['coverage']}", flush=True)
    if mode == "offline":
        print("Proxy only. Reusing earlier bound proposals without new model decisions.", flush=True)
    else:
        print(f"{report['coverage']['pages']} completion requests plus up to two screens per message", flush=True)
    path = Path(tempfile.mkdtemp(prefix=f"relationship-completion-{mode}.", dir=base)) / "comparison.json"
    print("Report path", path, flush=True)
    bound: Views = {CONTROL: {k: p.control.view for k, p in plans.items()}, arm: {}}
    screened: Views = {CONTROL: {}, arm: {}}
    _save(path, report)
    _loop(plans, report, path, arm, bound, screened, proxy, opener)
    _finish(report, cohort, questions, arm, bound, screened)
    if (report["implementation"] != implementation_digest() or report["assets"] != trial._inputs()
            or cohort.messages != _messages() or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Inputs changed during the run")
    _save(path, report)
    _show(report)
    print("Report saved to", path, flush=True)
    if report["status"] == "partial":
        raise SystemExit("Partial comparison. Inspect attempt reasons and excluded sources.")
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

"""Run two independent direct extraction tasks on three models, offline unless --live."""
from __future__ import annotations

import argparse
import tempfile
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from urllib.request import OpenerDirector

from memorii.core.semantic_ingestion.context_prompts import context_contract
from memorii.core.semantic_ingestion.relationship_prompts import relationship_contract
from run_belief_world_jury import _private_key

from .context_run import attempt_cost
from .diagnostic_archive import Cohort, load, score
from .diagnostic_requests import DirectDiagnostic, fixed_request
from .diagnostic_runner import DEFAULT_DIRECTORY, Views, _execute, _paired
from .discovery_session import _digest, implementation_digest
from .extraction_openrouter import (
    EXTRACTION_EFFORT,
    MODELS,
    VERIFICATION_EFFORT,
    VERIFIER,
    Gateway,
    portable_schema,
)
from .situation_comparison import Session, _labels, _messages
from .syntax_annotations import unannotated
from .syntax_comparison import _baseline
from .type_comparison import _save

TASKS = ("current", "E2")
ARMS = {f"{task}_{name}": (task, name) for task in TASKS for name in MODELS}
Batch = dict[str, dict[str, DirectDiagnostic]]


def _contracts() -> tuple[dict, dict]:
    contracts = {"syntax": relationship_contract("syntax"), "guided": relationship_contract("guided"),
                 "verify": context_contract("verify")}
    return ({s: c.registration_digest for s, c in contracts.items()},
            {s: _digest(portable_schema(c.output_schema)) for s, c in contracts.items()})


def _prepare(cohort: Cohort) -> tuple[Batch, dict]:
    batch: Batch = {}
    digests = {}
    for key, message in cohort.messages.items():
        group = {"current": unannotated(message, cohort.domain), "E2": fixed_request("E2", cohort.reviews[key])}
        for request in group.values():
            if request.message != message or request.past:
                raise ValueError("Expected only the current source")
            request.check()
        batch[key] = group
        digests[key] = {task: _digest(req.observation) for task, req in group.items()}
    return batch, digests


def _loop(batch: Batch, report: dict, output: Path, bound: Views, screened: Views,
          key: str, opener: OpenerDirector | None) -> None:
    clients = {name: Gateway(model, EXTRACTION_EFFORT, opener) for name, model in MODELS.items()}
    checker = Gateway(MODELS[VERIFIER], VERIFICATION_EFFORT, opener)
    verifier = Session(checker.model.slug, report["prompts"], key, checker)
    attempts = report["attempts"]
    names = tuple(ARMS)
    for n, (source, group) in enumerate(batch.items()):
        rows = report["cases"][source] = {}
        start = n % len(names)
        for arm in names[start:] + names[:start]:
            task, name = ARMS[arm]
            req = group[task]
            if req.message.source_id != source or _digest(req.observation) != report["inputs"][source][task]:
                raise ValueError("Request changed after preflight")
            gateway = clients[name]
            session = Session(gateway.model.slug, report["prompts"], key, gateway)
            rows[arm] = {}
            first = len(attempts)
            stop = _execute(req, session, report, arm, bound, screened, verifier=verifier)
            for attempt in attempts[first:]:
                client = checker if attempt["stage"] == "verify" else gateway
                attempt["model"] = client.model.slug
                if attempt["dispatched"]:
                    receipt, = client.receipts
                    client.receipts.clear()
                    attempt["gateway"] = receipt
                    if "error" in receipt:
                        attempt["reason"] = receipt["error"]
                if attempt["outcome"] not in ("completed", "no_candidates"):
                    print(f"{source} | {arm} | {attempt['stage']} | {attempt['outcome']} | "
                          f"{attempt['reason']}", flush=True)
            if stop:
                _save(output, report)
                return
        _save(output, report)
        print(f"{n+1}/{len(batch)} {source} | {sum(source in v for v in bound.values())}/6 extracted | "
              f"{sum(source in v for v in screened.values())}/6 screened | "
              f"{sum(x['dispatched'] for x in attempts)} calls", flush=True)


def _cost(rows: list[dict]) -> dict:
    sent = [x for x in rows if x["dispatched"]]
    costs = [x["gateway"].get("cost_usd") for x in sent]
    return {**attempt_cost(rows), "cost_usd": sum(costs) if None not in costs else None,
            "missing_costs": costs.count(None), "elapsed_seconds": sum(x["elapsed_seconds"] for x in sent),
            "outcomes": dict(Counter(x["outcome"] for x in rows))}


def _finish(cohort: Cohort, report: dict, bound: Views, screened: Views) -> None:
    report["cost"] = _cost(report["attempts"])
    report["by_arm"] = {}
    report["verification"] = {}
    report["before_binding"] = {}
    for arm, (task, _) in ARMS.items():
        rows = [a for a in report["attempts"] if a["arm"] == arm]
        report["by_arm"][arm] = {
            **_cost(rows), "extraction": _cost([a for a in rows if a["stage"] != "verify"]),
            "verification": _cost([a for a in rows if a["stage"] == "verify"]),
        }
        report["verification"][arm] = _paired(
            cohort, {"bound": bound[arm], "screened": screened[arm]}, "bound", "screened",
        )
        if task == "E2":
            totals: Counter = Counter()
            for source in bound[arm]:
                totals.update(report["cases"][source][arm]["before_binding"])
            report["before_binding"][arm] = dict(totals)

    report["stages"], report["paired"], report["common"] = {}, {}, {}
    for stage, views in (("bound", bound), ("screened", screened)):
        report["stages"][stage] = {arm: score(cohort.labels, cohort.messages, view) for arm, view in views.items()}
        report["paired"][stage] = {}
        report["common"][stage] = {}
        for task in TASKS:
            names = [arm for arm, (kind, _) in ARMS.items() if kind == task]
            shared = [k for k in cohort.messages if all(k in views[a] for a in names)]
            metrics = {}
            for arm in names:
                full = report["stages"][stage][arm]
                subset = full if shared == full["compared"] else score(
                    cohort.labels, cohort.messages, {k: views[arm][k] for k in shared},
                )
                metrics[arm] = subset.get("metrics")
                if arm != names[0]:
                    report["paired"][stage][arm] = _paired(cohort, views, names[0], arm)
            report["common"][stage][task] = {
                "compared": shared, "excluded": [k for k in cohort.messages if k not in shared], "metrics": metrics,
            }
    missing = any(v["excluded"] for stage in report["stages"].values() for v in stage.values())
    report["status"] = "partial" if missing else "complete"


def _show(report: dict) -> None:
    for stage, groups in report.get("common", {}).items():
        for task, group in groups.items():
            print(f"{stage} | {task} | {len(group['compared'])} shared sources")
            for arm, m in group["metrics"].items():
                if not m:
                    print(arm, "unmeasured")
                    continue
                entities = ("mentions and types supplied" if task == "E2" else
                            f"{m['entities']['exact_span']}/{m['entities']['expected']} spans, {m['typed_matches']} typed")
                print(f"  {arm} | {entities} | {m['directed_matches']}/{m['relationships']['expected']} directed"
                      f" | {m['relationships']['exact_citation']} exact citations")
    for arm, cost in report.get("by_arm", {}).items():
        price = cost["cost_usd"]
        amount = "unknown" if price is None else f"${price:.4f}"
        print(f"{arm} | {cost['dispatches']} calls | {cost['input_tokens']} in | {cost['output_tokens']} out"
              f" | {cost['elapsed_seconds']:.1f}s | {amount}")


def run(base: Path, *, live: bool = False, opener: OpenerDirector | None = None) -> Path:
    if live and opener is not None:
        raise ValueError("Live runs cannot inject a transport")
    mode = "live" if live else "offline" if opener is None else "controlled"
    version = implementation_digest()
    prompts, schemas = _contracts()
    print("Checking E0 and both direct inputs...", flush=True)
    cohort = load(base)
    baseline = _baseline(base, cohort)
    batch, inputs = _prepare(cohort)
    planned = len(batch) * len(ARMS)
    print(f"{mode} | {len(batch)} sources | {planned} extractions + up to {planned} fixed Luna checks", flush=True)
    print("Models", ", ".join(model.slug for model in MODELS.values()), flush=True)
    report: dict = {
        "status": "in_progress", "mode": mode, "entrypoint": "DirectDiagnostic.extract",
        "implementation": version, "prompts": prompts, "wire_schemas": schemas, "gateway": "OpenRouter",
        "models": {name: asdict(model) for name, model in MODELS.items()}, "verifier": VERIFIER,
        "extraction_effort": EXTRACTION_EFFORT, "verification_effort": VERIFICATION_EFFORT,
        "tasks": {"current": "unannotated source and domain", "E2": "supplied mentions and types, no pairs"},
        "arms": {a: {"task": task, "model": name} for a, (task, name) in ARMS.items()},
        "domain": cohort.domain, "sources": {k: m.digest for k, m in cohort.messages.items()},
        "labels_sha256": cohort.labels["sha256"], "archives": cohort.pins,
        "offline": baseline, "inputs": inputs, "attempts": [], "cases": {},
    }
    output = Path(tempfile.mkdtemp(prefix=f"models-{mode}.", dir=base)) / "comparison.json"
    print("Report path", output, flush=True)
    _save(output, report)
    if live or opener is not None:
        key = _private_key() if live else "controlled"
        if not key.isascii() or not key.isprintable() or any(ch.isspace() for ch in key):
            raise ValueError("Enter only the key, without whitespace")
        bound: Views = {arm: {} for arm in ARMS}
        screened: Views = {arm: {} for arm in ARMS}
        _loop(batch, report, output, bound, screened, key, opener)
        _finish(cohort, report, bound, screened)
    else:
        report.update(status="offline_complete", cost=_cost([]), pending_live=list(ARMS))
    if (version != implementation_digest() or _contracts() != (prompts, schemas)
            or cohort.messages != _messages() or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Comparison inputs changed during the run")
    _save(output, report)
    _show(report)
    print(f"{report['status']} | {report['cost']['dispatches']} calls")
    print("Report saved to", output, flush=True)
    if report["status"] == "partial":
        raise SystemExit("Partial comparison. Inspect excluded messages and attempt reasons.")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--live", action="store_true", help="Use the private OpenRouter key to run the full cohort")
    args = parser.parse_args()
    try:
        run(args.directory, live=args.live)
    except ValueError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()

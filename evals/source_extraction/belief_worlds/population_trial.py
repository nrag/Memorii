"""Direct Luna trial with supplied typed occurrences and a fixed, value-free business schema."""
from __future__ import annotations

import argparse
import tempfile
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from urllib.request import OpenerDirector

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
)
from memorii.core.semantic_ingestion.context_prompts import context_contract
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    relationship_contract,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)
from run_belief_world_jury import _private_key

from .candidate_inputs import ROOT, _read
from .diagnostic_archive import Cohort, load, score
from .diagnostic_requests import DirectDiagnostic, Result
from .diagnostic_runner import DEFAULT_DIRECTORY, Views, _execute, _paired
from .discovery_session import _digest, implementation_digest
from .extraction_openrouter import (
    EXTRACTION_EFFORT,
    MODELS,
    VERIFICATION_EFFORT,
    Gateway,
    portable_schema,
)
from .model_comparison import _cost
from .offline_comparison import _pinned
from .population_graph import Question, check_questions, field_scores, graph_report
from .situation_comparison import Session, _labels, _messages
from .syntax_comparison import _baseline
from .type_comparison import _save

ARM = "population"
SCHEMA = ROOT / "equipment_rental_schema.json"
QUESTIONS = ROOT / "equipment_rental_questions.json"
CONTROL = ROOT / "population_archive.json"
MODEL = MODELS["luna"]


def _inputs() -> dict:
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in (SCHEMA, QUESTIONS, CONTROL)}


def _control(base: Path, cohort: Cohort, baseline: dict) -> dict:
    pin = _read(CONTROL.read_bytes())
    previous = _read(_pinned(base / pin["comparison"], pin["sha256"]))
    if (previous["mode"] != "live" or previous["models"]["luna"]["slug"] != MODEL.slug
            or previous["extraction_effort"] != EXTRACTION_EFFORT or previous["offline"] != baseline
            or previous["labels_sha256"] != cohort.labels["sha256"]
            or previous["sources"] != {k: m.digest for k, m in cohort.messages.items()}
            or previous["prompts"]["guided"] != relationship_contract("guided").registration_digest
            or previous["prompts"]["verify"] != context_contract("verify").registration_digest):
        raise ValueError("Mismatched historical assisted comparison")
    return {stage: previous["stages"][stage]["E2_luna"] for stage in ("bound", "screened")}


def _request(message: SourceMessage, mentions: tuple[CatalogueMention, ...], schema: BusinessSchema) -> DirectDiagnostic:
    compiler = SchemaPopulation.prepare(message, mentions, schema)

    def bind(text: str) -> Result:
        result = compiler.bind(text)
        props = [{**asdict(p), "value": p.value.model_dump(), "evidence": p.evidence.model_dump()}
                 for p in result.properties]
        return Result(result.discovery.combined, result.discovery, {
            "properties": props, "rejections": list(result.rejections),
            "proposed_references": result.proposed_references, "proposed_values": result.proposed_values,
        })

    return DirectDiagnostic(message, "populate", compiler.observation(), bind)


def _batch(cohort: Cohort, schema: BusinessSchema) -> dict[str, DirectDiagnostic]:
    requests = {}
    for key, message in cohort.messages.items():
        catalogue = cohort.reviews[key].typed
        if catalogue.message != message or message.source_id != key:
            raise ValueError("Supplied catalogue is from another source")
        rows = catalogue.observation()["mentions"]
        if not isinstance(rows, list):
            raise TypeError("Expected a typed mention catalogue")
        mentions = tuple(CatalogueMention(quote=m["quote"], occurrence=m["occurrence"], label=m["label"])
                         for m in rows)
        request = _request(message, mentions, schema)
        request.check()
        requests[key] = request
    return requests


def _run_requests(batch: dict[str, DirectDiagnostic], key: str, opener: OpenerDirector | None,
                  report: dict, path: Path, bound: Views, screened: Views) -> None:
    gateway = Gateway(MODEL, EXTRACTION_EFFORT, opener)
    checker = Gateway(MODEL, VERIFICATION_EFFORT, opener)
    session = Session(MODEL.slug, report["prompts"], key, gateway)
    verifier = Session(MODEL.slug, report["prompts"], key, checker)
    attempts = report["attempts"]
    for i, (source, req) in enumerate(batch.items(), 1):
        if req.past or _digest(req.observation) != report["inputs"][source]:
            raise ValueError("Population input changed after preflight")
        report["cases"][source] = {ARM: {}}
        start = len(attempts)
        stop = _execute(req, session, report, ARM, bound, screened, verifier=verifier)
        for a in attempts[start:]:
            a["model"] = MODEL.slug
            if a["dispatched"]:
                client = checker if a["stage"] == "verify" else gateway
                receipt, = client.receipts
                client.receipts.clear()
                a["gateway"] = receipt
                if "error" in receipt:
                    a["reason"] = receipt["error"]
        case = report["cases"][source][ARM]
        _save(path, report)
        status = " | ".join(f"{x['stage']} {x['reason'] or x['outcome']}" for x in attempts[start:])
        print(f"{i}/{len(batch)} {source} | {status} | {len(case.get('relationships', []))} links | "
              f"{len(case.get('properties', []))} values", flush=True)
        if stop:
            break


def _metrics(report: dict, cohort: Cohort, questions: list[Question],
             bound: dict[str, ExtractionResult], screened: dict[str, ExtractionResult]) -> None:
    rows = report["cases"]
    fields = {k: rows[k][ARM]["properties"] for k in bound}
    report["stages"] = {name: score(cohort.labels, cohort.messages, view)
                        for name, view in (("bound", bound), ("screened", screened))}
    report["verification"] = _paired(cohort, {"bound": bound, "screened": screened}, "bound", "screened")
    report["scalars"] = field_scores(cohort, fields)
    report["graph"] = graph_report(cohort, bound, fields, questions)
    report["screened_graph"] = graph_report(cohort, screened, fields, questions)
    report["comparison"] = {}
    for stage, view in (("bound", bound), ("screened", screened)):
        previous = report["assisted_control"][stage]
        shared = {k: v for k, v in view.items() if k in previous["compared"]}
        trial = score(cohort.labels, cohort.messages, shared)
        report["comparison"][stage] = {
            "compared": trial["compared"], "excluded": trial["excluded"],
            "control": previous["metrics"] if trial["compared"] == previous["compared"] else None,
            "population": trial.get("metrics"),
        }
    totals: Counter = Counter()
    for k in bound:
        case = rows[k][ARM]
        totals.update({"proposed_references": case["proposed_references"],
                       "proposed_values": case["proposed_values"],
                       "bound_references": len(case["relationships"]), "bound_values": len(fields[k])})
        totals.update(r.split("/")[-1] for r in case["rejections"])
        totals.update(reason for link in case["binding"]["rows"] for reason in link["reasons"])
    report["binding"] = dict(totals)
    report["cost"] = _cost(report["attempts"])
    report["by_stage"] = {stage: _cost([x for x in report["attempts"] if x["stage"] == stage])
                          for stage in ("populate", "verify")}
    report["status"] = "complete" if len(bound) == len(screened) == len(cohort.messages) else "partial"
    metrics = report["stages"]["bound"].get("metrics", {})
    graph, values = report["graph"], report["scalars"]
    checks = {
        "field_precision": (values["precision"], 0.95), "field_recall": (values["recall"], 0.9),
        "relationship_precision": (metrics.get("directed_precision"), 0.95),
        "relationship_recall": (metrics.get("directed_recall"), 0.9),
        "graph_answers": (graph["accuracy"], 0.95),
    }
    report["targets"] = {name: {"actual": v, "minimum": m, "met": v is not None and v >= m}
                         for name, (v, m) in checks.items()}
    report["targets"]["false_clearances"] = {"actual": graph["false_clearances"], "maximum": 0,
                                            "met": graph["false_clearances"] == 0}
    report["live_targets_met"] = (report["mode"] == "live" and report["status"] == "complete"
                                  and all(v["met"] for v in report["targets"].values()))


def _show(report: dict) -> None:
    for stage, view in report.get("stages", {}).items():
        if "metrics" in view:
            m = view["metrics"]
            print(f"{stage} on {len(view['compared'])} messages | {m['directed_matches']}/"
                  f"{m['relationships']['expected']} relationships | {m['relationships']['exact_citation']} citations")
    if "graph" in report:
        graph, values = report["graph"], report["scalars"]
        print(f"Scalar matches {values['matches']}/{values['counts'].get('expected', 0)} | "
              f"graph answers {graph['correct']}/{graph['expected']} ({graph['measured']} measured) | "
              f"false clearances {graph['false_clearances']}")
        print("Live targets met", report["live_targets_met"])
    print(f"{report['status']} | {report['cost']['dispatches']} calls | USD {report['cost']['cost_usd']}")


def run(base: Path, *, live: bool = False, opener: OpenerDirector | None = None) -> Path:
    if live and opener is not None:
        raise ValueError("Live runs cannot inject a transport")
    mode = "live" if live else "offline" if opener is None else "controlled"
    version, assets = implementation_digest(), _inputs()
    contracts = {"populate": relationship_contract("populate"), "verify": context_contract("verify")}
    print("Checking the historical controls and rendering each direct input...", flush=True)
    cohort = load(base)
    baseline = _baseline(base, cohort)
    control = _control(base, cohort, baseline)
    schema = BusinessSchema.parse(SCHEMA.read_text())
    batch = _batch(cohort, schema)
    questions = [Question.model_validate(x) for x in _read(QUESTIONS.read_bytes())["questions"]]
    check_questions(questions, schema, cohort)
    report: dict = {
        "mode": mode, "status": "in_progress", "entrypoint": "DirectDiagnostic.extract",
        "implementation": version, "assets": assets, "model": MODEL.slug, "gateway": "OpenRouter",
        "prompts": {k: v.registration_digest for k, v in contracts.items()},
        "wire_schemas": {k: _digest(portable_schema(v.output_schema)) for k, v in contracts.items()},
        "archives": cohort.pins, "offline": baseline, "assisted_control": control,
        "supplied": ["schema", "typed occurrences"], "scalar_verification": "source binding only",
        "sources": {k: m.digest for k, m in cohort.messages.items()}, "labels_sha256": cohort.labels["sha256"],
        "inputs": {k: _digest(r.observation) for k, r in batch.items()},
        "attempts": [], "cases": {},
    }
    print(f"{mode} | {MODEL.slug} | {len(batch)} messages | "
          f"{sum(not q.guard_only for q in questions)} graph questions | "
          f"{sum(q.clearance for q in questions)} clearance checks | "
          f"up to {2*len(batch)} live calls", flush=True)
    path = Path(tempfile.mkdtemp(prefix=f"population-{mode}.", dir=base)) / "comparison.json"
    print("Report path", path, flush=True)
    if live or opener is not None:
        key = _private_key() if live else "controlled"
        if not key or not key.isascii() or not key.isprintable() or any(ch.isspace() for ch in key):
            raise ValueError("Enter only the OpenRouter key without whitespace")
        bound: Views = {ARM: {}}
        screened: Views = {ARM: {}}
        _save(path, report)
        _run_requests(batch, key, opener, report, path, bound, screened)
        _metrics(report, cohort, questions, bound[ARM], screened[ARM])
    else:
        report.update(status="offline_complete", cost=_cost([]))
    if (version != implementation_digest() or assets != _inputs()
            or cohort.messages != _messages() or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Inputs changed during the run")
    _save(path, report)
    _show(report)
    print("Report saved to", path, flush=True)
    if report["status"] == "partial":
        raise SystemExit("Partial comparison. Inspect the saved attempt reasons and exclusions.")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--live", action="store_true", help="Call Luna using the private OpenRouter key")
    args = parser.parse_args()
    try:
        run(args.directory, live=args.live)
    except ValueError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()

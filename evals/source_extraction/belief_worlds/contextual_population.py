"""Populate a business schema using predicted contextual mentions, with paired source repair."""

from __future__ import annotations

import argparse
import tempfile
from dataclasses import replace
from pathlib import Path
from urllib.request import OpenerDirector

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt, TrialOutput
from memorii.core.semantic_ingestion.context_prompts import (
    Verification,
    context_contract,
)
from memorii.core.semantic_ingestion.context_review import ReviewDecision
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.participant_typing import _view
from memorii.core.semantic_ingestion.relationship_candidates import Discovery
from memorii.core.semantic_ingestion.relationship_prompts import relationship_contract
from memorii.core.semantic_ingestion.schema_population import BusinessSchema
from run_belief_world_jury import _private_key

from . import population_trial as trial
from .candidate_inputs import _read
from .contextual_archive import REPORT_SHA256
from .contextual_mentions import ARMS, catalogue, inputs
from .contextual_projection import PIN, assisted_replies, project
from .contextual_scores import show, summarize
from .diagnostic_archive import Cohort, load
from .diagnostic_requests import DirectDiagnostic, Result, evidence
from .diagnostic_runner import DEFAULT_DIRECTORY, Views
from .discovery_session import _digest, implementation_digest
from .extraction_openrouter import (
    EXTRACTION_EFFORT,
    VERIFICATION_EFFORT,
    Gateway,
    portable_schema,
)
from .participant_comparison import _record_view
from .population_binding import _compiler, bind_pair
from .population_graph import Question, check_questions
from .population_pair import _record_call
from .situation_comparison import Session, _labels, _messages
from .type_comparison import _save

Batch = dict[str, dict[str, tuple[DirectDiagnostic | None, list[str]]]]


def prepare(cohort: Cohort, views: Views, schema: BusinessSchema, report: dict) -> Batch:
    batch: Batch = {}
    for source, message in cohort.messages.items():
        groups = batch[source] = {}
        case = report["cases"][source] = {}
        for arm in ARMS:
            view = views[arm][source]
            _record_view(case, arm, view)
            rows = catalogue(message, view)
            req = trial._request(message, rows, schema) if rows else None
            if req is not None:
                req.check()
            digest = _digest(req.observation) if req else "no_typed_mentions"
            if digest not in groups:
                groups[digest] = (req, [])
            groups[digest][1].append(arm)
            case[arm]["input_digest"] = digest
    report["planned_population_calls"] = sum(req is not None for g in batch.values() for req, _ in g.values())
    return batch


def _record(report: dict, attempt: ReviewAttempt, gateway: Gateway, source: str,
            consumers: list[str], digest: str) -> bool:
    stop = _record_call(report, attempt, gateway, consumers[0], source)
    report["attempts"][-1].update(consumers=consumers, input_digest=digest)
    return stop


def _empty(cohort: Cohort, source: str, arms: list[str], stages: dict[str, Views], report: dict) -> None:
    empty = _view(cohort.messages[source], {})
    for arm in arms:
        case = report["cases"][source][arm]
        case.update(extraction="no_typed_mentions", verification="no_candidates")
        for stage, views in stages.items():
            views[arm][source] = empty
            if stage != "screened":
                case[stage] = {"properties": [], "relationships": [], "entities": [], "rejections": []}


def _verification_key(graph: Discovery) -> str:
    # The wire quotes alone do not distinguish repeated evidence or speaker spans.
    slots = graph.catalogue.slots
    bindings = [
        [slots[i - 1].proposed_type for i in (row.subject, row.object, row.attribution) if i is not None]
        for row in graph.receipts if row.review_index is not None
    ]
    return _digest({"wire": graph.observation(), "types": bindings,
                    "claims": [r.model_dump(mode="json") for r in graph.new_links]})


def _verify(graph: Discovery, consumers: list[str], cache: dict[str, tuple[int, Verification | None]],
            gateway: Gateway, session: Session, report: dict, screened: Views) -> bool:
    message = graph.catalogue.message
    source = message.source_id
    key = _verification_key(graph)
    stop = False
    if key not in cache:
        received: list[Verification] = []

        def capture(answer: Verification) -> ExtractionResult:
            view = graph.screen(answer)
            received.append(answer)
            return view

        attempt = ReviewAttempt("verify")
        outcome = TrialOutput()
        outcome.verify_changes(session.client("verify", message), attempt, tuple(r.member_id for r in graph.new_links),
                               graph.observation, capture)
        index = len(report["attempts"])
        stop = _record(report, attempt, gateway, source, list(consumers), _digest(graph.observation()))
        cache[key] = (index, received[0] if "screened" in outcome.views else None)
    else:
        index, _ = cache[key]
        report["attempts"][index]["consumers"].extend(consumers)
    index, answer = cache[key]
    view = graph.screen(answer) if answer is not None else None
    if view is not None:
        validate_source(message, view)
    for arm in consumers:
        case = report["cases"][source][arm]
        case.update(verification=report["attempts"][index]["outcome"], verification_attempt=index)
        if view is not None and answer is not None:
            screened[arm][source] = view
            case["decisions"] = [
                ReviewDecision(member_id=graph.new_links[d.index - 1].member_id,
                               verdict=d.verdict).model_dump(mode="json") for d in answer.decisions
            ]
    return stop


def _loop(cohort: Cohort, base: Path, batch: Batch, schema: BusinessSchema, report: dict,
          stages: dict[str, Views], path: Path, opener: OpenerDirector | None) -> None:
    sessions: dict[str, tuple[Gateway, Session]] = {}
    offline = report["mode"] == "offline"
    saved = assisted_replies(base, cohort, schema) if offline else {}
    if not offline:
        key = _private_key() if report["mode"] == "live" else "controlled"
        if not key or not key.isascii() or not key.isprintable() or any(ch.isspace() for ch in key):
            raise ValueError("Expected a private OpenRouter key without whitespace")
        for stage, effort in (("populate", EXTRACTION_EFFORT), ("verify", VERIFICATION_EFFORT)):
            gateway = Gateway(trial.MODEL, effort, opener)
            sessions[stage] = gateway, Session(trial.MODEL.slug, report["prompts"], key, gateway)

    for index, (source, groups) in enumerate(batch.items(), 1):
        case = report["cases"][source]
        cache: dict[str, tuple[int, Verification | None]] = {}
        for digest, (request, consumers) in groups.items():
            if request is None:
                _empty(cohort, source, consumers, stages, report)
                continue
            if request.past or request.message != cohort.messages[source] or _digest(request.observation) != digest:
                raise ValueError("Changed population request")
            audit: dict = {}
            if offline:
                old, reply = saved[source]
                projected, omitted = project(old, _compiler(request, schema), reply)
                audit.update(omitted=omitted, extraction="assisted_projection")
                original, repaired, audit["repair"] = bind_pair(request, schema, projected.model_dump_json())
            else:
                gateway, session = sessions["populate"]
                out, stop = _extract(request, schema, gateway, session, report, consumers, digest, audit)
                if out is None:
                    for arm in consumers:
                        case[arm].update(audit)
                    _save(path, report)
                    if stop:
                        return
                    continue
                original, repaired = out

            for name, result in (("original", original), ("repaired", repaired)):
                audit[name] = evidence(result)
                for arm in consumers:
                    stages[name][arm][source] = result.view
            for arm in consumers:
                case[arm].update(audit, consumers=consumers)
            if offline:
                continue
            _save(path, report)
            verifier, client = sessions["verify"]
            graph = repaired.discovery
            if graph is None:
                raise ValueError("Missing population graph")
            stop = _verify(graph, consumers, cache, verifier, client, report, stages["screened"])
            _save(path, report)
            if stop:
                return
        print(f"{index}/{len(batch)} {source} | {len(groups)} distinct inputs", flush=True)


def _extract(request: DirectDiagnostic, schema: BusinessSchema, gateway: Gateway, session: Session,
             report: dict, arms: list[str], digest: str, audit: dict) -> tuple[tuple[Result, Result] | None, bool]:
    result = None

    def bind(text: str) -> Result:
        nonlocal result
        original, repaired, audit["repair"] = bind_pair(request, schema, text)
        result = (original, repaired)
        return repaired

    attempt = ReviewAttempt("populate")
    answer = replace(request, bind=bind).extract(session.client("populate", request.message), attempt)
    stop = _record(report, attempt, gateway, request.message.source_id, arms, digest)
    audit["extraction"] = attempt.outcome
    return (result if answer is not None else None), stop


def run(base: Path, *, live: bool = False, opener: OpenerDirector | None = None) -> Path:
    if live and opener is not None:
        raise ValueError("Live runs cannot inject a transport")
    mode = "live" if live else "controlled" if opener is not None else "offline"
    code, assets = implementation_digest(), trial._inputs()
    print("Replaying frozen contextual typing and checking all inputs...", flush=True)
    cohort = load(base)
    schema = BusinessSchema.parse(trial.SCHEMA.read_text(encoding="utf-8"))
    views = inputs(base, cohort, schema)
    questions = [Question.model_validate(x) for x in _read(trial.QUESTIONS.read_bytes())["questions"]]
    check_questions(questions, schema, cohort)
    contracts = {"populate": relationship_contract("populate"), "verify": context_contract("verify")}
    report: dict = {
        "mode": mode, "status": "in_progress", "implementation": code, "assets": assets,
        "entrypoint": "DirectDiagnostic.bind" if mode == "offline" else "DirectDiagnostic.extract",
        "model": trial.MODEL.slug if mode != "offline" else None,
        "gateway": "OpenRouter" if mode != "offline" else None,
        "extraction_effort": EXTRACTION_EFFORT, "verification_effort": VERIFICATION_EFFORT,
        "prompts": {s: c.registration_digest for s, c in contracts.items()},
        "wire_schemas": {s: _digest(portable_schema(c.output_schema)) for s, c in contracts.items()},
        "archives": cohort.pins, "typing_sha256": REPORT_SHA256, "labels_sha256": cohort.labels["sha256"],
        "sources": {k: m.digest for k, m in cohort.messages.items()},
        "scope": "Frozen predicted mentions. Only declared types enter population. "
                 "Independent screening covers repaired relationships only. Scalars remain unverified.",
        "cases": {}, "attempts": [],
    }
    stage_names = ["original", "repaired"]
    if mode == "offline":
        report["assisted_archive"] = _read(PIN.read_bytes())
        report["scope"] += " Offline proposals originally saw reviewed occurrences. Compatibility only."
        print("Offline link and property projection only. No new predictions or verifier votes.")
    else:
        stage_names.append("screened")
    stages: dict[str, Views] = {s: {a: {} for a in ARMS} for s in stage_names}
    batch = prepare(cohort, views, schema, report)
    path = Path(tempfile.mkdtemp(prefix=f"contextual-population-{mode}.", dir=base)) / "comparison.json"
    _save(path, report)
    print("Report path", path, flush=True)
    if mode != "offline":
        print(f"{report['planned_population_calls']} population requests and at most as many verifier requests.",
              flush=True)
    _loop(cohort, base, batch, schema, report, stages, path, opener)
    summarize(cohort, views, stages, questions, report)
    if (code != implementation_digest() or assets != trial._inputs() or cohort.messages != _messages()
            or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Inputs changed during the comparison")
    _save(path, report)
    show(report)
    print("Report saved to", path, flush=True)
    if report["status"] == "partial":
        raise SystemExit("Partial comparison. See the attempt reasons and excluded messages.")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--live", action="store_true", help="Request fresh population and verification via OpenRouter")
    args = parser.parse_args()
    try:
        run(args.directory, live=args.live)
    except ValueError as error:
        raise SystemExit(str(error)) from None

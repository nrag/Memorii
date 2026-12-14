"""Direct participant discovery and contextual typing. Offline mode reuses saved proposals only."""

from __future__ import annotations

import argparse
import tempfile
from hashlib import sha256
from pathlib import Path
from urllib.request import OpenerDirector

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.participant_typing import (
    DISCOVERY,
    TYPING,
    ContextualTyping,
    ParticipantDiscovery,
    RoleHint,
)
from memorii.core.semantic_ingestion.relationship_prompts import relationship_contract
from memorii.core.semantic_ingestion.schema_population import BusinessSchema
from run_belief_world_jury import _private_key

from .diagnostic_archive import Cohort, load, score
from .diagnostic_requests import DirectDiagnostic, Result
from .diagnostic_runner import DEFAULT_DIRECTORY, Views, _paired
from .discovery_session import _digest, implementation_digest
from .extraction_openrouter import EXTRACTION_EFFORT, Gateway, portable_schema
from .model_comparison import _cost
from .participant_archive import Proxy, archived
from .population_pair import _record_call
from .population_trial import MODEL, SCHEMA
from .situation_comparison import Session, _labels, _messages
from .syntax_comparison import _baseline
from .type_comparison import _save

CONTROL = "retained"
DISCOVER = "discovery"
CLASSIFY = "typing"
COMBINED = "combined"
ARMS = (CONTROL, DISCOVER, CLASSIFY, COMBINED)


def _request(plan: ParticipantDiscovery | ContextualTyping) -> DirectDiagnostic:
    def bind(raw: str) -> Result:
        result = plan.bind(raw)
        return Result(result.view, None, {"receipts": result.receipts})

    stage = DISCOVERY if isinstance(plan, ParticipantDiscovery) else TYPING
    return DirectDiagnostic(plan.message, stage, plan.observation(), bind)


def _preflight(cohort: Cohort, schema: BusinessSchema) -> dict[str, dict]:
    prepared = {}
    for key, message in cohort.messages.items():
        discovery = _request(ParticipantDiscovery(message))
        pages = [_request(plan) for plan in ContextualTyping.pages(message, cohort.baseline[key], schema)]
        for request in [discovery, *pages]:
            request.check()
        prepared[key] = {"discovery": _digest(discovery.observation),
                         "typing": [_digest(page.observation) for page in pages]}
    return prepared


def _call(request: DirectDiagnostic, report: dict, path: Path, session: Session | None,
          gateway: Gateway | None, arm: str, proxy: str | None) -> tuple[Result | None, bool]:
    source = request.message.source_id
    pages = report["cases"][source].setdefault(arm, {}).setdefault("pages", [])
    digest = _digest(request.observation)
    if arm != COMBINED:
        expected = report["inputs"][source][arm]
        if digest != (expected if arm == DISCOVER else expected[len(pages)]):
            raise ValueError("Participant request differs from preflight")
    request.check()
    row: dict = {"input_digest": digest}
    pages.append(row)
    stop = False
    if proxy is not None:
        if session is not None or report["mode"] != "offline":
            raise ValueError("Archive reading is restricted to offline mode")
        result = request.bind(proxy)
        row["outcome"] = "archive_proxy"
    else:
        if session is None or gateway is None:
            raise ValueError("A provider session is required")
        attempt = ReviewAttempt(request.stage)
        result = request.extract(session.client(request.stage, request.message), attempt)
        stop = _record_call(report, attempt, gateway, arm, source)
        report["attempts"][-1].update(page=len(pages), input_digest=digest)
        row.update(outcome=attempt.outcome, reason=attempt.reason)
    if result is not None:
        validate_source(request.message, result.view)
        row.update(result.details)
    if session is not None:
        _save(path, report)
    return result, stop


def _record_view(case: dict, arm: str, view: ExtractionResult) -> None:
    case.setdefault(arm, {})["mentions"] = [
        {"start": e.span.start, "end": e.span.end, "quote": e.span.quote, "label": e.proposed_type}
        for e in view.entities
    ]


def _hints(message: SourceMessage, page: dict) -> tuple[RoleHint, ...]:
    def source(at: tuple[int, int]) -> SourceSpan:
        start, end = at
        return SourceSpan(start=start, end=end, quote=message.text[start:end])

    return tuple(RoleHint(source(row["mention"]), source(row["evidence"]), row["role"])
                 for row in page["receipts"] if "reason" not in row)


def _type(message: SourceMessage, original: ExtractionResult, schema: BusinessSchema, report: dict,
          path: Path, session: Session | None, gateway: Gateway | None, arm: str,
          proxy: Proxy | None, hints: tuple[RoleHint, ...]) -> tuple[ExtractionResult | None, bool]:
    results: list[ExtractionResult] = []
    for plan in ContextualTyping.pages(message, original, schema, hints):
        answer = proxy.decisions(plan) if proxy is not None else None
        page, stop = _call(_request(plan), report, path, session, gateway, arm, answer)
        if page is None:
            return None, stop
        results.append(page.view)
    return ContextualTyping.merge(message, original, results), False


def _loop(cohort: Cohort, schema: BusinessSchema, report: dict, path: Path, views: Views,
          proxies: dict[str, Proxy] | None, opener: OpenerDirector | None) -> None:
    session = None
    gateway = None
    if proxies is None:
        key = _private_key() if report["mode"] == "live" else "controlled"
        if not key or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
            raise ValueError("Expected one OpenRouter key without whitespace")
        gateway = Gateway(MODEL, EXTRACTION_EFFORT, opener)
        session = Session(MODEL.slug, report["prompts"], key, gateway)
    for index, (key, message) in enumerate(cohort.messages.items(), 1):
        proxy = proxies[key] if proxies is not None else None
        case = report["cases"][key]
        original = views[CONTROL][key]
        _record_view(case, CONTROL, original)
        discovery, stop = _call(_request(ParticipantDiscovery(message)), report, path, session, gateway,
                                DISCOVER, proxy.discovery if proxy is not None else None)
        if stop:
            return
        sources: list[tuple[str, ExtractionResult, tuple[RoleHint, ...]]] = [(CLASSIFY, original, ())]
        if discovery is not None:
            views[DISCOVER][key] = discovery.view
            _record_view(case, DISCOVER, discovery.view)
            sources.append((COMBINED, discovery.view, _hints(message, discovery.details)))
        else:
            case[COMBINED] = {"excluded": "discovery_unavailable"}
        for arm, upstream, hints in sources:
            typed, stop = _type(message, upstream, schema, report, path, session, gateway, arm, proxy, hints)
            if stop:
                return
            if typed is not None:
                views[arm][key] = typed
                _record_view(case, arm, typed)
        _save(path, report)
        counts = [str(len(views[a][key].entities)) if key in views[a] else "unavailable" for a in ARMS[1:]]
        print(f"{index}/{len(cohort.messages)} {key} | discovery, typing, combined | " + ", ".join(counts),
              flush=True)


def _coverage(labels: dict, cases: dict) -> dict:
    # Post-scoring only. No reference coordinates or reviewed links enter either request.
    coverage = {}
    for message in labels["messages"]:
        key = message["id"]
        if key not in cases:
            continue
        rows = cases[key]["entities"]
        typed = {e["id"] for e in rows if e["verdict"] == "matched"}
        located = typed | {e["id"] for e in rows if e["verdict"] == "wrong_or_missing_type"}
        edges = message["expected"]["relationships"]
        coverage[key] = {
            "expected": len(edges),
            "exact": sum(e["subject_id"] in located and e["object_id"] in located for e in edges),
            "typed": sum(e["subject_id"] in typed and e["object_id"] in typed for e in edges),
        }
    return {"cases": coverage, **{n: sum(c[n] for c in coverage.values()) for n in ("expected", "exact", "typed")}}


def _finish(report: dict, cohort: Cohort, views: Views) -> None:
    report["cost"] = _cost(report["attempts"])
    report["by_arm"] = {}
    report["arms"] = {}
    for name, data in views.items():
        report["by_arm"][name] = _cost([a for a in report["attempts"] if a["arm"] == name])
        scores = score(cohort.labels, cohort.messages, data)
        scores["endpoints"] = _coverage(cohort.labels, scores.get("cases", {}))
        report["arms"][name] = scores
    if report["arms"][CONTROL]["metrics"] != report["frozen_metrics"]:
        raise ValueError("Historical retained extraction changed")
    report["paired"] = {
        f"{left}_to_{right}": _paired(cohort, views, left, right)
        for left, right in ((CONTROL, DISCOVER), (CONTROL, CLASSIFY), (CONTROL, COMBINED),
                            (DISCOVER, COMBINED), (CLASSIFY, COMBINED))
    }
    common = [k for k in cohort.messages if all(k in views[a] for a in ARMS)]
    report["common"] = {"compared": common, "metrics": {}, "endpoints": {}}
    for name, data in views.items():
        subset = report["arms"][name] if len(common) == len(data) else score(
            cohort.labels, cohort.messages, {k: data[k] for k in common})
        report["common"]["metrics"][name] = subset.get("metrics")
        endpoints = _coverage(cohort.labels, subset.get("cases", {}))
        report["common"]["endpoints"][name] = {k: endpoints[k] for k in ("exact", "typed", "expected")}
    report["status"] = "complete" if len(common) == len(cohort.messages) else "partial"


def _show(report: dict) -> None:
    for name, arm in report["arms"].items():
        if "metrics" not in arm:
            print(name, "unmeasured")
            continue
        m, e = arm["metrics"], arm["endpoints"]
        entities = m["entities"]
        print(f"{name} | {len(arm['compared'])} messages | spans {entities['exact_span']}/{entities['expected']}"
              f" from {m['predicted_spans']} | typed {m['typed_matches']}/{entities['expected']}"
              f" from {m['typed_predictions']} | both endpoints typed {e['typed']}/{e['expected']}")
    cost = report["cost"]
    print(f"{report['mode']} {report['status']} | {cost['dispatches']} calls | "
          f"{cost['input_tokens']} input tokens | {cost['output_tokens']} output tokens | USD {cost['cost_usd']}")

def run(base: Path, *, live: bool = False, opener: OpenerDirector | None = None) -> Path:
    if live and opener is not None:
        raise ValueError("Live comparisons cannot inject a transport")
    mode = "live" if live else "controlled" if opener is not None else "offline"
    code = implementation_digest()
    schema_data = SCHEMA.read_bytes()
    schema = BusinessSchema.parse(schema_data.decode("utf-8"))
    contracts = {s: relationship_contract(s) for s in (DISCOVERY, TYPING)}
    print("Checking frozen discovery baseline and source receipts...", flush=True)
    cohort = load(base)
    frozen = _baseline(base, cohort)
    inputs = _preflight(cohort, schema)
    proxies = None
    if mode == "offline":
        proxies = archived(base, cohort.messages, cohort.baseline, cohort.flat,
                           cohort.pins["comparison_sha256"], schema)
        print("Offline archive proxies only. No new Luna decisions.", flush=True)
    else:
        pages = sum(len(p["typing"]) for p in inputs.values())
        print(f"{mode} | {len(inputs)} discovery calls, {pages} retained typing pages, "
              "plus one typing page per 16 discovered spans per message.", flush=True)
    path = Path(tempfile.mkdtemp(prefix=f"participant-typing-{mode}.", dir=base)) / "comparison.json"
    report = {
        "mode": mode, "status": "in_progress", "implementation": code,
        "entrypoint": "DirectDiagnostic.extract" if proxies is None else "DirectDiagnostic.bind",
        "scope": "Detached mentions only. Typing uses supervised class definitions. Relationship metrics "
                 "outside the control are unmeasured. Endpoints measure opportunity, not extracted links.",
        "model": MODEL.slug if proxies is None else None, "gateway": "OpenRouter" if proxies is None else None,
        "effort": EXTRACTION_EFFORT if proxies is None else None, "inputs": inputs,
        "prompts": {s: c.registration_digest for s, c in contracts.items()},
        "wire_schemas": {s: _digest(portable_schema(c.output_schema)) for s, c in contracts.items()},
        "sources": {k: m.digest for k, m in cohort.messages.items()},
        "schema_sha256": sha256(schema_data).hexdigest(), "labels_sha256": cohort.labels["sha256"],
        "archives": cohort.pins, "baseline_receipt": frozen["receipt_sha256"],
        "frozen_metrics": frozen["E0"]["metrics"],
        "cases": {k: {} for k in cohort.messages}, "attempts": [],
    }
    if proxies is not None:
        report["proxy"] = "Archived retained, flat and joint proposals. No new model predictions."
    views: Views = {arm: {} for arm in ARMS}
    views[CONTROL] = cohort.baseline
    _save(path, report)
    print("Report path", path, flush=True)
    _loop(cohort, schema, report, path, views, proxies, opener)
    _finish(report, cohort, views)
    if (code != implementation_digest() or schema_data != SCHEMA.read_bytes()
            or cohort.messages != _messages() or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Comparison inputs changed during the run")
    _save(path, report)
    _show(report)
    print("Report saved to", path, flush=True)
    if report["status"] == "partial":
        raise SystemExit("Partial comparison. Inspect attempt reasons and excluded sources.")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--live", action="store_true", help="Use Luna through OpenRouter")
    args = parser.parse_args()
    try:
        run(args.directory, live=args.live)
    except ValueError as error:
        raise SystemExit(str(error)) from None

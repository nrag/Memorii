"""Replay a complete paired trial through the direct binders. No provider transport."""

from __future__ import annotations

import argparse
import json
import tempfile
from collections import Counter
from pathlib import Path

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence
from memorii.core.semantic_ingestion.belief_entity_contracts import SourceMessage
from memorii.core.semantic_ingestion.context_prompts import context_contract
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_prompts import (
    PopulationReply,
    relationship_contract,
)
from memorii.core.semantic_ingestion.schema_population import BusinessSchema

from . import population_trial as trial
from .candidate_inputs import ROOT, _read
from .diagnostic_archive import Cohort, load
from .diagnostic_requests import DirectDiagnostic, Result, evidence
from .diagnostic_runner import DEFAULT_DIRECTORY, Views, _paired
from .discovery_session import _digest, implementation_digest
from .offline_comparison import _pinned, _sample
from .population_binding import _compiler, bind_pair
from .population_graph import Question, check_questions
from .population_pair import ARMS, _field_changes, _finish
from .population_replay import View, _measure, _restore
from .population_semantics import normalize, reframe
from .population_verification import prepare
from .producer import _local_analyzer
from .reviewed_extraction_scoring import _score_message
from .statement_comparison import _changes
from .syntax_comparison import DEFAULT_ASSETS, _baseline
from .type_comparison import _save

ARCHIVE = ROOT / "population_pair_archive.json"
TREATMENTS = ("voice", "display", "combined")


def _controls(saved: dict, cohort: Cohort, batch: dict[str, DirectDiagnostic], schema: BusinessSchema,
              questions: list[Question]) -> dict[str, Result]:
    """Reproduce the paired bindings and both score projections, retaining every verifier gap."""
    inputs = {key: _digest(request.observation) for key, request in batch.items()}
    prompts = {"populate": relationship_contract("populate").registration_digest,
               "verify": context_contract("verify").registration_digest}
    if (saved["mode"] != "live" or saved["status"] not in ("partial", "complete")
            or saved["prompts"] != prompts or saved["assets"] != trial._inputs()
            or saved["model"] != trial.MODEL.slug or saved["archives"] != cohort.pins
            or saved["labels_sha256"] != cohort.labels["sha256"] or saved["inputs"] != inputs
            or list(saved["cases"]) != list(batch) or list(batch) != list(cohort.messages)
            or saved["sources"] != {k: m.digest for k, m in cohort.messages.items()}):
        raise ValueError("Different paired inputs or cohort")
    bound: Views = {n: {} for n in ARMS}
    screened: Views = {n: {} for n in ARMS}
    results = {}
    for key, request in batch.items():
        case = saved["cases"][key]
        if case["extraction"] != "completed" or case["input_digest"] != inputs[key]:
            raise ValueError("Missing shared population reply")
        original, expanded, shared = bind_pair(request, schema, json.dumps(case["shared"]["reply"]))
        if _digest(shared) != _digest(case["shared"]):
            raise ValueError("Citation repair drift")
        for arm, result in zip(ARMS, (original, expanded), strict=True):
            record = case[arm]
            if (record["input_digest"] != inputs[key] or record["reply_sha256"] != shared["reply_sha256"]
                    or any(_digest(record[k]) != _digest(v) for k, v in evidence(result).items())):
                raise ValueError("Saved binding failed to reproduce")
            bound[arm][key] = result.view
            sample = _sample(request.message, record)
            if ("decisions" in record) != (record["verification"] in {"completed", "no_candidates"}):
                raise ValueError("Inconsistent verification receipt")
            if "decisions" in record:
                if len(record["decisions"]) != len(result.view.relationships):
                    raise ValueError("Duplicate or missing vote")
                screened[arm][key] = result.view.model_copy(update={
                    "relationships": tuple(r for r in result.view.relationships if r.member_id in sample.supported)})
        results[key] = expanded
    check = dict(saved)
    _finish(check, cohort, questions, bound, screened)
    if any(_digest(check[k]) != _digest(saved[k]) for k in ("arms", "paired", "status")):
        raise ValueError("Archived paired scores or graph snapshots changed")
    return results


def _rebind(request: DirectDiagnostic, reply: PopulationReply) -> Result:
    result = request.bind(reply.model_dump_json())
    validate_source(request.message, result.view)
    if (result.discovery is None or result.discovery.rejections or result.details["rejections"]
            or len(result.view.relationships) != len(reply.references)
            or len(result.details["properties"]) != len(reply.values)):
        raise ValueError("A projected proposal did not survive the unchanged binder")
    return result


def _variants(request: DirectDiagnostic, schema: BusinessSchema, baseline: Result,
              sentences: tuple[SyntaxSentence, ...], history: tuple[SourceMessage, ...]) -> tuple[dict[str, Result], dict]:
    compiler = _compiler(request, schema)
    seed = _restore(compiler, baseline.view, baseline.details["properties"])
    unchanged = _rebind(request, seed)
    if unchanged.view != baseline.view or unchanged.details["properties"] != baseline.details["properties"]:
        raise ValueError("Changed facts during reconstruction")
    voice = reframe(compiler, seed, sentences, history)
    display = normalize(compiler, seed, sentences)
    combined = normalize(compiler, voice, sentences)
    results = {}
    edits = {}
    for name, reply in zip(TREATMENTS, (voice, display, combined), strict=True):
        result = _rebind(request, reply)
        if baseline.view.entities != result.view.entities:
            raise ValueError("Treatment altered supplied mentions")
        results[name] = result
        changes = []
        for kind in ("references", "values"):
            rows = zip(getattr(seed, kind), getattr(reply, kind), strict=True)
            for ordinal, (before, after) in enumerate(rows, 1):
                if before == after:
                    continue
                allowed = set() if name == "display" else {"attribution", "modality", "evidence", "occurrence"}
                if name != "voice":
                    allowed.add("normalized")
                if before.model_dump(exclude=allowed) != after.model_dump(exclude=allowed):
                    raise ValueError("Unexpected treatment change")
                changes.append({"kind": kind, "bound_ordinal": ordinal,
                                "before": before.model_dump(), "after": after.model_dump()})
        edits[name] = changes
    return results, edits


def _verification(result: Result, framed: Result, receipt: dict) -> list[dict]:
    """Plan isolated checks and flag old claims whose speech frame is disputed."""
    if result.discovery is None:
        raise ValueError("Missing source-bound discovery")
    units = prepare(result.discovery)
    rows = result.view.relationships
    votes = {d["member_id"]: d["verdict"] for d in receipt.get("decisions", ())}
    counts = Counter(r.predicate for r in rows)
    plans = []
    for unit, row, alternative in zip(units, rows, framed.view.relationships, strict=True):
        plans.append({"member_id": unit.member_id, "input_digest": unit.digest,
                      "archived_vote": votes.get(unit.member_id), "batch_size": len(rows),
                      "repeated_predicate": counts[row.predicate] > 1,
                      "disputed_voice": row != alternative})
    return plans


def _audit(cohort: Cohort, baseline: dict[str, Result], plans: dict[str, list[dict]]) -> dict:
    # Compare stricter abstention on the original batch only. No historical vote moves to an edit.
    views: Views = {"saved": {}, "hold_disputed": {}}
    groups: dict[str, Counter] = {}
    for label in cohort.labels["messages"]:
        key = label["id"]
        view = baseline[key].view
        units = plans[key]
        if any(item["archived_vote"] is None for item in units):
            continue
        if any(item["archived_vote"] not in {"supported", "unsupported", "contradicted", "insufficient"}
               for item in units):
            raise ValueError("Unexpected archived verifier verdict")
        for row, item in zip(view.relationships, units, strict=True):
            single = view.model_copy(update={"relationships": (row,)})
            scores = _score_message(label, cohort.messages[key], single)["relationships"]
            matched = any(s["verdict"] in ("matched", "citation_differs") for s in scores)
            item["matched"] = matched
            group = ("single" if item["batch_size"] == 1 else
                     "repeated" if item["repeated_predicate"] else "distinct")
            bucket = groups.setdefault(group, Counter())
            bucket["matched" if matched else "unmatched"] += 1
            if item["archived_vote"] != "supported":
                bucket["rejected_match" if matched else "rejected_extra"] += 1
        for name in views:
            kept = tuple(row for row, unit in zip(view.relationships, units, strict=True)
                         if unit["archived_vote"] == "supported" and
                         (name == "saved" or not unit["disputed_voice"]))
            views[name][key] = view.model_copy(update={"relationships": kept})
    return {"isolated_requests": sum(map(len, plans.values())), "isolated_verdicts": None,
            "archived_by_batch": groups, "units": plans, "abstention": _paired(cohort, views, "saved", "hold_disputed")}


def compare(base: Path, assets: Path) -> dict:
    pin = _read(ARCHIVE.read_bytes())
    saved = _read(_pinned(base / pin["comparison"], pin["sha256"]))
    cohort = load(base)
    if saved["implementation"] != pin["producer"] or saved["offline"] != _baseline(base, cohort):
        raise ValueError("Saved producer or historical control differs")
    questions = [Question.model_validate(q) for q in _read(trial.QUESTIONS.read_bytes())["questions"]]
    schema = BusinessSchema.parse(trial.SCHEMA.read_text())
    check_questions(questions, schema, cohort)
    batch = trial._batch(cohort, schema)
    baseline = _controls(saved, cohort, batch, schema, questions)
    print(f"Reproduced both bindings and graphs for {len(batch)} messages", flush=True)
    language, = {message.language for message in cohort.messages.values()}
    if not language:
        raise ValueError("A local parser pack is required")
    config = _pinned(base / "english-stanza.json", cohort.pins["local_pack_sha256"])
    analyzer, specs = _local_analyzer(config, assets, language)
    history: list[SourceMessage] = []
    treatments: dict[str, dict[str, View]] = {n: {} for n in TREATMENTS}
    edits = {}
    plans = {}
    for position, (key, request) in enumerate(batch.items()):
        message = request.message
        parsed = analyzer.extract(text=message.text, language=language)
        if (parsed.source_digest != message.digest or parsed.language != language
                or parsed.analyzer_fingerprint != specs[language][1]):
            raise ValueError("Unexpected syntax provenance")
        outputs, edits[key] = _variants(request, schema, baseline[key], parsed.sentences, tuple(history))
        plans[key] = _verification(baseline[key], outputs["voice"], saved["cases"][key]["expanded"])
        for name, result in outputs.items():
            treatments[name][key] = View(result.view, result.details["properties"])
        if position < cohort.opening:
            history.append(message)

    verification = _audit(cohort, baseline, plans)
    control = saved["arms"]["expanded"]
    if _digest(verification["abstention"]["metrics"]["saved"]) != _digest(control["stages"]["screened"]["metrics"]):
        raise ValueError("Archived verification exclusions changed")
    arms = {"expanded": {"links": control["stages"]["bound"], "scalars": control["scalars"],
                         "graph": control["graph"]}}
    for name, views in treatments.items():
        arm = arms[name] = _measure(cohort, views, questions)
        arm["changes"] = {
            "links": {k: _changes(arms["expanded"]["links"]["cases"][k], arm["links"]["cases"][k])
                      for k in views},
            "scalars": _field_changes(control["scalars"]["cases"], arm["scalars"]["cases"]),
        }
    for arm in arms.values():
        del arm["graph"]["snapshots"]
    return {"mode": "offline", "attempts": [], "archive": pin, "assets": saved["assets"],
            "sources": saved["sources"], "labels_sha256": saved["labels_sha256"], "parser": specs,
            "verification": verification, "edits": edits, "arms": arms,
            "scope": "Supplied typed occurrences. Bound proposals only. No fresh verifier decisions."}


def run(base: Path, assets: Path) -> Path:
    version = implementation_digest()
    report = compare(base, assets)
    if implementation_digest() != version or trial._inputs() != report["assets"]:
        raise ValueError("Implementation or inputs changed during replay")
    report["implementation"] = version
    path = Path(tempfile.mkdtemp(prefix="population-semantics.", dir=base)) / "comparison.json"
    _save(path, report)
    for name, arm in report["arms"].items():
        m, v, g = arm["links"]["metrics"], arm["scalars"], arm["graph"]
        print(f"{name} | {m['directed_matches']}/{m['relationships']['expected']} relationships "
              f"({m['relationships']['exact_citation']} exact) | {v['matches']}/{v['counts']['expected']} "
              f"properties ({v['exact_citations']} exact) | {g['correct']}/{g['expected']} graph answers")
    print("Saved vote comparison", report["verification"]["archived_by_batch"])
    print("Prepared", report["verification"]["isolated_requests"], "isolated reviews. No provider calls.")
    print("Report saved to", path)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--assets", type=Path, default=DEFAULT_ASSETS)
    args = parser.parse_args()
    run(args.directory, args.assets)

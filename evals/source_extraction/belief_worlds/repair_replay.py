"""Direct offline comparison on frozen outputs. There is no live mode."""

from __future__ import annotations

import argparse
import tempfile
from collections import Counter
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
)

from .candidate_inputs import ROOT, _read, _view
from .diagnostic_archive import Cohort, load, score
from .diagnostic_runner import DEFAULT_DIRECTORY, registrations
from .discovery_session import _digest, implementation_digest
from .literal_qualification import LiteralQualifier
from .occurrence_trial import OccurrenceTrial, Readings
from .offline_comparison import _pinned, _sample
from .prefix_recovery import ReplayCursor
from .producer import _local_analyzer
from .statement_comparison import _changes
from .type_comparison import _save

Views = dict[str, ExtractionResult]


def _restore(cursor: ReplayCursor, path: Path, archive: Views) -> ReplayCursor:
    _save(path, cursor.checkpoint())
    saved = _read(path.read_bytes())
    return ReplayCursor.restore(cursor.messages, cursor.domain, cursor.producer, saved, archive)


def _recover(cohort: Cohort, diagnostic: dict, output: Path) -> dict:
    messages = tuple(cohort.messages.values())
    opening = messages[:cohort.opening]
    producer = _digest([diagnostic["implementation"], diagnostic["model"], diagnostic["prompts"]])
    cursor = ReplayCursor(opening, cohort.domain, producer)
    archived: Views = {}
    missing = None
    replay_wire = None
    for i, message in enumerate(opening):
        case = diagnostic["cases"][message.source_id]["E6"]
        key, wire = cursor.request()
        if wire != case["input_digest"] or case["prior"] != cursor.prefix.receipt():
            raise ValueError("E6 request or prior graph changed")
        if case["extraction"] == "malformed":
            missing = i
            cursor.receive(key, None)
            cursor = _restore(cursor, output / "history-checkpoint.json", archived)
            retry, replay_wire = cursor.request()
            if retry.request != key.request or retry.ordinal != 2 or replay_wire != wire:
                raise ValueError("Retry changed the original request")
            break
        if case["extraction"] != "completed":
            raise ValueError("Unexpected response state before gap")
        result = _view(cohort.flat[message.source_id], {n: case[n] for n in ("entities", "relationships")})
        cursor.receive(key, result)
        archived[key.request] = result
        if cursor.prefix.receipt() != case["after"]:
            raise ValueError("E6 graph changed during restart")
    if missing is None or replay_wire is None:
        raise ValueError("Expected an archived incomplete run")
    failed = opening[missing].source_id
    for source in messages[missing+1:]:
        case = diagnostic["cases"][source.source_id]["E6"]
        if case["extraction"] != "prior_unavailable" or case["first_missing"] != failed:
            raise ValueError("Unexpected dependent E6 reply")
    e6 = {"restored": cursor.prefix.receipt(), "missing": failed, "retry_input": replay_wire,
          "dependent": len(messages)-missing-1, "state": "awaiting_same_request_response"}

    # This separate fault injection uses a complete history-independent stream.
    # A flat reading can never be substituted for the missing E6 completion.
    def exercise(inject: bool) -> dict:
        local = ReplayCursor(opening, cohort.domain, _digest(["fault-injection", cohort.pins["comparison_sha256"]]))
        replies: Views = {}
        for index, source in enumerate(opening):
            attempt, _ = local.request()
            if inject and index == missing:
                before = local.prefix.receipt()
                local.receive(attempt, None)
                local = _restore(local, output / "controlled-checkpoint.json", replies)
                if before != local.prefix.receipt() or local.request()[0].request != attempt.request:
                    raise ValueError("Failed delivery changed the prefix")
                attempt, _ = local.request()
            local.receive(attempt, cohort.flat[source.source_id])
            replies[attempt.request] = cohort.flat[source.source_id]
        if inject:
            local = _restore(local, output / "completed-checkpoint.json", replies)
        branches = {}
        for ending in messages[cohort.opening:]:
            branch = local.branch(ending)
            branch.receive(branch.request()[0], cohort.flat[ending.source_id])
            branches[ending.source_id] = branch.prefix.receipt()
        return {"opening": local.prefix.receipt(), "branches": branches}

    clean, restarted = exercise(False), exercise(True)
    if clean != restarted:
        raise ValueError("Restart changed opening or continuation")
    return {"E6": e6, "controlled_flat_replay": restarted, "same_as_uninterrupted": True}


def _variants(messages: dict[str, SourceMessage], baseline: Views, saved: dict, config: bytes, assets: Path,
              opening: int) -> dict:
    language, = {m.language for m in messages.values()}
    if not language:
        raise ValueError("Missing source language")
    analyzer, specs = _local_analyzer(config, assets, language)
    trial = OccurrenceTrial()
    views: dict[str, Views] = {k: {} for k in ("mentions", "selective", "meanings", "combined")}
    details, proofs = {}, {}
    for index, (key, message) in enumerate(messages.items()):
        syntax = analyzer.extract(text=message.text, language=language).sentences
        qualifier = LiteralQualifier.read(message, syntax)
        cases = saved[key]
        readings = Readings(tuple(_sample(message, cases[k]) for k in ("control", "schema")),
                            tuple(_sample(message, cases[k]) for k in ("joint", "combined")))
        result = trial.extract(message, baseline[key], syntax, readings)
        details[key] = result.details
        for name, view in views.items():
            view[key] = getattr(result, name)
        proofs[key] = {
            "readings": len(qualifier.readings), "E0": qualifier.check(message, baseline[key]),
            "combined": qualifier.check(message, result.combined),
        }
        if index < opening:
            trial.history.learn(message, readings)
    return {"syntax": specs, "views": {"E0": baseline, **views}, "details": details, "proofs": proofs}


def run(base: Path, assets: Path) -> Path:
    version = implementation_digest()
    cohort = load(base)
    pin = _read((ROOT / "repair_archive.json").read_bytes())
    diagnostic = _read(_pinned(base / pin["diagnostic"], pin["sha256"]))
    prior = _read(_pinned(base / "direct-situations.wa536zyf/comparison.json", cohort.pins["comparison_sha256"]))
    if (diagnostic["archives"] != cohort.pins or diagnostic["model"] != cohort.model
            or diagnostic["mode"] != "live" or diagnostic["prompts"] != registrations()
            or diagnostic["domain"] != cohort.domain or diagnostic["labels_sha256"] != cohort.labels["sha256"]
            or diagnostic["sources"] != {k: m.digest for k, m in cohort.messages.items()}):
        raise ValueError("Unexpected historical diagnostic receipt")
    out = Path(tempfile.mkdtemp(prefix="offline-repairs.", dir=base))
    config = _pinned(base / "english-stanza.json", cohort.pins["local_pack_sha256"])
    original = _digest([row.model_dump(mode="json") for row in cohort.baseline.values()])
    trial = _variants(cohort.messages, cohort.baseline, prior["cases"], config, assets, cohort.opening)
    recovery = _recover(cohort, diagnostic, out)
    if original != _digest([row.model_dump(mode="json") for row in cohort.baseline.values()]):
        raise ValueError("Changed the retained predictions")

    # Join expected rows only after freezing all detached predictions and restart receipts.
    stages = {name: score(cohort.labels, cohort.messages, views) for name, views in trial["views"].items()}
    reference = stages["E0"]
    if reference != diagnostic["offline"]["E0"]:
        raise ValueError("Historical E0 failed strict reproduction")
    for name, stage in stages.items():
        if name != "E0":
            changes = {k: _changes(reference["cases"][k], stage["cases"][k]) for k in cohort.messages}
            stage["delta"] = {metric: {way: sum(len(row[metric][way]) for row in changes.values())
                                        for way in ("added", "lost")} for metric in next(iter(changes.values()))}
            stage["changes"] = changes
        metrics = stage["metrics"]
        print(name, "mentions", metrics["entities"]["exact_span"], "typed", metrics["typed_matches"],
              "pairs", metrics["both_endpoints"], "meanings", metrics["directed_matches"],
              "citations", metrics["relationships"]["exact_citation"])
    proofs = trial["proofs"]
    checks = {arm: dict(Counter(x["reason"] for row in proofs.values() for x in row[arm]))
              for arm in ("E0", "combined")}
    shadow = {arm: sum(x["shadow_support"] for row in proofs.values() for x in row[arm])
              for arm in ("E0", "combined")}
    report = {
        "mode": "offline", "dispatches": 0, "implementation": version, "archives": cohort.pins,
        "diagnostic": pin, "labels_sha256": cohort.labels["sha256"], "baseline_digest": original,
        "sources": {k: m.digest for k, m in cohort.messages.items()}, "syntax": trial["syntax"],
        "stages": stages, "details": trial["details"],
        "qualification": {"counts": checks, "shadow_support": shadow, "cases": proofs},
        "recovery": recovery,
    }
    if version != implementation_digest():
        raise ValueError("Implementation changed during replay")
    path = out / "comparison.json"
    _save(path, report)
    print("Report saved to", path)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--assets", type=Path, default=Path("/private/tmp/memorii-multilingual-assets"))
    args = parser.parse_args()
    run(args.directory, args.assets)


if __name__ == "__main__":
    main()

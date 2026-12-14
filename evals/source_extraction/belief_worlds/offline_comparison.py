"""Replay three detached experiments on frozen direct-class receipts, without provider access."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    ProviderDispatchBounds,
    ReadContext,
    SourceDiagnostics,
    SourceMessage,
    SourceReference,
)
from memorii.core.semantic_ingestion.grounded_candidates import validate_source

from .candidate_inputs import ROOT, _read, _view
from .candidate_replay import _compare
from .contextual_extraction import reviewed_labels
from .discovery_session import implementation_digest
from .meaning_trial import _measure
from .offline_alignment import audit, citation_audit, coverage, word_similarity
from .offline_evidence import summarize, windows
from .offline_schema import (
    Sample,
    SchemaHistory,
    Vocabulary,
    project,
    simulate_neighbors,
)
from .producer import _local_analyzer
from .reviewed_extraction_scoring import score_reviewed_extraction
from .situation_comparison import ARMS, _registrations, _stage
from .type_catalogue import _load
from .type_comparison import _save, prepare
from .type_history import _run

Views = dict[str, ExtractionResult]


def _pinned(path: Path, digest: str) -> bytes:
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unrecognized or modified offline input {path.name}")
    return data


def _sample(message: SourceMessage, case: dict) -> Sample:
    if case["extraction"] != "completed":
        raise ValueError("No direct extraction available")
    base = ExtractionResult(
        source=SourceReference.from_message(message),
        read_context=ReadContext(scope=message.scope, status="unavailable", reason="detached_trial"),
        extractor_policy="direct_situation_trial", outcome="partial", source_diagnostics=SourceDiagnostics(origin="luna"),
        provider_dispatch_bounds=ProviderDispatchBounds(lower=1, upper=1),
    )
    result = _view(base, {k: case[k] for k in ("entities", "relationships")})
    validate_source(message, result)
    decisions = {d["member_id"]: d["verdict"] for d in case.get("decisions", ())}
    if "decisions" in case and decisions.keys() != {e.member_id for e in result.relationships}:
        raise ValueError("Verification subset differs from the saved receipt")
    return Sample(result, frozenset(k for k, v in decisions.items() if v == "supported"), tuple(case["properties"]))


def _serialize(prior: Vocabulary) -> list[dict]:
    return [{"term": term, "sources": [{"id": w.source.source_id, "span": w.span.model_dump()} for w in pair]}
            for term, pair in sorted(prior.items())]


def replay(directory: Path, typing: Path, situations: Path, config: Path, assets: Path) -> dict:
    pins = _read((ROOT / "situation_archive.json").read_bytes())
    saved = _read(_pinned(situations, pins["comparison_sha256"]))
    original = _read(_pinned(typing.parent / "business-history/comparison.json", pins["history_sha256"]))
    receipt, model, reviews = prepare(directory)
    typing_digest, readings = _load(typing, receipt, model)
    messages = {i.message.source_id: i.message for i in receipt.inputs}
    if (saved["mode"] != "live" or saved["implementation"] != pins["producer"] or saved["model"] != model
            or saved["prompts"] != _registrations() or saved["reviewed_labels_sha256"] != receipt.labels_digest
            or saved["sources"] != {k: m.digest for k, m in messages.items()} or list(saved["cases"]) != list(messages)):
        raise ValueError("Different source cohort or producer")
    raw = _pinned(directory / "experiments.json", receipt.metadata["files"]["experiments.json"])
    recorded = _read(raw)["context"]["replay"]
    trace = [*recorded["opening"]["trace"], *(recorded["branches"][k]["trace"] for k in ("question", "signed_release"))]
    previous = _run(receipt, reviews, readings, trace)
    mode = "discovery_and_lookback"
    baseline = {**previous.opening[mode], **{k: branch[mode][k] for k, branch in previous.endings.items()}}
    language, = {m.language for m in messages.values()}
    if not language:
        raise ValueError("A selected language pack is required")
    config_bytes = _pinned(config, pins["local_pack_sha256"])
    analyzer, specs = _local_analyzer(config_bytes, assets, language)
    syntax = {k: analyzer.extract(text=m.text, language=language).sentences for k, m in messages.items()}
    pack, = [p for p in _read(config_bytes)["stanza_packs"] if p["language"] == language]
    similarity = word_similarity(assets, pack)
    history = SchemaHistory()
    inventories: dict[str, Vocabulary] = {}
    arms: dict[str, Views] = {n: {} for n in ARMS}
    screened: dict[str, Views] = {n: {} for n in ARMS}
    evidence: dict[str, dict] = {method: {n: {} for n in ARMS} for method in ("syntax", "envelope")}
    missing: Counter[str] = Counter()
    for i, (key, message) in enumerate(messages.items()):
        inventories[key] = history.prior(message)
        samples = {}
        for name in ARMS:
            case = saved["cases"][key][name]
            sample = samples[name] = _sample(message, case)
            result = arms[name][key] = sample.result
            if "decisions" in case:
                screened[name][key] = result.model_copy(update={
                    "relationships": tuple(r for r in result.relationships if r.member_id in sample.supported),
                })
            missing[name] += sum(reason.endswith("/unbound_reference") for reason in case["rejections"])
            for method, groups in evidence.items():
                groups[name][key] = windows(message.text, syntax[key], result.entities, case,
                                            envelope=method == "envelope")
        if i < receipt.opening_count:
            history.learn(message, syntax[key], (samples["control"], samples["joint"]))

    # Freeze every suggestion before joining annotations. Never update the history with trial output.
    controls = {"previous": baseline, **arms}
    variants: dict[str, dict[str, Views]] = {}
    edits: dict[str, dict] = {}
    for name, control in controls.items():
        variants[name], edits[name] = {}, {}
        for treatment in ("history", "alignment", "both"):
            variants[name][treatment], edits[name][treatment] = {}, {}
            for key, message in messages.items():
                candidate, changes = project(
                    message, control[key], syntax[key], inventories[key], history=treatment != "alignment",
                    similarity=similarity if treatment != "history" else None,
                )
                variants[name][treatment][key] = candidate
                edits[name][treatment][key] = changes
        variants[name]["neighbor_diagnostic"] = {
            k: simulate_neighbors(m, variants[name]["alignment"][k], edits[name]["alignment"][k])
            for k, m in messages.items()
        }

    labels = reviewed_labels(receipt)
    if _measure(labels, messages, baseline) != original["arms"][mode]["candidate"]:
        raise ValueError("Historical baseline score did not reproduce")
    for stage, analyses in (("bound", arms), ("screened", screened)):
        if _stage(labels, messages, analyses) != saved["stages"][stage]:
            raise ValueError("Original paired comparison did not reproduce")
    counts = {k: dict(Counter(term[0] for term in rows)) for k, rows in inventories.items()}
    report = {
        "mode": "offline", "new_dispatches": 0, "implementation": implementation_digest(),
        "pins": pins, "labels": receipt.labels_digest, "syntax": specs[language], "typing": typing_digest,
        "source_run": receipt.metadata, "messages": len(messages), "opening": receipt.opening_count,
        "screened_exclusions": saved["stages"]["screened"]["excluded"],
        "schema": {"counts_before_message": counts, "coverage": coverage(labels, inventories),
                   "distinct_observed": history.candidate_counts(),
                   "opening_inventory": _serialize(inventories[next(iter(previous.endings))])},
        "projections": {}, "evidence": {},
    }
    for name, control in controls.items():
        scores = score_reviewed_extraction(labels, messages, control)
        report["projections"][name] = {
            "reference": _measure(labels, messages, control),
            "trials": {t: _compare(labels, messages, control, control, v)["paired"] for t, v in variants[name].items()},
            "edits": edits[name], "audit": audit(labels, scores["cases"], control, similarity),
        }
    for method, groups in evidence.items():
        report["evidence"][method] = {
            name: {**summarize(rows, missing[name]), "coordinates_only": citation_audit(labels, rows), "rows": rows}
            for name, rows in groups.items()
        }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("directory", "typing", "situations", "config", "assets", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Use a new private output path")
    report = replay(args.directory, args.typing, args.situations, args.config, args.assets)
    _save(args.output, report)
    print("Earlier vocabulary coverage", report["schema"]["coverage"])
    for name, row in report["projections"].items():
        print(name, {t: (v["candidate"]["typed_matches"], v["candidate"]["directed_matches"])
                     for t, v in row["trials"].items()})
    print("Offline report", args.output)


if __name__ == "__main__":
    main()

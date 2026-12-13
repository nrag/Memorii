"""Audit participant terminology, review budgets and graph admission on the enrolled offline trial."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

from build_belief_world_grading import read_vineyard_extraction_labels
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EvidenceReference,
    ExtractionResult,
    IdentityCoverage,
    PriorProposition,
)
from memorii.core.semantic_ingestion.extraction_coverage import (
    PAGE_BUDGETS,
    InventoryEntry,
    ParticipantSnapshot,
    ReviewOrder,
    TypeSuggestion,
    participant_types,
    review_order,
)
from memorii.core.semantic_ingestion.relationship_prompts import PAIR_LIMIT
from memorii.tools.identity_hygiene import scan_vineyard_report_identity
from run_belief_world_evals import _write

from .admission_audit import audit_admission
from .candidate_inputs import ROOT, CandidateInput, Receipt, _read, load_receipt
from .candidate_replay import Prediction, _compare, _coverage, _predict_all
from .reviewed_extraction_scoring import score_reviewed_extraction


@dataclass(frozen=True)
class Trial:
    control: ExtractionResult
    normalized: ExtractionResult
    suggested: ExtractionResult
    reasons: tuple[TypeSuggestion, ...]
    order: ReviewOrder


def _snapshot(result: ExtractionResult, graph: dict, trace: dict) -> ParticipantSnapshot:
    source = result.source
    if trace["source"] != source.model_dump(mode="json") or trace["delivery"] != source.source_id:
        raise ValueError("Different participant trace source")
    return ParticipantSnapshot(
        result,
        tuple(InventoryEntry(row["name"], row["type"], EvidenceReference.model_validate_json(json.dumps(row["evidence"])))
              for row in graph["inventory"]["entities"]),
        tuple(IdentityCoverage.model_validate_json(json.dumps(row)) for row in trace["read"]["identity"]),
        tuple((row["member_id"], PriorProposition.model_validate_json(json.dumps(row["proposition"])))
              for row in graph["admitted"]),
    )


def _project(item: CandidateInput, base: Prediction, history: tuple[ParticipantSnapshot, ...]) -> Trial:
    if item.control is None or base.normalized is None:
        raise ValueError("Study requires a measured control and normalized result for every delivery")
    order = review_order(item.message, item.control, item.slots)
    if order.ranked[:PAIR_LIMIT] != base.shortlist or order.distance[:PAIR_LIMIT] != base.shortlist:
        raise ValueError("First request differs from the frozen baseline")
    result, reasons = participant_types(
        item.message, base.normalized, history, aliases=item.aliases, recovered=item.recovered,
        contextual=frozenset(base.details["contextual_edits"]),
    )
    return Trial(item.control, base.normalized, result, reasons, order)


def _freeze(receipt: Receipt, base: dict[str, Prediction], opening: list[dict],
            context_cases: dict) -> dict[str, Trial]:
    history: tuple[ParticipantSnapshot, ...] = ()
    trials = {}
    for item, trace in zip(receipt.inputs[:receipt.opening_count], opening, strict=True):
        key = item.message.source_id
        trials[key] = _project(item, base[key], history)
        history += (_snapshot(item.raw, context_cases[key]["graph"], trace),)
    # Neither continuation is ever appended to history.
    for item in receipt.inputs[receipt.opening_count:]:
        key = item.message.source_id
        trials[key] = _project(item, base[key], history)
    return trials


def _types(trials: dict[str, Trial], before: dict, after: dict) -> dict:
    rows = []
    confusion: dict[str, Counter[str]] = defaultdict(Counter)
    for source, trial in trials.items():
        by_span = defaultdict(list)
        for entity, reason in zip(trial.normalized.entities, trial.reasons, strict=True):
            by_span[entity.span.start, entity.span.end].append(asdict(reason))
        expected = before[source]["entities"]
        for i, (old, new) in enumerate(zip(expected, after[source]["entities"], strict=True)):
            if old["verdict"] not in ("matched", "wrong_or_missing_type"):
                continue
            span = old["mention"]
            for submitted in old["actual_types"]:
                confusion[submitted][old["expected_type"]] += 1
            if old["verdict"] == "matched" and new["verdict"] == "matched":
                continue
            rows.append({
                "delivery": source, "index": i, "expected": old, "after": new,
                "proposals": by_span[span["start"], span["end"]],
                "reason": "lost" if old["verdict"] == "matched" else "different" if old["actual_types"] else "absent",
            })
    return {"counts": dict(Counter(r["reason"] for r in rows)), "cases": rows,
            "type_crosswalk_for_diagnosis_only": [
                {"submitted": name, "expected_counts": dict(counts), "ambiguous": len(counts) > 1}
                for name, counts in sorted(confusion.items())
            ]}


def _ranks(item: CandidateInput, base: Prediction, order: ReviewOrder, case: dict) -> list[dict]:
    original = _coverage(item, base, case)
    spans = {e["id"]: (e["mention"]["start"], e["mention"]["end"]) for e in case["entities"]}
    slots = {span: i for i, span in enumerate(item.slots, 1)}
    rows = []
    for i, edge in enumerate(case["relationships"]):
        if str(i) not in original:
            continue
        a, b = spans[edge["subject_id"]], spans[edge["object_id"]]
        left, right = slots.get(a), slots.get(b)
        reason = original[str(i)]
        ranked = distance = None
        if left is not None and right is not None and left != right and (left, right) in order.directions:
            pair = (min(left, right), max(left, right))
            ranked = order.ranked.index(pair) + 1 if pair in order.ranked else None
            distance = order.distance.index(pair) + 1 if pair in order.distance else None
        if (ranked is not None and ranked <= PAIR_LIMIT) != (reason == "selected"):
            raise ValueError("First-page coverage differs from original direction")
        rows.append({"delivery": item.message.source_id, "index": i, "verdict": edge["verdict"],
                     "subject": a, "object": b, "slots": [left, right], "predicate": edge["predicate"],
                     "baseline": reason, "rank": ranked, "distance_rank": distance})
    return rows


def _budgets(orders: list[ReviewOrder], rows: list[dict]) -> dict:
    eligible = [row for row in rows if row["baseline"] != "no_reviewable_pair"]
    curve = []
    for pages in PAGE_BUDGETS:
        bound = pages * PAIR_LIMIT
        hits = sum(row["rank"] is not None and row["rank"] <= bound for row in eligible)
        curve.append({
            "budget": pages, "pages": sum(order.pages(pages) for order in orders),
            "pairs": sum(min(order.possible, bound) for order in orders),
            "saturated": sum(order.possible > bound for order in orders),
            "hits": hits, "coverage": hits / len(eligible) if eligible else None,
            "distance_hits": sum(r["distance_rank"] is not None and r["distance_rank"] <= bound for r in eligible),
        })
    return {"eligible": len(eligible), "baseline": dict(Counter(row["baseline"] for row in rows)),
            "possible_pairs": sum(order.possible for order in orders), "budgets": curve,
            "rows": rows, "pair_answers": "unmeasured"}


def analyze(directory: Path) -> dict:
    receipt = load_receipt(directory)
    if not receipt.metadata["historical"]:
        raise ValueError("This retrospective requires the enrolled historical experiments")
    data = (directory / "experiments.json").read_bytes()
    if sha256(data).hexdigest() != receipt.metadata["files"]["experiments.json"]:
        raise ValueError("Experiment changed during load")
    report = _read(data)
    context = report["context"]
    base, _ = _predict_all(receipt)
    trials = _freeze(receipt, base, context["replay"]["opening"]["trace"], context["cases"])

    # Only the diagnostic joins below have access to reviewed labels or expected graph rows.
    fixture = ROOT / "world_drafts"
    labels = read_vineyard_extraction_labels({
        **json.loads((fixture / "vineyard_equipment_depot.json").read_bytes()),
        "expected_graph": json.loads((fixture / "vineyard_expected_graph.json").read_bytes()),
    }, world_drafts=fixture)
    if labels["sha256"] != receipt.labels_digest:
        raise ValueError("Changed reviewed labels")
    messages = {item.message.source_id: item.message for item in receipt.inputs}
    raw = {item.message.source_id: item.raw for item in receipt.inputs}
    control = {k: v.control for k, v in trials.items()}
    normalized = {k: v.normalized for k, v in trials.items()}
    suggested = {k: v.suggested for k, v in trials.items()}
    prior, before, after = (score_reviewed_extraction(labels, messages, values)
                            for values in (control, normalized, suggested))
    rows = []
    for item in receipt.inputs:
        key = item.message.source_id
        rows.extend(_ranks(item, base[key], trials[key].order, prior["cases"][key]))
    budgets = _budgets([t.order for t in trials.values()], rows)
    verdicts = prior["relationships"]["verdicts"]
    if len(rows) != sum(verdicts.get(v, 0) for v in ("missing_relationship", "reverse_direction_only")):
        raise ValueError("Unaccounted directional miss")
    return {
        "source_run": receipt.metadata, "decision": "keep_control", "canonical": receipt.canonical,
        "control": {k: prior[k] for k in ("entities", "relationships")},
        "normalization": _compare(labels, messages, raw, control, normalized),
        "participant_vs_control": _compare(labels, messages, raw, control, suggested),
        "participant_vs_normalization": _compare(labels, messages, raw, normalized, suggested),
        "typing": _types(trials, before["cases"], after["cases"]),
        "discovery": budgets, "admission": audit_admission(receipt, report),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--allow-local-processing", action="store_true", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Choose a new private report path")
    result = analyze(args.directory)
    if scan_vineyard_report_identity(result):
        raise ValueError("Unexpected protocol identity in report")
    _write(args.output, result)
    print("Report saved to", args.output)


if __name__ == "__main__":
    main()

"""Offline candidate graph replay over a verified direct-class run. Never makes provider calls."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from build_belief_world_grading import read_vineyard_extraction_labels
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
)
from memorii.core.semantic_ingestion.grounded_candidates import (
    CandidateLayer,
    GroundedCandidates,
)
from memorii.core.semantic_ingestion.relationship_pairs import (
    missing_pairs,
    uncovered_directions,
)
from memorii.tools.identity_hygiene import scan_vineyard_report_identity
from run_belief_world_evals import _write

from .candidate_inputs import ROOT, CandidateInput, Receipt, load_receipt
from .meaning_trial import _empty, _measure
from .reviewed_extraction_scoring import score_reviewed_extraction
from .statement_comparison import _changes


@dataclass(frozen=True)
class Prediction:
    normalized: ExtractionResult | None
    combined: ExtractionResult | None
    shortlist: tuple[tuple[int, int], ...]
    directions: frozenset[tuple[int, int]]
    details: dict


def _layer(layer: CandidateLayer) -> dict:
    # Member addresses are local to the source. Keep observations and advice separate.
    claims, beliefs = [], []
    for claim in layer.claims:
        row = claim.proposal
        claims.append({
            "member_id": row.member_id, "subject": claim.subject, "target": claim.target, "speaker": claim.speaker,
            "predicate": row.predicate, "citation": row.span.model_dump(mode="json"),
            "qualifiers": [span.model_dump(mode="json") for span in row.qualifiers],
            "attribution": row.attribution_span.model_dump(mode="json") if row.attribution_span else None,
            "object": row.object.model_dump(mode="json"), "subject_reference": row.subject.model_dump(mode="json"),
        })
        beliefs.append({
            "member_id": row.member_id, "polarity": row.polarity, "modality": row.modality,
            "basis": row.basis, "interval": row.interval.model_dump(mode="json"),
            "status": row.assessment.projected_status, "qualification": row.qualification,
            "reviewed_support": claim.reviewed_support, "evidence": [e.model_dump(mode="json") for e in row.evidence],
        })
    return {
        "source": layer.source.model_dump(mode="json"),
        "mentions": [{"member_id": m.member_id, "span": m.span.model_dump(mode="json"), "label": m.label}
                     for m in layer.mentions],
        "claims": claims, "beliefs": beliefs,
        "observations": [e.model_dump(mode="json") for e in layer.observations],
        "vocabulary": [{**asdict(item), "citation": item.citation.model_dump(mode="json")} for item in layer.vocabulary],
    }


def _summary(graph: GroundedCandidates) -> dict:
    layers = graph.layers()
    rows = [obs for layer in layers for obs in layer.observations]
    claims = [c for layer in layers for c in layer.claims]
    return {
        "deliveries": len(layers), "mentions": sum(len(layer.mentions) for layer in layers),
        "claims": len(claims), "reviewed_support": sum(c.reviewed_support for c in claims),
        "observations": len(rows), "business_statements": sum(e.business_statement is not None for e in rows),
        "source_statements": sum(e.statement is not None for e in rows),
        "actor_ids": sorted({stmt.actor.actor_id for e in rows if (stmt := e.statement or e.business_statement)}),
        "vocabulary": {kind: len({v.label for layer in layers for v in layer.vocabulary if v.kind == kind})
                       for kind in ("entity", "predicate")},
    }


def _predict(graph: GroundedCandidates, item: CandidateInput) -> Prediction:
    message, control = item.message, item.control
    if control is None:
        return Prediction(None, None, (), frozenset(), {"status": "unavailable"})
    shortlist = missing_pairs(message, control, item.slots)
    if item.requested is not None and shortlist != item.requested:
        raise ValueError("The saved shortlist differs from the source-bound selection")
    allowed = uncovered_directions(message, control, item.slots)
    directions = frozenset((i, j) for i, j in allowed if tuple(sorted((i, j))) in shortlist)
    combined = None
    if item.pairs is not None:
        combined = graph.preview(message, item.pairs, aliases=item.aliases).normalized
    result = graph.advance(message, control, supported=item.supported, recovered=item.recovered, aliases=item.aliases)
    details = {
        "status": "recovered_mentions" if item.recovered else "screened",
        "prior_sources": [hit.source.source_id for hit in result.prior],
        "prior_observations": [ev.occurrence_id for hit in result.prior for ev in hit.observations],
        "spelling_edits": result.spelling_edits, "contextual_edits": result.contextual_edits,
        "conflicts": result.conflicts, "predicate_alternatives": dict(result.alternatives),
        "slots": item.slots, "shortlist": shortlist,
        "eligible_directions": sorted(directions), "candidate_layer": _layer(result.layer),
    }
    return Prediction(result.normalized, combined, shortlist, directions, details)


def _predict_all(receipt: Receipt) -> tuple[dict[str, Prediction], dict]:
    allowed = {i.message.source_id: i.message for i in receipt.inputs}
    if len(allowed) != len(receipt.inputs) or len(allowed) != receipt.opening_count + 2:
        raise ValueError("Expected a unique opening and two alternative continuations")
    graph = GroundedCandidates(receipt.inputs[0].message.scope, lambda m: allowed.get(m.source_id) == m)
    predictions = {}
    for item in receipt.inputs[:receipt.opening_count]:
        predictions[item.message.source_id] = _predict(graph, item)
    summaries = {"opening": _summary(graph)}
    for name, item in zip(("question", "signed_release"), receipt.inputs[receipt.opening_count:], strict=True):
        branch = graph.fork()
        predictions[item.message.source_id] = _predict(branch, item)
        summaries[name] = _summary(branch)
    return predictions, summaries


def _coverage(item: CandidateInput, prediction: Prediction, case: dict) -> dict:
    index = {slot: i for i, slot in enumerate(item.slots, 1)}
    refs = {e["id"]: index.get((e["mention"]["start"], e["mention"]["end"])) for e in case["entities"]}
    losses = {}
    for i, row in enumerate(case["relationships"]):
        if row["verdict"] not in ("missing_relationship", "reverse_direction_only"):
            continue
        a, b = refs[row["subject_id"]], refs[row["object_id"]]
        if a is None or b is None or a == b:
            reason = "no_reviewable_pair"
        elif (a, b) in prediction.directions:
            reason = "selected"
        else:
            reason = "not_selected"
        losses[str(i)] = reason
    return losses


def _compare(review: dict, messages: dict[str, SourceMessage], raw: dict[str, ExtractionResult],
             control: dict[str, ExtractionResult], variant: dict[str, ExtractionResult]) -> dict:
    keys = [k for k in control if k in variant]
    unavailable = [k for k in messages if k not in variant]
    if not variant:
        return {"status": "unmeasured", "available": [], "unavailable": unavailable}
    complete = {k: variant[k] if k in variant else _empty(raw[k]) for k in messages}
    result = {"available": list(variant), "unavailable": unavailable, "metrics": _measure(review, messages, complete),
              "status": "partial" if unavailable else "measured"}
    if keys:
        paired = {"messages": [row for row in review["messages"] if row["id"] in keys]}
        cohort = {k: messages[k] for k in keys}
        before, after = ({k: arm[k] for k in keys} for arm in (control, variant))
        old, new = (score_reviewed_extraction(paired, cohort, values)["cases"] for values in (before, after))
        changes = {k: _changes(old[k], new[k]) for k in keys}
        totals = {metric: {way: sum(len(change[metric][way]) for change in changes.values())
                           for way in ("added", "lost")} for metric in changes[keys[0]]}
        result["paired"] = {"sources": keys, "control": _measure(paired, cohort, before),
                            "candidate": _measure(paired, cohort, after), "delta": totals, "cases": changes}
    return result


def replay(receipt: Receipt) -> dict:
    predictions, summaries = _predict_all(receipt)
    # No scorer, expected graph, or annotations are available to the projection code.
    fixture = ROOT / "world_drafts"
    review = read_vineyard_extraction_labels({
        **json.loads((fixture / "vineyard_equipment_depot.json").read_bytes()),
        "expected_graph": json.loads((fixture / "vineyard_expected_graph.json").read_bytes()),
    }, world_drafts=fixture)
    if review["sha256"] != receipt.labels_digest:
        raise ValueError("The reviewed labels differ from the original run")
    inputs = {i.message.source_id: i for i in receipt.inputs}
    messages = {k: item.message for k, item in inputs.items()}
    raw = {k: item.raw for k, item in inputs.items()}
    control = {k: i.control for k, i in inputs.items() if i.control is not None}
    comparison = {}
    for name, views in (
        ("control", control),
        ("normalization", {k: p.normalized for k, p in predictions.items() if p.normalized is not None}),
        ("pairs", {k: i.pairs for k, i in inputs.items() if i.pairs is not None}),
        ("combined", {k: p.combined for k, p in predictions.items() if p.combined is not None}),
    ):
        comparison[name] = _compare(review, messages, raw, control, views)
    base = {k: i.control if i.control is not None else _empty(i.raw) for k, i in inputs.items()}
    cases = score_reviewed_extraction(review, messages, base)["cases"]
    coverage = {k: _coverage(i, predictions[k], cases[k]) for k, i in inputs.items() if i.control is not None}
    screened = {k: i.control for k, i in inputs.items() if i.control is not None and i.reused_control}
    return {
        "report_version": 1, "source_run": receipt.metadata, "decision": "keep_control",
        "screened_only": _compare(review, messages, raw, control, screened),
        "arms": comparison, "canonical": receipt.canonical, "provisional": summaries,
        "missing_relationships": {
            "counts": dict(Counter(value for row in coverage.values() for value in row.values())),
            "cases": coverage, "shortlisted_pairs": sum(len(p.shortlist) for p in predictions.values()),
        },
        "cases": {k: p.details for k, p in predictions.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--allow-local-processing", action="store_true", required=True,
                        help="Process this exact local source cohort in memory, with no external calls.")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Use a new output path to preserve prior reports")
    result = replay(load_receipt(args.directory))
    if scan_vineyard_report_identity(result):
        raise ValueError("Invalid replay protocol identity")
    _write(args.output, result)
    print("Report saved to", args.output)


if __name__ == "__main__":
    main()

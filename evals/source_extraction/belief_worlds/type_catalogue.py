"""Replay two archived description treatments against earlier direct graph vocabulary, offline."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
from memorii.core.semantic_ingestion.grounded_candidates import GroundedCandidates
from memorii.core.semantic_ingestion.relationship_prompts import DescribedType
from memorii.core.semantic_ingestion.semantic_type_catalogue import (
    CatalogueTrial,
    ResolvedType,
    TypeChoice,
    TypeUse,
    resolve_types,
)
from memorii.core.semantic_ingestion.semantic_type_review import TypeReading, TypeReview
from pydantic import TypeAdapter

from .candidate_inputs import ROOT, Receipt, _read
from .candidate_replay import _compare
from .contextual_extraction import reviewed_labels
from .reviewed_extraction_scoring import score_reviewed_extraction
from .type_comparison import _details, _registrations, _save, prepare

TREATMENTS = ("descriptions", "combined")
_CHOICE = TypeAdapter(TypeChoice)
_USE = TypeAdapter(TypeUse)
_RESOLVED = TypeAdapter(ResolvedType)


@dataclass(frozen=True)
class Replay:
    arms: dict[str, dict[str, CatalogueTrial]]
    resolved: dict[str, tuple[ResolvedType, ...]]
    predictions: dict[str, ExtractionResult]


def _load(path: Path, receipt: Receipt, model: str) -> tuple[str, dict]:
    archive = _read((ROOT / "typing_archive.json").read_bytes())
    data = path.read_bytes()
    digest = sha256(data).hexdigest()
    if digest != archive["comparison_sha256"]:
        raise ValueError("Unknown or changed typing report")
    report = _read(data)
    source = report["source_run"]
    if (report["mode"] != "live" or report["model"] != model
            or report["implementation"] != archive["producer"] or report["prompts"] != _registrations()
            or source["files"] != receipt.metadata["files"] or source["run_id"] != receipt.metadata["run_id"]
            or list(report["cases"]) != [i.message.source_id for i in receipt.inputs]):
        raise ValueError("Typing report differs from the enrolled cohort")
    # The archive also contains scores and annotations. Only source decisions cross this boundary.
    return digest, {k: {name: case[name] for name in TREATMENTS} for k, case in report["cases"].items()}


def _rebind(review: TypeReview, case: dict) -> tuple[tuple[TypeReading, ...], ...]:
    if case["complete"] is not True:
        raise ValueError("Incomplete source review")
    decisions = iter(case["decisions"])
    pages = []
    for page in review.pages:
        expected = []
        answers = []
        for n, i in enumerate(page.page.entities, 1):
            entity = review.refinement.review.original.entities[i]
            row = next(decisions, None)
            if (row is None or row["member"] != entity.member_id or row["baseline"] != entity.proposed_type
                    or row["mention"] != entity.span.model_dump(mode="json")):
                raise ValueError("Different member, occurrence or baseline")
            expected.append(row)
            if row["status"] == "rejected":
                if row["answer"] is not None or row["citation"] is not None or not row["reason"]:
                    raise ValueError("Unexpected data in rejected row")
                # No rejected text was saved. Supply a no-edit slot and report the rejection separately.
                answers.append(DescribedType(index=n, description=None, function=None, parent_type=None,
                                             evidence=None, occurrence=None, label=None).model_dump())
            else:
                answers.append(row["answer"])
        readings = page.bind(json.dumps({"entities": answers}), describe=True)
        for saved, actual in zip(expected, readings, strict=True):
            if saved["status"] != "rejected" and _details(actual) != saved:
                raise ValueError("Bound type or citation differs from the archive")
        pages.append(readings)
    if next(decisions, None) is not None:
        raise ValueError("Unexpected extra type decision")
    return tuple(pages)


def _project(receipt: Receipt, reviews: dict[str, TypeReview], cases: dict) -> Replay:
    allowed = {i.message.source_id: i.message for i in receipt.inputs}
    opening = GroundedCandidates(receipt.inputs[0].message.scope, lambda m: allowed.get(m.source_id) == m)
    outputs: dict[str, dict[str, CatalogueTrial]] = {name: {} for name in TREATMENTS}
    resolved = {}
    predictions = {}
    for idx, item in enumerate(receipt.inputs):
        message = item.message
        key = message.source_id
        graph = opening if idx < receipt.opening_count else opening.fork()
        if item.control is None or reviews[key].refinement.review.message != message:
            raise ValueError("Missing original control or mismatched source")
        readings = {name: _rebind(reviews[key], cases[key][name]) for name in TREATMENTS
                    if cases[key][name]["complete"] is True}
        trials, resolved[key], predictions[key] = resolve_types(graph, reviews[key], readings)
        for name, trial in trials.items():
            outputs[name][key] = trial
        # No review, subtype or projected type feeds the vocabulary. Both continuations fork the same opening.
        graph.advance(message, item.control, supported=item.supported, recovered=item.recovered, aliases=item.aliases)
    return Replay(outputs, resolved, predictions)


def _contrast(receipt: Receipt, labels: dict, baseline: dict[str, ExtractionResult],
              values: dict[str, ExtractionResult]) -> dict:
    messages = {i.message.source_id: i.message for i in receipt.inputs}
    raw = {i.message.source_id: i.raw for i in receipt.inputs}
    if not values:
        raise ValueError("No complete descriptions to replay")
    result = _compare(labels, messages, raw, baseline, values)["paired"]
    if any(any(counts.values()) for key, counts in result["delta"].items() if key != "entities"):
        raise ValueError("Type review changed protected results")
    return result


def _summarize(receipt: Receipt, labels: dict, baseline: dict[str, ExtractionResult],
               trials: dict[str, CatalogueTrial], cases: dict, name: str) -> dict:
    def contrast(values: dict[str, ExtractionResult]) -> dict:
        return _contrast(receipt, labels, baseline, values)

    choices = [c for t in trials.values() for c in t.decisions]
    complete = {k: t.canonical for k, t in trials.items()}
    return {
        "unavailable": [k for k in baseline if k not in trials],
        "rejected": dict(Counter(r["reason"] for k in trials for r in cases[k][name]["decisions"]
                                 if r["status"] == "rejected")),
        "reasons": dict(Counter(c.reason for c in choices)),
        "subtypes": sum(c.subtype is not None for c in choices),
        "distinct_subtypes": len({(c.canonical, c.subtype) for c in choices if c.subtype is not None}),
        "specific": contrast({k: t.specific for k, t in trials.items()}),
        "parent_first": contrast({k: t.parent_first for k, t in trials.items()}),
        "catalogue": contrast(complete),
        "catalogue_with_baseline_fallback": contrast({**baseline, **complete}),
        "decisions": {k: [_CHOICE.dump_python(c, mode="json") for c in t.decisions] for k, t in trials.items()},
    }


def _audit(receipt: Receipt, labels: dict, baseline: dict[str, ExtractionResult], reviews: dict[str, TypeReview],
           outputs: Replay, paired: dict) -> dict:
    """Diagnose baseline misses after scoring. No answer here is an input to the catalogue."""
    messages = {i.message.source_id: i.message for i in receipt.inputs}
    cases = score_reviewed_extraction(labels, messages, baseline)["cases"]
    misses = []
    for key, case in cases.items():
        editable = {(baseline[key].entities[i].span.start, baseline[key].entities[i].span.end)
                    for i in reviews[key].refinement.entities}
        trials = [arm[key] for arm in outputs.arms.values() if key in arm]
        for index, row in enumerate(case["entities"]):
            if row["verdict"] != "wrong_or_missing_type":
                continue
            mention = row["mention"]
            position = mention["start"], mention["end"]
            expected = row["expected_type"].casefold()
            available = expected in {term.casefold() for term in trials[0].vocabulary}
            offered = any(term and term.casefold() == expected for trial in trials for c in trial.decisions
                          if (c.mention.start, c.mention.end) == position
                          for term in (c.proposed_label, c.proposed_parent))
            if position not in editable:
                reason = "protected"
            elif index in paired["cases"][key]["entities"]["added"]:
                reason = "corrected"
            elif not available:
                reason = "outside_catalogue"
            elif not offered:
                reason = "not_proposed"
            else:
                reason = "not_selected"
            misses.append({"source": key, "mention": mention, "expected_type": row["expected_type"],
                           "available": available, "offered": offered, "reason": reason})
    return {"counts": dict(Counter(r["reason"] for r in misses)), "rows": misses}


def replay(directory: Path, comparison: Path) -> dict:
    receipt, model, reviews = prepare(directory)
    digest, cases = _load(comparison, receipt, model)
    outputs = _project(receipt, reviews, cases)
    baseline = {k: r.refinement.review.original for k, r in reviews.items()}
    # Freeze all predictions before joining them to any reviewed type or strict scoring result.
    labels = reviewed_labels(receipt)
    arms = {name: _summarize(receipt, labels, baseline, trials, cases, name)
            for name, trials in outputs.arms.items()}
    combined = _contrast(receipt, labels, baseline, outputs.predictions)
    vocabulary = {k: {term: [_USE.dump_python(w, mode="json") for w in pair] for term, pair in t.vocabulary.items()}
                  for trials in outputs.arms.values() for k, t in trials.items()}
    return {
        "mode": "offline", "new_dispatches": 0, "typing_sha256": digest, "source_run": receipt.metadata,
        "baseline": combined["control"], "pooled": combined,
        "baseline_misses": _audit(receipt, labels, baseline, reviews, outputs, combined),
        "resolved_types": {k: [_RESOLVED.dump_python(c, mode="json") for c in choices]
                           for k, choices in outputs.resolved.items()},
        "vocabulary_before_source": vocabulary, "arms": arms,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("comparison", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Use a new output path")
    report = replay(args.directory, args.comparison)
    _save(args.output, report)
    for name, arm in report["arms"].items():
        print(name, "unavailable", arm["unavailable"])
        for view in ("specific", "parent_first", "catalogue", "catalogue_with_baseline_fallback"):
            paired = arm[view]
            before, after = paired["control"]["entities"], paired["candidate"]["entities"]
            print(view, before["exact_span_and_type"], "->", after["exact_span_and_type"],
                  "of", after["exact_span"], paired["delta"]["entities"])
    print("Pooled catalogue", report["pooled"]["candidate"]["entities"], report["pooled"]["delta"]["entities"])
    print("Saved offline comparison to", args.output)


if __name__ == "__main__":
    main()

"""Offline, as-of comparison of business type discovery, look-back and missed field recovery."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
from memorii.core.semantic_ingestion.business_type_history import (
    BusinessTypeHistory,
    ClassUse,
    TypeRevision,
    TypeSnapshot,
)
from memorii.core.semantic_ingestion.semantic_type_review import TypeReview
from pydantic import TypeAdapter

from .candidate_inputs import Receipt, _read
from .candidate_replay import _compare
from .contextual_extraction import _retained, reviewed_labels
from .reviewed_extraction_scoring import score_reviewed_extraction
from .type_catalogue import TREATMENTS, _load, _rebind
from .type_comparison import _save, prepare

_REVISION = TypeAdapter(TypeRevision)
_HINTS = TypeAdapter(tuple[tuple[ClassUse, ClassUse, ClassUse], ...])
_MODES = {"lookback_only": (False, False), "discovery_and_lookback": (True, False), "with_missing": (True, True)}
Views = dict[str, ExtractionResult]


@dataclass
class History:
    baseline: Views = field(default_factory=dict)
    arrival: Views = field(default_factory=dict)
    opening: dict[str, Views] = field(default_factory=dict)
    endings: dict[str, dict[str, Views]] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)
    terms: dict[str, list[str]] = field(default_factory=dict)
    initial_classes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    latest_classes: dict[str, tuple[str, ...]] = field(default_factory=dict)


def _snapshot(history: BusinessTypeHistory, sources: list[str]) -> dict[str, dict[str, TypeSnapshot]]:
    return {name: {k: history.snapshot(k, business=business, recover=recover) for k in sources}
            for name, (business, recover) in _MODES.items()}


def _results(snapshot: dict[str, dict[str, TypeSnapshot]]) -> dict[str, Views]:
    return {name: {k: view.result for k, view in group.items()} for name, group in snapshot.items()}


def _changes(before: dict[str, TypeSnapshot], after: dict[str, TypeSnapshot]) -> dict:
    changes = {}
    for key, view in after.items():
        previous = before[key].revisions if key in before else ()
        if view.revisions != previous:
            changes[key] = {
                "previous": [_REVISION.dump_python(r, mode="json") for r in previous],
                "current": [_REVISION.dump_python(r, mode="json") for r in view.revisions],
            }
    return changes


def _run(receipt: Receipt, reviews: dict[str, TypeReview], cases: dict, traces: list[dict]) -> History:
    allowed = {i.message.source_id: i.message for i in receipt.inputs}
    opening = BusinessTypeHistory(receipt.inputs[0].message.scope, lambda m: allowed.get(m.source_id) == m)
    prefix: list[str] = []
    previous: dict[str, dict[str, TypeSnapshot]] = {name: {} for name in _MODES}
    trial = History()
    for n, (item, trace) in enumerate(zip(receipt.inputs, traces, strict=True)):
        message = item.message
        key = message.source_id
        if item.control is None or message != reviews[key].refinement.review.message:
            raise ValueError("Unmeasured delivery or wrong type review")
        branch = n >= receipt.opening_count
        graph = opening.fork() if branch else opening
        readings = {name: _rebind(reviews[key], cases[key][name]) for name in TREATMENTS
                    if cases[key][name]["complete"] is True}
        trial.baseline[key] = graph.advance(
            reviews[key], item.control, readings, retained=_retained(item, trace),
            supported=item.supported, recovered=item.recovered, aliases=item.aliases,
        )
        current = _snapshot(graph, [*prefix, key])
        if current["lookback_only"][key].result != trial.baseline[key]:
            raise ValueError("Arrival without context must reproduce the frozen catalogue")
        contextual = current["discovery_and_lookback"][key]
        trial.arrival[key] = contextual.result
        trial.initial_classes[key] = contextual.vocabulary
        if branch:
            trial.latest_classes[key] = contextual.vocabulary
        else:
            for k, view in current["discovery_and_lookback"].items():
                trial.latest_classes[k] = view.vocabulary
        trial.terms[key] = sorted(set(contextual.vocabulary) - set(current["lookback_only"][key].vocabulary))
        trial.events.append({
            "trigger": key, "observed_at": message.observed_at.isoformat(), "continuation": branch,
            "changes": {name: _changes(previous[name], current[name]) for name in current},
            "nested_review_only": _HINTS.dump_python(graph.nested_hints(), mode="json"),
        })
        if branch:
            trial.endings[key] = _results(current)
        else:
            previous = current
            prefix.append(key)
    trial.opening = _results(previous)
    return trial


def _audit(cases: dict, trial: History, final: Views) -> dict:
    coverage = Counter()
    revisions = Counter()
    opportunities = Counter()
    for key, case in cases.items():
        initial = {term.casefold() for term in trial.initial_classes[key]}
        latest = {term.casefold() for term in trial.latest_classes[key]}
        targets = {}
        for row in case["entities"]:
            mention = row["mention"]
            expected = row["expected_type"].casefold()
            targets[mention["start"], mention["end"]] = expected
            if row["verdict"] == "wrong_or_missing_type":
                coverage["at_arrival" if expected in initial else
                         "later_only" if expected in latest else "never_available"] += 1
            elif row["verdict"] in ("missing_span", "overlapping_span"):
                # Diagnostic ceiling only. A matching string never authorizes a new entity.
                later = [e for other, result in trial.baseline.items()
                         if other in trial.opening["discovery_and_lookback"]
                         and result.source.observed_at > trial.baseline[key].source.observed_at
                         for e in result.entities if e.span.quote == mention["text"]]
                opportunities["same_text_and_type" if any(
                    e.proposed_type and e.proposed_type.casefold() == expected for e in later
                ) else "same_text" if later else "no_exact_repeat"] += 1
        for old, new in zip(trial.arrival[key].entities, final[key].entities, strict=True):
            if (old.member_id, old.span) != (new.member_id, new.span):
                raise ValueError("Different mention in look-back comparison")
            if old.proposed_type == new.proposed_type:
                continue
            target = targets.get((old.span.start, old.span.end))
            revisions["outside_exact_spans" if not target else
                      "corrected" if new.proposed_type and new.proposed_type.casefold() == target else
                      "lost" if old.proposed_type and old.proposed_type.casefold() == target else "still_wrong"] += 1
    return {"class_coverage_on_typing_misses": dict(coverage), "lookback_edits": dict(revisions),
            "later_opening_mentions_of_missing_spans": dict(opportunities)}


def _score(labels: dict, receipt: Receipt, trial: History) -> dict:
    messages = {i.message.source_id: i.message for i in receipt.inputs}
    raw = {i.message.source_id: i.raw for i in receipt.inputs}

    def compare(before: Views, after: Views) -> dict:
        if list(before) != list(after):
            raise ValueError("Different source cohort")
        subset = {"messages": [row for row in labels["messages"] if row["id"] in after]}
        cohort = {k: messages[k] for k in after}
        paired = _compare(subset, cohort, raw, before, after)["paired"]
        if any(any(paired["delta"][m].values()) for m in ("relationships", "citations", "qualified_citations")):
            raise ValueError("Type trial changed relationship results")
        if any(before[k].relationships != after[k].relationships for k in after):
            raise ValueError("Relationship change in type trial")
        return paired

    # One full denominator. The opening freezes before either ending. Each ending contributes
    # just its own answer. Revisions caused by endings are measured separately on their fork.
    full = {name: {**trial.opening[name], **{k: branch[name][k] for k, branch in trial.endings.items()}}
            for name in _MODES}
    arms = {"discovery": compare(trial.baseline, trial.arrival),
            **{name: compare(trial.baseline, view) for name, view in full.items()}}
    for name in ("discovery", "lookback_only", "discovery_and_lookback"):
        if any(arms[name]["delta"]["mentions"].values()):
            raise ValueError("Type-only view changed a reviewed mention")
    branches = {}
    for key, branch in trial.endings.items():
        branches[key] = {}
        for name, view in branch.items():
            original = {**trial.opening[name], key: view[key]}
            branches[key][name] = compare(original, view)
    original = score_reviewed_extraction(labels, messages, trial.baseline)["cases"]
    return {
        "audit": _audit(original, trial, full["discovery_and_lookback"]),
        "arms": arms, "lookback_vs_arrival": compare(trial.arrival, full["discovery_and_lookback"]),
        "missing_vs_retyped": compare(full["discovery_and_lookback"], full["with_missing"]),
        "endings_vs_frozen_opening": branches, "events": trial.events,
        "additional_classes_at_arrival": trial.terms,
        "original_types": {k: case["entities"] for k, case in original.items()},
    }


def replay(directory: Path, comparison: Path) -> dict:
    receipt, model, reviews = prepare(directory)
    digest, cases = _load(comparison, receipt, model)
    data = (directory / "experiments.json").read_bytes()
    if sha256(data).hexdigest() != receipt.metadata["files"]["experiments.json"]:
        raise ValueError("Source experiment changed since enrollment")
    recorded = _read(data)["context"]["replay"]
    traces = [*recorded["opening"]["trace"],
              *(recorded["branches"][k]["trace"] for k in ("question", "signed_release"))]
    trial = _run(receipt, reviews, cases, traces)
    # No scored row or expected class enters any of the timeline snapshots.
    return {"mode": "offline", "new_dispatches": 0, "typing_sha256": digest, "source_run": receipt.metadata,
            **_score(reviewed_labels(receipt), receipt, trial)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("comparison", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Choose a new private report path")
    report = replay(args.directory, args.comparison)
    _save(args.output, report)
    for name, result in report["arms"].items():
        print(name, result["candidate"]["entities"], result["delta"]["entities"])
    print("Saved offline history to", args.output)


if __name__ == "__main__":
    main()

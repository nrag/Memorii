"""Run the contextual profiles once, then grade the detached projections."""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from time import perf_counter

from in_memory_belief_graph import InMemoryBeliefGraph
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
)
from memorii.core.semantic_ingestion.context_dispatch import ContextTrial

from .context_replay import DirectHistory
from .discovery import _percentile
from .discovery_session import DiscoverySession
from .meaning_trial import _empty, _measure, _precision_counts
from .producer import ExtractorSession
from .provisional import ProvisionalGraph
from .replay import ReplayRun
from .replay_context import ReplayProfile
from .reviewed_extraction_scoring import score_reviewed_extraction

VIEWS = ("typed", "normalized", "supported")
CATALOGUE_VIEWS = ("typed", "expanded", "combined", "screened")
CATALOGUE_STAGES = ("catalogue", "links", "verify")


def per_message_precision(labels: dict, messages: dict[str, SourceMessage],
                          results: dict[str, ExtractionResult]) -> dict:
    return {item["id"]: dict(_precision_counts(item, messages[item["id"]], results[item["id"]]))
            for item in labels["messages"]}


def attempt_cost(attempts: list[dict]) -> dict:
    sent = [row for row in attempts if row["dispatched"]]
    elapsed = [row["elapsed_seconds"] * 1000 for row in sent]
    return {
        "dispatches": len(sent),
        **{key: sum(row[key] for row in sent) if all(type(row[key]) is int for row in sent) else None
           for key in ("input_tokens", "output_tokens")},
        "elapsed_p50_ms": _percentile(elapsed, 0.5),
        "elapsed_p95_ms": _percentile(elapsed, 0.95),
    }


@dataclass
class ContextRun:
    results: dict[str, ExtractionResult] = field(default_factory=dict)
    trials: dict[str, ContextTrial] = field(default_factory=dict)
    cases: dict[str, dict] = field(default_factory=dict)
    opening: ReplayRun | None = None
    branches: dict[str, ReplayRun] = field(default_factory=dict)
    provisional: dict[str, dict] = field(default_factory=dict)
    catalogue: bool = False

    def grade(self, labels: dict, messages: dict[str, SourceMessage]) -> dict:
        projections = {}
        views = CATALOGUE_VIEWS if self.catalogue else VIEWS
        stages = CATALOGUE_STAGES if self.catalogue else ("normalize", "verify")
        for view in views:
            projected = {key: call.output.views.get(view, _empty(self.results[key])) for key, call in self.trials.items()}
            projections[view] = {
                "available": [key for key, call in self.trials.items() if view in call.output.views],
                "precision": _measure(labels, messages, projected),
                "per_message_precision": per_message_precision(labels, messages, projected),
                "strict": score_reviewed_extraction(labels, messages, projected),
            }
        elapsed = [case["elapsed_ms"] for case in self.cases.values()]
        return {
            "cases": self.cases, "projections": projections,
            "cost": {stage: attempt_cost([row for case in self.cases.values()
                                           for row in case["attempts"] if row["stage"] == stage])
                     for stage in stages},
            **({"provisional": self.provisional} if self.provisional else {}),
            "elapsed_p50_ms": _percentile(elapsed, 0.5),
            "elapsed_p95_ms": _percentile(elapsed, 0.95),
        }


def run_context(messages: dict[str, SourceMessage], session: ExtractorSession, scope: str,
                experiment: DiscoverySession, profile: ReplayProfile | None) -> ContextRun:
    count = experiment.opening_count
    if (count is None) != (profile is None) or (count is not None and len(messages) != count + 2):
        raise ValueError("Expected an isolated cohort or an opening and two sibling branches")
    catalogue = experiment.mode == "catalogue"
    ttl = timedelta(minutes=4 if catalogue else 3)
    opening = DirectHistory(scope, session.clock, profile, snapshot_ttl=ttl) if profile else None
    candidates = ProvisionalGraph(scope, session.extractor.source_processing_is_authorized) if opening else None
    empty = InMemoryBeliefGraph(scope=scope, clock=session.clock, snapshot_lifetime=timedelta(minutes=3))
    run = ContextRun(catalogue=catalogue)
    for index, (key, message) in enumerate(messages.items()):
        if message.scope != scope:
            raise ValueError("Direct input outside session scope")
        started = perf_counter()
        branch = count is not None and index >= count
        history = opening.fork() if opening and branch else opening
        read = history.begin(message) if history else None
        graph = read.reader if read else empty
        trial = experiment.begin_trial(message, graph, read)
        overlay = candidates.fork() if candidates and branch else candidates
        possible = overlay.lookup(message) if overlay else ()
        result = session.extractor.extract(message, graph, trial=trial)
        output = trial.output
        run.trials[key], run.results[key] = trial, result
        case = {
            "attempts": [asdict(attempt) for attempt in output.attempts],
            "decisions": [item.model_dump(mode="json") for item in output.decisions],
            "hint_count": len(trial.hints), "prior_messages": len(trial.sources),
            "proposals": {stage: view.model_dump(mode="json", include={"entities", "relationships"})
                          for stage, view in output.views.items()},
        }
        if history and read:
            if output.resolved is None:
                raise ValueError("Missing direct resolution")
            case["graph"] = history.advance(read, output.resolved, result, session)
            if overlay:
                richest = next((view for view in ("combined", "expanded") if view in output.views), "raw")
                case["provisional"] = {
                    "source_view": richest,
                    "prior_candidates": len(possible),
                    **overlay.advance(message, output.views.get(richest, result), output.decisions if catalogue else ()),
                }
            if catalogue:
                case["rejections"] = output.rejections
                case["new_links"] = output.new_links
                case["binding_trace"] = asdict(output.binding_trace) if output.binding_trace else None
            if branch:
                name = "question" if index == count else "signed_release"
                run.branches[name] = ReplayRun(tuple(history.steps), history.graph)
                if overlay:
                    run.provisional[name] = overlay.export()
        case["elapsed_ms"] = (perf_counter() - started) * 1000
        run.cases[key] = case
        print(f"{index+1}/{len(messages)} {experiment.mode} {result.source_diagnostics.origin} "
              + " ".join(f"{row.stage}={row.outcome}" for row in output.attempts), file=sys.stderr, flush=True)
    if opening:
        run.opening = ReplayRun(tuple(opening.steps), opening.graph)
    if candidates:
        run.provisional["opening"] = candidates.export()
    return run

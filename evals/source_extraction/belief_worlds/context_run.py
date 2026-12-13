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
from memorii.core.semantic_ingestion.context_dispatch import ContextTrial, TrialOutput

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


EXPERIMENT_ARMS = {
    "recovery": (("verify", "verify"), ("mentions", "screened", "partial")),
    "typing": (("types",), ("typed",)),
    "propositions": (("frames", "project", "verify"), ("combined", "screened")),
}
GROUNDED_ARMS = {"recovery": EXPERIMENT_ARMS["recovery"],
                 "pairs": (("guided", "verify"), ("combined", "screened"))}


GUIDANCE_ARMS = {
    "retained": (("links", "verify"), ("combined", "screened")),
    "guided": (("guided", "verify"), ("combined", "screened")),
    "refined": (("refine", "verify"), ("typed", "normalized", "screened")),
}


def _receipt(output: TrialOutput) -> dict:
    return {
        "attempts": [asdict(attempt) for attempt in output.attempts],
        "decisions": [item.model_dump(mode="json") for item in output.decisions],
        "proposals": {stage: view.model_dump(mode="json", include={"entities", "relationships"})
                      for stage, view in output.views.items()},
    }


def _binding(output: TrialOutput) -> dict:
    return {
        "rejections": output.rejections, "new_links": output.new_links,
        "binding_trace": asdict(output.binding_trace) if output.binding_trace else None,
    }


def _cost(cases: dict[str, dict], stages: tuple[str, ...]) -> dict:
    return {stage: attempt_cost([row for case in cases.values() for row in case["attempts"]
                                 if row["stage"] == stage]) for stage in dict.fromkeys(stages)}


@dataclass
class ContextRun:
    results: dict[str, ExtractionResult] = field(default_factory=dict)
    trials: dict[str, ContextTrial] = field(default_factory=dict)
    cases: dict[str, dict] = field(default_factory=dict)
    opening: ReplayRun | None = None
    branches: dict[str, ReplayRun] = field(default_factory=dict)
    provisional: dict[str, dict] = field(default_factory=dict)
    catalogue: bool = False
    guidance: bool = False
    experiments: bool = False
    grounded: bool = False

    def _project(self, labels: dict, messages: dict[str, SourceMessage], outputs: dict[str, TrialOutput],
                 views: tuple[str, ...], *, new_links_only: bool = False) -> dict:
        projections = {}
        for view in views:
            projected = {key: out.views.get(view, _empty(self.results[key])) for key, out in outputs.items()}
            if new_links_only:
                # Use the same approved scorer with exactly the projected suffix, excluding inherited wins.
                for key, result in projected.items():
                    if view not in outputs[key].views:
                        continue
                    original = self.results[key].relationships
                    if result.relationships[:len(original)] != original:
                        raise ValueError("A projection rewrote a source relationship")
                    projected[key] = result.model_copy(update={"relationships": result.relationships[len(original):]})
            projections[view] = {
                "available": [key for key, out in outputs.items() if view in out.views],
                "precision": _measure(labels, messages, projected),
                "per_message_precision": per_message_precision(labels, messages, projected),
                "strict": score_reviewed_extraction(labels, messages, projected),
            }
        return projections

    def grade(self, labels: dict, messages: dict[str, SourceMessage]) -> dict:
        views = CATALOGUE_VIEWS if self.catalogue else VIEWS
        stages = CATALOGUE_STAGES if self.catalogue else ("normalize", "verify")
        projections = self._project(labels, messages, {k: t.output for k, t in self.trials.items()}, views)
        variants = {}
        if self.guidance or self.experiments or self.grounded:
            arms = GROUNDED_ARMS if self.grounded else EXPERIMENT_ARMS if self.experiments else GUIDANCE_ARMS
            for arm, (steps, names) in arms.items():
                outputs = {k: t.output.variants[arm] for k, t in self.trials.items()}
                cases = {k: {**_receipt(out), **_binding(out), "pairs": out.pairs,
                             "reused_control": out.reused_control} for k, out in outputs.items()}
                variants[arm] = {
                    "cases": cases, "cost": _cost(cases, steps),
                    "projections": self._project(labels, messages, outputs, names),
                }
                if arm == "propositions":
                    for key, output in outputs.items():
                        cases[key]["frames"] = [f.model_dump(mode="json") for f in output.frames]
                        cases[key]["frame_indices"] = output.frame_indices
                    variants[arm]["new_links_only"] = self._project(
                        labels, messages, outputs, names, new_links_only=True,
                    )
        elapsed = [case["elapsed_ms"] for case in self.cases.values()]
        return {
            "cases": self.cases, "projections": projections,
            "cost": _cost(self.cases, stages),
            **({"variants": variants} if variants else {}),
            **({"provisional": self.provisional} if self.provisional else {}),
            "elapsed_p50_ms": _percentile(elapsed, 0.5),
            "elapsed_p95_ms": _percentile(elapsed, 0.95),
        }


def run_context(messages: dict[str, SourceMessage], session: ExtractorSession, scope: str,
                experiment: DiscoverySession, profile: ReplayProfile | None) -> ContextRun:
    count = experiment.opening_count
    if (count is None) != (profile is None) or (count is not None and len(messages) != count + 2):
        raise ValueError("Expected an isolated cohort or an opening and two sibling branches")
    guidance = experiment.mode == "guidance"
    experiments = experiment.mode == "experiments"
    grounded = experiment.mode == "grounded"
    catalogue = guidance or experiments or grounded or experiment.mode == "catalogue"
    ttl = timedelta(minutes=7 if guidance or experiments or grounded else 4 if catalogue else 3)
    opening = DirectHistory(scope, session.clock, profile, snapshot_ttl=ttl) if profile else None
    candidates = ProvisionalGraph(scope, session.extractor.source_processing_is_authorized) if opening else None
    empty = InMemoryBeliefGraph(scope=scope, clock=session.clock, snapshot_lifetime=timedelta(minutes=3))
    run = ContextRun(catalogue=catalogue, guidance=guidance, experiments=experiments, grounded=grounded)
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
        case = {**_receipt(output), "hint_count": len(trial.hints), "prior_messages": len(trial.sources)}
        if history and read:
            if output.resolved is None:
                raise ValueError("Missing direct resolution")
            if guidance or experiments or grounded:
                session.extractor.check_trial_access(trial)
            case["graph"] = history.advance(read, output.resolved, result, session)
            if overlay:
                richest = next((view for view in ("combined", "expanded") if view in output.views), "raw")
                case["provisional"] = {
                    "source_view": richest,
                    "prior_candidates": len(possible),
                    **overlay.advance(message, output.views.get(richest, result), output.decisions if catalogue else ()),
                }
            if catalogue:
                case.update(_binding(output))
            if branch:
                name = "question" if index == count else "signed_release"
                run.branches[name] = ReplayRun(tuple(history.steps), history.graph)
                if overlay:
                    run.provisional[name] = overlay.export()
        case["elapsed_ms"] = (perf_counter() - started) * 1000
        run.cases[key] = case
        statuses = [f"{row.stage}={row.outcome}" for row in output.attempts]
        for arm, variant in output.variants.items():
            statuses.extend(f"{arm}.{row.stage}={row.outcome}" for row in variant.attempts)
        print(f"{index+1}/{len(messages)} {experiment.mode} {result.source_diagnostics.origin} "
              + " ".join(statuses), file=sys.stderr, flush=True)
    if opening:
        run.opening = ReplayRun(tuple(opening.steps), opening.graph)
    if candidates:
        run.provisional["opening"] = candidates.export()
    return run

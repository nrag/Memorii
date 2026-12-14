"""Pinned E0 replay and offline controls. Historical responses never substitute for new inputs."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
)
from memorii.core.semantic_ingestion.context_prompts import render_review

from .candidate_inputs import ROOT, _read
from .contextual_extraction import reviewed_labels
from .diagnostic_history import Prefix
from .diagnostic_inputs import Reviewed, qualification_summary, strict_sources
from .diagnostic_requests import fixed_request, history_request
from .meaning_trial import _measure, _ratio
from .offline_comparison import _pinned, _sample
from .reviewed_extraction_scoring import score_reviewed_extraction
from .situation_comparison import _messages, _registrations
from .type_catalogue import _load
from .type_comparison import prepare
from .type_history import _run


@dataclass(frozen=True)
class Cohort:
    messages: dict[str, SourceMessage]
    opening: int
    model: str
    domain: str
    labels: dict
    reviews: dict[str, Reviewed]
    baseline: dict[str, ExtractionResult]
    flat: dict[str, ExtractionResult]
    pins: dict


def load(base: Path) -> Cohort:
    directory = base / "direct-relations.wUkCzQyd"
    typing = base / "direct-typing.9f671lc_/comparison.json"
    pins = _read((ROOT / "situation_archive.json").read_bytes())
    saved = _read(_pinned(base / "direct-situations.wa536zyf/comparison.json", pins["comparison_sha256"]))
    original = _read(_pinned(typing.parent / "business-history/comparison.json", pins["history_sha256"]))
    receipt, model, reviews = prepare(directory)
    typing_digest, readings = _load(typing, receipt, model)
    messages = {i.message.source_id: i.message for i in receipt.inputs}
    if (messages != _messages() or saved["mode"] != "live" or saved["model"] != model
            or saved["prompts"] != _registrations() or saved["implementation"] != pins["producer"]
            or saved["sources"] != {k: m.digest for k, m in messages.items()}
            or list(saved["cases"]) != list(messages) or saved["reviewed_labels_sha256"] != receipt.labels_digest):
        raise ValueError("Mismatched archived cohort")
    recorded = _read(_pinned(directory / "experiments.json", receipt.metadata["files"]["experiments.json"]))
    run = recorded["context"]["replay"]
    trace = [*run["opening"]["trace"], *(run["branches"][k]["trace"] for k in ("question", "signed_release"))]
    history = _run(receipt, reviews, readings, trace)
    name = "discovery_and_lookback"
    retained = {**history.opening[name], **{k: b[name][k] for k, b in history.endings.items()}}
    flat = {k: _sample(m, saved["cases"][k]["control"]).result for k, m in messages.items()}
    labels = reviewed_labels(receipt)
    if _measure(labels, messages, retained) != original["arms"][name]["candidate"]:
        raise ValueError("Retained E0 score changed")
    if score(labels, messages, flat)["metrics"] != saved["stages"]["bound"]["arms"]["control"]["metrics"]:
        raise ValueError("Direct E0 control changed")
    return Cohort(messages, receipt.opening_count, model, saved["domain"], labels,
                  strict_sources(messages, labels, saved["domain"]), retained, flat,
                  {**pins, "typing": typing_digest, "experiments": receipt.metadata["files"]["experiments.json"]})


def score(labels: dict, messages: dict[str, SourceMessage], views: dict[str, ExtractionResult]) -> dict:
    compared = {k: m for k, m in messages.items() if k in views}
    result: dict = {"compared": list(compared), "excluded": [k for k in messages if k not in views]}
    if compared:
        subset = {"messages": [row for row in labels["messages"] if row["id"] in compared]}
        metrics = _measure(subset, compared, views)
        metrics["mention_precision"] = _ratio(metrics["entities"]["exact_span"], metrics["predicted_spans"])
        result.update(metrics=metrics, cases=score_reviewed_extraction(subset, compared, views)["cases"])
    return result


def _conditional(metrics: dict) -> dict:
    """Measure attrition on original inputs, without supplying missing observations."""
    entities = metrics["entities"]
    links = metrics["relationships"]
    counts = {
        "exact_mentions": (entities["exact_span"], entities["expected"]),
        "typed_on_exact_mentions": (entities["exact_span_and_type"], entities["exact_span"]),
        "endpoints_present": (metrics["both_endpoints"], links["expected"]),
        "directed_candidates_given_endpoints": (metrics["directed_candidates"], metrics["both_endpoints"]),
        "meaning_given_directed_candidate": (links["exact_direction_and_semantics"], metrics["directed_candidates"]),
        "citation_given_meaning": (links["exact_citation"], links["exact_direction_and_semantics"]),
        "qualification_given_citation": (links["exact_citation_and_qualified"], links["exact_citation"]),
    }
    return {name: {"matches": n, "eligible": total, "fraction": _ratio(n, total)}
            for name, (n, total) in counts.items()}


def _available(prefix: Prefix, current: Reviewed) -> Counter:
    # Evaluation only. The current review never enters either graph query.
    types = {node["label"].casefold() for frame in prefix.frames for node in frame["mentions"] if node["label"]}
    predicates = {edge["predicate"].casefold() for frame in prefix.frames for edge in frame["relationships"]}
    return Counter(
        mentions=len(current.typed.slots), relationships=len(current.links),
        type_available=sum((e.proposed_type or "").casefold() in types for e in current.typed.slots),
        predicate_available=sum(e.predicate.casefold() in predicates for e in current.links),
    )


def offline(cohort: Cohort) -> dict:
    messages = cohort.messages
    reviewed = Prefix.empty(messages, reviewed=True)
    saved = Prefix.empty(messages, reviewed=False)
    supplied: dict[str, ExtractionResult] = {}
    decisions = {}
    checks = {}
    availability: dict[str, Counter] = {"reviewed": Counter(), "saved_flat": Counter()}
    for index, (k, message) in enumerate(messages.items()):
        review = cohort.reviews[k]
        for arm in ("E1", "E2", "E3", "E4"):
            fixed_request(arm, review).check()
        test = review.supplied_citations()
        render_review("verify", test.discovery.observation())
        supplied[k] = test.discovery.combined
        decisions[k] = test.qualification
        branch = index >= cohort.opening
        left, right = (reviewed.fork(), saved.fork()) if branch else (reviewed, saved)
        for graph in (left, right):
            history_request(message, graph, cohort.domain).check()
        checks[k] = {"E5_prior": left.receipt(), "saved_flat_prior": right.receipt()}
        availability["reviewed"].update(_available(left, review))
        availability["saved_flat"].update(_available(right, review))
        advanced = left.reviewed(review), right.predicted(message, cohort.flat[k])
        if not branch:
            reviewed, saved = advanced

    baseline = score(cohort.labels, messages, cohort.baseline)
    flat = score(cohort.labels, messages, cohort.flat)
    cases = baseline["cases"]
    # Conditional measurements on the original outputs, never predictions for the assisted arms.
    observed = Counter()
    for case in cases.values():
        for row in case["relationships"]:
            observed[row["verdict"]] += 1
    return {
        "E0": baseline, "saved_flat_control": flat,
        "conditional_on_saved_outputs": {"E0": _conditional(baseline["metrics"]),
                                         "flat": _conditional(flat["metrics"])},
        "prior_term_overlap": {k: dict(v) for k, v in availability.items()},
        "E0_verdicts": dict(observed), "preflight_only": checks,
        "E4_with_supplied_citations": {
            "binding_control": score(cohort.labels, messages, supplied),
            "qualification_by_message": decisions, "qualification": qualification_summary(decisions),
            "anchor": "full_assertion_no_separate_reviewed_anchor",
        },
    }

"""Single-pass direct trials. No comparator or label material enters the session."""

from __future__ import annotations

import hashlib
import json
import math
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from belief_worlds.reviewed_extraction_scoring import (
    _score_message,
    score_reviewed_extraction,
)
from in_memory_belief_graph import DEFAULT_SNAPSHOT_LIFETIME, InMemoryBeliefGraph
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    ExtractionResult,
    SourceMessage,
    SourceReference,
)

if TYPE_CHECKING:
    from belief_worlds.producer import ExtractorSession
    from memorii.core.prompts.models import RenderedPrompt
    from memorii.core.semantic_ingestion.belief_entity_meaning import (
        MeaningProbe,
        MeaningReview,
    )


def run_direct_messages(
    messages: Mapping[str, SourceMessage], session: ExtractorSession, scope: str, *, probe: MeaningProbe | None = None,
) -> tuple[dict[str, ExtractionResult], dict[str, MeaningReview]]:
    """Only the caller's ordered, authorized messages and an empty, read-only prior."""
    # Pin once for extraction and any local review. Never renew an already-issued snapshot.
    lifetime = DEFAULT_SNAPSHOT_LIFETIME
    if probe is not None:
        lifetime += probe.REVIEW_BUDGET
    graph = InMemoryBeliefGraph(scope=scope, clock=session.clock, snapshot_lifetime=lifetime)
    results: dict[str, ExtractionResult] = {}
    reviews: dict[str, MeaningReview] = {}
    for index, (key, message) in enumerate(messages.items(), 1):
        if message.scope != scope:
            raise ValueError("Direct input outside session scope")
        if probe is None:
            results[key] = session.extractor.extract(message, graph)
        else:
            result, review = probe.extract(session.extractor, message, graph)
            if result.source != SourceReference.from_message(message) or review.source != result.source:
                raise ValueError("Direct trial receipt mismatch")
            results[key], reviews[key] = result, review
            print(f"{index}/{len(messages)}  {result.source_diagnostics.origin}  "
                  f"blind={review.blind_available}  comparison={review.comparison_available}  "
                  f"{review.reason or 'complete'}", file=sys.stderr, flush=True)
    return results, reviews


def _maximum_matching(neighbors: Iterable[set[int]]) -> int:
    edges = list(neighbors)
    matched: dict[int, int] = {}

    def augment(prediction: int, seen: set[int]) -> bool:
        for label in sorted(edges[prediction] - seen):
            seen.add(label)
            if label not in matched or augment(matched[label], seen):
                matched[label] = prediction
                return True
        return False

    for position in range(len(edges)):
        augment(position, set())
    return len(matched)


def _precision_counts(label: dict, message: SourceMessage, result: ExtractionResult) -> Counter:
    """Supply one distinct prediction at a time to the existing strict comparator."""
    entities: dict[tuple, set[int]] = {}
    relationships: dict[tuple, set[int]] = {}
    spans = defaultdict(set)
    for entity in result.entities:
        if entity.reference is not None:
            spans[entity.reference].add((entity.span.start, entity.span.end))
        name = entity.proposed_type.casefold() if entity.proposed_type else None
        key = (entity.span, name)
        if key not in entities:
            view = result.model_copy(update={"entities": (entity,), "relationships": ()})
            rows = _score_message(label, message, view)["entities"]
            entities[key] = {i for i, row in enumerate(rows) if row["verdict"] == "matched"}
    for edge in result.relationships:
        if not isinstance(edge.object, EntityReference):
            continue
        key = (tuple(sorted(spans[edge.subject])), tuple(sorted(spans[edge.object])), edge.predicate.casefold(),
               edge.modality, edge.polarity, edge.attribution_span,
               tuple((e.source_id, e.scope, e.revision, e.digest, e.span) for e in edge.evidence))
        if key not in relationships:
            view = result.model_copy(update={"relationships": (edge,)})
            rows = _score_message(label, message, view)["relationships"]
            relationships[key] = {i for i, row in enumerate(rows) if row["verdict"] in {"matched", "citation_differs"}}
    return Counter(typed_predictions=len(entities), directed_predictions=len(relationships),
                   typed_matches=_maximum_matching(entities.values()),
                   directed_matches=_maximum_matching(relationships.values()))


def _ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def _measure(labels: dict, messages: dict[str, SourceMessage], results: dict[str, ExtractionResult]) -> dict:
    scores = score_reviewed_extraction(labels, messages, results)
    totals = Counter()
    for label in labels["messages"]:
        key = label["id"]
        totals.update(_precision_counts(label, messages[key], results[key]))
    entities = scores["entities"]
    edges = scores["relationships"]
    return {
        "entities": entities, "relationships": edges, **totals,
        "predicted_spans": sum(case["produced_entity_mentions"] for case in scores["cases"].values()),
        "binary_proposals": sum(case["produced_entity_relationships"] for case in scores["cases"].values()),
        "mention_recall": _ratio(entities["exact_span"], entities["expected"]),
        "typed_recall": _ratio(entities["exact_span_and_type"], entities["expected"]),
        "conditional_typing_accuracy": _ratio(entities["exact_span_and_type"], entities["exact_span"]),
        "both_endpoints": edges["expected"] - edges["verdicts"].get("missing_endpoint", 0),
        "directed_candidates": edges["exact_direction_and_semantics"] + edges["verdicts"].get("semantics_differ", 0),
        "directed_recall": _ratio(edges["exact_direction_and_semantics"], edges["expected"]),
        **{f"{kind}_precision": _ratio(totals[f"{kind}_matches"], totals[f"{kind}_predictions"])
           for kind in ("typed", "directed")},
        **{f"{kind}_extras": totals[f"{kind}_predictions"] - totals[f"{kind}_matches"]
           for kind in ("typed", "directed")},
    }


def _matched_positions(case: dict) -> dict[str, set[int]]:
    edges = case["relationships"]
    return {
        "typed": {i for i, row in enumerate(case["entities"]) if row["verdict"] == "matched"},
        "directed": {i for i, row in enumerate(edges) if row["verdict"] in {"matched", "citation_differs"}},
        "cited": {i for i, row in enumerate(edges) if row["verdict"] == "matched"},
    }


def _delta(before: dict, after: dict) -> dict:
    left, right = _matched_positions(before), _matched_positions(after)
    return {kind: {"added": sorted(right[kind] - left[kind]), "lost": sorted(left[kind] - right[kind])}
            for kind in left}


def _passes(control: dict, trial: dict, *, blind: bool) -> bool:
    for kind in ("typed", "directed"):
        previous, now = control[f"{kind}_precision"], trial[f"{kind}_precision"]
        if now is None or (previous is None and now != 1.0) or (previous is not None and now < previous):
            return False
    typed = trial["entities"]["exact_span_and_type"] - control["entities"]["exact_span_and_type"]
    directed = trial["relationships"]["exact_direction_and_semantics"] - control["relationships"]["exact_direction_and_semantics"]
    cited = trial["relationships"]["exact_citation"] - control["relationships"]["exact_citation"]
    return min(typed, directed, cited) >= 0 and (cited > 0 if blind else typed + directed > 0)


def _empty(result: ExtractionResult) -> ExtractionResult:
    return result.model_copy(update={"entities": (), "relationships": (), "source_evidence": (), "unresolved": ()})


@dataclass(frozen=True)
class DirectMeaningTrial:
    """Explicit capability for an exact ordered cohort, separate from provider egress."""

    infer: Callable[[RenderedPrompt, float], str]
    fingerprint: str
    source_digest: str
    current: Callable[[], bool]
    expires: float

    @staticmethod
    def digest(messages: Iterable[SourceMessage]) -> str:
        return hashlib.sha256(json.dumps([m.model_dump(mode="json") for m in messages],
                                         sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def prepare(self, messages: tuple[SourceMessage, ...]) -> MeaningProbe:
        from memorii.core.semantic_ingestion.belief_entity_meaning import MeaningProbe

        if self.digest(messages) != self.source_digest:
            raise ValueError("Local grant does not cover this ordered source cohort")
        originals = frozenset(m.model_dump_json() for m in messages)
        if len(originals) != len(messages) or not math.isfinite(self.expires):
            raise ValueError("Invalid direct trial authorization")

        def permitted(message: SourceMessage) -> bool:
            return (time.monotonic() < self.expires and message.model_dump_json() in originals
                    and self.current() is True)

        return MeaningProbe(infer=self.infer, authorized=permitted, fingerprint=self.fingerprint)

    def score(self, labels: dict, messages: dict[str, SourceMessage], results: dict[str, ExtractionResult],
              reviews: dict[str, MeaningReview], session: ExtractorSession) -> dict:
        """Only anonymous positions and measurements leave the trial."""
        if tuple(messages) != tuple(results) or tuple(results) != tuple(reviews):
            raise ValueError("Incomplete direct review sequence")
        if self.digest(messages.values()) != self.source_digest:
            raise ValueError("Review source cohort changed")
        authorized = self.current() is True and time.monotonic() < self.expires
        names: dict[str, ExtractionResult] = {}
        blind: dict[str, ExtractionResult] = {}
        details = []
        for index, (label, key) in enumerate(zip(labels["messages"], messages, strict=True)):
            message, baseline, review = messages[key], results[key], reviews[key]
            if (label["id"] != key or review.source != SourceReference.from_message(message)
                    or review.source_class != message.source_class or review.fingerprint != self.fingerprint):
                raise ValueError("Review identity differs from authorized result")
            current = authorized and session.extractor.source_processing_is_authorized(message)
            names[key] = review.names_only if current and review.names_only is not None else baseline
            blind[key] = review.blind_only if current and review.blind_only is not None else _empty(baseline)
            original = _score_message(label, message, baseline)
            details.append({
                "position": index, "origin": baseline.source_diagnostics.origin,
                "reason": review.reason if current else "authorization_expired",
                "prebinding": review.prebinding,
                "blind_incomplete": len(review.reading.incomplete) if current and review.reading else 0,
                "qualified_original": sum(edge.qualification == "qualified" for edge in baseline.relationships),
                "comparison_by_kind": dict(Counter(f"{item.reading_kind}.{item.outcome}"
                                                   for item in review.decisions)) if current else {},
                "comparison_attempted": current and review.comparison_attempted,
                "blind_available": current and review.blind_available,
                "comparison_available": current and review.comparison_available,
                "decisions": dict(Counter(item.outcome for item in review.decisions)) if current else {},
                "reasons": dict(Counter(item.reason for item in review.decisions)) if current else {},
                "stage_counts": dict(Counter((item.stage + "." + item.disposition + "." + item.reason)
                                             for item in baseline.source_diagnostics.members)),
                "names_only": _delta(original, _score_message(label, message, names[key])),
                "blind_only": _delta(original, _score_message(label, message, blind[key])),
            })
        control = _measure(labels, messages, results)
        normalized = _measure(labels, messages, names)
        independent = _measure(labels, messages, blind)
        return {
            "source_digest": self.source_digest, "reader_digest": self.fingerprint,
            "policy_digest": hashlib.sha256(session.policy.model_dump_json().encode()).hexdigest(),
            "qualification_digest": hashlib.sha256(session.qualification.model_dump_json().encode()).hexdigest(),
            "scorer_digest": hashlib.sha256(Path(__file__).with_name("reviewed_extraction_scoring.py").read_bytes()).hexdigest(),
            "messages": len(messages), "blind_available": sum(item["blind_available"] for item in details),
            "comparison_available": sum(item["comparison_available"] for item in details),
            "comparison_attempted": sum(item["comparison_attempted"] for item in details),
            "baseline": control, "names_only": normalized, "blind_only": independent,
            "names_screen": _passes(control, normalized, blind=False),
            "blind_screen": _passes(control, independent, blind=True),
            "cases": details,
        }

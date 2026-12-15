"""Strict reporting over predicted occurrence catalogues. All label access is post-extraction."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import replace

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    ExtractionResult,
)
from memorii.core.semantic_ingestion.relationship_evidence import Bounds, bounds
from memorii.core.semantic_ingestion.relationship_prompts import CatalogueMention

from .contextual_mentions import BASE, catalogue
from .contextual_projection import positions
from .diagnostic_archive import Cohort, score
from .diagnostic_inputs import Reviewed
from .diagnostic_runner import Views, _paired
from .meaning_trial import _maximum_matching
from .model_comparison import _cost
from .participant_comparison import _coverage
from .population_graph import Question, field_scores, graph_report
from .population_pair import _field_changes


def _one_endpoint(review: Reviewed, result: ExtractionResult, verdicts: list[dict]) -> tuple[int, int]:
    """Count near misses among actual edges separately from missing mention coverage."""
    spans: dict[EntityReference, set[Bounds]] = defaultdict(set)
    for entity in result.entities:
        if entity.reference is not None:
            spans[entity.reference].add(bounds(entity.span))
    located = {span for occurrences in spans.values() for span in occurrences}
    slots = review.typed.slots
    targets = []
    coverage = 0
    for link, row in zip(review.links, verdicts, strict=True):
        subject = bounds(slots[link.subject - 1].span)
        target = bounds(slots[link.object - 1].span)
        speaker = bounds(slots[link.attribution - 1].span) if link.attribution else None
        meaning = (link.predicate.casefold(), link.modality, link.polarity, speaker)
        coverage += (subject in located) != (target in located)
        targets.append((subject, target, meaning, row["verdict"] in ("matched", "citation_differs")))

    candidates: dict[tuple, set[int]] = {}
    for edge in result.relationships:
        if not isinstance(edge.object, EntityReference):
            continue
        left, right = frozenset(spans[edge.subject]), frozenset(spans[edge.object])
        speaker = bounds(edge.attribution_span) if edge.attribution_span else None
        signature = (edge.predicate.casefold(), edge.modality, edge.polarity, speaker)
        matches = set()
        for i, (subject, target, meaning, complete) in enumerate(targets):
            if signature != meaning:
                continue
            if subject in left and target in right:
                # A full prediction cannot double as a near miss on a sibling edge.
                break
            if not complete and (subject in left) != (target in right):
                matches.add(i)
        else:
            candidates[left, right, signature] = matches
    return _maximum_matching(candidates.values()), coverage


def _standard_metrics(cohort: Cohort, views: dict[str, ExtractionResult], part: dict) -> dict:
    if not views:
        return {"messages": 0}
    edge_count = coverage = 0
    for key, view in views.items():
        partial, located = _one_endpoint(cohort.reviews[key], view, part["cases"][key]["relationships"])
        edge_count += partial
        coverage += located
    metrics = part["metrics"]
    fields = part["scalars"]
    return {
        "messages": len(views),
        "entities": {"precision": metrics["typed_precision"], "recall": metrics["typed_recall"]},
        "mentions": {"precision": metrics["mention_precision"], "recall": metrics["mention_recall"]},
        "relationships": {"precision": metrics["directed_precision"], "recall": metrics["directed_recall"],
                          "one_endpoint": edge_count, "only_one_endpoint_present": coverage},
        "properties": {"precision": fields["precision"], "recall": fields["recall"]},
    }


def score_fields(cohort: Cohort, key: str, view: ExtractionResult, props: list[dict]) -> list[dict]:
    """Translate source-local indices only on copies for the existing scalar comparator."""
    slots = cohort.reviews[key].typed.observation()["mentions"]
    if not isinstance(slots, list):
        raise TypeError("Expected reviewed occurrences")
    reviewed = tuple(CatalogueMention(quote=r["quote"], occurrence=r["occurrence"], label=r["label"]) for r in slots)
    proposed = catalogue(cohort.messages[key], view)
    if len(proposed) != len(view.entities):
        raise ValueError("Scalar owners require fully typed occurrences")
    matches = positions(proposed, reviewed)

    def index(i: int) -> int:
        if type(i) is not int or not 1 <= i <= len(proposed):
            raise ValueError("Invalid predicted owner or attribution")
        # No reviewed position can be negative. Unknown attribution is distinct from no attribution.
        return matches.get(i, -i)

    return [{**p, "owner": index(p["owner"]),
             "attribution": None if p["attribution"] is None else index(p["attribution"])} for p in props]


def partial_graph(cohort: Cohort, views: dict[str, ExtractionResult], fields: dict[str, list[dict]],
                  questions: list[Question]) -> dict:
    """Replay available observations in order. Branches still fork the same incomplete opening."""
    opening = list(cohort.messages)[:cohort.opening]
    messages = {k: v for k, v in cohort.messages.items() if k in views}
    reduced = replace(cohort, messages=messages, opening=sum(k in views for k in opening))
    available = [q for q in questions if q.source in messages]
    diagnostic = graph_report(reduced, views, fields, available) if messages else {
        "questions": [], "progress": [], "measured": 0, "correct": 0,
    }
    return {"diagnostic_only": True, "missing": [k for k in cohort.messages if k not in views],
            "messages": len(messages), "questions": diagnostic["questions"],
            "progress": diagnostic["progress"], "measured": diagnostic["measured"],
            "correct": diagnostic["correct"], "expected": sum(not q.guard_only for q in questions)}


def summarize(cohort: Cohort, mentions: Views, stages: dict[str, Views], questions: list[Question],
              report: dict) -> None:
    attempts = report["attempts"]
    report["cost"] = _cost(attempts)
    report["by_stage"] = {s: _cost([x for x in attempts if x["stage"] == s])
                          for s in dict.fromkeys(("populate", "verify", *report.get("prompts", {})))}
    results = report["arms"] = {}
    for arm, data in mentions.items():
        scored = score(cohort.labels, cohort.messages, data)
        result = results[arm] = {"mentions": scored, "endpoints": _coverage(cohort.labels, scored.get("cases", {}))}
        result["standalone_cost"] = _cost([x for x in attempts if arm in x["consumers"]])
        stage_scores = result["stages"] = {}
        standard = result["standard_metrics"] = {}
        for name, views in stages.items():
            actual = views[arm]
            part = stage_scores[name] = score(cohort.labels, cohort.messages, actual)
            source = "repaired" if name == "screened" else name
            fields = {k: report["cases"][k][arm][source]["properties"] for k in actual}
            # Graph IDs belong to the predicted catalogue. Only the scalar scorer uses reviewed ordinals.
            part["scalars"] = field_scores(cohort, {k: score_fields(cohort, k, actual[k], rows)
                                                    for k, rows in fields.items()})
            part["graph"] = graph_report(cohort, actual, fields, questions)
            if "recovery" in report and len(actual) != len(cohort.messages):
                part["partial_graph"] = partial_graph(cohort, actual, fields, questions)
            losses: Counter[str] = Counter()
            for k in actual:
                details = report["cases"][k][arm][source]
                losses.update(reason.split("/")[-1] for reason in details["rejections"])
                losses.update(reason for row in details.get("binding", {}).get("rows", []) for reason in row["reasons"])
            part["binding_losses"] = dict(losses)
            standard[name] = _standard_metrics(cohort, actual, part)
        result["repair"] = _paired(cohort, {s: v[arm] for s, v in stages.items()}, "original", "repaired")
        result["field_changes"] = _field_changes(stage_scores["original"]["scalars"]["cases"],
                                                 stage_scores["repaired"]["scalars"]["cases"])
        if "screened" in stages:
            result["verification"] = _paired(cohort, {s: v[arm] for s, v in stages.items()}, "repaired", "screened")
    report["paired"] = {
        name: {arm: _paired(cohort, views, BASE, arm) for arm in mentions if arm != BASE}
        for name, views in {"mentions": mentions, **stages}.items()
    }
    report["status"] = "complete" if all(
        len(views[a]) == len(cohort.messages) for views in stages.values() for a in mentions) else "partial"


def _show_standard(report: dict) -> None:
    def rates(group: dict) -> str:
        return " / ".join(f"{v:.1%}" if v is not None else "n/a" for v in (group["precision"], group["recall"]))

    print("Precision / recall by stage. Entities require both the exact mention and its type.")
    print("Arm | Stage | Messages | Entities | Relationships | One end | Properties | Mentions | Only one present")
    for arm, row in report["arms"].items():
        for name, metrics in row["standard_metrics"].items():
            if not metrics["messages"]:
                print(f"{arm} | {name} | 0 | unmeasured")
                continue
            links = metrics["relationships"]
            print(f"{arm} | {name} | {metrics['messages']} | {rates(metrics['entities'])} | {rates(links)} | "
                  f"{links['one_endpoint']} | {rates(metrics['properties'])} | {rates(metrics['mentions'])} | "
                  f"{links['only_one_endpoint_present']}")
    print("One end counts proposed edges with matching meaning and one correct endpoint. "
          "Only one present counts expected edges with just one mention found.")


def show(report: dict) -> None:
    _show_standard(report)
    for arm, row in report["arms"].items():
        if "metrics" not in row["mentions"]:
            print(f"{arm} | no measured inputs")
            continue
        m = row["mentions"]["metrics"]
        print(f"{arm} | exact {m['entities']['exact_span']} from {m['predicted_spans']} | "
              f"typed {m['typed_matches']} | typed pairs {row['endpoints']['typed']}")
        for name, stage in row["stages"].items():
            if "metrics" not in stage:
                print(f"  {name} unmeasured")
                continue
            s, f, g = stage["metrics"], stage["scalars"], stage["graph"]
            graph_text = (f"{g['correct']}/{g['expected']}" if g["accuracy"] is not None
                          else f"unscored ({g['measured']}/{g['expected']} measured)")
            print(f"  {name} | {len(stage['compared'])} messages | links {s['directed_matches']}/"
                  f"{s['relationships']['expected']} | exact citations {s['relationships']['exact_citation']} | "
                  f"properties {f['matches']}/{f['counts'].get('expected', 0)} | "
                  f"graph {graph_text}")
            if "partial_graph" in stage:
                partial = stage["partial_graph"]
                print(f"    Partial history only | {partial['correct']} correct, {partial['measured']} measured "
                      f"of {partial['expected']} | missing {', '.join(partial['missing'])}")
    cost = report["cost"]
    history = " cumulative" if "recovery" in report else ""
    print(f"{report['mode']} {report['status']} | {cost['dispatches']}{history} calls | "
          f"{cost['input_tokens']} input tokens | {cost['output_tokens']} output tokens | USD {cost['cost_usd']}")

"""Replay detached proposals and evaluate fixed questions without reading source text."""
from __future__ import annotations

from collections import Counter

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
from memorii.core.semantic_ingestion.schema_population import BusinessSchema
from pydantic import BaseModel, ConfigDict, Field

from .diagnostic_archive import Cohort
from .discovery_session import _digest
from .provisional import ProvisionalGraph


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    question: str = Field(min_length=1)
    source: str
    owner_type: str
    surface: str | None
    path: list[str] = Field(min_length=1, max_length=5)
    answers: list[str | int | bool]
    clearance: bool
    guard_only: bool = False


def check_questions(questions: list[Question], schema: BusinessSchema, cohort: Cohort) -> None:
    if not questions or len({q.question for q in questions}) != len(questions):
        raise ValueError("Expected distinct competency questions")
    for q in questions:
        if q.guard_only and not q.clearance:
            raise ValueError("A standalone safety check needs a clearance rule")
        if q.source not in cohort.messages or q.owner_type not in schema.objects:
            raise ValueError("Unknown question scope")
        types = {q.owner_type}
        for index, name in enumerate(q.path):
            objects = [schema.objects[t] for t in types]
            types = {target for obj in objects for target in obj.references.get(name, ())}
            if not types and (index + 1 < len(q.path) or not any(name in obj.values for obj in objects)):
                raise ValueError(f"Unknown query path for {q.question}")


def _asserted(item: dict) -> bool:
    return item["modality"] == "asserted" and item["polarity"] == "positive" and item["attribution"] is None


def _answer(state: dict, query: Question) -> dict:
    # Search only the extracted graph. Never use a transcript or the expected answer for traversal.
    nodes = {e["id"]: e for e in state["entities"]}
    active = {key for key, e in nodes.items()
              if e["citation"]["source_id"] == query.source and e["type_label"] == query.owner_type
              and (query.surface is None or e["surface"] == query.surface)}
    if len(active) != 1:
        return {"available": False, "answers": [], "proof": []}
    paths = []
    values = []
    for name in query.path:
        targets, values = set(), []
        for edge, belief in zip(state["claims"], state["beliefs"], strict=True):
            if edge["id"] != belief["claim_id"]:
                raise ValueError("Graph evidence mismatch")
            if (edge["subject"] in active and edge["predicate"] == name
                    and _asserted({**belief, "attribution": edge["attribution"]})):
                targets.add(edge["object"])
                paths.append(edge["id"])
        for prop in state["properties"]:
            if prop["owner_id"] in active and prop["field"] == name and _asserted(prop):
                values.append(prop["normalized"] if prop["normalized"] is not None else prop["value"]["quote"])
                paths.append(prop["id"])
        active = targets
    answers = [nodes[k]["surface"] for k in sorted(active)] + values
    return {"available": True, "answers": answers, "proof": paths}


def _facts(state: dict, questions: list[Question]) -> list[dict]:
    results = []
    for q in questions:
        got = _answer(state, q)
        expected, actual = [Counter(_digest(v) for v in values) for values in (q.answers, got["answers"])]
        results.append({"question": q.question, "source": q.source, "expected": q.answers, **got,
                        "guard_only": q.guard_only, "clearance": q.clearance,
                        "correct": got["available"] and actual == expected,
                        "false_clearance": q.clearance and bool(actual - expected)})
    return results


def graph_report(cohort: Cohort, views: dict[str, ExtractionResult], fields: dict[str, list[dict]],
                 questions: list[Question]) -> dict:
    scope, = {m.scope for m in cohort.messages.values()}
    graph = ProvisionalGraph(scope, lambda m: cohort.messages.get(m.source_id) == m)
    properties: list[dict] = []
    progress, snapshots, results = [], {}, []
    keys = list(cohort.messages)
    opening = keys[:cohort.opening]
    gap = None
    for n, (key, message) in enumerate(cohort.messages.items()):
        branch = n >= cohort.opening
        if gap or key not in views:
            progress.append({"source": key, "unavailable_from": gap or key})
            if not branch:
                gap = gap or key
            continue
        local = graph.fork() if branch else graph
        props = list(properties) if branch else properties
        update = local.advance(message, views[key], ())
        state = local.export()
        owners = {i: e["id"] for i, e in enumerate(
            (e for e in state["entities"] if e["citation"]["source_id"] == key), 1)}
        for prop in fields[key]:
            props.append({**prop, "id": f"scalar:{len(props)+1}", "owner_id": owners[prop["owner"]],
                          "source": key, "qualification": "unverified"})
        state["properties"] = list(props)
        progress.append({"source": key, **update, "scalar_count": len(fields[key]),
                         "total_claims": len(state["claims"]), "total_properties": len(props)})
        if n + 1 == cohort.opening or branch:
            snapshots[key if branch else "opening"] = state
            subset = [q for q in questions if (q.source == key if branch else q.source in opening)]
            results.extend(_facts(state, subset))
    probes = [row for row in results if not row["guard_only"]]
    guards = [row for row in results if row["clearance"]]
    measured = sum(row["available"] for row in probes)
    correct = sum(row["correct"] for row in probes)
    expected = sum(not q.guard_only for q in questions)
    guard_count = sum(q.clearance for q in questions)
    checked = sum(row["available"] for row in guards)
    return {"progress": progress, "snapshots": snapshots, "questions": probes,
            "expected": expected, "measured": measured, "correct": correct,
            "accuracy": correct / expected if expected and measured == expected else None,
            "clearance_checks": guards, "checks_expected": guard_count, "checks_measured": checked,
            "false_clearances": sum(row["false_clearance"] for row in guards)
            if guard_count and checked == guard_count else None}


def field_scores(cohort: Cohort, fields: dict[str, list[dict]]) -> dict:
    cases = {}
    total = Counter()
    for msg in cohort.labels["messages"]:
        key = msg["id"]
        expected = msg["expected"]
        if key not in fields:
            continue
        ordered = sorted(expected["entities"], key=lambda x: (x["mention"]["start"], x["mention"]["end"]))
        positions = {e["id"]: i for i, e in enumerate(ordered, 1)}
        values = fields[key]
        used = set()
        rows = []
        total["predicted"] += len(values)
        for prop in expected["properties"]:
            total["expected"] += 1
            owner = positions[prop["subject_id"]]
            who = positions[prop["attributed_to_id"]] if "attributed_to_id" in prop else None
            claim = prop["evidence"]
            cited = [ordered[i-1]["mention"] for i in (owner, who) if i]
            if any(t["start"] < claim["start"] or t["end"] > claim["end"] for t in cited):
                total["citation_excludes_participant"] += 1
            if isinstance(prop["value"], list):
                total["task_id_lists"] += 1
            options = [(i, x) for i, x in enumerate(values) if i not in used
                       and (x["owner"], x["field"]) == (owner, prop["predicate"])]
            aligned = [(i, x) for i, x in options if (x["attribution"], x["modality"], x["polarity"]) ==
                       (who, prop.get("commitment", "asserted"), prop.get("polarity", "positive"))]
            matches = [(i, x) for i, x in aligned if _digest(prop["value"]) == _digest(
                x["normalized"] if x["normalized"] is not None else x["value"]["quote"])]
            exact = [(i, x) for i, x in matches if (x["evidence"]["start"], x["evidence"]["end"]) ==
                     (claim["start"], claim["end"])]
            if matches:
                used.add((exact or matches)[0][0])
            verdict = ("matched" if exact else "citation_differs" if matches else "value_differs" if aligned
                       else "force_or_attribution_differs" if options else "missing_field")
            total[verdict] += 1
            rows.append({"owner": owner, "field": prop["predicate"], "expected": prop["value"],
                         "verdict": verdict, "candidates": [i+1 for i, _ in options]})
        cases[key] = {"values": rows, "unmatched_predictions": [i+1 for i in range(len(values)) if i not in used]}
    matched = total["matched"] + total["citation_differs"]
    return {"cases": cases, "counts": dict(total), "matches": matched, "exact_citations": total["matched"],
            "precision": matched / total["predicted"] if total["predicted"] else None,
            "recall": matched / total["expected"] if total["expected"] else None}

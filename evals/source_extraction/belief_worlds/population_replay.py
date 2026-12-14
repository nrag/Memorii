"""Offline reconstruction of literal evidence from saved schema-population proposals."""
from __future__ import annotations

import argparse
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TypeVar

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    ExtractionResult,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.relationship_candidates import _ordinal
from memorii.core.semantic_ingestion.relationship_evidence import bounds, literal_span
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    FieldReference,
    FieldValue,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

from .candidate_inputs import ROOT, _read
from .diagnostic_archive import Cohort, load, score
from .diagnostic_runner import DEFAULT_DIRECTORY
from .discovery_session import _digest, implementation_digest
from .offline_comparison import _pinned, _sample
from .offline_evidence import _operands, _span
from .population_evidence import expand, repair
from .population_graph import Question, check_questions, field_scores, graph_report
from .population_trial import ARM, QUESTIONS, SCHEMA, _inputs
from .type_comparison import _save

PIN = ROOT / "population_evidence_archive.json"
Item = TypeVar("Item", FieldReference, FieldValue)


@dataclass(frozen=True)
class View:
    result: ExtractionResult
    fields: list[dict]


def _occurrence(text: str, span: SourceSpan) -> int:
    ordinal = _ordinal(text, span)
    if ordinal is None:
        raise ValueError("Saved span is not an exact occurrence")
    return ordinal


def _restore(compiler: SchemaPopulation, result: ExtractionResult, fields: list[dict]) -> PopulationReply:
    """Only surviving proposals have the field and assertion force needed to rebind."""
    text = compiler.message.text
    positions = {e.reference: i for i, e in enumerate(result.entities, 1)}
    slots = {(f.owner_type, f.name): i for i, f in enumerate(compiler.fields, 1)}

    def slot(owner: int, name: str) -> int:
        label = compiler.mentions[owner-1].label
        if label is None or (label, name) not in slots:
            raise ValueError("Saved field does not belong to this type")
        return slots[label, name]

    references = []
    for r in result.relationships:
        if not isinstance(r.object, EntityReference):
            raise TypeError("A saved reference needs two entity mentions")
        owner = positions[r.subject]
        references.append(FieldReference(
            owner=owner, target=positions[r.object], slot=slot(owner, r.predicate),
            attribution=positions[r.attributed_to] if r.attributed_to else None,
            polarity=r.polarity, modality=r.modality, evidence=r.span.quote, occurrence=_occurrence(text, r.span),
        ))
    values = []
    for prop in fields:
        proof = SourceSpan.model_validate(prop["evidence"])
        value = SourceSpan.model_validate(prop["value"])
        values.append(FieldValue(
            owner=prop["owner"], slot=slot(prop["owner"], prop["field"]), attribution=prop["attribution"],
            polarity=prop["polarity"], modality=prop["modality"], normalized=prop["normalized"],
            value=value.quote, value_occurrence=_occurrence(text, value),
            evidence=proof.quote, occurrence=_occurrence(text, proof),
        ))
    return PopulationReply(references=references, values=values)


def _clip(text: str, mentions: tuple[SourceSpan, ...], item: Item) -> Item:
    """Positive control only. Hide one boundary participant, keeping intervening text intact."""
    seed = literal_span(text, item.evidence, item.occurrence)
    if seed is None:
        raise ValueError("Missing original evidence in the positive control")
    indices = [item.owner]
    if isinstance(item, FieldReference):
        indices.append(item.target)
    if item.attribution:
        indices.append(item.attribution)
    for i in indices:
        participant = mentions[i-1]
        if participant.start == seed.start:
            left, right = participant.end, seed.end
        elif participant.end == seed.end:
            left, right = seed.start, participant.start
        else:
            continue
        if isinstance(item, FieldValue):
            value = literal_span(text, item.value, item.value_occurrence)
            if not value or value.start < left or value.end > right:
                continue
        if any(c.isalnum() for c in text[left:right]):
            part = _span(text, (left, right))
            occurrence = _ordinal(text, part)
            if occurrence:
                return item.model_copy(update={"evidence": part.quote, "occurrence": occurrence})
    return item


def _bind(compiler: SchemaPopulation, reply: PopulationReply) -> View:
    result = compiler.bind(reply.model_dump_json())
    fields = [{**asdict(p), "value": p.value.model_dump(), "evidence": p.evidence.model_dump()}
              for p in result.properties]
    return View(result.discovery.combined, fields)


def _trace(text: str, case: dict, result: ExtractionResult) -> list[dict]:
    """A rejected receipt provides source coordinates only. Never turn it into a claim."""
    trace = case["binding"]
    if (trace["read_only"] or trace["overflow"]
            or trace["slots"] != [list(bounds(e.span)) for e in result.entities]):
        raise ValueError("Unexpected receipt catalogue")
    refs = [i for i in case["rejections"] if i.startswith("reference/")]
    values = [i for i in case["rejections"] if i.startswith("value/")]
    if (len(trace["rows"]) + len(refs) != case["proposed_references"]
            or len(case["properties"]) + len(values) != case["proposed_values"]
            or len(values) + len(refs) != len(case["rejections"])):
        raise ValueError("Unaccounted population proposals")
    skipped = {int(i.split("/")[1]) for i in refs}
    ordinals = [i for i in range(1, case["proposed_references"]+1) if i not in skipped]
    rows = []
    accepted = 0
    for i, (ordinal, row) in enumerate(zip(ordinals, trace["rows"], strict=True), 1):
        if row["ordinal"] != i:
            raise ValueError("Unexpected binding order")
        if not row["reasons"]:
            accepted += 1
            if row["review_index"] != accepted:
                raise ValueError("Broken bound link index")
            continue
        parts = _operands(result.entities, row)
        old = _span(text, tuple(row["claim"])) if row["claim"] else None
        if old and literal_span(text, old.quote, row["occurrence"]) != old:
            raise ValueError("Stale evidence occurrence")
        candidate = None
        if old and not set(row["reasons"]) - {
            "subject_outside_claim", "object_outside_claim", "speaker_outside_claim",
        }:
            candidate = expand(text, parts, old)
        rows.append({
            "reference": ordinal, "operands": tuple(map(bounds, parts)),
            "original": row["claim"], "reasons": row["reasons"],
            "outcome": candidate.reason if candidate else "ineligible",
            "window": candidate.interval if candidate else None,
            "occurrence": candidate.occurrence if candidate else None,
        })
    if accepted != len(result.relationships):
        raise ValueError("Lost bound relationship")
    return rows


def _replay(message: SourceMessage, case: dict, schema: BusinessSchema) -> tuple[dict[str, View], dict]:
    sample = _sample(message, case)
    result = sample.result
    mentions = tuple(CatalogueMention(
        quote=e.span.quote, occurrence=_occurrence(message.text, e.span), label=e.proposed_type,
    ) for e in result.entities)
    compiler = SchemaPopulation.prepare(message, mentions, schema)
    if _digest(compiler.observation()) != case["input_digest"]:
        raise ValueError("Population input differs from archived input")
    saved = _restore(compiler, result, case["properties"])
    repaired = repair(compiler, saved)
    retained = _bind(compiler, repaired)
    if (repaired != saved or retained.result.entities != result.entities
            or retained.result.relationships != result.relationships or retained.fields != case["properties"]):
        raise ValueError("Rebinding changed an accepted proposal")
    if case["verification"] != ("completed" if result.relationships else "no_candidates"):
        raise ValueError("Incomplete archived verifier")
    screened = result.model_copy(update={
        "relationships": tuple(r for r in result.relationships if r.member_id in sample.supported),
    })
    spans = tuple(e.span for e in result.entities)
    clipped = PopulationReply(
        references=[_clip(message.text, spans, x) for x in saved.references],
        values=[_clip(message.text, spans, x) for x in saved.values],
    )
    restored = repair(compiler, clipped)
    views = {
        "retained": retained, "screened": View(screened, retained.fields),
        "clipped": _bind(compiler, clipped), "restored": _bind(compiler, restored),
    }
    details = {
        "proposed_links": case["proposed_references"], "proposed_values": case["proposed_values"],
        "bound_links": len(result.relationships), "bound_values": len(sample.properties),
        "clipped": {
            "links": sum(a != b for a, b in zip(saved.references, clipped.references, strict=True)),
            "values": sum(a != b for a, b in zip(saved.values, clipped.values, strict=True)),
            "fully_restored": restored == saved,
        },
        "rejections": case["rejections"], "coordinates": _trace(message.text, case, result),
    }
    return views, details


def _diagnose(cohort: Cohort, details: dict, baseline: dict) -> dict:
    """Join frozen intervals to the review only here. Count proposals and missed rows separately."""
    totals = Counter()
    missing = Counter()
    for msg in cohort.labels["messages"]:
        key = msg["id"]
        case = details[key]
        actual = case["coordinates"]
        totals.update({n: case[n] for n in ("proposed_links", "bound_links", "proposed_values", "bound_values")})
        totals.update(i.split("/")[-1] for i in case["rejections"])
        totals.update(r["outcome"] for r in actual)
        expected = msg["expected"]
        spans = {e["id"]: (e["mention"]["start"], e["mention"]["end"]) for e in expected["entities"]}
        for row in actual:
            row.update(pair=False, attribution=False, exact_interval=False)
        for edge, verdict in zip(expected["relationships"], baseline["cases"][key]["relationships"], strict=True):
            if verdict["verdict"] != "missing_relationship":
                continue
            pair = (spans[edge["subject_id"]], spans[edge["object_id"]])
            participants = (*pair, spans[edge["attributed_to_id"]]) if "attributed_to_id" in edge else pair
            proof = edge["evidence"]["start"], edge["evidence"]["end"]
            same = [r for r in actual if r["operands"][:2] == pair]
            available = [r for r in same if r["window"]]
            for row in available:
                row["pair"] = True
                if row["operands"] == participants:
                    row["attribution"] = True
                    if row["window"] == proof:
                        row["exact_interval"] = True
            missing.update(total=1, ordered_pair=int(bool(same)), constructed=int(bool(available)),
                           with_attribution=int(any(r["operands"] == participants for r in available)),
                           exact_interval=int(any(r["operands"] == participants and r["window"] == proof
                                                  for r in available)))
        for flag in ("pair", "attribution", "exact_interval"):
            totals[flag] += sum(row[flag] for row in actual)
    return {"receipts": dict(totals), "missing_relationships": dict(missing),
            "messages_with_windows": sum(any(r["window"] for r in rows["coordinates"])
                                         for rows in details.values())}


def _measure(cohort: Cohort, views: dict[str, View], questions: list[Question]) -> dict:
    results = {k: v.result for k, v in views.items()}
    fields = {k: v.fields for k, v in views.items()}
    return {"links": score(cohort.labels, cohort.messages, results),
            "scalars": field_scores(cohort, fields), "graph": graph_report(cohort, results, fields, questions)}


def compare(saved: dict, cohort: Cohort, schema: BusinessSchema, questions: list[Question]) -> dict:
    if (saved["mode"] != "live" or saved["status"] != "complete" or saved["assets"] != _inputs()
            or saved["labels_sha256"] != cohort.labels["sha256"] or saved["archives"] != cohort.pins
            or saved["sources"] != {k: m.digest for k, m in cohort.messages.items()}
            or list(saved["cases"]) != list(cohort.messages)):
        raise ValueError("Incomplete or different source cohort")
    views: dict[str, dict[str, View]] = {}
    details = {}
    for key, message in cohort.messages.items():
        case = saved["cases"][key][ARM]
        if saved["inputs"][key] != case["input_digest"]:
            raise ValueError("Input digest changed")
        local, details[key] = _replay(message, case, schema)
        for arm, view in local.items():
            views.setdefault(arm, {})[key] = view

    check_questions(questions, schema, cohort)
    arms = {arm: _measure(cohort, view, questions) for arm, view in views.items()}
    for arm, stage, graph in (("retained", "bound", "graph"), ("screened", "screened", "screened_graph")):
        for part, original in (("links", saved["stages"][stage]), ("scalars", saved["scalars"]),
                               ("graph", saved[graph])):
            if _digest(arms[arm][part]) != _digest(original):
                raise ValueError(f"Archived {stage} {part} failed to reproduce")
    audit = _diagnose(cohort, details, arms["retained"]["links"])
    for row in arms.values():
        del row["graph"]["snapshots"]
    return {"mode": "offline", "attempts": [], "status": "complete", "sources": saved["sources"],
            "labels_sha256": saved["labels_sha256"], "assets": saved["assets"],
            "scope": "Only retained complete proposals can enter strict scoring. Rejected windows are diagnostics.",
            "retained": arms["retained"], "archived_screened": arms["screened"],
            "controlled_clipping": {
                "links_clipped": sum(case["clipped"]["links"] for case in details.values()),
                "values_clipped": sum(case["clipped"]["values"] for case in details.values()),
                "all_replies_restored": all(case["clipped"]["fully_restored"] for case in details.values()),
                "before_repair": arms["clipped"], "after_repair": arms["restored"],
            },
            "audit": audit, "cases": details}


def run(base: Path) -> Path:
    pin = _read(PIN.read_bytes())
    saved = _read(_pinned(base / pin["comparison"], pin["sha256"]))
    if saved["implementation"] != pin["producer"]:
        raise ValueError("Different source producer")
    version = implementation_digest()
    report = compare(saved, load(base), BusinessSchema.parse(SCHEMA.read_text()),
                     [Question.model_validate(x) for x in _read(QUESTIONS.read_bytes())["questions"]])
    if implementation_digest() != version or report["assets"] != _inputs():
        raise ValueError("Implementation or input changed during replay")
    report.update(implementation=version, archive=pin)
    path = Path(tempfile.mkdtemp(prefix="population-evidence.", dir=base)) / "comparison.json"
    _save(path, report)
    print(f"Reproduced {len(report['cases'])} messages, zero provider calls")
    print("Unscored coordinate diagnostics", report["audit"])
    control = report["controlled_clipping"]
    print("Controlled recovery of clipped copies", control["links_clipped"], "links,",
          control["values_clipped"], "values. All replies restored", control["all_replies_restored"])
    for name, row in [("retained", report["retained"]), ("clipped", control["before_repair"]),
                      ("restored", control["after_repair"])]:
        links = row["links"]["metrics"]
        print(f"{name} | {links['directed_matches']}/{links['directed_predictions']} links | "
              f"{links['relationships']['exact_citation']} exact | {row['scalars']['matches']} values | "
              f"{row['graph']['correct']} graph answers")
    print("Report saved to", path)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    run(parser.parse_args().directory)

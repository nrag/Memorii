"""Compare local descriptor, sparse discovery and attributed reads on enrolled saved outputs."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from build_belief_world_grading import read_vineyard_extraction_labels
from memorii.core.semantic_ingestion.attributed_observations import (
    AttributedObservations,
    ObservationAddress,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import SourceEvidence
from memorii.core.semantic_ingestion.contextual_extraction import (
    ContextView,
    project_context,
)
from memorii.core.semantic_ingestion.extraction_coverage import PAGE_BUDGETS
from memorii.core.semantic_ingestion.relationship_prompts import PAIR_LIMIT
from memorii.core.semantic_ingestion.semantic_typing import SemanticTyping
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
)
from memorii.tools.identity_hygiene import scan_vineyard_report_identity
from run_belief_world_evals import _write

from .admission_audit import audit_admission
from .candidate_inputs import ROOT, CandidateInput, Receipt, _read, load_receipt
from .candidate_replay import Prediction, _compare, _predict_all
from .extraction_coverage import Trial, _budgets, _freeze, _ranks
from .producer import _local_analyzer
from .reviewed_extraction_scoring import score_reviewed_extraction


def _retained(item: CandidateInput, trace: dict) -> tuple[SourceEvidence, ...]:
    if (trace["source"] != item.raw.source.model_dump(mode="json")
            or trace["delivery"] != item.message.source_id):
        raise ValueError("Trace differs from source")
    return tuple(e for e in item.raw.source_evidence if (e.statement or e.business_statement)
                 and e.model_dump(mode="json") in trace["source_evidence"])


def _address(address: ObservationAddress) -> tuple[str, str]:
    return address.source.source_id, address.occurrence


def _snapshot(graph: AttributedObservations) -> dict:
    rows = graph.lookup()
    claims = graph.review()
    witnesses = []
    for row in rows:
        e = row.observation
        address = ObservationAddress(e.source, e.occurrence_id)
        if graph.lookup(address=address) != (row,):
            raise ValueError("Observation cannot be read by its source address")
        witnesses.append({
            "source": e.source.source_id, "id": e.occurrence_id, "observation": e.model_dump(mode="json"),
            "confidence": row.confidence, "agreement": list(map(_address, row.agreement)),
            "opposition": list(map(_address, row.opposition)),
        })
    return {
        "observations": witnesses, "count": len(rows), "actors": len({r.observation.source.actor_id for r in rows}),
        "confidence": dict(Counter(r.confidence for r in rows)),
        "review_only": [{"source": source.source_id, "member": c.proposal.member_id,
                         "predicate": c.proposal.predicate, "advisory_support": c.reviewed_support}
                        for source, c in claims],
    }


def _project_all(receipt: Receipt, base: dict[str, Prediction], trials: dict[str, Trial],
                 replay: dict, analyzer: StanzaCandidateExtractor | None, fingerprint: str,
                 ) -> tuple[dict[str, ContextView], dict[str, SemanticTyping], dict]:
    allowed = {i.message.source_id: i.message for i in receipt.inputs}
    opening = AttributedObservations(receipt.inputs[0].message.scope, lambda m: allowed.get(m.source_id) == m)
    views: dict[str, ContextView] = {}
    semantic: dict[str, SemanticTyping] = {}

    def advance(graph: AttributedObservations, item: CandidateInput, trace: dict) -> None:
        message = item.message
        key = message.source_id
        trial = trials[key]
        if not message.language:
            raise ValueError("Missing local analysis language")
        retained = _retained(item, trace)
        if analyzer is not None:
            terms = graph.type_terms(message)
            analysis = analyzer.extract(text=message.text, language=message.language)
            views[key] = project_context(
                message, trial.control, trial.suggested, slots=item.slots, analysis=analysis, fingerprint=fingerprint,
                prior=trial.reasons, conflicts=frozenset(base[key].details["conflicts"]), aliases=item.aliases,
                retained=retained, prior_terms=terms,
            )
        graph.advance(message, trial.control, retained=retained, aliases=item.aliases,
                      recovered=item.recovered, supported=item.supported)
        excluded = frozenset(r.member for r in trial.reasons if r.reason != "no_prior_name")
        semantic[key] = graph.semantic_types(
            message, trial.suggested, excluded=excluded.union(base[key].details["conflicts"]),
        )

    for item, trace in zip(receipt.inputs[:receipt.opening_count], replay["opening"]["trace"], strict=True):
        advance(opening, item, trace)
    cuts = {"opening": _snapshot(opening)}
    for name, item in zip(("question", "signed_release"), receipt.inputs[receipt.opening_count:], strict=True):
        branch = opening.fork()
        advance(branch, item, replay["branches"][name]["trace"])
        cuts[name] = _snapshot(branch)
    return views, semantic, cuts


def _discovery(receipt: Receipt, base: dict[str, Prediction], trials: dict[str, Trial],
               views: dict[str, ContextView], scores: dict) -> dict:
    rows = []
    for item in receipt.inputs:
        key = item.message.source_id
        agenda = views[key].agenda
        original = trials[key].order
        if not agenda.directions.issubset(original.directions):
            raise ValueError("Agenda includes a protected direction")
        ranks = {pair: index for index, pair in enumerate(agenda.pairs, 1)}
        for row in _ranks(item, base[key], original, scores["cases"][key]):
            a, b = row["slots"]
            row["sparse_rank"] = ranks[min(a, b), max(a, b)] if (a, b) in agenda.directions else None
            rows.append(row)
    old = _budgets([t.order for t in trials.values()], rows)
    verdicts = scores["relationships"]["verdicts"]
    if len(rows) != sum(verdicts.get(v, 0) for v in ("missing_relationship", "reverse_direction_only")):
        raise ValueError("Incomplete directional denominator")
    eligible = [row for row in rows if row["baseline"] != "no_reviewable_pair"]
    for limit, budget in zip(PAGE_BUDGETS, old["budgets"], strict=True):
        def hits(field: str, bound: int) -> set[tuple[str, int]]:
            return {(row["delivery"], row["index"]) for row in eligible
                    if row[field] is not None and row[field] <= bound}

        prior, sparse = (hits(field, limit * PAIR_LIMIT) for field in ("rank", "sparse_rank"))
        budget["sparse"] = {
            "hits": len(sparse), "pairs": sum(min(limit * PAIR_LIMIT, len(v.agenda.pairs)) for v in views.values()),
            "pages": sum(min(limit, len(v.agenda.pages())) for v in views.values()),
            "added": sorted(sparse - prior), "lost": sorted(prior - sparse),
            "coverage": len(sparse) / len(eligible) if eligible else None,
        }
    old["compact"] = {
        "hits": sum(row["sparse_rank"] is not None
                    and row["sparse_rank"] <= views[row["delivery"]].agenda.compact_count for row in eligible),
        "pairs": sum(v.agenda.compact_count for v in views.values()),
        "pages": sum((v.agenda.compact_count + PAIR_LIMIT - 1) // PAIR_LIMIT for v in views.values()),
    }
    old["considered"] = sum(v.agenda.considered for v in views.values())
    old["requests"] = {k: {"pages": v.agenda.pages(), "directions": sorted(v.agenda.directions),
                           "slots": base[k].details["slots"], "compact_count": v.agenda.compact_count}
                       for k, v in views.items()}
    return old


def _attribution(cuts: dict, audit: dict) -> dict:
    for phase, cut in cuts.items():
        visible = {(o["source"], o["id"]) for o in cut["observations"]}
        retained = {(o["delivery"], o["occurrence"]["occurrence_id"]) for o in audit["observations"]
                    if o["phase"] in ("opening", phase) and o["retained"] and o["trace_occurrence"]}
        if visible != retained:
            raise ValueError("Attributed prefix differs from the original consumer")
    lookup = {(o["source"], o["id"]) for o in cuts["opening"]["observations"]}
    rows = []
    for row in audit["attribution"]["rows"]:
        components = row["resolved_components"]
        addresses = [(e["source"], e.get("occurrence_id")) for c in components
                     if (e := c["evidence"]) and e["status"] == "matched"]
        rows.append({"section": row["section"], "key": row["key"], "gap": row["gap"],
                     "verdict": row["verdict"], "required_withholding": row["required_withholding"],
                     "components": addresses, "all_components_readable": bool(components)
                     and len(addresses) == len(components) and all(a in lookup for a in addresses)})
    return {"cuts": cuts, "evidence_only": rows,
            "withheld_with_readable_components": sum(row["required_withholding"] and row["all_components_readable"]
                                                      and row["verdict"] == "missing" for row in rows)}


def frozen_inputs(directory: Path) -> tuple[Receipt, dict, dict[str, Prediction], dict[str, Trial]]:
    receipt = load_receipt(directory)
    if not receipt.metadata["historical"]:
        raise ValueError("Only the enrolled offline comparison is supported")
    data = (directory / "experiments.json").read_bytes()
    if sha256(data).hexdigest() != receipt.metadata["files"]["experiments.json"]:
        raise ValueError("Experiment changed during load")
    report = _read(data)
    context = report["context"]
    base, _ = _predict_all(receipt)
    trials = _freeze(receipt, base, context["replay"]["opening"]["trace"], context["cases"])
    return receipt, report, base, trials


def reviewed_labels(receipt: Receipt) -> dict:
    root = ROOT / "world_drafts"
    labels = read_vineyard_extraction_labels({
        **json.loads((root / "vineyard_equipment_depot.json").read_bytes()),
        "expected_graph": json.loads((root / "vineyard_expected_graph.json").read_bytes()),
    }, world_drafts=root)
    if labels["sha256"] != receipt.labels_digest:
        raise ValueError("Changed reviewed labels")
    return labels


def analyze(directory: Path, config: Path, assets: Path) -> dict:
    receipt, report, base, trials = frozen_inputs(directory)
    context = report["context"]
    language = receipt.inputs[0].message.language
    if not language or any(i.message.language != language for i in receipt.inputs):
        raise ValueError("A single selected local language pack is required")
    analyzer, specs = _local_analyzer(config.read_bytes(), assets, language)
    manifest, fingerprint = specs[language]
    views, semantic, cuts = _project_all(receipt, base, trials, context["replay"], analyzer, fingerprint)

    # Reviewed annotations and reconstruction joins start here, after both siblings are frozen.
    labels = reviewed_labels(receipt)
    messages = {i.message.source_id: i.message for i in receipt.inputs}
    raw = {i.message.source_id: i.raw for i in receipt.inputs}
    control = {k: t.control for k, t in trials.items()}
    previous = {k: t.suggested for k, t in trials.items()}
    scores = score_reviewed_extraction(labels, messages, control)
    semantic_arms = {
        "declared": {k: v.declarations for k, v in semantic.items()},
        "analogy": {k: v.analogies for k, v in semantic.items()},
        "combined": {k: v.combined for k, v in semantic.items()},
    }
    return {
        "source_run": receipt.metadata, "decision": "keep_control", "canonical": receipt.canonical,
        "local_syntax": {"language": language, "manifest": manifest, "fingerprint": fingerprint},
        "participant_vs_control": _compare(labels, messages, raw, control, previous),
        "semantic_vs_participant": {
            name: _compare(labels, messages, raw, previous, arm) for name, arm in semantic_arms.items()
        },
        "semantic_evidence": {k: [asdict(d) for d in v.decisions] for k, v in semantic.items()},
        "descriptor_vs_participant": _compare(labels, messages, raw, previous, {k: v.exploratory for k, v in views.items()}),
        "operand_vs_participant": _compare(labels, messages, raw, previous, {k: v.operand_trial for k, v in views.items()}),
        "witnessed_vs_participant": _compare(labels, messages, raw, previous, {k: v.typed for k, v in views.items()}),
        "descriptors": {k: {"suggestions": [asdict(d) for d in v.descriptors], "selected": v.selected}
                        for k, v in views.items()},
        "discovery": _discovery(receipt, base, trials, views, scores),
        "attribution": _attribution(cuts, audit_admission(receipt, report)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--allow-local-processing", action="store_true", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Choose a new private report path")
    result = analyze(args.directory, args.config, args.assets)
    if scan_vineyard_report_identity(result):
        raise ValueError("Unexpected protocol identity in report")
    _write(args.output, result)
    print("Report saved to", args.output)


if __name__ == "__main__":
    main()

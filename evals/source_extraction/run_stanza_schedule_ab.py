"""Compare offline Stanza changes, then score identical saved graph inputs twice."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from graph_score_diagnostics import graph_score_diagnostics
from luna_prompt_quality import ENGLISH_ASSIGNMENT_EDITS_WORKFLOW, STANDING_ONE_CALL_WORKFLOW, STANDING_PROMPT_ASSETS
from luna_stanza_citation_replay import (
    STANDING_STANZA_BASELINE_PROFILE,
    STANDING_TEMPORAL_BASELINE_PROFILE,
    STANDING_TEMPORAL_REPAIRS,
    _load,
    _load_comparison,
)
from luna_stanza_hybrid import create_analyzer, replay
from stanza_runtime_class_evals import candidate_graph, labeled_graph, load_corpus, score_graphs, scored_graph_exact

from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1

CORPUS = Path(__file__).with_name("english-assignment-validation-v1") / "labels.jsonl"
STANDING_CORPUS = Path(__file__).with_name("standing-stanza-validation-v1") / "labels.jsonl"
STANDING_TEMPORAL_CORPUS = Path(__file__).with_name("standing-stanza-validation-v2") / "labels.jsonl"
VARIANTS = {"current": {}, "article-guard": {"protect_assignment_subject": True},
            "schedule-repair": {"repair_schedules": True}}
COMBINED = VARIANTS["article-guard"] | VARIANTS["schedule-repair"]


def _graph_digest(expected, actual):
    graphs = [{"entities": sorted(graph.entities), "states": sorted(graph.states),
               "edges": sorted(graph.edges, key=repr), "unscored_members": graph.unscored_members}
              for graph in (expected, actual)]
    return sha256(json.dumps(graphs, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _write(path, report):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return sha256(path.read_bytes()).hexdigest()


def _verify_control(arm, rows, original):
    for row, frozen in zip(rows, original["cases"], strict=True):
        if (row["id"] != frozen["id"] or row["scored_graph_exact"] != frozen["normalized_exact"]
                or row["matched_exact_citations"] != frozen["normalized_exact_citations"]
                or row["matched_covering_citations"] != frozen["normalized_covering_citations"]
                or any(row.get(key) != frozen.get(key) for key in (
                    "article_repairs", "scope_repairs", "punctuation_repairs", "schedule_repairs", "occurrence_repairs",
                ))):
            raise ValueError(f"current replay differs from the saved control for {arm}: {row['id']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--comparison", type=Path, action="append")
    inputs.add_argument("--standing-comparison", type=Path, help="compare the standalone extension on saved standing validation")
    inputs.add_argument("--standing-temporal-comparison", type=Path,
                        help="compare calendar article treatment on saved standing temporal v2 validation")
    parser.add_argument("--stanza-config", type=Path, required=True)
    parser.add_argument("--stanza-assets", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--combined", action="store_true", help="compare both repairs together against the current pass")
    parser.add_argument("--standalone-event-articles", action="store_true",
                        help="add an event article variant alongside the standalone date-only arm")
    parser.add_argument("--past-occurrence", action="store_true",
                        help="compare the prior event article arm with the completed-event date and citation repair")
    parser.add_argument("--performer-citation", action="store_true",
                        help="isolate performer citation trimming on committed standing temporal v2 validation")
    args = parser.parse_args()
    if (args.standalone_event_articles or args.past_occurrence) and args.standing_comparison is None:
        parser.error("standalone event and past occurrence repairs require --standing-comparison")
    if args.performer_citation and args.standing_temporal_comparison is None:
        parser.error("--performer-citation requires --standing-temporal-comparison")
    replay_options = VARIANTS
    corpus_path = CORPUS
    standing_directory = args.standing_temporal_comparison or args.standing_comparison
    standing_profile = None
    if args.standing_comparison is not None:
        if args.combined:
            parser.error("standing validation already uses the combined repairs as its control")
        replay_options = {"current": COMBINED, "standalone": {**COMBINED, "repair_standalone_schedules": True}}
        corpus_path = STANDING_CORPUS
        standing_profile = STANDING_STANZA_BASELINE_PROFILE
        if args.standalone_event_articles or args.past_occurrence:
            replay_options["standalone-event"] = {**replay_options["standalone"],
                                                  "trim_standalone_event_articles": True}
        if args.past_occurrence:
            replay_options["past-occurrence"] = {**replay_options["standalone-event"], "repair_past_occurrences": True}
    elif args.standing_temporal_comparison is not None:
        if args.combined:
            parser.error("standing temporal validation already uses the full v2 pass as its control")
        current = COMBINED | STANDING_TEMPORAL_REPAIRS
        replay_options = {"current": current, "calendar-articles": {**current, "allow_calendar_article_variants": True}}
        if args.performer_citation:
            replay_options["performer-citation"] = {**current, "trim_fronted_performer_citations": True}
            replay_options["calendar-and-performer"] = {**replay_options["calendar-articles"],
                                                        "trim_fronted_performer_citations": True}
        corpus_path = STANDING_TEMPORAL_CORPUS
        standing_profile = STANDING_TEMPORAL_BASELINE_PROFILE
    elif args.combined:
        replay_options = {"current": VARIANTS["current"], "combined": COMBINED}
    stanza_path = args.output_dir / "stanza-comparison.json"
    scorer_path = args.output_dir / "scorer-comparison.json"
    if stanza_path.exists() or scorer_path.exists():
        parser.error("the output directory already contains comparison results")
    directories = args.comparison if standing_directory is None else [standing_directory]
    if len({path.resolve() for path in directories}) != len(directories):
        parser.error("select each saved comparison once")
    notes, corpus_digest = load_corpus(corpus_path)
    expected = {note["id"]: labeled_graph(note["expected"]) for note in notes}
    analyzer = create_analyzer(args.stanza_config, args.stanza_assets)
    analyzer.prepare(note["language"] for note in notes)
    cached = SimpleNamespace(analyze=lru_cache(maxsize=len(notes))(analyzer.analyze), metadata=analyzer.metadata)
    report = {"eval_split": "validation", "corpus_sha256": corpus_digest, "additional_provider_attempts": 0,
              "stanza_assets": analyzer.metadata, "replay_options": replay_options, "draws": []}
    graph_inputs = []
    seen_manifests = set()
    for directory in directories:
        if standing_directory is None:
            arms, manifest_digest = _load_comparison(directory, notes, corpus_digest, ENGLISH_ASSIGNMENT_EDITS_WORKFLOW)
            saved = json.loads((directory / "direct-english-assignment-edits-stanza-punctuation.json").read_bytes())
            saved_arms = saved["arms"]
            saved_identity = saved["comparison_sha256"]
        else:
            raw, manifest_digest = _load(directory / "direct-standing.json", notes, corpus_digest)
            arms = {"original": (raw, manifest_digest)}
            saved = json.loads((directory / "direct-standing-stanza-baseline.json").read_bytes())
            if (raw["workflow"] != STANDING_ONE_CALL_WORKFLOW
                    or saved.get("stanza_replay_profile") != standing_profile):
                parser.error(f"standing validation requires the {standing_profile} Stanza profile")
            saved_arms = {"original": saved}
            saved_identity = saved["source_report_sha256"]
        if manifest_digest in seen_manifests:
            parser.error(f"{directory} repeats an already selected draw")
        seen_manifests.add(manifest_digest)
        if (saved_identity != manifest_digest or saved["corpus_sha256"] != corpus_digest
                or saved["eval_split"] != "validation"):
            parser.error(f"saved Stanza replay does not belong to {directory}")
        if arms["original"][0]["prompt_assets"]["graph"] != STANDING_PROMPT_ASSETS:
            parser.error(f"standing prompt changed in {directory}")
        draw = {"source": str(directory), "manifest_sha256": manifest_digest, "arms": {}}
        report["draws"].append(draw)
        for arm, (raw, digest) in arms.items():
            if (raw["mode"] != "live" or raw["eval_split"] != "validation" or not raw["complete"]
                    or saved_arms[arm]["source_report_sha256"] != digest
                    or saved_arms[arm]["stanza_assets"] != analyzer.metadata):
                parser.error(f"expected a complete live validation arm and the original Stanza packs: {arm}")
            variants = {}
            draw["arms"][arm] = {"source_report_sha256": digest, "prompt_assets": raw["prompt_assets"],
                                 "variants": variants}
            for variant, options in replay_options.items():
                result = replay(notes, raw, cached, normalize_articles=True, trim_scope=True, trim_punctuation=True,
                                repair_stitched=False, **options)
                if variant == "current":
                    _verify_control(arm, result["cases"], saved_arms[arm])
                variants[variant] = {"scores": result["scores"], "cases": []}
                for row in result["cases"]:
                    candidate = (StanzaOnlyCandidateV1.model_validate_json(json.dumps(row["candidate"]))
                                 if row["candidate"] is not None else None)
                    reference, prediction = expected[row["id"]], candidate_graph(candidate)
                    legacy = score_graphs(reference, prediction)
                    if any(row[key] != value for key, value in legacy.items()):
                        raise ValueError(f"replayed strict score differs in {row['id']}")
                    identity = {"manifest_sha256": manifest_digest, "arm": arm, "variant": variant,
                                "id": row["id"], "language": row["language"]}
                    row_result = {"id": row["id"], "language": row["language"],
                                  "scored_graph_exact": row["scored_graph_exact"], **legacy,
                                  **{key: value for key, value in row.items() if key.endswith("_repairs")},
                                  "binding_rejected_members": row["binding_rejected_members"]}
                    variants[variant]["cases"].append(row_result)
                    graph_inputs.append((identity, reference, prediction, legacy, row["scored_graph_exact"]))
    report_digest = _write(stanza_path, report)

    shadow_rows = []
    totals = Counter()
    for identity, reference, prediction, legacy, complete in graph_inputs:
        before = _graph_digest(reference, prediction)
        diagnostics = graph_score_diagnostics(reference, prediction)
        if before != _graph_digest(reference, prediction) or any(legacy[key] != diagnostics[key]
                                                                for key in legacy.keys() & diagnostics.keys()):
            raise ValueError(f"shadow scoring changed a graph or a strict metric: {identity}")
        if legacy["matched_covering_citations"] != diagnostics["matched_exact_citations"] + diagnostics["covering_only_citations"]:
            raise ValueError(f"covering citation counts disagree: {identity}")
        legacy_exact = scored_graph_exact(legacy)
        shadow_exact = scored_graph_exact(diagnostics)
        if legacy_exact != shadow_exact:
            raise ValueError(f"strict graph verdicts disagree: {identity}")
        totals.update({"graphs_compared": 1, "strict_metric_disagreements": 0, "strict_verdict_disagreements": 0})
        shadow_rows.append({**identity, "graph_inputs_sha256": before, "legacy_scores": legacy,
                            "scored_graph_exact": complete, "legacy_structure_exact": legacy_exact,
                            "shadow_structure_exact": shadow_exact, "diagnostics": diagnostics})
    _write(scorer_path, {"stanza_comparison_sha256": report_digest, "eval_split": "validation",
                         "additional_provider_attempts": 0, **totals, "cases": shadow_rows})
    print(f"Saved {len(graph_inputs)} frozen graph comparisons to {args.output_dir}; no provider calls")


if __name__ == "__main__":
    main()

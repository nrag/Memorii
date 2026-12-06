"""Compare saved Luna citations against a local Stanza citation pass."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path

from luna_prompt_quality import (
    COMPARISON_REPORTS,
    COMPARISON_VARIANTS,
    STANDING_ONE_CALL_WORKFLOW,
    STANDING_PROMPT_ASSETS,
    WORKFLOW,
)
from luna_stanza_hybrid import create_analyzer, replay
from stanza_runtime_class_evals import (
    ASSIGNMENT_TYPING_VALIDATION_SHA256,
    ENGLISH_ASSIGNMENT_VALIDATION_SHA256,
    EVENT_INTEGRITY_EVAL_SPLITS,
    PLANNED_ASSIGNMENT_VALIDATION_SHA256,
    STANDING_STANZA_VALIDATION_SHA256,
    STANDING_TEMPORAL_VALIDATION_SHA256,
    load_corpus,
)

_REPLAYABLE_ARMS = {"one-call", "original", "typing", STANDING_ONE_CALL_WORKFLOW,
                    *(arm for arms in COMPARISON_VARIANTS.values() for arm in arms)}
STANDING_STANZA_BASELINE_PROFILE = "standing-combined-v1"
STANDING_TEMPORAL_BASELINE_PROFILE = "standing-temporal-v2"
_STANDING_PROFILES = {
    STANDING_STANZA_VALIDATION_SHA256: STANDING_STANZA_BASELINE_PROFILE,
    STANDING_TEMPORAL_VALIDATION_SHA256: STANDING_TEMPORAL_BASELINE_PROFILE,
}


def _load(path, notes, digest):
    raw = path.read_bytes()
    baseline = json.loads(raw)
    rows = baseline["cases"]
    if not 0 < len(rows) <= len(notes):
        raise ValueError(f"{path.name} has an invalid note count")
    identity = json.dumps([(note["id"], note["language"]) for note in notes[:len(rows)]],
                          ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    split = ("validation" if digest in (ASSIGNMENT_TYPING_VALIDATION_SHA256, PLANNED_ASSIGNMENT_VALIDATION_SHA256,
                                        ENGLISH_ASSIGNMENT_VALIDATION_SHA256, *_STANDING_PROFILES) else
             EVENT_INTEGRITY_EVAL_SPLITS.get(digest))
    if (baseline.get("evaluation") != "direct_luna_class"
            or baseline.get("workflow") not in _REPLAYABLE_ARMS
            or baseline.get("corpus_sha256") != digest
            or baseline.get("eval_split") != split
            or baseline.get("selected_notes_sha256") != sha256(identity).hexdigest()
            or baseline.get("complete") != (len(rows) == len(notes))):
        raise ValueError(f"{path.name} does not match the selected corpus")
    if baseline["workflow"] == STANDING_ONE_CALL_WORKFLOW and (
        not baseline["complete"] or baseline["prompt_assets"] != {"graph": STANDING_PROMPT_ASSETS}
    ):
        raise ValueError(f"{path.name} does not match the complete frozen standing run")
    return baseline, sha256(raw).hexdigest()


def _normalize(notes, baseline, report_digest, analyzer, *, trim_scope, trim_punctuation, trim_targets,
               standing_stanza_profile=None):
    rows = baseline["cases"]
    standing_stanza_baseline = standing_stanza_profile is not None
    temporal_repairs = (dict(repair_standalone_schedules=True, trim_standalone_event_articles=True,
                             repair_past_occurrences=True)
                        if standing_stanza_profile == STANDING_TEMPORAL_BASELINE_PROFILE else {})
    result = replay(notes[:len(rows)], baseline, analyzer, normalize_articles=True, repair_stitched=False,
                    trim_scope=trim_scope, trim_punctuation=trim_punctuation, trim_targets=trim_targets,
                    protect_assignment_subject=standing_stanza_baseline, repair_schedules=standing_stanza_baseline,
                    **temporal_repairs)
    return {
        "evaluation": "direct_luna_stanza_citation_replay",
        "source_report_sha256": report_digest,
        "corpus_sha256": baseline["corpus_sha256"],
        **({"eval_split": baseline["eval_split"]} if "eval_split" in baseline else {}),
        "selected_notes_sha256": baseline["selected_notes_sha256"],
        "model": baseline["model"],
        "original_workflow": baseline["workflow"],
        "prompt_assets": baseline["prompt_assets"],
        "original_scores": baseline["scores"],
        "normalized_scores": result["scores"],
        "stanza_assets": result["stanza_assets"],
        **({"stanza_replay_profile": standing_stanza_profile} if standing_stanza_baseline else {}),
        "additional_provider_attempts": 0,
        "cases": [{"id": original["id"], "language": original["language"],
                   "original_exact": original["scored_graph_exact"],
                   "normalized_exact": normalized["scored_graph_exact"],
                   "original_exact_citations": original["matched_exact_citations"],
                   "normalized_exact_citations": normalized["matched_exact_citations"],
                   "original_covering_citations": original["matched_covering_citations"],
                   "normalized_covering_citations": normalized["matched_covering_citations"],
                   "article_repairs": normalized["article_repairs"],
                   **({"scope_repairs": normalized["scope_repairs"]} if trim_scope else {}),
                   **({"punctuation_repairs": normalized["punctuation_repairs"]} if trim_punctuation else {}),
                   **({"schedule_repairs": normalized["schedule_repairs"]} if standing_stanza_baseline else {}),
                   **({"occurrence_repairs": normalized["occurrence_repairs"]} if temporal_repairs else {}),
                   **({"target_repairs": normalized["target_repairs"]} if trim_targets else {})}
                  for original, normalized in zip(rows, result["cases"], strict=True)],
    }


def _load_comparison(directory, notes, digest, workflow):
    names = COMPARISON_REPORTS[workflow]
    manifest_bytes = (directory / names[workflow]).read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest.get("evaluation") != "direct_luna_prompt_quality_comparison" or manifest.get("workflow") != workflow:
        raise ValueError(f"Expected a direct Luna {workflow} comparison")
    arms = {}
    for arm in ("original", *COMPARISON_VARIANTS[workflow]):
        report, report_digest = _load(directory / names[arm], notes, digest)
        same_run = all(report[key] == manifest[key] for key in (
            "mode", "model", "corpus_sha256", "selected_notes_sha256", "selection_digest", "complete",
        ))
        if (report["workflow"] != arm or not same_run or report_digest != manifest["arm_report_sha256"][arm]
                or report.get("eval_split") != manifest.get("eval_split")
                or report["prompt_assets"] != manifest["prompt_assets"][arm]
                or report["scores"] != manifest["scores"][arm]):
            raise ValueError(f"{names[arm]} does not belong to this comparison")
        arms[arm] = (report, report_digest)
    return arms, sha256(manifest_bytes).hexdigest()


def main(argv=None, *, analyzer_factory=create_analyzer):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--report", type=Path)
    inputs.add_argument("--comparison-dir", type=Path)
    parser.add_argument("--comparison-workflow", choices=tuple(COMPARISON_REPORTS))
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--stanza-config", type=Path, required=True)
    parser.add_argument("--stanza-assets", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trim-scope", action="store_true", help="also trim verified detached material")
    parser.add_argument("--trim-punctuation", action="store_true", help="also trim verified terminal punctuation")
    parser.add_argument("--trim-targets", action="store_true", help="also shorten source-bound target citations")
    parser.add_argument("--standing-stanza-baseline", action="store_true",
                        help="use the baseline profile pinned to the standing Stanza validation corpus")
    args = parser.parse_args(argv)

    if args.output.exists():
        parser.error("output already exists")
    if args.comparison_workflow is not None and args.comparison_dir is None:
        parser.error("--comparison-workflow requires --comparison-dir")
    notes, digest = load_corpus(args.corpus)
    standing_profile = _STANDING_PROFILES.get(digest)
    standing_validation = standing_profile is not None
    if args.standing_stanza_baseline != standing_validation or (
        standing_validation and (args.report is None or args.trim_targets)
    ):
        parser.error("the standing Stanza baseline requires its frozen validation corpus and one standing report")
    try:
        if args.comparison_dir is not None:
            arms, comparison_digest = _load_comparison(args.comparison_dir, notes, digest, args.comparison_workflow or WORKFLOW)
        else:
            report, report_digest = _load(args.report, notes, digest)
            if standing_validation and report["workflow"] != STANDING_ONE_CALL_WORKFLOW:
                raise ValueError("the standing Stanza baseline requires the frozen standing prompt")
            arms = {report["workflow"]: (report, report_digest)}
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))
    row_count = len(next(iter(arms.values()))[0]["cases"])
    analyzer = analyzer_factory(args.stanza_config, args.stanza_assets)
    analyzer.prepare(note["language"] for note in notes[:row_count])
    results = {arm: _normalize(notes, report, report_digest, analyzer, trim_scope=args.trim_scope or standing_validation,
                               trim_punctuation=args.trim_punctuation or standing_validation, trim_targets=args.trim_targets,
                               standing_stanza_profile=standing_profile)
               for arm, (report, report_digest) in arms.items()}
    if args.comparison_dir is None:
        output = next(iter(results.values()))
    else:
        output = {"evaluation": "direct_luna_prompt_quality_citation_replay",
                  "comparison_sha256": comparison_digest, "corpus_sha256": digest,
                  "additional_provider_attempts": 0, "arms": results}
        if "eval_split" in results["original"]:
            output["eval_split"] = results["original"]["eval_split"]
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(output, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(f"Saved {row_count} cases per arm to {args.output}; no provider calls")


if __name__ == "__main__":
    main()

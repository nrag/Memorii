"""Run three independent semantic judges per dimension on saved world output."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from getpass import GetPassWarning, getpass
from pathlib import Path
from warnings import catch_warnings, simplefilter

from belief_worlds.jury import (
    DEFAULT_OUTPUT_TOKENS,
    Calibration,
    NumericScenarios,
    Panel,
    ScorePanel,
    calibration_scores,
    controlled_reply,
    prepare,
    read_object,
    run_panels,
    verify_partitions,
    verify_scenario_partitions,
)
from belief_worlds.jury_inputs import DIMENSIONS, JudgeCase, world_cases
from belief_worlds.jury_openrouter import OpenRouter
from belief_worlds.jury_score_report import (
    case_score_table,
    markdown_case_table,
    numeric_summary,
)
from belief_worlds.jury_training_reference import (
    ReferenceGrade,
    load_reference,
    training_agreement,
)
from run_belief_world_evals import BUNDLE_ROOT, _write

_DEEPSEEK_CAPS = {"cap_1536": DEFAULT_OUTPUT_TOKENS, "cap_3072": 3072}
_TRAINING_FIXTURE = BUNDLE_ROOT / "jury_training_core.json"
_JOINT_TRAINING_FIXTURE = BUNDLE_ROOT / "jury_joint_training.json"
_JOINT_TRAINING_REFERENCE = BUNDLE_ROOT / "jury_joint_training_labels.json"


def _private_key() -> str:
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        if not sys.stdin.isatty():
            raise ValueError("Set OPENROUTER_API_KEY privately or run from a terminal with a hidden prompt")
        with catch_warnings():
            simplefilter("error", GetPassWarning)
            try:
                key = getpass("OpenRouter API key (hidden): ").strip()
            except (EOFError, GetPassWarning):
                raise ValueError("Open a terminal where the key can be entered without echo") from None
    if not key:
        raise ValueError("No OpenRouter key entered")
    return key


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("score", "train", "calibrate", "test"))
    parser.add_argument("--backend", choices=("plan", "controlled", "openrouter"), default="plan")
    parser.add_argument("--input", type=Path, help="saved report from the world runner's all mode")
    parser.add_argument("--bundle-root", type=Path, default=BUNDLE_ROOT)
    parser.add_argument("--grading", choices=("numeric", "verdict"),
                        help="score and test default to numeric; train and calibrate default to verdict")
    parser.add_argument("--prompts", type=Path, help="compatible prompt pack for the selected grading format")
    parser.add_argument("--baseline-prompts", type=Path, help="frozen prompt pack for a training A/B")
    parser.add_argument("--baseline-style", choices=("general", "tailored"), default="general")
    parser.add_argument("--training", type=Path, help="run only the supplied single-dimension training fixture")
    parser.add_argument("--scenarios", type=Path, help="joint scenario fixture for numeric train or test")
    parser.add_argument("--numeric-reference", type=Path, help="reviewed 0–5 labels bound to the selected fixture")
    parser.add_argument("--deepseek-cap-ab", action="store_true",
                        help="compare 1,536 and 3,072 output tokens on identical DeepSeek training requests")
    parser.add_argument("--calibration", type=Path, default=BUNDLE_ROOT / "jury_calibration.json")
    parser.add_argument("--variant", choices=("general", "tailored", "both"), default="tailored")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--dimension", choices=DIMENSIONS, action="append")
    parser.add_argument("--language", choices=("en", "es"), action="append")
    parser.add_argument("--max-calls", type=int, help="optional paid request cap")
    args = parser.parse_args(argv)
    if args.grading is None:
        args.grading = "numeric" if args.mode in {"score", "test"} else "verdict"
    numeric_training = args.mode == "train" and args.grading == "numeric"
    if args.mode == "test" and (args.grading != "numeric" or args.scenarios is None):
        parser.error("test requires numeric grading and an explicit --scenarios fixture")
    if args.scenarios is not None:
        if args.grading != "numeric" or args.mode not in {"train", "test"}:
            parser.error("--scenarios requires numeric train or test")
        if args.numeric_reference is None:
            parser.error("--scenarios requires its own --numeric-reference file")
        if args.training is not None:
            parser.error("Select either --training or --scenarios")
    if args.numeric_reference is not None and not (numeric_training or args.mode == "test"):
        parser.error("--numeric-reference requires numeric train or test")
    if args.deepseek_cap_ab and (
        not numeric_training or args.variant != "tailored" or args.baseline_prompts is not None
        or args.scenarios is not None
    ):
        parser.error("--deepseek-cap-ab requires numeric training with one tailored prompt pack")
    args.include_joint_training = (
        numeric_training and args.training is None and args.scenarios is None and not args.deepseek_cap_ab
    )
    if args.training is None:
        args.training = _TRAINING_FIXTURE
    if (numeric_training and args.numeric_reference is None
            and args.training.resolve() == _TRAINING_FIXTURE.resolve()):
        args.numeric_reference = BUNDLE_ROOT / "jury_training_numeric_labels.json"
    if args.mode == "calibrate" and args.grading == "numeric":
        parser.error("The reviewed calibration file has verdict labels and requires verdict grading")
    if args.prompts is None:
        if args.grading == "numeric":
            name = "jury_prompts_numeric.json" if args.deepseek_cap_ab else "jury_prompts_numeric_mistral.json"
        else:
            name = "jury_prompts.json"
        args.prompts = BUNDLE_ROOT / name
    if args.mode == "score" and args.input is None:
        parser.error("score needs a saved world report via --input")
    if args.mode != "score" and args.input is not None:
        parser.error("Only saved-world score mode accepts --input")
    if args.mode != "train" and args.variant != "tailored":
        parser.error("Compare judge prompt variants on training cases")
    if args.baseline_prompts is not None and (args.mode != "train" or args.variant != "both"):
        parser.error("--baseline-prompts requires train --variant both")
    if args.baseline_style == "tailored" and args.baseline_prompts is None:
        parser.error("--baseline-style tailored requires --baseline-prompts")
    if args.backend == "openrouter" and args.output is None:
        parser.error("Give OpenRouter results a file with --output")
    if args.max_calls is not None and args.max_calls < 1:
        parser.error("--max-calls must be positive")
    if args.output is not None and args.output.resolve() in {
        item.resolve() for item in (
            args.input, args.prompts, args.baseline_prompts, args.training, args.calibration,
            args.scenarios, args.numeric_reference,
            _JOINT_TRAINING_FIXTURE if args.mode == "test" or args.include_joint_training else None,
            _JOINT_TRAINING_REFERENCE if args.include_joint_training else None,
        )
        if item is not None
    }:
        parser.error("Choose a result file separate from the inputs")
    return args


def _numeric_results(
    results: list[dict], models: list[str], reference: dict[str, ReferenceGrade] | None,
) -> dict:
    report = numeric_summary(results, models)
    report["test_table"] = case_score_table(results)
    if reference is not None:
        report.update(training_agreement(results, reference))
    return report


def _run_variant(
    seats, provider, calibration: Calibration | None, reference: dict[str, ReferenceGrade] | None,
) -> dict:
    results = run_panels(seats, provider)
    scores = {
        "complete_panels": sum(row["complete"] for row in results),
        "vote_status": dict(Counter(vote["status"] for row in results for vote in row["votes"])),
        "results": results,
    }
    if seats[0].grading == "numeric":
        scores.update(_numeric_results(results, list(dict.fromkeys(seat.model for seat in seats)), reference))
        return scores
    scores["cases_with_consensus"] = sum(row["consensus"] is not None for row in results)
    if calibration is not None:
        scores["calibration"] = calibration_scores(results, calibration)
    return scores


def _compare(baseline: list[dict], tailored: list[dict], *, baseline_arm: str) -> list[dict]:
    return [
        {"dimension": before["dimension"], "language": before["language"], "model": before["model"],
         f"{baseline_arm}_exact": before["exact"], "tailored_exact": after["exact"], "cases": before["planned"],
         f"{baseline_arm}_valid": before["valid"], "tailored_valid": after["valid"],
         "delta_exact": after["exact"] - before["exact"]}
        for before, after in zip(baseline, tailored, strict=True)
    ]


def _run_paired(jobs, provider, calibration: Calibration | None, reference: dict[str, ReferenceGrade] | None) -> dict:
    (first, first_seats), (second, second_seats) = jobs.items()
    replies = {first: {}, second: {}}
    for index, (before, after) in enumerate(zip(first_seats, second_seats, strict=True)):
        pair = ((first, before), (second, after))
        # Alternate which prompt runs first so a late rate limit does not favor one arm.
        for arm, seat in pair if index % 2 == 0 else reversed(pair):
            replies[arm][seat.request_sha256] = provider(seat)
    return {arm: _run_variant(seats, lambda seat, arm=arm: replies[arm][seat.request_sha256], calibration, reference)
            for arm, seats in jobs.items()}


def _scenario_inputs(
    path: Path, split: str, panel: ScorePanel, baseline: ScorePanel,
) -> tuple[NumericScenarios, tuple[JudgeCase, ...], str]:
    data, fixture_sha = read_object(path)
    scenarios = NumericScenarios.model_validate(data)
    if scenarios.split != split:
        raise ValueError(f"The {scenarios.split} scenario fixture cannot run in {split} mode")
    cases = scenarios.inputs(panel)
    if baseline is not panel:
        scenarios.inputs(baseline)
    return scenarios, cases, fixture_sha


def _add_training_sections(
    result: dict, models: list[str], reference: dict[str, ReferenceGrade], joint_ids: set[str],
) -> None:
    groups: dict[str, list[dict]] = {"single_dimension": [], "joint_scenarios": []}
    for case in result["results"]:
        group = "joint_scenarios" if case["id"] in joint_ids else "single_dimension"
        groups[group].append(case)
    result["by_fixture"] = {
        name: _numeric_results(cases, models, reference)
        for name, cases in groups.items() if cases
    }
    result["training_gate"]["passed"] = result["training_gate"]["passed"] and all(
        section["training_gate"]["passed"] for section in result["by_fixture"].values()
    )


def run(args: argparse.Namespace) -> tuple[dict, int]:
    numeric = args.grading == "numeric"
    panel_type = ScorePanel if numeric else Panel
    prompt_data, prompts_sha = read_object(args.prompts)
    panel = panel_type.model_validate(prompt_data)
    if args.deepseek_cap_ab and not any(model.startswith("deepseek/") for model in panel.models):
        raise ValueError("The DeepSeek cap comparison requires a prompt pack with a DeepSeek judge")
    baseline, baseline_sha = panel, prompts_sha
    if args.baseline_prompts is not None:
        baseline_data, baseline_sha = read_object(args.baseline_prompts)
        baseline = panel_type.model_validate(baseline_data)
        if baseline.models != panel.models:
            raise ValueError("The baseline and candidate must use the same judges in the same order")
    calibration = None
    reference = None
    case_source_sha = None
    if args.scenarios is not None:
        assert isinstance(panel, ScorePanel) and isinstance(baseline, ScorePanel)
        scenarios, cases, case_source_sha = _scenario_inputs(args.scenarios, args.mode, panel, baseline)
        source = {"scenario_cases_sha256": case_source_sha, "scenario_split": scenarios.split}
        if args.mode == "test":
            training_data, joint_train_sha = read_object(_JOINT_TRAINING_FIXTURE)
            joint_training = NumericScenarios.model_validate(training_data)
            if joint_training.split != "train":
                raise ValueError("The canonical joint training fixture must declare the train split")
            verify_scenario_partitions(joint_training, scenarios)
            source["joint_training_sha256"] = joint_train_sha
    elif args.mode in {"train", "calibrate"}:
        training_data, training_sha = read_object(args.training)
        calibration_data, calibration_sha = read_object(args.calibration)
        training = Calibration.model_validate(training_data)
        reviewed = Calibration.model_validate(calibration_data)
        verify_partitions(training, reviewed)
        training_cases = training.inputs(panel, require_verdict_coverage=False)
        calibration_cases = reviewed.inputs(panel)
        if args.baseline_prompts is not None:
            training.inputs(baseline, require_verdict_coverage=False)
            reviewed.inputs(baseline)
        calibration, cases = (training, training_cases) if args.mode == "train" else (reviewed, calibration_cases)
        case_source_sha = training_sha
        source = {"training_cases_sha256": training_sha, "calibration_cases_sha256": calibration_sha,
                  "label_status": calibration.label_status}
    else:
        saved, source_sha = read_object(args.input)
        cases = world_cases(saved, args.bundle_root)
        source = {"saved_report_sha256": source_sha, "extraction_backend": saved["backend"],
                  "catalog_sha256": saved["identity"]["runtime_catalog_sha256"]}
    if args.numeric_reference is not None:
        assert case_source_sha is not None
        reference, reference_sha = load_reference(args.numeric_reference, case_source_sha, {case.id for case in cases})
        source["numeric_reference_sha256"] = reference_sha
    joint_ids: set[str] = set()
    if args.include_joint_training:
        assert reference is not None and isinstance(panel, ScorePanel) and isinstance(baseline, ScorePanel)
        _, joint_cases, joint_sha = _scenario_inputs(_JOINT_TRAINING_FIXTURE, "train", panel, baseline)
        joint_ids = {case.id for case in joint_cases}
        joint_reference, joint_reference_sha = load_reference(_JOINT_TRAINING_REFERENCE, joint_sha, joint_ids)
        if reference.keys() & joint_ids:
            raise ValueError("The single-dimension and joint training fixtures share a case ID")
        reference.update(joint_reference)
        cases = (*cases, *joint_cases)
        source.update(joint_training_sha256=joint_sha, joint_numeric_reference_sha256=joint_reference_sha)
    selected = tuple(case for case in cases if (args.language is None or case.language in args.language)
                     and (args.dimension is None or case.dimension in args.dimension))
    baseline_arm = "baseline" if args.baseline_style == "tailored" else "general"
    variants = (baseline_arm, "tailored") if args.variant == "both" else (args.variant,)
    if args.deepseek_cap_ab:
        jobs = {
            arm: tuple(seat for seat in prepare(selected, panel, output_tokens=tokens)
                       if seat.model.startswith("deepseek/"))
            for arm, tokens in _DEEPSEEK_CAPS.items()
        }
    else:
        jobs = {
            variant: prepare(selected, baseline if variant == baseline_arm else panel, tailored=variant != "general")
            for variant in variants
        }
    all_seats = tuple(seat for seats in jobs.values() for seat in seats)
    report = {
        "format_version": 2 if numeric else 1,
        "mode": args.mode, "backend": args.backend, "source": source,
        "variant": "deepseek_cap_ab" if args.deepseek_cap_ab else args.variant,
        "prompts_sha256": prompts_sha, "models": list(dict.fromkeys(seat.model for seat in all_seats)),
        "cases": len(selected), "planned_seats": len(all_seats), "openrouter_attempts": 0,
        "request_bytes_total": sum(len(seat.request_bytes) for seat in all_seats),
        "request_bytes_max": max(len(seat.request_bytes) for seat in all_seats),
        "prompts": [
            {"variant": variant, "dimension": dimension, "language": language, "model": model, "sha256": fingerprint}
            for variant, dimension, language, model, fingerprint in sorted({
                (variant, seat.case.dimension, seat.case.language, seat.model, seat.prompt_sha256)
                for variant, seats in jobs.items() for seat in seats
            })
        ],
    }
    if numeric:
        report.update(grading="numeric", score_scale=[0, 5], tests=len({case.test_id or case.id for case in selected}))
    if args.deepseek_cap_ab:
        report["output_token_caps"] = _DEEPSEEK_CAPS
    gate_key = "test_gate" if args.mode == "test" else "training_gate"
    if reference is not None:
        report[f"{gate_key}_scope"] = (
            "selected_cases_and_judges" if args.deepseek_cap_ab or args.language or args.dimension else "full_panel"
        )
    if baseline_arm in jobs:
        report["baseline_prompts_sha256"] = baseline_sha
        report["baseline_style"] = args.baseline_style
    if args.max_calls is not None and len(all_seats) > args.max_calls:
        raise ValueError(f"{len(all_seats)} planned requests exceed --max-calls {args.max_calls}")
    if args.backend == "plan":
        return report, 0
    if args.backend == "openrouter":
        print(f"Running {len(all_seats)} OpenRouter judge requests.", file=sys.stderr, flush=True)
        provider = OpenRouter(_private_key())
        report["openrouter_attempts"] = len(all_seats)
    else:
        provider = controlled_reply
    if len(jobs) == 2:
        completed = _run_paired(jobs, provider, calibration, reference)
        report["by_variant"] = completed
        if not numeric:
            report["comparison"] = _compare(
                completed[baseline_arm]["calibration"], completed["tailored"]["calibration"], baseline_arm=baseline_arm,
            )
    else:
        result = _run_variant(jobs[args.variant], provider, calibration, reference)
        if args.mode == "test":
            result["test_gate"] = result.pop("training_gate")
        completed = {args.variant: result}
    if args.include_joint_training:
        assert reference is not None
        for result in completed.values():
            _add_training_sections(result, report["models"], reference, joint_ids)
    if len(jobs) == 1:
        report.update(completed[args.variant])
    complete = all(row["complete_panels"] == len(selected) for row in completed.values())
    meets_reference_gate = reference is None or all(row[gate_key]["passed"] for row in completed.values())
    return report, 0 if complete and meets_reference_gate else 1


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    try:
        report, status = run(args)
    except (OSError, TypeError, ValueError) as error:
        print(f"World jury: {error}", file=sys.stderr)
        return 2
    if args.output is not None:
        _write(args.output, report)
        print(f"Report saved to {args.output}")
        for arm, result in (report.get("by_variant") or {"": report}).items():
            if "test_table" not in result:
                continue
            if arm:
                print(f"\n{arm.replace('_', ' ').capitalize()}\n")
            else:
                print()
            if "by_fixture" in result:
                for name, section in result["by_fixture"].items():
                    print(f"\n{name.replace('_', ' ').capitalize()}\n")
                    print(markdown_case_table(section["test_table"]))
            else:
                print(markdown_case_table(result["test_table"]))
            gate_key = "test_gate" if args.mode == "test" else "training_gate"
            if gate_key in result:
                print(f"\n{args.mode.capitalize()} agreement gate " +
                      ("passed." if result[gate_key]["passed"] else "unmet."))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return status


if __name__ == "__main__":
    raise SystemExit(main())

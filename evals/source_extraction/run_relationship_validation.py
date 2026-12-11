"""Run direct relationship evals and their offline Stanza replay."""

import argparse
import json
import os
import subprocess
from getpass import GetPassWarning, getpass
from pathlib import Path
from tempfile import mkdtemp
from warnings import catch_warnings, simplefilter

_RUNNER = Path(__file__).resolve().with_name("run_extraction_evals.sh")
_TARGET_SMOKE = "planned-target-smoke-v1"


def _require_live_key(environment: dict[str, str]) -> str:
    api_key = environment.pop("OPENAI_API_KEY", "").strip()
    if not api_key:
        with catch_warnings():
            simplefilter("error", GetPassWarning)
            try:
                api_key = getpass("OpenAI API key (hidden): ").strip()
            except (EOFError, GetPassWarning):
                raise SystemExit("Run this command in Terminal or export OPENAI_API_KEY in this shell.") from None
        if not api_key:
            raise SystemExit("No API key entered.")
    return api_key


def _planned_target_smoke(environment: dict[str, str], *, show_cases: bool) -> int:
    notes = [json.loads(line) for line in (_RUNNER.parent / _TARGET_SMOKE / "labels.jsonl").read_text("utf-8").splitlines()]
    for note in notes:
        graph = note["expected"]
        mentions = {item["id"]: item["mention"]["text"] for item in graph["entities"]}
        targets = [f"{mentions[edge['subject_id']]} → {mentions[edge['object_id']]}"
                   for edge in graph["relationships"] if edge["predicate"] == "target"]
        print(f"\n{note['id']}\n{note['text']}\nExpected target: {', '.join(targets) or 'none'}", flush=True)
    if show_cases:
        return 0

    api_key = _require_live_key(environment)
    results = Path(mkdtemp(prefix="memorii-planned-target-smoke.", dir=Path("/tmp").resolve()))
    environment.update(MEMORII_EXTRACTION_DATASET=_TARGET_SMOKE, MEMORII_EXTRACTION_BASELINE="current",
                       MEMORII_EXTRACTION_LIMIT=str(len(notes)), OPENAI_API_KEY=api_key)
    run = subprocess.run(["sh", str(_RUNNER), "direct", "live", str(results), "one-call"], env=environment, check=False)
    if run.returncode:
        return run.returncode

    path = results / "direct-live.json"
    report = json.loads(path.read_text("utf-8"))
    for row in report["cases"]:
        candidate = row["candidate"]
        targets = []
        if candidate is not None:
            proposal = candidate["proposal"]
            mentions = {item["local_id"]: item["mention_quote"] for item in proposal["mentions"]}
            targets = [f"{mentions[fact['subject_entity_ref']]} → {mentions[fact['object']['entity_ref']]}"
                       for fact in proposal["facts"] if fact["predicate_id"] == "target"
                       and fact["object"]["kind"] == "entity"]
        exact = "PASS" if row["scored_graph_exact"] else "MISS"
        print(f"{row['id']}: {', '.join(targets) or 'no target edge'} | exact graph {exact} | {row['transport_outcome']}")
    for language in ("en", "es"):
        score = report["scores"][language]
        print(f"{language.upper()} exact graphs {score['scored_graph_exact_notes']}/{score['notes']}, "
              f"{score['provider_attempts']} Luna attempts")
    print(f"Full report: {path}")
    return 0 if report["scores"]["all"]["scored_graph_exact_notes"] == len(notes) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--repeat-anchors", action="store_true",
                      help="compare event-specific anchors against the standing baseline twice")
    mode.add_argument("--final-test", action="store_true",
                      help="run the frozen standing prompt once on the sealed test set")
    mode.add_argument("--assignment-typing", action="store_true",
                      help="compare future assignment and contextual typing on both EN/ES validation sets")
    mode.add_argument("--focused-graph-types", action="store_true",
                      help="compare planned graphs and type specificity on the focused EN/ES set")
    mode.add_argument("--confirm-planned-assignments", action="store_true",
                      help="compare planned assignment examples on fresh EN/ES validation notes")
    mode.add_argument("--english-assignment-edits", action="store_true",
                      help="compare two isolated English example edits on fresh EN/ES validation notes")
    mode.add_argument("--standing-stanza-validation", action="store_true",
                      help="validate the frozen standing prompt with the current Stanza baseline on fresh notes")
    mode.add_argument("--uncertain-event-validation", action="store_true",
                      help="compare uncertain-event demonstrations on fresh EN/ES notes with standing-temporal-v2")
    mode.add_argument("--planned-target-smoke", action="store_true",
                      help="check the current production Luna class on four planned-target smoke notes")
    parser.add_argument("--show-cases", action="store_true",
                        help="show the planned-target smoke notes and expected edges without running Luna")
    args = parser.parse_args()
    environment = os.environ.copy()
    if args.planned_target_smoke:
        return _planned_target_smoke(environment, show_cases=args.show_cases)
    if args.show_cases:
        parser.error("--show-cases requires --planned-target-smoke")
    config = Path(environment.get("MEMORII_STANZA_CANDIDATE_CONFIG") or
                  "/tmp/memorii-qualified-eval-configs/stanza-only-profile.json").expanduser()
    assets = Path(environment.get("MEMORII_STANZA_ASSETS") or
                  "/tmp/memorii-eval-open-assets-verified").expanduser()
    if not config.is_file():
        raise SystemExit(f"Stanza config missing at {config}. Set MEMORII_STANZA_CANDIDATE_CONFIG.")
    if not assets.is_dir():
        raise SystemExit(f"Stanza assets missing at {assets}. Set MEMORII_STANZA_ASSETS.")

    api_key = _require_live_key(environment)

    validation = "event-integrity-validation-v1"
    runs = (("", validation),)
    if args.final_test:
        runs = (("", "event-integrity-test-v1"),)
        live_workflow, replay_workflow = "standing-one-call", "replay-standing"
        results_prefix = "memorii-standing-final-test."
    elif args.standing_stanza_validation:
        runs = (("", "standing-stanza-validation-v2"),)
        live_workflow, replay_workflow = "standing-one-call", "replay-standing-baseline"
        results_prefix = "memorii-standing-stanza-validation."
    elif args.uncertain_event_validation:
        runs = (("", "uncertain-event-validation-v1"),)
        live_workflow, replay_workflow = "compare-uncertain-events", "replay-uncertain-events"
        results_prefix = "memorii-uncertain-event-validation."
    elif args.assignment_typing:
        runs = (("regression", validation), ("focused", "assignment-typing-validation-v1"))
        live_workflow = "compare-assignment-and-typing"
        replay_workflow = "replay-assignment-and-typing"
        results_prefix = "memorii-assignment-typing."
    elif args.focused_graph_types:
        runs = (("", "assignment-typing-validation-v1"),)
        live_workflow = "compare-planned-graphs-and-type-specificity"
        replay_workflow = "replay-planned-graphs-and-type-specificity"
        results_prefix = "memorii-planned-graphs-and-type-specificity."
    elif args.confirm_planned_assignments:
        runs = (("", "planned-assignment-validation-v1"),)
        live_workflow, replay_workflow = "compare-planned-assignments", "replay-planned-assignments"
        results_prefix = "memorii-planned-assignments."
    elif args.english_assignment_edits:
        runs = (("", "english-assignment-validation-v1"),)
        live_workflow, replay_workflow = "compare-english-assignment-edits", "replay-english-assignment-edits"
        results_prefix = "memorii-english-assignment-edits."
    elif args.repeat_anchors:
        runs = (("run-1", validation), ("run-2", validation))
        live_workflow, replay_workflow = "compare-repeated-event-binding", "replay-repeated-event-binding"
        results_prefix = "memorii-repeated-event-binding."
    else:
        live_workflow, replay_workflow = "compare-event-anchors-and-standing", "replay-event-anchors-and-standing"
        results_prefix = "memorii-event-anchors-standing."
    results = Path(mkdtemp(prefix=results_prefix, dir=Path("/tmp").resolve()))
    print(f"Results will be saved in {results}", flush=True)
    runner = str(_RUNNER)
    environment.update(
        MEMORII_EXTRACTION_BASELINE="persona",
        MEMORII_EXTRACTION_MODEL="gpt-6-luna",
        MEMORII_EXTRACTION_LIMIT="16",
        MEMORII_STANZA_TRIM_PUNCTUATION="1",
        MEMORII_STANZA_TRIM_TARGETS="0",
        MEMORII_STANZA_CANDIDATE_CONFIG=str(config.resolve()),
        MEMORII_STANZA_ASSETS=str(assets.resolve()),
    )
    for folder, dataset in runs:
        run_dir = results / folder
        run_environment = {**environment, "MEMORII_EXTRACTION_DATASET": dataset}
        if folder:
            print(f"Running {folder} validation in {run_dir}", flush=True)
        live = subprocess.run(["sh", runner, "direct", "live", str(run_dir), live_workflow],
                              env={**run_environment, "OPENAI_API_KEY": api_key}, check=False)
        if live.returncode:
            return live.returncode
        replay = subprocess.run(["sh", runner, "direct", "replay", str(run_dir), replay_workflow],
                                env=run_environment, check=False)
        if replay.returncode:
            return replay.returncode
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None

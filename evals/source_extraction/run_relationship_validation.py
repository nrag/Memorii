"""Run the direct relationship validation and its offline Stanza replay."""

import argparse
import os
import subprocess
from getpass import GetPassWarning, getpass
from pathlib import Path
from tempfile import mkdtemp
from warnings import catch_warnings, simplefilter


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat-anchors", action="store_true",
                        help="compare event-specific anchors against the standing baseline twice")
    args = parser.parse_args()
    environment = os.environ.copy()
    api_key = environment.pop("OPENAI_API_KEY", "").strip()
    config = Path(environment.get("MEMORII_STANZA_CANDIDATE_CONFIG") or
                  "/tmp/memorii-qualified-eval-configs/stanza-only-profile.json").expanduser()
    assets = Path(environment.get("MEMORII_STANZA_ASSETS") or
                  "/tmp/memorii-eval-open-assets-verified").expanduser()
    if not config.is_file():
        raise SystemExit(f"Stanza config missing at {config}. Set MEMORII_STANZA_CANDIDATE_CONFIG.")
    if not assets.is_dir():
        raise SystemExit(f"Stanza assets missing at {assets}. Set MEMORII_STANZA_ASSETS.")

    if not api_key:
        with catch_warnings():
            simplefilter("error", GetPassWarning)
            try:
                api_key = getpass("OpenAI API key (hidden): ").strip()
            except (EOFError, GetPassWarning):
                raise SystemExit("Run this command in Terminal or export OPENAI_API_KEY in this shell.") from None
        if not api_key:
            raise SystemExit("No API key entered.")

    comparison, repetitions = (("repeated-event-binding", 2) if args.repeat_anchors else
                               ("event-anchors-and-standing", 1))
    results_prefix = "memorii-repeated-event-binding." if args.repeat_anchors else "memorii-event-anchors-standing."
    results = Path(mkdtemp(prefix=results_prefix, dir=Path("/tmp").resolve()))
    print(f"Validation results will be saved in {results}", flush=True)
    runner = str(Path(__file__).resolve().with_name("run_extraction_evals.sh"))
    environment.update(
        MEMORII_EXTRACTION_DATASET="event-integrity-validation-v1",
        MEMORII_EXTRACTION_BASELINE="persona",
        MEMORII_EXTRACTION_MODEL="gpt-6-luna",
        MEMORII_EXTRACTION_LIMIT="16",
        MEMORII_STANZA_TRIM_PUNCTUATION="1",
        MEMORII_STANZA_TRIM_TARGETS="0",
        MEMORII_STANZA_CANDIDATE_CONFIG=str(config.resolve()),
        MEMORII_STANZA_ASSETS=str(assets.resolve()),
    )
    live_environment = {**environment, "OPENAI_API_KEY": api_key}
    for replicate in range(1, repetitions + 1):
        run_dir = results / f"run-{replicate}" if args.repeat_anchors else results
        if args.repeat_anchors:
            print(f"Validation pair {replicate}/{repetitions}", flush=True)
        live = subprocess.run(["sh", runner, "direct", "live", str(run_dir), f"compare-{comparison}"],
                              env=live_environment, check=False)
        if live.returncode:
            return live.returncode
        replay = subprocess.run(["sh", runner, "direct", "replay", str(run_dir), f"replay-{comparison}"],
                                env=environment, check=False)
        if replay.returncode:
            return replay.returncode
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None

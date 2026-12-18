"""Synthetic direct-class evaluation. Local preview unless explicitly enabled."""

import argparse
import getpass
import os
from pathlib import Path

from belief_worlds.extraction_openrouter import MODELS

from .attempts import Luna
from .run import compare, exercise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, help="Reviewed export from Evidence desk")
    parser.add_argument("--out", required=True, type=Path, help="Private run directory, reused for exact resume")
    parser.add_argument("--assessments", type=Path, help="Completed copy of blind-review.json")
    parser.add_argument("--backend", choices=("local", "postgres"), default="local")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--live", action="store_true", help="Authorize synthetic Luna requests for reviewed cases")
    modes.add_argument("--exercise", action="store_true", help="Run empty controlled responses. No quality score")
    args = parser.parse_args()
    model, send = "lexical", None
    if args.live:
        if not args.labels:
            parser.error("Supply a reviewed label export first")
        model = MODELS["luna"].slug
        send = Luna(os.environ.get("OPENROUTER_API_KEY") or getpass.getpass("OpenRouter key (hidden): "))
    elif args.exercise:
        model, send = "controlled", exercise
    result = compare(
        args.out, labels=args.labels, model=model, send=send, backend=args.backend, assessments=args.assessments
    )
    print(model, result["questions"], "questions,", len(result["results"]), "cells")
    if result["usage"]:
        print(result["usage"])
    print("Report saved to", args.out / "comparison.json")
    if result["incomplete"] or result["missing_controls"]:
        raise SystemExit("Incomplete comparison. Inspect the saved receipts before resuming.")
    if not result["summary"]:
        print("Preview only. No accuracy claims.")


if __name__ == "__main__":
    main()

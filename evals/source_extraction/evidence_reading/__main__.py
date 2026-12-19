"""Synthetic direct-class evaluation. Local preview unless explicitly enabled."""

import argparse
import getpass
import os
import subprocess
import sys
from pathlib import Path

from belief_worlds.extraction_openrouter import MODELS

from .attempts import Luna
from .run import compare, exercise


def _keychain_secret() -> str:
    """Read only this user's dedicated evaluation item. Never fall back to another key."""
    if sys.platform != "darwin":
        raise ValueError("--keychain requires macOS")
    import pwd

    account = pwd.getpwuid(os.getuid()).pw_name
    try:
        result = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-a", account, "-s", "memorii.evals.openrouter", "-w"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=90,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("Could not access the Memorii evaluation item in Keychain") from None
    if result.returncode:
        raise ValueError("The Memorii evaluation item is missing, locked or access was declined")
    value = result.stdout.removesuffix(b"\n")
    if not value or any(c < 33 or c > 126 for c in value):
        raise ValueError("The Memorii evaluation item is empty or contains invalid characters")
    return value.decode("ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, help="Reviewed export from Evidence desk")
    parser.add_argument("--out", required=True, type=Path, help="Private run directory, reused for exact resume")
    parser.add_argument("--assessments", type=Path, help="Completed copy of blind-review.json")
    parser.add_argument("--backend", choices=("local", "postgres"), default="local")
    parser.add_argument("--keychain", action="store_true", help="Use this Mac's Memorii OpenRouter item with --live")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--live", action="store_true", help="Authorize synthetic Luna requests for reviewed cases")
    modes.add_argument("--exercise", action="store_true", help="Run empty controlled responses. No quality score")
    args = parser.parse_args()
    if args.keychain and not args.live:
        parser.error("--keychain requires --live")
    model, send = "lexical", None
    if args.live:
        if not args.labels:
            parser.error("Supply a reviewed label export first")
        model = MODELS["luna"].slug
        if args.keychain:
            try:
                send = Luna(_keychain_secret())
            except ValueError as error:
                parser.error(str(error))
        else:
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

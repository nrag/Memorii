"""Export historical predictions or import externally supplied labels."""

import argparse
import json
from pathlib import Path

from . import historical, regrade


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    control = commands.add_parser("historical")
    for name in ("data", "paired", "scores", "out"):
        control.add_argument(name, type=Path)
    grade = commands.add_parser("regrade")
    for name in ("data", "run", "out"):
        grade.add_argument(name, type=Path)
    grade.add_argument("grades", nargs="+", type=Path)
    args = cli.parse_args()
    if args.command == "historical":
        report = historical(args.data, args.paired, args.scores, args.out)
    else:
        report = regrade(args.data, args.run, args.out, *args.grades)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()

"""Reproduce the twelve-turn unindexed comparison only."""

import argparse
from pathlib import Path

from .retrieve import retrieve_control

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("data", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    retrieve_control(args.data, args.out)

"""Load the pinned public histories once into an isolated PostgreSQL database."""

import argparse
import json
import subprocess
from pathlib import Path

from evidence_holdout import FULL, HASHES, history
from memorii.core.retrieval.conversation_search import windows

from .indexed import capture
from .retrieve import dataset, key, stamp


def records(rows):
    for scope, row in enumerate(rows):
        public = history(row)
        clock = stamp(public.clock)
        yield "cut", [scope, clock.isoformat()]
        for session in public.sessions:
            recorded = stamp(session.recorded)
            for position, (speaker, body) in enumerate(session.turns):
                if body.strip():
                    yield (
                        "original",
                        [
                            scope,
                            key(session.position, position),
                            session.position,
                            position,
                            recorded.isoformat(),
                            speaker,
                            body,
                        ],
                    )
        for window in windows(capture(public), clock):
            yield (
                "window",
                [
                    scope,
                    window.document.source_id,
                    list(window.members),
                    window.document.text,
                ],
            )


def load(data: Path, container: str):
    rows = dataset(data)
    schema = Path(__file__).with_name("corpus.sql").read_text()
    first, second = schema.split("-- COPY RECORDS HERE")
    with subprocess.Popen(
        [
            "docker",
            "exec",
            "-i",
            container,
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
        ],
        stdin=subprocess.PIPE,
        encoding="utf-8",
    ) as proc:
        assert proc.stdin is not None
        proc.stdin.write(first)
        for kind, record in records(rows):
            line = json.dumps([kind, record], ensure_ascii=False)
            proc.stdin.write(line.replace("\\", "\\\\") + "\n")
        proc.stdin.write("\\.\n")
        proc.stdin.write(second.replace("CORPUS_DIGEST", HASHES[FULL]))
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("PostgreSQL corpus load failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("container")
    args = parser.parse_args()
    load(args.data, args.container)

"""Read-only database checks. No prompts, reference labels or answer grading."""

import json
import subprocess
from pathlib import Path

from evidence_holdout import FULL, HASHES, history
from memorii.core.retrieval.conversation_search import windows

from .indexed import capture
from .retrieve import dataset, stamp


def check(data: Path, container: str):
    rows = dataset(data)
    requests = []
    for scope, row in enumerate(rows):
        public = history(row)
        turns = capture(public)
        membership = {
            w.document.source_id: list(w.members)
            for w in windows(turns, stamp(public.clock))
        }
        requests.append(
            (scope, public.question, {t.message.source_id for t in turns}, membership)
        )
    command = [
        "docker",
        "exec",
        "-i",
        container,
        "psql",
        "-U",
        "postgres",
        "-XqAt",
        "-v",
        "ON_ERROR_STOP=1",
    ]
    sql = [
        "BEGIN READ ONLY;",
        "SET LOCAL ROLE corpus_reader;",
        "SELECT sha256 FROM corpus.provenance;",
        "SELECT count(*) FROM corpus.original;",
    ]
    for scope, question, _, _ in requests:
        # Hex transport avoids interpreting benchmark text as psql commands.
        q = f"convert_from(decode('{question.encode().hex()}','hex'),'UTF8')"
        sql.append(f"""
            SELECT json_build_array(
              (SELECT count(*) FROM corpus.passage WHERE scope={scope} AND kind='original'),
              (SELECT count(*) FROM corpus.passage WHERE scope={scope} AND kind='window'),
              ARRAY(SELECT doc FROM corpus.bm25({scope},'original',{q})),
              ARRAY(SELECT doc FROM corpus.bm25({scope},'window',{q})));
        """)
    sql.append("COMMIT;")
    result = subprocess.run(
        command, input="\n".join(sql), text=True, stdout=subprocess.PIPE, check=True
    )
    sha, total, *answers = result.stdout.splitlines()
    if sha != HASHES[FULL] or int(total) != sum(
        bool(body.strip())
        for row in rows
        for s in history(row).sessions
        for _, body in s.turns
    ):
        raise ValueError("Unexpected corpus")
    counts = [0, 0]
    empty = []
    for (scope, _, allowed, membership), answer in zip(requests, answers, strict=True):
        n, w, messages, groups = json.loads(answer)
        if (
            (n, w) != (len(allowed), len(membership))
            or not set(messages) <= allowed
            or not set(groups) <= membership.keys()
        ):
            raise ValueError(f"Wrong search population for {scope}")
        counts[0] += bool(messages)
        counts[1] += bool(groups)
        if not messages or not groups:
            empty.append(
                {
                    "scope": scope,
                    "eligible": n,
                    "originals": len(messages),
                    "windows": len(groups),
                }
            )
    return {
        "questions": len(requests),
        "original_matches": counts[0],
        "window_matches": counts[1],
        "empty": empty,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("container")
    args = parser.parse_args()
    print(check(args.data, args.container))

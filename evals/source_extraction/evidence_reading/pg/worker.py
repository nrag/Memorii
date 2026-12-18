"""Container-only offline scoring. This process sees only source versions, text and query."""

from __future__ import annotations

import hashlib
import json
import sys
import time
from contextlib import redirect_stdout
from importlib import import_module

from pg_search.checkpoints import COLBERT, QWEN, verify
from pg_search.models import Encoder, Judge
from pg_search.pipeline import DEPTH, Index, fuse


def connect():
    # This dependency exists only in the local offline model image.
    psycopg = import_module("psycopg")
    deadline = time.monotonic() + 30
    while True:
        try:
            return psycopg.connect(host="127.0.0.1", user="postgres", dbname="postgres", connect_timeout=2)
        except psycopg.OperationalError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.2)


class Scoring:
    def __init__(self, index: Index):
        self.index = index
        self.encoder = Encoder()
        self.judge = Judge()
        self.documents: dict[str, tuple[int, str]] = {}

    def build(self, rows: list[list[str]]) -> None:
        self.documents = {v: (i, body) for i, (v, body) in enumerate(rows, 1)}
        originals = [{"id": i, "text": body} for i, body in self.documents.values()]
        texts = list(dict.fromkeys(t for _, t in rows))
        vectors = {}
        for start in range(0, len(texts), 8):
            batch = texts[start:start + 8]
            vectors.update(zip(batch, self.encoder.encode(batch, False), strict=True))
        stats = self.index.build(originals, vectors, [], {})
        if len(rows) != stats["messages"] or stats["tokens"] != sum(len(vectors[t]) for _, t in rows):
            raise ValueError("Incomplete index")

    def search(self, query: str) -> tuple[dict[int, float], int, int]:
        lexical = self.index.db.execute("SELECT * FROM pg_temp.bm25(%s) LIMIT %s", (query, DEPTH)).fetchall()
        semantic = self.index.nearest(self.encoder.encode([query], True)[0])
        # Compare ANN coverage to an exhaustive MaxSim control without admitting any of its rows.
        exact = self.index.db.execute(
            """WITH best AS (
                 SELECT d.id, q.position, max(-(d.embedding <#> q.embedding)) AS similarity
                 FROM token d CROSS JOIN query_token q GROUP BY d.id,q.position
               ) SELECT id FROM best GROUP BY id ORDER BY sum(similarity ORDER BY position) DESC, id LIMIT %s""",
            (DEPTH,),
        ).fetchall()
        if len(exact) != min(len(self.documents), DEPTH):
            raise ValueError("Incomplete exact comparison")
        missed = len({row[0] for row in exact} - {row[0] for row in semantic})
        ordered = fuse([i for i, _ in lexical], [i for i, _ in semantic])
        return {i: 1.0 / rank for rank, i in enumerate(ordered, 1)}, missed, len(exact)

    def rerank(self, query: str, ids: list[int], texts: list[str]) -> dict[int, float]:
        scores = []
        for start in range(0, len(texts), 8):
            scores.extend(self.judge.score(query, texts[start:start + 8]))
        self.index.db.execute("TRUNCATE inference")
        with self.index.db.cursor() as cur:
            cur.executemany(
                "INSERT INTO inference VALUES (%s,%s,%s)",
                [(query, i, score) for i, score in zip(ids, scores, strict=True)],
            )
        return dict(self.index.rank(query, ids))

    def handle(self, operation: str, query: str, rows: list[list[str]]):
        if not self.documents:
            self.build(rows)
        records = {self.documents[v][0]: v for v, body in rows if self.documents[v][1] == body}
        if len(records) != len(rows):
            raise ValueError("Inconsistent input")
        if operation == "score" and len(records) == len(self.documents):
            values, missed, compared = self.search(query)
        elif operation == "rerank":
            values = self.rerank(query, list(records), [text for _, text in rows])
            missed, compared = None, 0
        else:
            raise ValueError("Unknown scoring operation or incomplete population")
        return dict(
            scores=[dict(version=records[i], value=value) for i, value in values.items()],
            approximate_misses=missed, compared=compared,
        )


if __name__ == "__main__":
    with connect() as db:
        with redirect_stdout(sys.stderr):
            verify()
            scoring = Scoring(Index(db))
        print("ready", COLBERT, QWEN, flush=True)
        for line in sys.stdin.buffer:
            with redirect_stdout(sys.stderr):
                result = scoring.handle(**json.loads(line))
            fingerprint = hashlib.sha256(line.rstrip(b"\n")).hexdigest()
            print(json.dumps(dict(fingerprint=fingerprint, **result), allow_nan=False), flush=True)
        db.rollback()

"""Container-only persisted token projection and exact PostgreSQL search smoke."""

import json
import sys

import numpy as np
from conversation_ranking import ranked_context
from full_worker import HistoryScoring
from pg_search.checkpoints import COLBERT, verify
from pg_search.models import Encoder, Judge
from pg_search.pipeline import fuse
from worker import connect


class Projector(HistoryScoring):
    def __init__(self):
        self.encoder = Encoder()


def vectors(matrix):
    return [
        json.dumps(v.tolist(), allow_nan=False, separators=(",", ":")) for v in matrix
    ]


def build(db, scope, model):
    if db.execute(
        "SELECT 1 FROM corpus.colbert WHERE scope=%s AND model<>%s LIMIT 1",
        (scope, COLBERT),
    ).fetchone():
        raise ValueError("Changed ColBERT checkpoint")
    rows = db.execute(
        """SELECT p.kind,p.source,p.body FROM corpus.passage p
           LEFT JOIN corpus.colbert c USING(scope,kind,source)
           WHERE p.scope=%s AND c.source IS NULL ORDER BY p.kind,p.source""",
        (scope,),
    ).fetchall()
    for i in range(0, len(rows), 16):
        batch = rows[i : i + 16]
        starts, matrix, _ = model.project([body for _, _, body in batch])
        for (kind, source, _), block in zip(
            batch, np.split(matrix, starts[1:]), strict=True
        ):
            db.execute(
                "INSERT INTO corpus.colbert VALUES (%s,%s,%s,%s,%s::vector[])",
                (scope, kind, source, COLBERT, vectors(block)),
            )
    db.commit()
    print(json.dumps({"scope": scope, "indexed": len(rows)}), flush=True)


def read(db, scope, question):
    db.execute("SET TRANSACTION READ ONLY")
    db.execute("SET LOCAL ROLE corpus_reader")
    q = vectors(Encoder().encode([question], True)[0])
    scores = {}
    for kind in ("original", "window"):
        docs = dict(
            db.execute(
                "SELECT source,members FROM corpus.passage WHERE scope=%s AND kind=%s ORDER BY source",
                (scope, kind),
            ).fetchall()
        )
        indexed = db.execute(
            "SELECT count(*) FROM corpus.colbert WHERE scope=%s AND kind=%s AND model=%s",
            (scope, kind, COLBERT),
        ).fetchone()[0]
        if indexed != len(docs):
            raise ValueError("Incomplete semantic population")
        lexical = db.execute(
            "SELECT * FROM corpus.bm25(%s,%s,%s)", (scope, kind, question)
        ).fetchall()
        semantic = db.execute(
            "SELECT * FROM corpus.maxsim(%s,%s,%s,%s::vector[])",
            (scope, kind, COLBERT, q),
        ).fetchall()
        if len(semantic) != min(12, len(docs)):
            raise ValueError("Incomplete semantic search")
        hits = fuse([k for k, _ in lexical], [k for k, _ in semantic])
        best = {}
        for rank, source in enumerate(hits, 1):
            for member in docs[source]:
                best.setdefault(member, 1 / (10 + rank))
        for member, value in best.items():
            scores[member] = scores.get(member, 0) + value
    chosen = sorted(scores, key=lambda k: (-scores[k], k))[:24]
    originals = dict(
        db.execute(
            """SELECT p.source,p.body FROM corpus.passage p
               JOIN corpus.original o USING(scope,source)
               JOIN corpus.history h USING(scope)
               WHERE p.scope=%s AND p.kind='original' AND o.retained<=h.cutoff
                 AND o.conversation IN (
                    SELECT conversation FROM corpus.original
                    WHERE scope=p.scope AND source=ANY(%s))
               ORDER BY o.retained,o.conversation,o.ordinal""",
            (scope, chosen),
        ).fetchall()
    )
    if not chosen or not set(chosen) <= originals.keys():
        raise ValueError("Missing original evidence")
    judge = Judge()
    values = {key: judge.score(question, [body])[0] for key, body in originals.items()}
    ranked, kept = ranked_context(originals, values)
    print(
        json.dumps(
            {
                "scope": scope,
                "matches": len(chosen),
                "reranked": len(ranked),
                "selected": kept,
                "read_only": True,
            }
        )
    )


if __name__ == "__main__":
    verify()
    with connect() as connection:
        if sys.argv[1] == "index":
            projector = Projector()
            for number in sys.argv[2:]:
                build(connection, int(number), projector)
        elif sys.argv[1] == "read":
            read(connection, int(sys.argv[2]), json.load(sys.stdin))
        else:
            raise ValueError("Unsupported operation")

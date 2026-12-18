"""Search receives only a question, its branch-local index and independent model scores."""

from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

import psycopg
from pgvector.psycopg import register_vector
from psycopg.types.json import Jsonb

from .materialize import key

ROOT = Path(__file__).parent
DEPTH = 12
BUDGET = 6
MAX_ROUNDS = 2


def fuse(first: list[int], semantic: list[int]) -> list[int]:
    weights: dict[int, float] = {}
    for ranking in (first, semantic):
        for pos, doc in enumerate(ranking[:DEPTH], 1):
            weights[doc] = weights.get(doc, 0.0) + 1 / (12 + pos)
    return sorted(weights, key=lambda doc: (-weights[doc], doc))[:DEPTH]


def weakness(ranked: list[tuple[int, float]]) -> str | None:
    if len(ranked) < BUDGET:
        return "few candidates"
    if ranked[0][1] < 0.65:
        return "weak best match"
    if sum(score >= 0.5 for _, score in ranked[:BUDGET]) < 2:
        return "few strong matches"
    return None


class Feedback(TypedDict):
    reason: str | None
    seeds: list[int]
    terms: list[str]
    cutoff: float
    accepted: list[tuple]


@dataclass
class Index:
    db: psycopg.Connection

    def build(self, messages, vectors, questions, scores):
        self.db.execute("SET LOCAL lock_timeout = '10s'")
        self.db.execute("CREATE EXTENSION IF NOT EXISTS vector")
        self.db.execute("CREATE SCHEMA IF NOT EXISTS ai")
        register_vector(self.db)
        self.db.execute((ROOT / "index.sql").read_bytes())
        with self.db.cursor() as cur:
            cur.executemany(
                "INSERT INTO message(id,body,record) VALUES (%s,%s,%s)",
                [(m["id"], m["text"], Jsonb(m)) for m in messages],
            )
            cur.executemany(
                "INSERT INTO pointer VALUES (%s,%s) ON CONFLICT DO NOTHING",
                [(m["id"], m[rel]) for m in messages for rel in ("reply_to", "forwarded_from") if rel in m],
            )
            with cur.copy("COPY token (id,position,embedding) FROM STDIN") as copy:
                for m in messages:
                    for pos, vec in enumerate(vectors[m["text"]]):
                        copy.write_row((m["id"], pos, vec))
            cur.executemany(
                "INSERT INTO inference VALUES (%s,%s,%s)",
                [(q, m["id"], scores[key(q, m["text"])]) for q in questions for m in messages],
            )
        self.db.execute((ROOT / "postings.sql").read_bytes())
        # Exercise both index paths even on a 26-row fixture. No production planner settings change.
        self.db.execute("SET LOCAL jit = off")
        self.db.execute("SET LOCAL hnsw.ef_search = 100")
        self.db.execute("SET LOCAL enable_seqscan = off")
        if [x[0] for x in self.db.execute("SELECT record FROM message ORDER BY id")] != messages:
            raise ValueError("Raw transcript did not survive the database round trip")
        stats = self.db.execute(
            """SELECT (SELECT count(*) FROM token), (SELECT count(*) FROM pointer),
                      current_setting('server_version'), extversion FROM pg_extension WHERE extname='vector'"""
        ).fetchone()
        if stats is None:
            raise ValueError("Missing pgvector index metadata")
        return dict(messages=len(messages), tokens=stats[0], links=stats[1], version=stats[2], vector=stats[3])

    def nearest(self, vectors):
        self.db.execute("TRUNCATE query_token")
        with self.db.cursor() as cursor:
            cursor.executemany("INSERT INTO query_token VALUES (%s,%s)", list(enumerate(vectors)))
        return self.db.execute("SELECT * FROM pg_temp.late_interaction() LIMIT %s", (DEPTH,)).fetchall()

    def rank(self, question, ids):
        return self.db.execute(
            """SELECT id, ai.score(%s,id) AS relevance FROM message
               WHERE id=ANY(%s) ORDER BY relevance DESC,id""",
            (question, ids),
        ).fetchall()

    def retry(self, question, ranked, seen, frontier):
        # Reformulate from the newly retrieved records. Prefer rare shared terms absent
        # from the question. Fall back to a semantic scan when the topic has no bridge.
        terms = [
            t
            for (t,) in self.db.execute(
                """SELECT DISTINCT ON (a.df,a.lexeme) a.lexeme FROM postings a, stats
               WHERE a.id=ANY(%s) AND a.df BETWEEN 2 AND greatest(2,n/3)
                 AND NOT (a.lexeme=ANY(tsvector_to_array(to_tsvector('english',%s))))
               ORDER BY a.df, a.lexeme LIMIT 8""",
                (frontier, question),
            )
        ]
        links = self.db.execute("SELECT * FROM pg_temp.bridges(%s)", (frontier,)).fetchall()
        linked = [i for i, *_ in links if i not in seen]
        base = ranked[0][1] if ranked else 0.0
        threshold = min(0.5, max(0.02, base * 0.2))
        # A new SQL query can discover rows outside both first-stage pools.
        extra = self.db.execute(
            """WITH feedback AS (SELECT * FROM pg_temp.bm25(%s))
               SELECT id, ai.score(%s,id) AS relevance, coalesce(f.score,0), id=ANY(%s) AS linked
               FROM message LEFT JOIN feedback f ON doc=id
               WHERE id <> ALL(%s) AND ai."if"(%s,id,%s)
               ORDER BY (f.score IS NOT NULL OR id=ANY(%s)) DESC, relevance DESC, id LIMIT 4""",
            (" ".join(terms), question, linked, sorted(seen), question, threshold, linked),
        ).fetchall()
        return Feedback(reason=weakness(ranked), seeds=frontier, terms=terms, cutoff=threshold, accepted=extra)

    def search(self, question, query_vectors):
        lexical = self.db.execute("SELECT * FROM pg_temp.bm25(%s) LIMIT %s", (question, DEPTH)).fetchall()
        semantic = self.nearest(query_vectors)
        return self.rank_channels(question, lexical, semantic)

    def rank_channels(self, question, lexical, semantic):
        """Apply the same fusion, expansion and retries to paired candidate channels."""
        first, second = [i for i, _ in lexical], [i for i, _ in semantic]
        hybrid = fuse(first, second)
        reranked = self.rank(question, hybrid)
        seeds = [i for i, _ in reranked[:4]]
        bridges = self.db.execute("SELECT * FROM pg_temp.bridges(%s)", (seeds,)).fetchall()
        expansion = [r for r in bridges if r[0] not in hybrid][:BUDGET]
        seen = set(hybrid) | {r[0] for r in expansion}
        expanded = self.rank(question, sorted(seen))
        ranked = expanded
        rounds = []
        frontier = [i for i, _ in ranked[:3]]
        while weakness(ranked) and len(rounds) < MAX_ROUNDS:
            step = self.retry(question, ranked, seen, frontier)
            rounds.append(step)
            frontier = [r[0] for r in step["accepted"]]
            if not frontier:
                break
            seen.update(frontier)
            ranked = self.rank(question, sorted(seen))
        # Independent full-scan control, only after the final selection.
        exhaustive = self.db.execute(
            "SELECT id,ai.score(%s,id) AS relevance FROM message ORDER BY relevance DESC,id", (question,)
        ).fetchall()
        rankings = dict(
            bm25=first,
            colbert=second,
            hybrid=hybrid,
            reranked=[i for i, _ in reranked],
            expanded=[i for i, _ in expanded[:DEPTH]],
            iterative=[i for i, _ in ranked[:DEPTH]],
            exhaustive=[i for i, _ in exhaustive[:DEPTH]],
        )
        trace = dict(
            lexical=lexical,
            semantic=semantic,
            seeds=seeds,
            expansion=expansion,
            rounds=rounds,
            admitted=sorted(seen),
            unresolved=weakness(ranked),
            all_scores=exhaustive,
        )
        return dict(rankings=rankings, trace=trace)

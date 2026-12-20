"""Offline Docker worker for full-history search. One Postgres transaction per question."""

import hashlib
import json
import sys
from contextlib import redirect_stdout

import numpy as np
import torch
from pg_search.checkpoints import COLBERT, QWEN, verify
from pg_search.pipeline import DEPTH, Index, fuse
from worker import Scoring, connect


class HistoryScoring(Scoring):
    """Keep the two checkpoints resident. Compare every original with exact MaxSim."""

    def build(self, rows):
        self.index.db.rollback()
        self.documents = {v: (i, body) for i, (v, body) in enumerate(rows, 1)}
        if len(self.documents) != len(rows):
            raise ValueError("Duplicate original")
        messages = [{"id": i, "text": body} for i, body in self.documents.values()]
        # Postgres owns original texts, postings and BM25. No token ANN on long histories.
        self.index.build(messages, {t: [] for _, t in rows}, [], {})
        self.starts, self.embeddings, self.chunks = self.project([text for _, text in rows])
        self.scores = {}

    @torch.inference_mode()
    def project(self, texts):
        encoder = self.encoder
        tokenizer = encoder.tok
        limit = encoder.bert.config.max_position_embeddings - 3
        units = tokenizer(texts, add_special_tokens=False, verbose=False)["input_ids"]
        cls, marker, end = tokenizer.cls_token_id, tokenizer.convert_tokens_to_ids("[unused1]"), tokenizer.sep_token_id
        blocks = [(i, [cls, marker, *ids[j:j+limit], end]) for i, ids in enumerate(units)
                  for j in range(0, max(1, len(ids)), limit)]
        blocks.sort(key=lambda x: len(x[1]))
        vectors = [[] for _ in units]
        punctuation = torch.tensor(sorted(encoder.punctuation))
        for j in range(0, len(blocks), 16):
            batch = blocks[j:j+16]
            width = len(batch[-1][1])
            ids = torch.tensor([row + [tokenizer.pad_token_id] * (width - len(row)) for _, row in batch])
            attention = ids.ne(tokenizer.pad_token_id)
            hidden = encoder.bert(input_ids=ids, attention_mask=attention.long()).last_hidden_state
            values = torch.nn.functional.normalize(hidden @ encoder.projection.T, dim=-1)
            keep = attention & ~torch.isin(ids, punctuation)
            for (i, _), value, mask in zip(batch, values, keep, strict=True):
                vectors[i].append(value[mask].numpy())
        starts = np.cumsum([0, *(sum(map(len, parts)) for parts in vectors)])
        matrix = np.concatenate([part for parts in vectors for part in parts])
        if not np.isfinite(matrix).all() or any(np.diff(starts) <= 0):
            raise ValueError("Invalid projection")
        return starts[:-1], matrix, len(blocks)

    def search(self, query):
        lexical = self.index.db.execute("SELECT * FROM pg_temp.bm25(%s) LIMIT %s", (query, DEPTH)).fetchall()
        q = self.encoder.encode([query], True)[0]
        scores = np.maximum.reduceat(self.embeddings @ q.T, self.starts, axis=0).sum(axis=1, dtype=np.float64)
        if not np.isfinite(scores).all():
            raise ValueError("Invalid MaxSim")
        ordered = fuse([i for i, _ in lexical], (np.argsort(-scores, kind="stable") + 1).tolist())
        return {i: 1.0 / rank for rank, i in enumerate(ordered, 1)}

    def handle(self, operation, query, rows):
        if operation == "build":
            self.build(rows)
            return {"count": len(rows), "chunks": self.chunks}
        keys = {self.documents[v][0]: v for v, t in rows if self.documents[v][1] == t}
        if len(rows) != len(keys):
            raise ValueError("Original mismatch")
        if operation == "score" and len(keys) == len(self.documents):
            scores = self.search(query)
        elif operation == "rerank":
            pending = sorted(((v, t) for v, t in rows if (query, v) not in self.scores), key=lambda r: len(r[1]))
            for j in range(0, len(pending), 4):
                batch = pending[j:j+4]
                if len(batch[-1][1].encode()) > 6000:
                    for v, t in batch:
                        self.scores[query, v] = self.judge.score(query, [t])[0]
                else:
                    for (v, _), score in zip(batch, self.judge.score(query, [t for _, t in batch]), strict=True):
                        self.scores[query, v] = score
            scores = {i: self.scores[query, v] for i, v in keys.items()}
        else:
            raise ValueError("Unrecognized operation")
        return {keys[i]: s for i, s in scores.items()}


if __name__ == "__main__":
    with connect() as db:
        with redirect_stdout(sys.stderr):
            verify()
            scoring = HistoryScoring(Index(db))
        print("ready", COLBERT, QWEN, flush=True)
        for line in sys.stdin.buffer:
            with redirect_stdout(sys.stderr):
                output = scoring.handle(**json.loads(line))
            fingerprint = hashlib.sha256(line.rstrip(b"\n")).hexdigest()
            print(json.dumps([fingerprint, output], allow_nan=False), flush=True)
        db.rollback()

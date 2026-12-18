"""Batch the pointwise SQL inference operator. Never compare across histories."""

import hashlib
import json
import math
import time
from pathlib import Path


def key(question: str, document: str) -> str:
    return hashlib.sha256(json.dumps([question, document]).encode()).hexdigest()


def selected_histories(data):
    # The prior pilot also returns intermediate prefixes that have no open questions.
    return {b: data["histories"][b] for b in dict.fromkeys(b for b, _ in data["queries"])}


def pairs(data):
    return {key(q, row["text"]): (q, row["text"]) for branch, q in data["queries"] for row in data["histories"][branch]}


def signature(data):
    base = Path(__file__).parent
    return hashlib.sha256(
        json.dumps(data, sort_keys=True).encode()
        + b"".join((base / f).read_bytes() for f in ("models.py", "checkpoints.py", "Dockerfile"))
    ).hexdigest()


def read_scores(data, path, *, complete=True):
    saved = json.loads(path.read_bytes())
    expected = set(pairs(data))
    rows = saved["scores"]
    if (
        saved["signature"] != signature(data)
        or set(rows) - expected
        or (complete and set(rows) != expected)
        or any(type(x) is not float or not 0 <= x <= 1 for x in rows.values())
        or sum(b["count"] for b in saved["batches"]) != len(rows)
        or not all(math.isfinite(b["seconds"]) and b["seconds"] >= 0 for b in saved["batches"])
    ):
        raise ValueError("Incomplete or mismatched pointwise scores")
    return saved


def run(data, path: Path):
    items = pairs(data)
    saved = (
        read_scores(data, path, complete=False)
        if path.exists()
        else {"signature": signature(data), "scores": {}, "batches": []}
    )
    scores = saved["scores"]
    print("Scored", len(scores), "of", len(items))
    if len(items) == len(scores):
        return
    from .models import Judge

    model = Judge()
    for q in dict.fromkeys(query for query, _ in items.values()):
        todo = sorted(
            (k for k, (query, _) in items.items() if query == q and k not in scores), key=lambda k: len(items[k][1])
        )
        for pos in range(0, len(todo), 8):
            keys = todo[pos : pos + 8]
            start = time.monotonic()
            results = model.score(q, [items[k][1] for k in keys])
            saved["batches"].append({"count": len(keys), "seconds": time.monotonic() - start})
            scores.update(zip(keys, results, strict=True))
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(saved, allow_nan=False))
            tmp.replace(path)
        print("Scored", len(scores), "of", len(items), flush=True)
    read_scores(data, path)


if __name__ == "__main__":
    run(json.loads(Path("/input/raw.json").read_bytes()), Path("/cache/qwen.json"))

"""Evaluate complete, coherent proofs only after the predictions are sealed."""

import hashlib
import json
from pathlib import Path
from statistics import mean


def _read(path: Path, digest: str):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Changed replay artifact {path.name}")
    return json.loads(raw)


def measure(sets, ids):
    # Credit one coherent proof path, never an incompatible mix of alternatives.
    proof = max(sets, key=lambda s: len(set(s).intersection(ids)) / len(s))
    found = len(set(proof).intersection(ids))
    return dict(
        complete=found == len(proof),
        recall=found / len(proof),
        precision=found / len(ids) if ids else 0.0,
        missing=sorted(set(proof) - set(ids)),
    )


def grade(path: Path, seal: str):
    predictions = _read(path, seal)
    here = Path(__file__).parent
    references = _read(here / "references.json", "5e35d36dee78819b1296b057b17d35431364bed17ec5e909a50d38ff5666309e")
    previous = _read(here / "historical.json", "804710fdbeb24798b5468ba2d8f0b34e0fca4a79252063c8577f1b58f981b9b9")
    scores = {}
    for actual, old in zip(predictions["rows"], previous, strict=True):
        name, branch, question, arms = actual
        if actual[:3] != old[:3] or set(arms) != {"raw", "ranked", "indexed"}:
            raise ValueError("Incomplete or reordered comparison")
        code = name if name in references else f"{name}/{branch}"
        if code in scores:
            raise ValueError("Duplicate question")
        proof = references[code][0]
        cells = {}
        for variant, packet in (old[3] | arms).items():
            selected, pool = packet["selected"], packet["ranked"]
            if not (len(set(selected)) == len(selected) <= 6 and set(selected) <= set(pool) <= set(range(1, 27))):
                raise ValueError("Invalid evidence population")
            cells[variant] = dict(
                **packet, at6=measure(proof, selected), rank12=measure(proof, pool[:12]),
                candidates=measure(proof, pool),
            )
        scores[code] = dict(question=question, branch=branch, proofs=proof, arms=cells)
    if len(scores) != 30 or set(scores) != set(references):
        raise ValueError("Missing questions")
    summary = {}
    for name in next(iter(scores.values()))["arms"]:
        results = {k: row["arms"][name] for k, row in scores.items()}
        summary[name] = dict(
            complete=sum(r["at6"]["complete"] for r in results.values()),
            top12=sum(r["rank12"]["complete"] for r in results.values()),
            pool=sum(r["candidates"]["complete"] for r in results.values()),
            precision=mean(r["at6"]["precision"] for r in results.values()),
            recall=mean(r["at6"]["recall"] for r in results.values()),
            missed=[k for k, r in results.items() if not r["at6"]["complete"]],
        )
    return dict(
        seal=seal, implementation=predictions["implementation"], inputs=predictions["inputs"],
        postgres=predictions["postgres"], summary=summary, questions=scores,
    )

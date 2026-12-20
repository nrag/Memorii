"""Shared original-only reranking contract for direct and PostgreSQL reads."""

import math


def ranked_context(bodies: dict[str, str], scores: dict[str, float]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Rank the complete population before applying reader limits in score order."""
    if scores.keys() != bodies.keys() or any(
        type(value) not in (int, float) or not math.isfinite(value) for value in scores.values()
    ):
        raise ValueError("Incomplete conversation reranking")
    ranked = tuple(sorted(bodies, key=lambda key: (-scores[key], key)))
    selected: set[str] = set()
    remaining = 24000
    for key in ranked:
        if len(selected) == 32:
            break
        size = len(bodies[key].encode())
        if size <= remaining:
            selected.add(key)
            remaining -= size
    return ranked, tuple(key for key in bodies if key in selected)

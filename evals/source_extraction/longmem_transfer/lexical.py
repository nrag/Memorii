"""Independent ordinary keyword-search diagnostic. Never reused as the reranked packet."""
import argparse
from pathlib import Path
from time import monotonic

from evidence_holdout import history

from memorii.core.retrieval.message_search import search_synthetic
from memorii.core.retrieval.planner import split_question

from .retrieve import LIMITS, capture, dataset, eligible, sealed, stamp


def compare(data: Path, output: Path):
    start = monotonic()
    predictions = []
    for i, row in enumerate(dataset(data)):
        h = history(row)
        messages = eligible(h)
        parts = split_question(h.question)
        result = search_synthetic(
            h.question, messages, reference_time=stamp(h.clock), limits=LIMITS,
            mode="ranked", focused=True, rewrites=parts[:LIMITS.rewrites] if len(parts)>1 else (),
        ) if messages else None
        predictions.append(dict(
            snapshot=capture(h, messages), eligible=len(messages),
            candidates=list(result.candidates) if result else [],
            selected=[m.source_id for m in result.messages] if result else [],
            flags=list(result.limitations) if result else ["incomplete_support"],
        ))
        if (i+1) % 50 == 0:
            print(i+1, round(monotonic()-start, 2), flush=True)
    sealed(output, dict(mode="lexical", rankings=predictions))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    compare(args.data, args.out)

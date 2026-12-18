"""Replay the two histories using only frozen proposals and original messages."""

from __future__ import annotations

import argparse
import hashlib
import json
from contextlib import nullcontext
from dataclasses import asdict
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from evidence_reading.postgres import backend
from evidence_reading.run import LIMITS, implementation
from pg_search.materialize import key

from memorii.core.retrieval.message_records import (
    Link,
    Mention,
    Message,
    Occurrence,
    Pair,
    Projection,
    ProjectionPolicy,
    prefix,
    publish,
    verified_hints,
)
from memorii.core.retrieval.message_search import SearchResult, search_synthetic
from memorii.core.retrieval.planner import RetrievalPlanner
from memorii.domain.retrieval import RetrievalScope

from .grading import grade

INPUTS = "14583fb0c7b4c1de27b78cb12f4a3ba3eaac38d012e4d6a5b1ce993d089e4c02"


def snapshot(entries):
    rows: list[Message] = []
    links: list[Link] = []
    for i, entry in enumerate(entries, start=1):
        item = entry["row"]
        if item["id"] != i:
            raise ValueError("Changed branch or ordering")
        message = Message(
            f"s{i:04d}", item["text"], datetime.fromisoformat(item["at"]).astimezone(UTC),
            str(item["speaker"]), language="en",
        )
        origin = item.get("forwarded_from")
        if origin:
            if not 1 <= origin < i:
                raise ValueError("Invalid forward")
            links.append(Link(message.source_id, rows[origin - 1].source_id, "forward"))
        rows.append(message)
    return tuple(rows), tuple(links)


def frozen_index(branch: str, entries, rows: tuple[Message, ...]):
    # The historical generator specified exact occurrences, including repeated text.
    # Replay those offsets and apply the normal read-time version and span checks.
    policy = ProjectionPolicy("trial", branch, INPUTS, "archived", INPUTS, "recent+relevant", "joint", 0.95)
    records = []
    for i, (message, entry) in enumerate(zip(rows, entries, strict=True)):
        def versions(ids, end=i):
            if any(not 1 <= ordinal <= end for ordinal in ids):
                raise ValueError("Context outside visible prefix")
            return tuple(rows[ordinal - 1].version for ordinal in ids)

        pairs = tuple(Pair(Occurrence(*span), q, a, versions(refs)) for span, q, a, refs in entry["qa"])
        mentions = tuple(
            Mention(Occurrence(*span), kind, number / 100)
            for span, kind, number in entry["mentions"] if number / 100 >= policy.cutoff
        )
        records.append(Projection(
            message.version, prefix(policy, rows[:i + 1]), versions(entry["context"]), (),
            message.retained_at, pairs, mentions,
        ))
    index = publish(policy, rows, tuple(records))
    _, drops = verified_hints(policy, index, rows, (), rows[-1].retained_at)
    if drops:
        raise ValueError("Historical input no longer validates")
    return policy, index


def packet(result: SearchResult):
    if "optional_channel_unavailable" in result.limitations:
        raise ValueError("Cannot compare a degraded search")
    return {
        "selected": [int(m.source_id[1:]) for m in result.messages],
        "ranked": [int(source[1:]) for source in result.candidates],
        "channels": result.channels, "limitations": result.limitations, "exchanges": result.exchanges,
        "rounds": [asdict(r) for r in result.rounds],
    }


def collect(use_postgres: bool):
    content = Path(__file__).with_name("inputs.json").read_bytes()
    if hashlib.sha256(content).hexdigest() != INPUTS:
        raise ValueError("Changed replay inputs")
    data = json.loads(content)
    planner = RetrievalPlanner()
    predictions = {}
    for branch, end in (("desk", 25), ("card", 26)):
        entries = data["records"][:25] + [data["records"][end]]
        rows, links = snapshot(entries)
        policy, index = frozen_index(branch, entries, rows)
        with backend() if use_postgres else nullcontext() as session:
            semantic = lru_cache(maxsize=128)(session.score) if session else None
            for position, (case, history, question) in enumerate(data["questions"]):
                if history != branch:
                    continue
                plan = planner.message_plan(question, RetrievalScope(task_id=policy.scope), LIMITS)
                arms = {}
                for name in ("raw", "ranked", "indexed"):
                    result = search_synthetic(
                        plan.question, rows, reference_time=rows[-1].retained_at, limits=plan.limits, links=links,
                        mode="ranked" if name == "ranked" else "isolate",
                        rewrites=plan.parts[:plan.limits.rewrites] if len(plan.parts) > 1 else (),
                        policy=None if name == "raw" else policy, index=None if name == "raw" else index,
                        scorer=semantic, rerank=pointwise(data["cache"]) if session else None,
                    )
                    arms[name] = packet(result)
                predictions[position] = [case, history, question, arms]
    return {
        "inputs": INPUTS, "implementation": implementation(), "postgres": use_postgres,
        "rows": [predictions[i] for i in range(len(data["questions"]))],
    }


def pointwise(scores: dict[str, float]):
    def lookup(query: str, rows: tuple[Message, ...]) -> dict[str, float]:
        return {m.source_id: scores[key(query, m.text)] for m in rows}
    return lookup


def run(out: Path, use_postgres: bool) -> None:
    out.mkdir(parents=True, exist_ok=False)
    predictions = out / "retrieved.json"
    frozen = json.dumps(collect(use_postgres), ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    predictions.write_bytes(frozen)
    report = grade(predictions, hashlib.sha256(frozen).hexdigest())
    (out / "comparison.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    for arm, metrics in report["summary"].items():
        print(arm, metrics["complete"], "/30", "recall", round(metrics["recall"], 4), "missed", metrics["missed"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--postgres", action="store_true")
    args = parser.parse_args()
    run(args.out, args.postgres)

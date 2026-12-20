"""Inventory external evaluation data without loading the reader, tuning or dispatching."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

# These are hashes of public downloads, never model inputs or scoring keys.
FULL = "longmemeval-s-98d7416c.json"
ORACLE = "longmemeval-oracle-98d7416c.json"
SPANISH = "sqac-test-f9928e88.json"
WORKPLACE = "enterprise-questions-69916e31.parquet"
HASHES = {
    FULL: "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442",
    ORACLE: "821a2034d219ab45846873dd14c14f12cfe7776e73527a483f9dac095d38620c",
    SPANISH: "af84d20d4afeba9a6936c3c7d8b5f577a15af5461c8f0e29f94286bb2205b18d",
    WORKPLACE: "e25066f4eff3843dd0f3df0d1348113471e072e75007ffe390a0aa83f2a80af2",
}


@dataclass(frozen=True)
class Session:
    position: int
    recorded: str
    turns: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class History:
    question: str
    clock: str
    sessions: tuple[Session, ...]


def history(row: dict, *, references_only: bool = False) -> History:
    """Derive both views from S. Never pass through labels, original IDs or question category."""
    keys = row["haystack_session_ids"]
    wanted = set(row["answer_session_ids"]) if references_only else set()
    if references_only and (not wanted or any(keys.count(key) != 1 for key in wanted)):
        raise ValueError("Missing or ambiguous reference session")
    sessions = tuple(
        Session(i, recorded, tuple((turn["role"], turn["content"]) for turn in turns))
        for i, (key, recorded, turns) in enumerate(
            zip(keys, row["haystack_dates"], row["haystack_sessions"], strict=True)
        )
        if not references_only or key in wanted
    )
    return History(row["question"], row["question_date"], sessions)


def inventory(root: Path) -> dict:
    # DuckDB is only needed for reading the local Parquet question index.
    import duckdb

    for name, checksum in HASHES.items():
        with (root / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != checksum:
                raise ValueError(f"File does not match pinned release: {name}")
    full = json.loads((root / FULL).read_bytes())
    oracle = {r["question_id"]: r for r in json.loads((root / ORACLE).read_bytes())}
    if len(full) != len(oracle) or {r["question_id"] for r in full} != oracle.keys():
        raise ValueError("Question populations differ")
    counts = Counter()
    groups = Counter()
    for row in full:
        reference = oracle[row["question_id"]]
        if any(row[k] != reference[k] for k in ("question", "question_type", "answer")) or (
            set(row["answer_session_ids"]) != set(reference["answer_session_ids"])
        ):
            raise ValueError("Reference and full-history question mismatch")
        packet = history(row)
        control = history(row, references_only=True)
        if packet.clock != control.clock or any(packet.sessions[s.position] != s for s in control.sessions):
            raise ValueError("History selection changed message or clock")
        counts["external_clock_differs"] += packet.clock != reference["question_date"]
        counts["external_calendar_day_differs"] += packet.clock[:10] != reference["question_date"][:10]
        counts["over_256_turns"] += sum(len(s.turns) for s in packet.sessions) > 256
        counts["control_over_12_turns"] += sum(len(s.turns) for s in control.sessions) > 12
        counts["duplicate_session_ids"] += len(set(row["haystack_session_ids"])) != len(packet.sessions)
        groups[row["question_type"]] += 1
        marked = {
            key for key, turns in zip(row["haystack_session_ids"], row["haystack_sessions"], strict=True)
            if any(turn.get("has_answer") for turn in turns)
        }
        if row["question_id"].endswith("_abs"):
            counts["abstention"] += 1
        elif marked == set(row["answer_session_ids"]):
            counts["aligned_answerable"] += 1
        else:
            counts["differing_turn_and_session_labels"] += 1
    articles = json.loads((root / SPANISH).read_bytes())["data"]
    spans = [q["id"] for a in articles for p in a["paragraphs"] for q in p["qas"]]
    if len(set(spans)) != len(spans):
        raise ValueError("Duplicate Spanish question IDs")
    with duckdb.connect(":memory:") as db:
        work = db.execute("""
            SELECT count(*), count(DISTINCT question_id), countif(len(expected_doc_ids)>0),
                   countif(len(expected_doc_ids)>1)
            FROM read_parquet(?)
        """, [str(root / WORKPLACE)]).fetchone()
    if work is None or work[0] != work[1]:
        raise ValueError("Missing or duplicate workplace questions")
    return {
        "file_sha256": HASHES, "scored": False,
        "longmemeval_s": {"questions": len(full), "categories": dict(groups), **counts},
        "sqac_test": {"articles": len(articles), "questions": len(spans)},
        "enterprise_questions": {"questions": work[0], "document_labels": work[2], "multiple_documents": work[3]},
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    print(json.dumps(inventory(cli.parse_args().root), indent=2, sort_keys=True))

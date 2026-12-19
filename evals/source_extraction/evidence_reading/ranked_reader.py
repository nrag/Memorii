"""Direct comparison using a frozen focused candidate order and twelve whole originals."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from evidence_labeling import Case, load_cases, load_reviews
from grounded_reader import Reader
from memorii.core.retrieval.evidence_selection import Hit, select
from memorii.core.retrieval.message_records import digest
from memorii.core.retrieval.message_search import (
    FollowUp,
    IdentifierGap,
    Round,
    SearchResult,
    identifier_gaps,
)
from memorii.core.retrieval.planner import split_question

from .attempts import Journal, Luna
from .comparison import DirectComparison, Experiment, Prediction, Snapshot
from .grading import freeze, score
from .retrieval_trials import _unavailable
from .run import BUDGET, LIMITS, implementation, serialized, write

TRIAL = Experiment(replace(LIMITS, messages=12), 0.95, Luna.model, "development", True)


@dataclass(frozen=True)
class RankedPacket:
    case: Case
    snap: Snapshot
    original: SearchResult
    search: SearchResult
    gaps: tuple[IdentifierGap, ...]
    seal: str


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(case: Case, saved: dict, binding: list) -> RankedPacket:
    """Recover whole originals from the authorized prefix, never from saved reader prose."""
    snap = DirectComparison(TRIAL).preflight(case)
    limits = TRIAL.limits
    sources = {m.source_id: m for m in snap.messages}
    pool = tuple(saved["candidates"])
    if len(pool) != limits.candidates or len(set(pool)) != len(pool) or not sources.keys() >= set(pool):
        raise ValueError("Invalid candidate population")
    if saved["id"] != case.id or saved["arm"] != "focused_qwen_12" or saved["exchanges"]:
        raise ValueError("Expected an unchanged focused ranking")
    hits = tuple(Hit(**{**h, "ranges": tuple(tuple(pair) for pair in h["ranges"])}) for h in saved["reasons"])
    rounds = tuple(
        Round(FollowUp(**r["attempt"]), tuple(r["admitted"]), r["stop"], tuple(r["displaced"]))
        for r in saved["rounds"]
    )
    rank = {key: 1 / i for i, key in enumerate(pool, 1)}
    picked = select(rank, hits, sources, snap.links, 1 + max(h.need for h in hits), limits, "ranked", reranked=True)
    ids = set(picked.selected)
    if picked.incomplete or ids != set(pool[:limits.messages]) or any(
        ids.intersection(r.admitted) and r.attempt.source_id not in ids for r in rounds
    ):
        raise ValueError("Unbound or incomplete ranked selection")
    messages = tuple(sources[key] for key in picked.selected)
    links = tuple(e for e in snap.links if e.from_id in ids and e.to_id in ids)
    flags = tuple(saved["limitations"])
    if set(flags) - {"context_limited", "incomplete_support", "follow_up_exhausted"}:
        raise ValueError("Degraded source ranking")
    if binding != [case.id, snap.capture, case.question, [m.version for m in messages], list(flags)]:
        raise ValueError("Changed source capture or question")
    original = SearchResult(messages, links, flags, pool, hits, rounds, (), tuple(saved["channels"]), saved["discarded"])
    public = serialized(case, Prediction(saved["arm"], original, None, 0, 0))["packet"]
    if json.loads(json.dumps(public)) != saved["packet"]:
        raise ValueError("Changed message text or packet metadata")

    # The earlier search used a different final selector. Re-evaluate every bridge
    # on this exact packet. Keep exhausted searches with no attributable gap global.
    gaps = tuple(identifier_gaps(case.question, tuple(sources[k] for k in pool), picked.selected, snap.links))
    current = ["context_limited"]
    exhausted = "follow_up_exhausted" in flags
    if gaps or exhausted:
        current.append("incomplete_support")
    if exhausted:
        current.append("follow_up_exhausted")
        if not any(not g.in_pool for g in gaps):
            gaps = ()
    return RankedPacket(case, snap, original, replace(original, limitations=tuple(current)), gaps, saved["seal"])


def _offline(packet: RankedPacket, journal: Journal) -> Prediction:
    # Only the local gate changes. Render the original registrations and require
    # every saved request, upstream digest and the original full prediction seal.
    case, snap, result = packet.case, packet.snap, packet.original
    direct = DirectComparison(TRIAL, journal)
    old = direct.read(case, snap, "focused_qwen_12", "routed", result, 0)
    if old.sealed() != packet.seal or old.reading is None or not old.reading.complete:
        raise ValueError("Original reader did not reproduce")
    scope = direct.reader_scope(case, snap, result)
    reading = Reader(journal.reader(scope)).read(
        question=case.question, reference_time=case.clock, language=case.language, messages=result.messages,
        links=result.links, parts=split_question(case.question), mode="routed",
        limitations=packet.search.limitations, identifier_gaps=packet.gaps,
    )
    if not reading.complete or [c for c in reading.checks if c.stage != "support"] != [
        c for c in old.reading.checks if c.stage != "support"
    ]:
        raise ValueError("Changed upstream judgments in local replay")
    return Prediction("claim_support", packet.search, reading, 0, 0)


def compare(source: Path, labels: Path, out: Path, *, run: str, predictions: str, live: bool) -> dict:
    previous = json.loads((source / "manifest.json").read_bytes())
    if digest(previous) != run or _sha(source / "predictions.json") != predictions:
        raise ValueError("Unexpected source manifest or predictions")
    if previous["trial"] != asdict(TRIAL) or previous["mode"] != "routed" or previous["budget"] != asdict(BUDGET):
        raise ValueError("Changed model, policy or budget")
    workbook = _sha(labels)
    rows = json.loads((source / "predictions.json").read_bytes())
    packets = [
        prepare(c, saved, binding)
        for c, saved, binding in zip(load_cases(labels), rows, previous["cases"], strict=True)
    ]
    if not packets or len({p.case.id for p in packets}) != len(packets):
        raise ValueError("Missing or duplicate cases")
    manifest = {
        "source": run, "predictions": predictions, "workbook": workbook, "implementation": implementation(),
        "trial": asdict(TRIAL), "budget": asdict(BUDGET), "live": live,
        "support": [
            {"id": p.case.id, "limitations": p.search.limitations, "gaps": [asdict(g) for g in p.gaps]}
            for p in packets
        ],
    }
    identity = digest(manifest)
    out.mkdir(parents=True, mode=0o700, exist_ok=True)
    if (out / "manifest.json").exists():
        if digest(json.loads((out / "manifest.json").read_bytes())) != identity:
            raise ValueError("Incompatible output directory")
    elif any(out.iterdir()):
        raise ValueError("Expected a new run directory")
    else:
        write(out / "manifest.json", manifest)
    frozen = []
    with TemporaryDirectory() as tmp:
        if live:
            from .__main__ import _keychain_secret

            transport = Luna(_keychain_secret())
            attempts = out / "attempts.sqlite"
        else:
            attempts = Path(tmp) / "saved.sqlite"
            shutil.copy(source / "attempts.sqlite", attempts)
            transport = _unavailable
        with Journal(attempts, run=identity if live else run, model=TRIAL.model, budget=BUDGET, send=transport) as journal:
            if journal.stopped:
                raise ValueError("Unresolved journal")
            direct = DirectComparison(TRIAL, journal)
            for index, p in enumerate(packets, 1):
                item = direct.read(
                    p.case, p.snap, "evidence_aware", "routed", p.search, 0,
                    identifier_gaps=p.gaps, evidence_aware=True,
                ) if live else _offline(p, journal)
                frozen.append(freeze(p.case.id, (item,)))
                write(out / f"answer-{index:02d}.json", serialized(p.case, item))
                usage = journal.totals()
                if item.reading is None:
                    raise ValueError("Missing reading")
                print(index, p.case.id, item.reading.failure or "complete", usage["attempts"], flush=True)
                if journal.stopped:
                    raise ValueError("Journal stopped: " + journal.stopped)
    if implementation() != manifest["implementation"] or _sha(labels) != workbook:
        raise ValueError("Changed inputs")
    items = [serialized(p.case, f.predictions[0]) for p, f in zip(packets, frozen, strict=True)]
    write(out / "predictions.json", items)
    results = [
        dict(row, metrics=score(review, f, {})[row["arm"]])
        for row, f, review in zip(items, frozen, load_reviews(labels), strict=True)
    ]
    report = {
        "run": identity, "live": live, "model": TRIAL.model, "questions": len(items), "results": results,
        "usage": usage if live else None, "offline_receipt_reads": 0 if live else usage["reused"],
    }
    write(out / "comparison.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "labels", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--run", required=True, help="Frozen baseline run digest")
    parser.add_argument("--predictions", required=True, help="SHA-256 of the ungraded baseline predictions")
    parser.add_argument("--live", action="store_true", help="Use the private macOS evaluation item for fresh calls")
    args = parser.parse_args()
    report = compare(**vars(args))
    print(args.out / "comparison.json", report["usage"] or "offline")
    if any(not row["metrics"]["complete"] for row in report["results"]):
        raise SystemExit("Incomplete readings in report")


if __name__ == "__main__":
    main()

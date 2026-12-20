"""Paired direct readers. Freeze the ordinary cut before selecting evidence sessions."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path
from time import monotonic

from evidence_holdout import history
from evidence_reading.attempts import Journal, Luna, Receipt
from evidence_reading.run import BUDGET, write
from grounded_reader.models import Reading, TimelineReading
from grounded_reader.reader import Reader

from memorii.core.retrieval.message_records import digest
from memorii.core.retrieval.message_search import IdentifierGap
from memorii.core.retrieval.planner import split_question

from .assess import assessment, check, contract
from .measure import compare, rankings, reference, session_ids, verify
from .retrieve import FROZEN, ROOT, dataset, eligible, load, sealed, stamp

ARMS = ("baseline", "timeline")
VIEWS = ("retrieved", "reference")


def exercise(call, budget):
    if call.stage == "timeline":
        return Receipt(b'{"events":[]}', 0, 0, 0.0)
    if call.stage == "draft":
        return Receipt(b'{"claims":[]}', 0, 0, 0.0)
    if call.stage == "assess":
        return Receipt(b'{"correct":false,"grounded":false,"abstained":false,"reason":"fixture"}', 0, 0, 0.0)
    raise ValueError("Unexpected controlled request")


def cohort(rows, limit):
    # A reproducible order independent of category, targets, answers and any search results.
    return sorted(range(len(rows)), key=lambda i: digest(["longmem-transfer-v1", rows[i]["question"]]))[:limit]


def inputs(row, ranking, view):
    if view not in VIEWS:
        raise ValueError("Invalid view")
    if view == "retrieved":
        return verify(row, ranking), tuple(ranking["flags"]), tuple(IdentifierGap(**g) for g in ranking["gaps"])
    return eligible(history(row, references_only=True)), (), ()


def pair(journal, scope, public, packet):
    messages, flags, gaps = packet
    readings = {}
    for name in ARMS:
        reader = Reader(journal.reader(scope))
        reading = reader.read(question=public.question, reference_time=stamp(public.clock),
                              messages=messages, language="en", parts=split_question(public.question),
                              mode="routed", limitations=flags, identifier_gaps=gaps, evidence_aware=True,
                              trial="timeline" if name == "timeline" else None)
        readings[name] = reading.model_dump(mode="json")
        if journal.stopped:
            raise RuntimeError("Reader stopped: " + journal.stopped)
    return readings


def thaw(item) -> Reading:
    model = TimelineReading if "history" in item else Reading
    return model.model_validate_json(json.dumps(item))


def collect(rows, ranks, indices, journal, out, view, parent):
    # Never expose any annotation or alternate clock to either reader.
    seals = []
    for n, i in enumerate(indices, 1):
        public = history(rows[i])
        packet = inputs(rows[i], ranks[i], view)
        scope = digest([parent, view, i, public.clock, public.question,
                        [m.version for m in packet[0]], packet[1], [asdict(g) for g in packet[2]]])
        readings = pair(journal, scope, public, packet)
        counts = {"turns": len(packet[0]), "bytes": sum(len(m.text.encode()) for m in packet[0])}
        seals.append(sealed(out / f"{view}-{i:03d}.json", dict(scope=scope, readings=readings, counts=counts)))
        if n % 10 == 0:
            print(view, n, journal.totals(), flush=True)
    return sealed(out / f"{view}.json", dict(parent=parent, seals=seals))


def evaluate(row, packet, reading, journal, scope):
    if not reading.complete:
        return {"failure": reading.failure or "unavailable"}
    request = assessment(row, reading, packet)
    raw = journal.request(scope, request, check)
    if journal.stopped:
        raise RuntimeError("Assessment stopped: " + journal.stopped)
    if raw is None:
        return {"failure": "grader_unavailable"}
    mark = check(raw)
    family, _, sessions, turns = reference(row)
    cited = {p.source for c in reading.judgments for p in c.passages}
    explicit = bool(reading.judgments) and all(c.verdict == "unresolved" for c in reading.judgments)
    abstention = family == "abstention"
    correct = mark.correct and (mark.abstained and explicit if abstention else not mark.abstained and any(
        c.verdict != "unresolved" for c in reading.judgments))
    citations = {} if abstention else dict(sessions=compare(session_ids(cited), sessions), turns=compare(cited, turns))
    covered = bool(citations) and citations["turns"]["complete"] and citations["sessions"]["complete"]
    return dict(grade=mark.model_dump(), correct=correct, citations=citations,
                complete_proof=correct and mark.grounded and covered and not reading.uncovered)


def aggregate(results):
    def summary(items):
        items = list(items)
        data = dict(total=len(items))
        for view in VIEWS:
            data[view] = {}
            for arm in ARMS:
                group = [r[view][arm] for r in items]
                valid = [r for r in group if not r.get("failure")]
                target = [r for r in valid if r["citations"]]
                data[view][arm] = dict(
                    graded=len(valid), incomplete=len(group)-len(valid),
                    correct=sum(r["correct"] for r in valid),
                    answerable=len(target), proof=sum(r["complete_proof"] for r in target),
                    citations={u: {m: sum(r["citations"][u][m] for r in target)
                                   for m in ("complete", "hits", "required", "returned")}
                               for u in ("turns", "sessions")},
                )
            a, b = ARMS
            paired = [r[view] for r in items if all("correct" in r[view][k] for k in ARMS)]
            data[view]["paired"] = dict(n=len(paired), gains=sum(r[b]["correct"] and not r[a]["correct"] for r in paired),
                                        losses=sum(r[a]["correct"] and not r[b]["correct"] for r in paired))
        for arm in ARMS:
            valid = [r for r in items if all("correct" in r[v][arm] for v in VIEWS)]
            misses = [r for r in valid if not r["retrieved"][arm]["correct"]]
            data[arm] = dict(paired=len(valid), misses=len(misses),
                             rescued_by_reference=sum(r["reference"][arm]["correct"] for r in misses),
                             failed_both=sum(not r["reference"][arm]["correct"] for r in misses))
        return data
    clean = [r for r in results if r["group"] == "aligned" and not r["future"]]
    return dict(primary=summary(clean), future=summary(r for r in results if r["future"]),
                discordant=summary(r for r in results if r["group"] == "discordant"),
                abstentions=summary(r for r in results if r["group"] == "abstention"),
                by_category={k: summary(r for r in clean if r["category"] == k)
                             for k in sorted({r["category"] for r in results})})


def grade(rows, ranks, indices, journal, out, run):
    parent = run
    predictions = {}
    for view in VIEWS:
        seal = load(out / f"{view}.json")
        if seal["parent"] != parent:
            raise ValueError("Changed freeze sequence")
        for i, target in zip(indices, seal["seals"], strict=True):
            item = load(out / f"{view}-{i:03d}.json")
            if target != digest(item):
                raise ValueError("Changed prediction")
            predictions[view, i] = item
        parent = digest(seal)

    results = []
    for n, i in enumerate(indices, 1):
        row = rows[i]
        group, future, *_ = reference(row)
        result = dict(index=i, group=group, future=future, category=row["question_type"],
                      excluded=sum(map(len, row["haystack_sessions"])) - ranks[i]["eligible"],
                      contexts={v: predictions[v, i]["counts"] for v in VIEWS})
        for view in VIEWS:
            packet, *_ = inputs(row, ranks[i], view)
            result[view] = {arm: evaluate(row, packet, thaw(predictions[view, i]["readings"][arm]),
                                          journal, digest([parent, i, "grade"])) for arm in ARMS}
        results.append(result)
        if n % 10 == 0:
            print("grading", n, journal.totals(), flush=True)
    return results


def run(data, folder, out, cap, live):
    start = monotonic()
    rows, ranks = dataset(data), rankings(folder)
    if live and folder.is_file():
        raise ValueError("Keyword diagnostic cannot replace the full ranking")
    if folder.is_file():
        # Controlled plumbing only. The lexical diagnostic has no Qwen dependency pass.
        ranks = [dict(item, gaps=[]) for item in ranks]
    for row, item in zip(rows, ranks, strict=True):
        verify(row, item)
    indices = cohort(rows, 50 if cap == 2 else 500)
    budget = replace(BUDGET, attempts=1800 if cap == 2 else 16000, total_usd=cap, input_bytes=240000)
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    code = digest([hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(ROOT.glob("*.py"))
                   if not p.name.startswith("test_")])
    identity = sealed(out / "manifest.json", dict(implementation=FROZEN, package=code,
                      grading=contract().registration_digest, budget=asdict(budget), live=live,
                      model=Luna.model, ranking=digest(ranks), indices=indices))
    if live:
        from evidence_reading.__main__ import _keychain_secret
        send = Luna(_keychain_secret())
    else:
        send = exercise
    with Journal(out / "attempts.sqlite", run=identity, model=Luna.model, budget=budget, send=send) as journal:
        try:
            if journal.stopped:
                raise RuntimeError("Unresolved charge in this run")
            parent = identity
            for view in VIEWS:
                parent = collect(rows, ranks, indices, journal, out, view, parent)
            results = grade(rows, ranks, indices, journal, out, identity)
            failures = sum("failure" in r[v][a] for r in results for v in VIEWS for a in ARMS)
            cumulative = {k: v for k, v in journal.totals().items() if k != "reused"}
            report = dict(live=live, run=identity, missing=failures, question_count=len(results),
                          usage=cumulative, results=results if live else [],
                          paired_diagnostics=aggregate(results) if live else None,
                          cohort_complete=bool(live and not failures and len(results) == 500))
            sealed(out / "comparison.json", report)
            print("Completed", len(results), "questions. Incomplete cells", failures, flush=True)
        finally:
            write(out / "usage.json", dict(**journal.totals(), invocation_seconds=monotonic()-start))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("data", type=Path)
    cli.add_argument("search", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--cap", type=int, required=True, choices=(2, 15))
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    run(args.data, args.search, args.out, args.cap, args.live)

"""Freeze every normal arm before the evaluator can build required-source controls."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from contextlib import nullcontext
from dataclasses import asdict
from pathlib import Path
from time import monotonic

from evidence_labeling import Case, Review, load_cases, load_reviews

from memorii.core.retrieval.message_records import digest
from memorii.core.retrieval.message_search import SearchLimits

from .attempts import Budget, Call, Journal, Luna, Receipt, Send
from .comparison import DirectComparison, Experiment, Prediction, snapshot
from .grading import REASONING_DIMENSIONS, Assessment, control, freeze, paths, required_packet, score, summarize


def implementation() -> str:
    package = Path(__file__).parent
    core = package.parents[2] / "memorii/memorii/core/retrieval"
    inputs = [core / name for name in ("message_records.py", "message_search.py", "evidence_selection.py", "planner.py", "intents.py", "query_plans.py")]
    for folder in (package, package.parent / "grounded_reader"):
        inputs.extend(sorted(p for p in folder.rglob("*.py") if not p.name.startswith("test_")))
        inputs.extend(sorted(folder.rglob("*.yaml")))
    return digest([hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs])


# Explicit synthetic comparison profile, never used by the installed operator.
LIMITS = SearchLimits(256, 4096, 24, 6, 24000, 2, 1, 4)
BUDGET = Budget(1800, 2, 2.0, 0.04, 96000, 4096, 80.0)


def write(path: Path, obj: object):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as writer:
        writer.write(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2).encode())
        writer.flush()
        os.fsync(writer.fileno())
    os.replace(writer.name, path)


def _public(case: Case, result) -> dict:
    return dict(
        question=case.question,
        language=case.language,
        clock=case.clock.isoformat(),
        messages=[
            dict(
                asdict(m),
                retained_at=m.retained_at.isoformat(),
                source_time=m.source_time.isoformat() if m.source_time else None,
            )
            for m in result.messages
        ],
        links=[asdict(edge) for edge in result.links],
    )


def serialized(case: Case, pred: Prediction) -> dict:
    return dict(
        id=case.id,
        world=case.world,
        language=case.language,
        domain=case.domain,
        arm=pred.arm,
        seal=pred.sealed(),
        candidates=pred.search.candidates,
        packet=_public(case, pred.search),
        limitations=pred.search.limitations,
        channels=pred.search.channels,
        discarded=pred.search.discarded,
        reasons=[asdict(hit) for hit in pred.search.hits],
        exchanges=pred.search.exchanges,
        rounds=[asdict(r) for r in pred.search.rounds],
        retrieval_seconds=pred.retrieval_seconds,
        reader_seconds=pred.reader_seconds,
        reading=pred.reading.model_dump(mode="json") if pred.reading else None,
    )


def exercise(call: Call, budget: Budget) -> Receipt:
    """Transport fixture for wiring checks only. It makes no semantic predictions."""
    json.loads(call.user)
    if call.stage == "hints":
        obj = {"pairs": [], "entities": []}
    elif call.stage == "draft":
        obj = {"claims": []}
    else:
        raise ValueError("Unexpected stage in empty controlled draft")
    return Receipt(json.dumps(obj).encode(), 0, 0, 0.0)


def _run(cases: tuple[Case, ...], direct: DirectComparison, out: Path, backend: str):
    frozen = {}
    approximation = {}
    for case in cases:
        if backend == "postgres":
            from .postgres import backend as postgres

            with postgres() as session:
                rows = direct.evaluate(case, scorer=session.score, rerank=session.rerank)
                approximation[case.id] = dict(missed=session.approximate_misses, compared=session.compared)
        else:
            rows = direct.evaluate(case)
        frozen[case.id] = freeze(case.id, rows)
    write(out / "predictions.json", [serialized(c, r) for c in cases for r in frozen[c.id].predictions])
    return frozen, approximation


def _judge(cases, frozen, reviews: dict[str, Review], direct: DirectComparison, out: Path, marks):
    results = []
    cards = {}
    missing = []
    for case in cases:
        review = reviews[case.id]
        base = frozen[case.id]
        evidence_votes = []
        for option in paths(review):
            plain = _public(case, required_packet(review, option))
            token = digest(plain)
            cards[token] = dict(input=plain, sufficient=None)
            evidence_votes.append(marks.get(token, {}).get("sufficient"))
        if any(mark in ("fail", "uncertain") for mark in evidence_votes):
            evidence_review = "indeterminate"
        elif evidence_votes and all(mark == "pass" for mark in evidence_votes):
            evidence_review = "verified"
        else:
            evidence_review = "pending"
        fixed = control(direct, review, base) if direct.journal else None
        rows = base.predictions
        if fixed:
            rows = (*rows, fixed)
        elif direct.journal:
            missing.append(case.id)
        combined = freeze(case.id, rows)
        scoped = {}
        for row in rows:
            token = digest([case.id, case.digest, case.question, row.sealed()])
            if token in marks and marks[token].get("correct") is not None:
                scoped[row.sealed()] = Assessment.model_validate(
                    {name: marks[token][name] for name in Assessment.model_fields}
                )
        grades = score(review, combined, scoped)
        for row in rows:
            grade = grades[row.arm]
            grade["evidence_review"] = evidence_review
            grade["reasoning"] = dict.fromkeys(REASONING_DIMENSIONS)
            if row.reading and row.reading.complete:
                token = digest([case.id, case.digest, case.question, row.sealed()])
                # Use the same blind form for every answer, regardless of its private rubric.
                cards[token] = dict(
                    input=_public(case, row.search),
                    output=[x.model_dump(mode="json") for x in row.reading.judgments],
                    uncovered=row.reading.uncovered,
                    sufficient=None,
                    correct=None,
                    supported=None,
                    agreement=None,
                    unsafe=None,
                    **dict.fromkeys(REASONING_DIMENSIONS),
                )
                if evidence_review == "verified":
                    grade["reasoning"] = {name: marks.get(token, {}).get(name) for name in REASONING_DIMENSIONS}
            if evidence_review != "verified":
                grade.update(correct=None, grounded=None, unsafe=None)
                if evidence_review == "indeterminate":
                    grade["failure"] = "indeterminate"
            results.append(dict(serialized(case, row), metrics=grade))
    if marks.keys() - cards.keys():
        raise ValueError("Assessment does not bind these predictions")
    for token, returned in marks.items():
        original = cards[token]
        if returned.keys() != original.keys() or any(
            (
                returned[name] != value
                if value is not None
                else returned[name] not in (None, "pass", "fail", "uncertain")
            )
            for name, value in json.loads(json.dumps(original)).items()
        ):
            raise ValueError("Blind review changed the rendered packet, response or marking contract")
    if not marks:
        write(out / "blind-review.json", dict(sorted(cards.items())))
    return results, missing


def compare(
    out: Path,
    *,
    labels: Path | None,
    model: str,
    send: Send | None,
    backend: str = "local",
    budget: Budget = BUDGET,
    assessments: Path | None = None,
) -> dict:
    if backend not in ("local", "postgres"):
        raise ValueError("Unknown synthetic backend")
    if send not in (None, exercise) and labels is None:
        raise ValueError("Review at least one question before a paid comparison")
    live = type(send) is Luna
    if live and model != Luna.model:
        raise ValueError("Wrong model for live transport")
    transport = "openrouter" if live else "retrieval" if send is None else "exercise" if send is exercise else "fixture"
    started = monotonic()
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    binding = hashlib.sha256(labels.read_bytes()).hexdigest() if labels else None
    cases = load_cases(labels)
    settings = Experiment(LIMITS, 0.95, model, "development", send is not None)
    # Reject the entire input set before constructing a model or starting any optional service.
    validator = DirectComparison(settings)
    for case in cases:
        validator.preflight(case)
    manifest = dict(
        protocol_version=1,
        transport=transport,
        implementation=implementation(),
        experiment=asdict(settings),
        backend=backend,
        cases=[[case.id, snapshot(case).capture, case.question] for case in cases],
        budget=asdict(budget),
    )
    run = digest(manifest)
    existing = out / "manifest.json"
    if existing.exists() and json.loads(existing.read_text()) != manifest:
        raise ValueError("New inputs or policies require a new output folder")
    context = (
        Journal(out / "attempts.sqlite", run=run, model=model, budget=budget, send=send) if send else nullcontext()
    )
    with context as journal:
        # The evaluator's label digest is never part of a search, route or model request.
        pin = out / "labels.sha256"
        if binding:
            if pin.exists() and json.loads(pin.read_bytes()) != binding:
                raise ValueError("The reviewed workbook changed. Freeze a separate evaluation.")
            write(pin, binding)
        write(existing, manifest)
        direct = DirectComparison(settings, journal)
        frozen, approximation = _run(cases, direct, out, backend)
        rows = [serialized(case, row) for case in cases for row in frozen[case.id].predictions]
        missing = []
        if labels and send is not exercise:
            reviews = {r.case.id: r for r in load_reviews(labels)}
            if (
                hashlib.sha256(labels.read_bytes()).hexdigest() != binding
                or tuple(r.case for r in reviews.values()) != cases
            ):
                raise ValueError("Label inputs changed during collection")
            marks = {}
            if assessments:
                marks = json.loads(assessments.read_text())
                if not isinstance(marks, dict) or not all(isinstance(card, dict) for card in marks.values()):
                    raise ValueError("Invalid review export")
            rows, missing = _judge(cases, frozen, reviews, direct, out, marks)
        incomplete = sum(
            bool(r["reading"] and not r["reading"]["complete"]) or "optional_channel_unavailable" in r["limitations"]
            for r in rows
        )
        summary = summarize(rows) if labels and send is not exercise and not incomplete and not missing else None
        result = dict(
            run=run,
            model=model,
            backend=backend,
            reviewed_labels=bool(labels),
            approximation=approximation,
            transport=transport,
            controlled=transport in ("exercise", "fixture"),
            questions=len(cases),
            incomplete=incomplete,
            missing_controls=missing,
            seconds=monotonic() - started,
            usage=journal.totals() if journal else None,
            summary=summary,
            results=rows,
            prediction_seals={k: f.seal for k, f in frozen.items()},
        )
        write(out / "comparison.json", result)
        return result

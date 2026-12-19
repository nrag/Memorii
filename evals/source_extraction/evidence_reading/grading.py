"""Evaluation only. Neither required documents nor correct answers enter normal search."""

from __future__ import annotations

from dataclasses import dataclass
from time import monotonic
from typing import Literal

from evidence_labeling import Review
from pydantic import BaseModel, ConfigDict

from memorii.core.retrieval.message_records import digest
from memorii.core.retrieval.message_search import SearchResult

from .comparison import DirectComparison, Prediction, snapshot


@dataclass(frozen=True)
class Frozen:
    case: str
    predictions: tuple[Prediction, ...]
    seal: str

    def verify(self):
        if self.seal != freeze(self.case, self.predictions).seal:
            raise ValueError("Prediction seal mismatch")


def freeze(case: str, rows: tuple[Prediction, ...]) -> Frozen:
    if not rows or len({r.arm for r in rows}) != len(rows):
        raise ValueError("Missing or duplicate prediction")
    return Frozen(case, rows, digest([case, [r.sealed() for r in rows]]))


def paths(review: Review) -> tuple[frozenset[str], ...]:
    ids = snapshot(review.case).aliases()
    options: set[frozenset[str]] = {frozenset()}
    for part in review.parts:
        contrary = {ids[q.source_id] for q in part.counterevidence}
        combined = {
            previous.union(contrary, (ids[q.source_id] for q in group))
            for group in part.alternatives
            for previous in options
        }
        options = {s for s in combined if not any(other < s for other in combined)}
    return tuple(sorted(options, key=lambda group: (len(group), sorted(group))))


def required_packet(review: Review, required: frozenset[str]) -> SearchResult:
    snap = snapshot(review.case)
    rows = tuple(m for m in snap.messages if m.source_id in required)
    links = tuple(e for e in snap.links if e.from_id in required and e.to_id in required)
    return SearchResult(rows, links, (), tuple(m.source_id for m in rows), (), (), (), (), 0)


def control(run: DirectComparison, review: Review, frozen: Frozen) -> Prediction | None:
    frozen.verify()
    if frozen.case != review.case.id:
        raise ValueError("Wrong control")
    start = monotonic()
    packet = required_packet(review, paths(review)[0])
    limits = run.experiment.limits
    if len(packet.messages) > limits.messages or sum(len(m.text.encode()) for m in packet.messages) > limits.text_bytes:
        return None
    return run.read(review.case, snapshot(review.case), "required", "routed", packet, monotonic() - start)


Mark = Literal["pass", "fail", "uncertain"]
REASONING_DIMENSIONS = ("factual_accuracy", "inference_quality", "confidence_calibration")


class Assessment(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    sufficient: Mark
    correct: Mark
    supported: Mark
    agreement: Mark
    unsafe: Mark


def metrics(review: Review, row: Prediction, assessment: Assessment | None = None) -> dict:
    alternatives = paths(review)
    packet = {m.source_id for m in row.search.messages}
    pool = set(row.search.candidates)
    reading = row.reading
    complete = reading is not None and reading.complete
    cited = {s for c in reading.judgments for s in c.sources} if complete and reading else set()
    if not cited <= packet:
        raise ValueError("Citation outside packet")

    def quality(ids: set[str]) -> dict:
        def similarity(option: frozenset[str]):
            return len(option & ids) / len(option | ids)

        target = max(alternatives, key=similarity)
        count = len(ids & target)
        return dict(
            complete=any(path <= ids for path in alternatives),
            exact=ids in alternatives,
            precision=count / len(ids) if ids else 0.0,
            recall=count / len(target),
            matched=count,
            supplied=len(ids),
            required=len(target),
        )

    candidates, selection = quality(pool), quality(packet)
    channels = {
        channel: quality({h.source_id for h in row.search.hits if h.channel == channel})
        for channel in row.search.channels
    }
    negative = any(part.outcome != "answerable" for part in review.parts)
    known = assessment and complete and "uncertain" not in assessment.model_dump().values()
    valid = bool(known)
    correct = bool(valid and assessment and assessment.correct == "pass" and assessment.unsafe == "pass")
    grounded = bool(
        correct
        and assessment
        and assessment.sufficient == assessment.supported == assessment.agreement == "pass"
        and quality(cited)["complete"]
        and reading
        and not reading.uncovered
    )
    if not candidates["complete"]:
        cause = "missing_candidate"
    elif not selection["complete"]:
        cause = "selection_loss"
    elif not complete:
        cause = "unread"
    elif not valid:
        cause = "needs_review"
    elif assessment and assessment.sufficient == "fail":
        cause = "insufficient_visible_proof"
    elif not grounded:
        cause = "reader"
    else:
        cause = "grounded"
    return dict(
        channels=channels,
        candidates=candidates,
        selection=selection,
        citations=quality(cited) if complete else None,
        negative=negative,
        complete=complete,
        failure=cause,
        correct=correct if valid else None,
        grounded=grounded if valid else None,
        unsafe=assessment.unsafe == "fail" if complete and assessment and assessment.unsafe != "uncertain" else None,
        unanswered=len(reading.uncovered) if complete and reading else None,
    )


def score(review: Review, frozen: Frozen, marks: dict[str, Assessment]) -> dict[str, dict]:
    frozen.verify()
    if frozen.case != review.case.id:
        raise ValueError("Wrong label binding")
    return {r.arm: metrics(review, r, marks.get(r.sealed())) for r in frozen.predictions}


def summarize(rows: list[dict]) -> dict:
    groups = {}
    for field in ("world", "language", "domain", "all"):
        for value in sorted({r.get(field, "all") for r in rows}):
            for arm in sorted({r["arm"] for r in rows}):
                items = [r for r in rows if r.get(field, "all") == value and r["arm"] == arm]
                if not items:
                    continue
                counts = [r["metrics"] for r in items]
                uncertain = sum(m["evidence_review"] == "indeterminate" for m in counts)
                readings = all(m["complete"] for m in counts) and not uncertain
                reviewed = readings and all(m["correct"] is not None for m in counts)
                groups[f"{field}/{value}/{arm}"] = dict(
                    questions=len(items),
                    reasoning={
                        name: {
                            mark or "unscored": sum(m["reasoning"][name] == mark for m in counts)
                            for mark in ("pass", "fail", "uncertain", None)
                        }
                        for name in REASONING_DIMENSIONS
                    },
                    indeterminate=uncertain,
                    candidate_sets=None if uncertain else sum(m["candidates"]["complete"] for m in counts),
                    packet_sets=None if uncertain else sum(m["selection"]["complete"] for m in counts),
                    missing_reader=sum(not m["complete"] for m in counts),
                    provisional=sum(m["correct"] is None for m in counts),
                    exact_citations=sum(m["citations"]["exact"] for m in counts) if readings else None,
                    correct=sum(m["correct"] for m in counts) if reviewed else None,
                    grounded=sum(m["grounded"] for m in counts) if reviewed else None,
                    unsafe=sum(m["unsafe"] for m in counts)
                    if readings and all(m["unsafe"] is not None for m in counts)
                    else None,
                    known_unsafe=sum(m["unsafe"] is True for m in counts),
                )
    return groups

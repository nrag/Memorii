"""Reconstruct candidate citation windows without inventing redacted relationships."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    SourceSpan,
)
from memorii.core.semantic_ingestion.relationship_candidates import _ordinal
from memorii.core.semantic_ingestion.relationship_evidence import (
    Bounds,
    bounds,
    contains,
    literal_span,
)
from memorii.core.semantic_ingestion.relationship_guidance import _paths


@dataclass(frozen=True)
class Window:
    reason: str
    interval: Bounds | None = None
    occurrence: int | None = None


def _span(text: str, interval: Bounds) -> SourceSpan:
    left, right = interval
    if not 0 <= left < right <= len(text):
        raise ValueError("Invalid saved citation offsets")
    return SourceSpan(start=left, end=right, quote=text[left:right])


def _window(text: str, start: int, end: int, parts: tuple[SourceSpan, ...]) -> Window:
    span = _span(text, (start, end))
    ordinal = _ordinal(text, span)
    if not ordinal or literal_span(text, span.quote, ordinal) != span or not all(contains(span, x) for x in parts):
        return Window("unbound")
    return Window("candidate", (start, end), ordinal)


def construct(text: str, sentences: tuple[SyntaxSentence, ...], operands: tuple[SourceSpan, ...],
              seed: SourceSpan | None = None, *, envelope: bool = False) -> Window:
    """Compare a single-sentence dependency path with a literal source-local envelope."""
    if len(operands) < 2 or operands[0] == operands[1]:
        return Window("invalid_operands")
    parts = (*operands, seed) if seed else operands
    for span in parts:
        if _span(text, bounds(span)) != span:
            raise ValueError("Citation inputs disagree with source")
    start, end = min(p.start for p in parts), max(p.end for p in parts)
    if envelope:
        # A separate source-local lower bound, including all intervening context.
        if seed and any(not contains(seed, x) and x.quote in seed.quote for x in operands):
            return Window("ambiguous_occurrence")
        return _window(text, start, end, parts)
    sentence = next((s for s in sentences if s.tokens and s.tokens[0].start <= start
                     and end <= s.tokens[-1].end), None)
    if sentence is None:
        return Window("outside_one_sentence")
    if seed and any(not contains(seed, x) and x.quote in seed.quote for x in operands):
        return Window("ambiguous_occurrence")
    paths = _paths(sentence, len(text))
    routes = []
    for span in operands:
        touched = [paths[t.id] for t in sentence.tokens if t.start < span.end and span.start < t.end]
        if not touched:
            return Window("no_token")
        routes.extend(touched)
    shared = []
    for level in zip(*routes):
        if len(set(level)) != 1:
            break
        shared.append(level[0])
    if not shared:
        return Window("disconnected")
    selected = {node for route in routes for node in route[len(shared) - 1:]}
    # Preserve function words and scope markers attached to the path, regardless of language.
    for token in sentence.tokens:
        if token.id in selected or (token.head in selected and token.upos in
                                    {"AUX", "ADP", "PART", "SCONJ", "ADV"}):
            start = min(start, token.start)
            end = max(end, token.end)
    return _window(text, start, end, parts)


def _operands(slots: tuple[EntityProposal, ...], receipt: dict) -> tuple[SourceSpan, ...]:
    indices = [receipt["subject"], receipt["object"]]
    if receipt["attribution"] is not None:
        indices.append(receipt["attribution"])
    if any(type(i) is not int or not 1 <= i <= len(slots) for i in indices):
        raise ValueError("Missing catalogue slot")
    return tuple(slots[i - 1].span for i in indices)


def windows(text: str, sentences: tuple[SyntaxSentence, ...], slots: tuple[EntityProposal, ...],
            case: dict, *, envelope: bool = False) -> list[dict]:
    trace = case["binding"]
    if trace["slots"] != [list(bounds(e.span)) for e in slots] or trace["read_only"]:
        raise ValueError("Receipt and catalogue disagree")
    outcomes = []
    for row in trace["rows"]:
        parts = _operands(slots, row)
        old = _span(text, tuple(row["claim"])) if row["claim"] else None
        if row["reasons"]:
            if not old or set(row["reasons"]) - {
                "subject_outside_claim", "object_outside_claim", "speaker_outside_claim",
            }:
                result = Window("ineligible")
            else:
                result = construct(text, sentences, parts, old, envelope=envelope)
            kind = "rejected"
        else:
            if not old or not all(contains(old, x) for x in parts):
                raise ValueError("Accepted link lacks its original evidence")
            # Blind reconstruction. Only compare with the withheld quote after selecting a window.
            result = construct(text, sentences, parts, envelope=envelope)
            kind = "masked"
        outcomes.append({
            "ordinal": row["ordinal"], "group": kind, "operands": [bounds(x) for x in parts],
            "original": bounds(old) if old else None, "window": result.interval,
            "occurrence": result.occurrence, "reason": result.reason,
            "reproduced": bool(kind == "masked" and old and bounds(old) == result.interval),
        })
    return outcomes


def summarize(rows: dict[str, list[dict]], unbound: int) -> dict:
    totals = {}
    for group in ("rejected", "masked"):
        selected = [r for group_rows in rows.values() for r in group_rows if r["group"] == group]
        reasons = Counter(row["reason"] for row in selected)
        if group == "rejected":
            reasons["missing_reference"] += unbound
        totals[group] = {"rows": reasons.total(), "outcomes": dict(reasons),
                         "reproduced": sum(r["reproduced"] for r in selected)}
    return totals

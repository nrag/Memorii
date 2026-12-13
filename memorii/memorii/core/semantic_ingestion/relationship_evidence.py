"""Source coordinates for detached relationship proposals and redacted binding diagnostics."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import EntityProposal, SourceSpan
from memorii.core.semantic_ingestion.relationship_prompts import Link

Reason = Literal[
    "unknown_subject", "unknown_object", "same_operand", "unknown_attribution",
    "blank_evidence", "nonliteral_evidence", "occurrence_out_of_range",
    "subject_outside_claim", "object_outside_claim", "speaker_outside_claim", "invalid_label", "duplicate_link",
]
Bounds = tuple[int, int]


def bounds(span: SourceSpan) -> Bounds:
    return span.start, span.end


def contains(outer: SourceSpan, inner: SourceSpan) -> bool:
    return outer.start <= inner.start and inner.end <= outer.end


def literal_span(text: str, quote: str, occurrence: int) -> SourceSpan | None:
    if not quote.strip() or occurrence < 1:
        return None
    match = next((m for i, m in enumerate(re.finditer(re.escape(quote), text), 1) if i == occurrence), None)
    return SourceSpan(start=match.start(), end=match.end(), quote=quote) if match else None


@dataclass(frozen=True)
class LinkReceipt:
    """One parsed row. Only indices and offsets survive a rejection."""

    ordinal: int
    subject: int
    object: int
    attribution: int | None
    occurrence: int
    claim: Bounds | None
    reasons: tuple[Reason, ...]
    review_index: int | None


@dataclass(frozen=True)
class BindingTrace:
    slots: tuple[Bounds, ...]
    read_only: tuple[int, ...]
    overflow: int
    rows: tuple[LinkReceipt, ...] | None = None


@dataclass(frozen=True)
class LinkEvidence:
    subject: EntityProposal | None
    target: EntityProposal | None
    speaker: EntityProposal | None
    claim: SourceSpan | None

    def receipt(self, item: Link, ordinal: int, problems: list[Reason],
                review_index: int | None) -> LinkReceipt:
        return LinkReceipt(
            ordinal, item.subject, item.object, item.attribution, item.occurrence,
            bounds(self.claim) if self.claim else None,
            tuple(problems), review_index,
        )


def check_evidence(item: Link, slots: tuple[EntityProposal, ...],
                   text: str, problems: list[Reason]) -> LinkEvidence:
    def slot(index: int, reason: Reason) -> EntityProposal | None:
        if 1 <= index <= len(slots):
            row = slots[index - 1]
            if row.reference is not None and row.reference.kind == "local":
                return row
        problems.append(reason)
        return None

    subject = slot(item.subject, "unknown_subject")
    target = slot(item.object, "unknown_object")
    if subject and target and (subject.reference == target.reference or subject.span == target.span):
        problems.append("same_operand")
    speaker = slot(item.attribution, "unknown_attribution") if item.attribution is not None else None
    claim = literal_span(text, item.evidence, item.occurrence)
    if claim is None:
        if not item.evidence.strip():
            problems.append("blank_evidence")
        elif item.evidence not in text:
            problems.append("nonliteral_evidence")
        else:
            problems.append("occurrence_out_of_range")
    else:
        if subject and not contains(claim, subject.span):
            problems.append("subject_outside_claim")
        if target and not contains(claim, target.span):
            problems.append("object_outside_claim")
        if speaker and not contains(claim, speaker.span):
            problems.append("speaker_outside_claim")
    return LinkEvidence(subject, target, speaker, claim)

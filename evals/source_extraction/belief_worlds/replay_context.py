"""Contracts for separately authorized reads in the direct replay host."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    PropositionVersion,
    SourceEvidence,
    SourceMessage,
    SourceReference,
    SourceSpan,
)


@dataclass(frozen=True)
class SourceReceipt:
    source: SourceReference
    envelope_digest: str

    @classmethod
    def from_message(cls, message: SourceMessage) -> SourceReceipt:
        envelope = sha256(message.model_dump_json().encode("utf-8")).hexdigest()
        return cls(SourceReference.from_message(message), envelope)


@dataclass(frozen=True)
class ContextKey:
    kind: Literal["reply", "asset", "slot", "actor"]
    value: SourceReceipt | str

    def __post_init__(self) -> None:
        if self.kind == "reply" and isinstance(self.value, SourceReceipt):
            return
        if self.kind in {"asset", "slot", "actor"} and isinstance(self.value, str) and self.value:
            return
        raise ValueError("invalid_context_lookup_key")


@dataclass(frozen=True)
class ContextRequest:
    scope: str
    principal: str
    purpose: Literal["conversation_evidence", "withheld_reassessment"]
    prefix_id: str
    snapshot_token: str
    sources: tuple[SourceReceipt, ...]
    cursor: int
    cutoff: datetime | None
    knowledge_ordinal: int
    target_receipt: SourceReceipt | None = None
    target_family: str | None = None


@dataclass(frozen=True)
class ContextGrant:
    request: ContextRequest
    allowed_sources: frozenset[SourceReceipt]

    @classmethod
    def for_request(cls, request: ContextRequest,
                    allowed_sources: tuple[SourceReceipt, ...] | None = None) -> ContextGrant:
        return cls(request, frozenset(request.sources if allowed_sources is None else allowed_sources))


@dataclass(frozen=True)
class ForwardQuote:
    original: SourceReference
    original_span: SourceSpan
    forwarded: SourceReference
    forwarded_span: SourceSpan


@dataclass(frozen=True)
class ForwardedEvidence:
    forwarded: SourceReference
    forwarded_span: SourceSpan
    forwarding_origin: AttestedOrigin
    original: SourceReference
    original_span: SourceSpan
    original_evidence: tuple[str, ...]
    kind: Literal["forwarded_report"] = "forwarded_report"


@dataclass(frozen=True)
class ContextRow:
    key: ContextKey
    status: Literal["complete", "incomplete", "denied", "stale", "unavailable"]
    prefix_id: str
    snapshot_token: str
    items: tuple[SourceEvidence, ...] = ()
    receipts: tuple[SourceReceipt, ...] = ()
    forwarded: tuple[ForwardedEvidence, ...] = ()
    reason: Literal["prior_delivery_coverage_limit", "source_evidence_coverage_limit",
                    "prior_sources_not_authorized"] | None = None


@dataclass(frozen=True)
class ReleaseAdmission:
    booking_issuer_namespace: str
    booking_asset_predicate: str
    booking_revision_slot: str
    booking_delivery_predicate: str
    card_predicate: str
    match_predicate: str
    signature_predicate: str

    @property
    def conditions(self) -> frozenset[str]:
        return frozenset((self.match_predicate, self.signature_predicate))


@dataclass(frozen=True)
class ReleaseGroup:
    receipt: SourceReceipt
    evidence_id: str
    booking: PropositionVersion
    booking_key: str
    asset_key: str
    card_key: str
    booked_party: str
    delivery_day: date
    delivery_at: datetime
    condition_versions: tuple[PropositionVersion, ...]
    cursor: int
    known_at: datetime
    knowledge_ordinal: int


@dataclass(frozen=True)
class PreservedBooking:
    occurrence_id: str
    status: Literal["verified", "unresolved"]
    reason: str | None = None
    booking: PropositionVersion | None = None
    prior_receipt: SourceReceipt | None = None
    booking_key: str | None = None
    asset_key: str | None = None
    booked_party: str | None = None
    delivery_at: datetime | None = None


@dataclass(frozen=True)
class ReplayProfile:
    context_authorize: Callable[[ContextRequest], ContextGrant | None]
    principal: str
    forward_quotes: tuple[ForwardQuote, ...] = ()
    release: ReleaseAdmission | None = None
    booking_schedule_predicate: str | None = None


@dataclass(frozen=True)
class Reassessment:
    receipt: SourceReceipt
    message: SourceMessage
    family: str
    expected_prefix: str

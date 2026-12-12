"""Replay one authorized delivery at a time through the belief extractor."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from hashlib import sha256
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BeliefPolicy,
    EffectiveInterval,
    Endpoint,
    EntityLookupKey,
    EntityReference,
    EvidenceReference,
    EvidenceRule,
    ExtractionResult,
    GraphSnapshot,
    IdentityCoverage,
    IdentityMatch,
    IdentityRead,
    OrganizationAffiliation,
    PriorAssessment,
    PriorProposition,
    PropositionCoverage,
    PropositionKey,
    PropositionRead,
    PropositionVersion,
    ProviderDispatchBounds,
    QualificationPack,
    RelationshipProposal,
    ResolvedRelationship,
    ResolvedStage,
    ScalarValue,
    SlotAnchor,
    SourceDiagnostics,
    SourceEvidence,
    SourceMessage,
    SourceReference,
    SourceSpan,
    SourceStage,
    SourceStatement,
    UnresolvedItem,
    VersionedDatetime,
)
from memorii.core.semantic_ingestion.belief_entity_extractor import (
    BeliefAwareEntityExtractor,
)
from memorii.core.semantic_ingestion.belief_entity_qualification import (
    slot_orientations,
)
from memorii.core.semantic_ingestion.belief_entity_reader import (
    identity_key,
    prospective_identity,
    source_evidence,
)
from memorii.core.semantic_ingestion.belief_entity_source_evidence import (
    BOOKING_EVIDENCE_PREDICATES,
)

from .replay_context import (
    ContextGrant,
    ContextKey,
    ContextRequest,
    ContextRow,
    ForwardedEvidence,
    ForwardQuote,
    PreservedBooking,
    Reassessment,
    ReleaseAdmission,
    ReleaseGroup,
    ReplayProfile,
    SourceReceipt,
)

_Operation = Literal["add", "attach_evidence", "correct"]
_ContextFailure = Literal["denied", "stale", "unavailable"]
_ContextLimit = Literal["prior_delivery_coverage_limit", "source_evidence_coverage_limit", "prior_sources_not_authorized"]
_MAX_PRIOR_DELIVERIES = 4
_MAX_DELIVERY_EVIDENCE = 32
_MAX_REPLAY_EVIDENCE = 4_096
_SNAPSHOT_TTL = timedelta(minutes=1)
_FACTUAL = frozenset({"asserted", "reported", "quoted"})


class ReplayInputError(ValueError):
    """An invalid fixture envelope or knowledge position cannot be replayed."""


@dataclass(frozen=True)
class Delivery:
    cursor: int
    message: SourceMessage
    known_at: datetime
    knowledge_ordinal: int
    outcome: RecordedOutcome | None = None

    @property
    def receipt(self) -> SourceReceipt:
        return SourceReceipt.from_message(self.message)


@dataclass(frozen=True)
class EntityRecord:
    entity_id: str
    distinguishing_key: str
    name: str
    proposed_type: str | None
    evidence: EvidenceReference
    key_evidence: EvidenceReference
    cursor: int
    issuer_namespace: str | None = None
    affiliation: OrganizationAffiliation | None = None
    knowledge_ordinal: int = 0


@dataclass(frozen=True)
class AssertionSide:
    proposition: PropositionVersion | None
    value: Endpoint
    polarity: Literal["positive", "negative"]
    interval: EffectiveInterval
    evidence: EvidenceReference


@dataclass(frozen=True)
class DisputeResolution:
    cursor: int
    observed_at: datetime
    interval: EffectiveInterval
    successor: PropositionVersion
    knowledge_ordinal: int


@dataclass(frozen=True)
class DisputeRecord:
    dispute_id: str
    scope: str
    slot: str
    anchor_id: str
    interval: EffectiveInterval
    prior: AssertionSide
    asserted: AssertionSide
    cursor: int
    observed_at: datetime
    knowledge_ordinal: int
    resolutions: tuple[DisputeResolution, ...] = ()


@dataclass(frozen=True)
class DisputeSlice:
    dispute: DisputeRecord
    interval: EffectiveInterval
    status: Literal["open", "resolved"]


@dataclass(frozen=True)
class _Version:
    proposition: PriorProposition
    cursor: int
    known_at: datetime
    knowledge_ordinal: int
    predecessor: PropositionVersion | None = None
    retirement_cursor: int | None = None
    retirement_time: datetime | None = None
    retirement_ordinal: int | None = None
    retired_known_at: datetime | None = None


@dataclass(frozen=True)
class _KnowledgeCut:
    cursor: int
    cutoff: datetime | None
    ordinal: int

    def includes(self, cursor: int, known_at: datetime, ordinal: int) -> bool:
        return cursor <= self.cursor and ordinal <= self.ordinal and self.cutoff is not None and known_at <= self.cutoff


@dataclass(frozen=True)
class _EvidenceEntry:
    receipt: SourceReceipt
    cursor: int
    known_at: datetime
    ordinal: int
    item: SourceEvidence | None = None
    forward: ForwardedEvidence | None = None
    original_receipt: SourceReceipt | None = None


@dataclass(frozen=True)
class ReplayGraph:
    scope: str
    cursor: int = 0
    cutoff: datetime | None = None
    entities: tuple[EntityRecord, ...] = ()
    deliveries: tuple[Delivery, ...] = ()
    disputes: tuple[DisputeRecord, ...] = ()
    knowledge_ordinal: int = 0
    release_groups: tuple[ReleaseGroup, ...] = ()
    _versions: tuple[_Version, ...] = ()
    _receipts: frozenset[str] = frozenset()
    _evidence: tuple[_EvidenceEntry, ...] = ()

    @property
    def prefix_id(self) -> str:
        """Hash the ordered immutable envelope receipts for this branch."""
        return self._prefix(self.cursor)

    def _prefix(self, cursor: int) -> str:
        return _stable(self.scope, *(delivery.receipt.envelope_digest for delivery in self.deliveries[:cursor]))

    def _view_id(self, cut: _KnowledgeCut) -> str:
        return _stable(self._prefix(cut.cursor), str(cut.ordinal), str(cut.cutoff),
                       *(item.model_dump_json() for item in self._active_at(cut)),
                       *(entry.item.model_dump_json() if entry.item is not None else repr(entry.forward)
                         for entry in self._evidence if cut.includes(entry.cursor, entry.known_at, entry.ordinal)))

    @property
    def propositions(self) -> tuple[PriorProposition, ...]:
        """The last delivered prefix's admitted version heads."""
        return tuple(item.proposition for item in self._versions if item.retirement_cursor is None)

    @property
    def history(self) -> tuple[PriorProposition, ...]:
        """Superseded versions with their original effective intervals and evidence."""
        retired = []
        for item in self._versions:
            if item.retirement_time is None:
                continue
            prior = item.proposition
            end = item.retirement_time
            if prior.lifecycle_start is not None and end <= prior.lifecycle_start:
                end = None
            retired.append(PriorProposition.model_validate({
                **prior.model_dump(), "lifecycle": "superseded", "lifecycle_end": end,
            }))
        return tuple(retired)

    def _cut(self, cursor: int | None = None, cutoff: datetime | None = None,
             knowledge_ordinal: int | None = None) -> _KnowledgeCut:
        latest = cursor is None
        cursor = self.cursor if cursor is None else cursor
        if not 0 <= cursor <= self.cursor or cutoff is not None and cutoff.utcoffset() is None:
            raise ReplayInputError("invalid_knowledge_position")
        delivery = self.deliveries[cursor - 1] if cursor else None
        last_ordinal = self.knowledge_ordinal if latest else (delivery.knowledge_ordinal if delivery else 0)
        ordinal = last_ordinal if knowledge_ordinal is None else knowledge_ordinal
        if not 0 <= ordinal <= self.knowledge_ordinal:
            raise ReplayInputError("invalid_knowledge_ordinal")
        if cutoff is None:
            cutoff = self.cutoff if latest or ordinal > last_ordinal else (delivery.known_at if delivery else None)
        cursor = max((item.cursor for item in self.deliveries[:cursor] if cutoff is not None
                      and item.known_at <= cutoff and item.knowledge_ordinal <= ordinal), default=0)
        return _KnowledgeCut(cursor, cutoff, ordinal)

    def _active_at(self, cut: _KnowledgeCut) -> tuple[PriorProposition, ...]:
        return tuple(item.proposition for item in self._versions
                     if item.proposition.scope == self.scope and cut.includes(item.cursor, item.known_at,
                                                                              item.knowledge_ordinal)
                     and not (item.retirement_cursor is not None and item.retired_known_at is not None
                              and item.retirement_ordinal is not None
                              and cut.includes(item.retirement_cursor, item.retired_known_at, item.retirement_ordinal))
                     and all(self._evidence_visible(evidence, cut) for evidence in item.proposition.evidence))

    def _evidence_visible(self, evidence: EvidenceReference, cut: _KnowledgeCut) -> bool:
        if evidence.scope != self.scope:
            return False
        return any(cut.includes(item.cursor, item.known_at, item.knowledge_ordinal)
                   and _evidence_matches(evidence, item.message) for item in self.deliveries)

    def _identity_evidence_visible(self, evidence: EvidenceReference, item: EntityRecord, cut: _KnowledgeCut) -> bool:
        if self._evidence_visible(evidence, cut):
            return True
        affiliation = item.affiliation
        return (affiliation is not None and cut.cutoff is not None and evidence == item.key_evidence == affiliation.evidence
                and self._evidence_visible(item.evidence, cut)
                and affiliation.scope == self.scope and max(affiliation.known_at, affiliation.valid_from) <= cut.cutoff
                and (item.issuer_namespace, item.distinguishing_key) == (
                    affiliation.issuer_namespace, affiliation.organization_id,
                ))

    def read_propositions(self, *, scope: str, effective_at: date | datetime,
                          cursor: int | None = None, cutoff: datetime | None = None,
                          knowledge_ordinal: int | None = None) -> tuple[PriorProposition, ...]:
        """Read admitted state at independent knowledge and effective coordinates."""
        if scope != self.scope:
            return ()
        return tuple(item for item in self._active_at(self._cut(cursor, cutoff, knowledge_ordinal))
                     if _contains(item.interval, effective_at))

    def read_disputes(self, *, scope: str, slot: str, interval: EffectiveInterval,
                      anchor_id: str | None = None, cursor: int | None = None,
                      cutoff: datetime | None = None, knowledge_ordinal: int | None = None) -> tuple[DisputeSlice, ...]:
        """Read visible open/resolved slices without feeding opposition to extraction."""
        if scope != self.scope:
            return ()
        cut = self._cut(cursor, cutoff, knowledge_ordinal)
        replies = []
        for item in self.disputes:
            if (item.slot != slot or anchor_id is not None and item.anchor_id != anchor_id
                    or not cut.includes(item.cursor, item.observed_at, item.knowledge_ordinal)
                    or not self._evidence_visible(item.prior.evidence, cut)
                    or not self._evidence_visible(item.asserted.evidence, cut)
                    or (common := _intersection(item.interval, interval)) is None):
                continue
            visible = tuple(entry for entry in item.resolutions
                            if cut.includes(entry.cursor, entry.observed_at, entry.knowledge_ordinal))
            record = replace(item, resolutions=visible)
            remaining = (common,)
            for resolution in visible:
                new_remaining = []
                for open_slice in remaining:
                    resolved = _intersection(open_slice, resolution.interval)
                    if resolved is None:
                        new_remaining.append(open_slice)
                    else:
                        replies.append(DisputeSlice(record, resolved, "resolved"))
                        new_remaining.extend(_subtract(open_slice, resolved))
                remaining = tuple(new_remaining)
            replies.extend(DisputeSlice(record, open_slice, "open") for open_slice in remaining)
        return tuple(replies)

    def read_context(self, profile: ReplayProfile, keys: tuple[ContextKey, ...], *, cursor: int | None = None,
                     cutoff: datetime | None = None, knowledge_ordinal: int | None = None) -> tuple[ContextRow, ...]:
        """Open a fresh authorized read of evidence in an exact accepted prefix."""
        cut = self._cut(cursor, cutoff, knowledge_ordinal)
        token = _stable("context", self._view_id(cut))
        return _Context(self, cut, profile, token).fetch(keys)

    def read_release_groups(self, *, scope: str, cursor: int | None = None, cutoff: datetime | None = None,
                            knowledge_ordinal: int | None = None) -> tuple[ReleaseGroup, ...]:
        """Read exact booking releases at their knowledge cut."""
        if scope != self.scope:
            return ()
        cut = self._cut(cursor, cutoff, knowledge_ordinal)
        return tuple(group for group in self.release_groups
                     if cut.includes(group.cursor, group.known_at, group.knowledge_ordinal))


@dataclass(frozen=True)
class ReadAudit:
    snapshot: GraphSnapshot | None
    cursor: int
    cutoff: datetime
    identity: tuple[IdentityCoverage, ...]
    propositions: tuple[PropositionCoverage, ...]
    prefix_id: str
    knowledge_ordinal: int


@dataclass(frozen=True)
class AdmittedEffect:
    member_id: str
    disposition: _Operation
    proposition: PriorProposition
    predecessor: PriorProposition | None = None


@dataclass(frozen=True)
class EffectFailure:
    member_id: str | None
    reason: str
    family: str | None = None


@dataclass(frozen=True)
class RecordedOutcome:
    source: SourceStage
    resolved: ResolvedStage
    result: ExtractionResult
    admitted: tuple[AdmittedEffect, ...]
    failures: tuple[EffectFailure, ...]
    reads: ReadAudit


@dataclass(frozen=True)
class ReplayStep:
    message: SourceMessage
    source: SourceStage
    resolved: ResolvedStage
    result: ExtractionResult
    before: ReplayGraph
    after: ReplayGraph
    admitted: tuple[AdmittedEffect, ...]
    failures: tuple[EffectFailure, ...]
    reads: ReadAudit
    operation: Literal["delivery", "duplicate", "reassessment"] = "delivery"
    recorded_outcome: RecordedOutcome | None = None
    preserved_bookings: tuple[PreservedBooking, ...] = ()

    @property
    def new_provider_dispatches(self) -> ProviderDispatchBounds:
        if self.operation == "duplicate":
            return ProviderDispatchBounds(lower=0, upper=0)
        return self.source.provider_dispatch_bounds


@dataclass(frozen=True)
class ReplayRun:
    steps: tuple[ReplayStep, ...]
    graph: ReplayGraph

    @property
    def disputes(self) -> tuple[DisputeRecord, ...]:
        return self.graph.disputes


def _stable(*values: str) -> str:
    # Length framing keeps different input tuples distinct.
    data = "".join(f"{len(value)}:{value}" for value in values)
    return sha256(data.encode("utf-8")).hexdigest()


def _version(proposition: PriorProposition) -> PropositionVersion:
    return PropositionVersion(proposition_id=proposition.proposition_id, version_id=proposition.version_id)


def _contains(interval: EffectiveInterval, at: date | datetime) -> bool:
    if isinstance(at, datetime) and at.utcoffset() is None:
        raise ReplayInputError("effective_time_requires_offset")
    return (interval.start is not None and type(interval.start) is type(at)
            and interval.start <= at and (interval.end is None or at < interval.end))


def _intersection(left: EffectiveInterval, right: EffectiveInterval) -> EffectiveInterval | None:
    if left.start is None or right.start is None or not left.overlaps(right):
        return None
    ends = tuple(end for end in (left.end, right.end) if end is not None)
    return EffectiveInterval(precision=left.precision, start=max(left.start, right.start),
                             end=min(ends) if ends else None)


def _subtract(interval: EffectiveInterval, removed: EffectiveInterval) -> tuple[EffectiveInterval, ...]:
    """Subtract a bound intersection, retaining both half-open remainders."""
    if interval.precision != "timestamp" or interval.start is None or removed.start is None:
        return ()
    remaining = []
    if interval.start < removed.start:
        remaining.append(EffectiveInterval(precision="timestamp", start=interval.start, end=removed.start))
    if removed.end is not None and (interval.end is None or removed.end < interval.end):
        remaining.append(EffectiveInterval(precision="timestamp", start=removed.end, end=interval.end))
    return tuple(remaining)


def _span_matches(span: SourceSpan, message: SourceMessage) -> bool:
    return span.end <= len(message.text) and message.text[span.start:span.end] == span.quote


def _evidence_matches(item: EvidenceReference, message: SourceMessage) -> bool:
    return (
        (item.scope, item.source_id, item.revision, item.digest, item.source_class, item.actor_id, item.origin)
        == (message.scope, message.source_id, message.revision, message.digest, message.source_class,
            message.actor_id, message.origin)
        and item.span is not None and _span_matches(item.span, message)
    )


def _lookup_identity(item: EntityRecord, key: EntityLookupKey) -> bool:
    return key.distinguishing_key is not None and (item.issuer_namespace, item.distinguishing_key) == (
        key.issuer_namespace, key.distinguishing_key,
    )


def _identifier_span(key: str, mention: SourceSpan, clause: SourceSpan) -> SourceSpan | None:
    candidates = tuple(SourceSpan(start=clause.start + part.start(), end=clause.start + part.end(), quote=key)
                       for part in re.finditer(rf"(?<!\w){re.escape(key)}(?!\w)", clause.quote))
    within_mention = tuple(item for item in candidates if mention.start <= item.start and item.end <= mention.end)
    choices = within_mention or candidates
    return choices[0] if len(choices) == 1 else None


def _key_matches(item: PriorProposition, key: PropositionKey) -> bool:
    if key.slot is not None:
        return item.slot == key.slot and item.slot_anchor_id == key.anchor_id
    return (item.subject_id == key.anchor_id and item.predicate == key.predicate
            and (key.value is None or item.object == key.value))


def _prior_orientation_matches(item: PriorProposition, orientation: SlotAnchor | None) -> bool:
    if orientation is None:
        return False
    subject = EntityReference(kind="canonical", entity_id=item.subject_id)
    anchor, value = (subject, item.object) if orientation == "subject" else (item.object, subject)
    return isinstance(anchor, EntityReference) and (anchor.entity_id, value) == (item.slot_anchor_id, item.slot_value)


class _Context:
    def __init__(self, graph: ReplayGraph, cut: _KnowledgeCut, profile: ReplayProfile, token: str, *,
                 target_receipt: SourceReceipt | None = None, family: str | None = None,
                 snapshot_is_current: Callable[[], bool] = lambda: True) -> None:
        self.graph = graph
        self.cut = cut
        self.profile = profile
        self.snapshot_is_current = snapshot_is_current
        recovered_receipts = {entry.receipt for entry in graph._evidence if cut.includes(
            entry.cursor, entry.known_at, entry.ordinal,
        )}
        self.deliveries = {
            item.receipt: item for item in graph.deliveries
            if cut.includes(item.cursor, item.known_at, item.knowledge_ordinal)
            and item.outcome is not None
            and (item.outcome.source.source_diagnostics.reason != "source_processing_unauthorized"
                 or item.receipt == target_receipt or item.receipt in recovered_receipts)
        }
        purpose = "conversation_evidence" if family is None else "withheld_reassessment"
        self.request = ContextRequest(graph.scope, profile.principal, purpose, graph._prefix(cut.cursor), token,
                                      tuple(self.deliveries), cut.cursor, cut.cutoff, cut.ordinal,
                                      target_receipt, family)
        grant, status = self._authorize()
        self.grant: ContextGrant | None = grant
        self.status: Literal["complete"] | _ContextFailure = status
        self.fetched: set[SourceReceipt] = set()
        self.coverage_limit: _ContextLimit | None = None
        self.limited_receipts = {receipt for receipt, delivery in self.deliveries.items()
                                 if delivery.outcome is not None and any(
                                     failure.reason == "source_evidence_coverage_limit"
                                     for failure in delivery.outcome.failures
                                 )}

    def proof_receipts(self, evidence: Iterable[EvidenceReference]) -> tuple[SourceReceipt, ...]:
        visible: dict[tuple[str, str, str, str | None], SourceReceipt] = {
            (receipt.source.scope, receipt.source.source_id, receipt.source.revision, receipt.source.digest): receipt
            for receipt in self.deliveries
        }
        keys = tuple(dict.fromkeys((item.scope, item.source_id, item.revision, item.digest) for item in evidence))
        if any(key not in visible for key in keys):
            raise _Withheld("prior_sources_not_authorized")
        return tuple(visible[key] for key in keys)

    def reserve(self, receipts: Iterable[SourceReceipt], *, recorded_evidence: bool = False) -> _ContextLimit | None:
        selected = set(receipts)
        if self.grant is None or not selected.issubset(self.grant.allowed_sources):
            return "prior_sources_not_authorized"
        if len(self.fetched | selected) > _MAX_PRIOR_DELIVERIES:
            self.coverage_limit = "prior_delivery_coverage_limit"
            return "prior_delivery_coverage_limit"
        if recorded_evidence and selected & self.limited_receipts:
            self.coverage_limit = "source_evidence_coverage_limit"
            return "source_evidence_coverage_limit"
        self.fetched.update(selected)
        return None

    def require_evidence(self, named: Iterable[EvidenceReference]) -> None:
        if not self.current():
            raise _Withheld("prior_sources_not_authorized")
        if reason := self.reserve(self.proof_receipts(named)):
            raise _Withheld(reason)

    def _authorize(self) -> tuple[ContextGrant | None, Literal["complete"] | _ContextFailure]:
        if not self.snapshot_is_current():
            return None, "stale"
        grant = self.profile.context_authorize(self.request)
        if grant is None or not self.profile.principal:
            return None, "denied"
        if not isinstance(grant, ContextGrant) or not isinstance(grant.allowed_sources, frozenset):
            return None, "unavailable"
        if grant.request != self.request:
            return None, "stale"
        if not grant.allowed_sources.issubset(self.deliveries):
            return None, "unavailable"
        return grant, "complete"

    def current(self) -> bool:
        return self.grant is not None and self._authorize()[0] == self.grant

    @staticmethod
    def _matches(entry: _EvidenceEntry, key: ContextKey) -> bool:
        if key.kind == "reply":
            return key.value == entry.receipt
        statement = entry.item.statement if entry.item is not None else None
        if statement is None:
            return False
        if key.kind == "asset":
            return key.value == statement.asset_key
        if key.kind == "slot":
            return key.value in {statement.booking_key, statement.card_key}
        return statement.actor is not None and key.value == statement.actor.actor_id

    def fetch(self, keys: tuple[ContextKey, ...]) -> tuple[ContextRow, ...]:
        def empty(status: _ContextFailure) -> tuple[ContextRow, ...]:
            return tuple(ContextRow(key, status, self.request.prefix_id, self.request.snapshot_token) for key in keys)

        grant = self.grant
        if grant is None:
            return empty(self.status if self.status != "complete" else "unavailable")
        fresh, status = self._authorize()
        if fresh != grant:
            return empty("denied" if status == "complete" else status)
        visible = tuple(entry for entry in self.graph._evidence
                        if self.cut.includes(entry.cursor, entry.known_at, entry.ordinal))
        by_key = tuple(tuple(entry for entry in visible if self._matches(entry, key)) for key in keys)
        requested = {key.value for key in keys if key.kind == "reply" and isinstance(key.value, SourceReceipt)
                     and key.value in grant.allowed_sources}
        for key, entries in zip(keys, by_key, strict=True):
            if key.kind == "reply" and key.value not in grant.allowed_sources:
                continue
            for entry in entries:
                if entry.receipt in grant.allowed_sources:
                    requested.add(entry.receipt)
                    if entry.original_receipt in grant.allowed_sources:
                        requested.add(entry.original_receipt)
        if reason := self.reserve(requested, recorded_evidence=True):
            return tuple(ContextRow(key, "denied", self.request.prefix_id, self.request.snapshot_token)
                         if key.kind == "reply" and key.value not in grant.allowed_sources
                         else ContextRow(key, "incomplete", self.request.prefix_id, self.request.snapshot_token,
                                         reason=reason) for key in keys)
        rows = []
        for key, entries in zip(keys, by_key, strict=True):
            if key.kind == "reply" and key.value not in grant.allowed_sources:
                rows.append(ContextRow(key, "denied", self.request.prefix_id, self.request.snapshot_token))
                continue
            if (key.kind != "reply" and self.limited_receipts & grant.allowed_sources
                    or any(entry.receipt in self.limited_receipts for entry in entries)):
                rows.append(ContextRow(key, "incomplete", self.request.prefix_id, self.request.snapshot_token,
                                       reason="source_evidence_coverage_limit"))
                continue
            if any(entry.receipt not in grant.allowed_sources
                   or entry.original_receipt is not None and entry.original_receipt not in grant.allowed_sources
                   for entry in entries):
                rows.append(ContextRow(key, "incomplete", self.request.prefix_id, self.request.snapshot_token,
                                       reason="prior_sources_not_authorized"))
                continue
            items = {entry.item.occurrence_id: entry for entry in entries if entry.item is not None}
            bindings = tuple((entry.item, entry.receipt) for entry in items.values() if entry.item is not None)
            if any(item.source != receipt.source or not all(
                _span_matches(span, self.deliveries[receipt].message) for span in item.spans
            ) for item, receipt in bindings):
                rows.append(ContextRow(key, "unavailable", self.request.prefix_id, self.request.snapshot_token))
                continue
            rows.append(ContextRow(key, "complete", self.request.prefix_id, self.request.snapshot_token,
                                   tuple(item for item, _ in bindings), tuple(receipt for _, receipt in bindings),
                                   tuple(entry.forward for entry in entries if entry.forward is not None)))
        fresh, status = self._authorize()
        if fresh != grant:
            return empty("denied" if status == "complete" else status)
        return tuple(rows)


class _Reader:
    def __init__(self, graph: ReplayGraph, message: SourceMessage, clock: Callable[[], datetime], *,
                 profile: ReplayProfile | None = None, snapshot_ttl: timedelta = _SNAPSHOT_TTL) -> None:
        self._graph = graph
        self._clock = clock
        self._message = message
        self._cut = graph._cut()
        self.as_of = _position(graph, message.observed_at)
        self._profile = profile
        self._snapshot_ttl = snapshot_ttl
        self.reassessment: _Context | None = None
        self.coverage_reason: str | None = None
        self.snapshot: GraphSnapshot | None = None
        self.identity: tuple[IdentityCoverage, ...] = ()
        self.propositions: tuple[PropositionCoverage, ...] = ()

    def audit(self) -> ReadAudit:
        return ReadAudit(self.snapshot, self._cut.cursor, self.as_of, self.identity, self.propositions,
                         self._graph.prefix_id, self._cut.ordinal)

    def open_snapshot(self, *, scope: str, as_of: datetime) -> GraphSnapshot:
        if scope != self._graph.scope or scope != self._message.scope or as_of != self.as_of:
            raise OSError("snapshot_knowledge_binding_mismatch")
        if self.snapshot is not None:
            self._check(self.snapshot)
            return self.snapshot
        now = self._clock()
        if now.utcoffset() is None:
            raise OSError("snapshot_clock_requires_offset")
        token = _stable(scope, self._graph._view_id(self._cut), self.as_of.isoformat(),
                        now.isoformat(), self._message.model_dump_json())
        self.snapshot = GraphSnapshot(scope=scope, token=f"replay:{token}", expires_at=now + self._snapshot_ttl)
        return self.snapshot

    def context(self, *, target: SourceReceipt | None = None, family: str | None = None) -> _Context | None:
        if self._profile is None:
            return None
        try:
            snapshot = self.snapshot or self.open_snapshot(scope=self._graph.scope, as_of=self.as_of)
        except OSError:
            return None

        def current() -> bool:
            now = self._clock()
            return self.snapshot == snapshot and now.utcoffset() is not None and now < snapshot.expires_at

        return _Context(self._graph, self._cut, self._profile, snapshot.token,
                        target_receipt=target, family=family, snapshot_is_current=current)

    def _check(self, snapshot: GraphSnapshot) -> None:
        now = self._clock()
        if snapshot != self.snapshot or now.utcoffset() is None or snapshot.expires_at <= now:
            raise OSError("stale_or_expired_replay_snapshot")

    def _allows_prior(self, evidence: Iterable[EvidenceReference]) -> bool:
        if self.reassessment is None:
            return True
        try:
            self.reassessment.require_evidence(evidence)
        except _Withheld as error:
            self.coverage_reason = str(error)
            return False
        return True

    def resolve_entities(self, *, snapshot: GraphSnapshot, keys: tuple[EntityLookupKey, ...]) -> IdentityRead:
        self._check(snapshot)
        self.identity = tuple(IdentityCoverage(key=key, status="complete", matches=tuple(
            IdentityMatch(entity_id=item.entity_id, scope=snapshot.scope, matched_identifier=item.distinguishing_key,
                          match_kind="identifier", verified=True, issuer_namespace=item.issuer_namespace,
                          identity_evidence=tuple(dict.fromkeys((item.evidence, item.key_evidence))),
                          existence=PriorAssessment(status="supported", evidence=(item.evidence,)))
            for item in self._graph.entities
            if _lookup_identity(item, key) and item.cursor <= self._cut.cursor
            and item.knowledge_ordinal <= self._cut.ordinal
            and self._graph._evidence_visible(item.evidence, self._cut)
            and self._graph._identity_evidence_visible(item.key_evidence, item, self._cut)
        )) for key in keys)
        self.identity = tuple(
            row if self._allows_prior(item for match in row.matches for item in match.identity_evidence)
            else IdentityCoverage(key=row.key, status="incomplete")
            for row in self.identity
        )
        return IdentityRead(scope=snapshot.scope, token=snapshot.token, rows=self.identity)

    def read_propositions(self, *, snapshot: GraphSnapshot, keys: tuple[PropositionKey, ...]) -> PropositionRead:
        self._check(snapshot)
        active = sorted(self._graph._active_at(self._cut), key=lambda item: (item.proposition_id, item.version_id))
        self.propositions = tuple(PropositionCoverage(key=key, status="complete", propositions=tuple(
            item for item in active if _key_matches(item, key)
        )) for key in keys)
        self.propositions = tuple(
            row if self._allows_prior(item for proposition in row.propositions for item in proposition.evidence)
            else PropositionCoverage(key=row.key, status="incomplete")
            for row in self.propositions
        )
        return PropositionRead(scope=snapshot.scope, token=snapshot.token, rows=self.propositions)


class _Withheld(ValueError):
    """A failed group check leaves other independent groups available."""


@dataclass(frozen=True)
class _BoundEffect:
    proposal: RelationshipProposal
    relationship: ResolvedRelationship
    evidence: EvidenceReference
    rule: EvidenceRule
    subject: EntityReference
    object: Endpoint
    anchor: EntityReference
    value: Endpoint
    entities: tuple[EntityRecord, ...]
    receipt: str
    supporting_spans: tuple[EvidenceReference, ...] = ()

    @property
    def slot(self) -> str | None:
        return self.relationship.source.slot


def _eligible(evidence: EvidenceReference, rule: EvidenceRule, modality: str) -> bool:
    if (evidence.scope != rule.scope or evidence.origin is None or evidence.basis == "inferred"
            or evidence.stance == "contextual" or modality not in _FACTUAL or not rule.allows_record(evidence)):
        return False
    if evidence.basis == "attributed":
        return evidence.origin.actor_id is not None and evidence.origin.source_class in rule.source_classes
    return evidence.source_class in rule.source_classes


def _origin(item: EvidenceReference) -> str | None:
    return item.origin.origin_id if item.origin is not None else None


def _matches_assertion(item: PriorProposition, bound: _BoundEffect) -> bool:
    if bound.slot is not None:
        return (item.slot, item.slot_anchor_id, item.slot_value) == (bound.slot, bound.anchor.entity_id, bound.value)
    return (item.predicate, item.subject_id, item.object) == (
        bound.proposal.predicate, bound.subject.entity_id, bound.object,
    )


def _supports(item: PriorProposition, rule: EvidenceRule) -> tuple[EvidenceReference, ...]:
    return tuple(evidence for evidence in item.evidence
                 if evidence.stance == "supporting" and _eligible(evidence, rule, item.modality))


class _Consumer:
    def __init__(self, message: SourceMessage, source: SourceStage, resolved: ResolvedStage, result: ExtractionResult,
                 audit: ReadAudit, graph: ReplayGraph, updated: ReplayGraph, qualification: QualificationPack,
                 policy: BeliefPolicy, clock: Callable[[], datetime], known_at: datetime,
                 extractor: BeliefAwareEntityExtractor, *, context: _Context | None = None,
                 profile: ReplayProfile | None = None, target_family: str | None = None,
                 context_failure: str | None = None) -> None:
        self.message = message
        self.source = source
        self.resolved = resolved
        self.result = result
        self.audit = audit
        self.before = graph
        self.graph = updated
        self.policy = policy
        self.qualification = qualification
        self.extractor = extractor
        self.clock = clock
        self.known_at = known_at
        self.context = context
        self.profile = profile
        self.release = profile.release if profile is not None else None
        self.target_family = target_family
        self.context_failure = context_failure
        self.orientations = slot_orientations(qualification)
        self.slots: dict[str, set[str | None]] = {}
        for rule in qualification.facts:
            if rule.language == message.language:
                self.slots.setdefault(rule.predicate, set()).add(rule.slot)
        for form in qualification.versioned_slots:
            if form.language == message.language:
                self.slots.setdefault(form.predicate, set()).add(form.slot)
        self.entity_rows = {row.key: row for row in audit.identity}
        self.proposition_rows = {row.key: row for row in audit.propositions}
        self.source_entities = {item.member_id: item for item in source.entities}
        self.resolved_entities = {item.member_id: item for item in resolved.entities}
        self.result_entities = {item.member_id: item for item in result.entities}
        self.relationships = {item.source.member_id: item for item in resolved.relationships}
        self.cut = graph._cut()

    def _check_view(self) -> None:
        if not self.extractor.source_processing_is_authorized(self.message):
            raise _Withheld("source_processing_unauthorized")
        if (self.source.message != self.message or self.resolved.source != self.source
                or self.result.source != SourceReference.from_message(self.message)
                or self.result.extractor_policy != self.policy.policy_id):
            raise _Withheld("source_result_binding_mismatch")
        snapshot = self.audit.snapshot
        if (snapshot is None or self.resolved.read_context != self.result.read_context
                or self.result.read_context.status == "unavailable"
                or self.result.read_context.scope != self.message.scope
                or self.result.read_context.snapshot != snapshot or snapshot.scope != self.before.scope
                or (self.audit.cursor, self.audit.cutoff, self.audit.prefix_id, self.audit.knowledge_ordinal)
                != (self.cut.cursor, _position(self.before, self.message.observed_at), self.before.prefix_id,
                    self.cut.ordinal)):
            raise _Withheld("snapshot_read_binding_mismatch")
        now = self.clock()
        if now.utcoffset() is None or snapshot.expires_at <= now:
            raise _Withheld("graph_snapshot_expired")

    def _entity(self, member_id: str, reference: Endpoint, clause: SourceSpan, created: list[EntityRecord], *,
                affiliation: OrganizationAffiliation | None = None) -> Endpoint:
        item = self.source_entities.get(member_id)
        entity = self.resolved_entities.get(member_id)
        if (item is None or entity is None or self.result_entities.get(member_id) != entity
                or item.span != entity.span or not _span_matches(item.span, self.message)):
            raise _Withheld("entity_occurrence_unbound")
        citation = source_evidence(self.message, member_id, item.span)
        if entity.evidence != (citation,):
            raise _Withheld("entity_evidence_unbound")
        if isinstance(reference, ScalarValue):
            if item.literal != reference or entity.literal != reference:
                raise _Withheld("scalar_occurrence_unbound")
            return reference
        if item.distinguishing_key is None or entity.reference != reference:
            raise _Withheld("entity_discriminator_unbound")
        if affiliation is None:
            key_span = _identifier_span(item.distinguishing_key, item.span, clause)
            if key_span is None:
                raise _Withheld("entity_discriminator_occurrence_unbound")
            key_evidence = source_evidence(self.message, member_id, key_span)
            name = item.span.quote
        else:
            if (affiliation.actor_id != self.message.actor_id
                    or not affiliation.is_known_at(self.before.scope, self.message.observed_at)
                    or (item.issuer_namespace, item.distinguishing_key) != (
                        affiliation.issuer_namespace, affiliation.organization_id,
                    )):
                raise _Withheld("organization_affiliation_unbound")
            key_evidence = affiliation.evidence
            name = affiliation.organization_name
        key = identity_key(item)
        if entity.issuer_namespace != key.issuer_namespace:
            raise _Withheld("entity_issuer_unbound")
        row = self.entity_rows.get(key)
        if row is None or row.status != "complete":
            raise _Withheld("entity_lookup_not_complete")
        if reference.kind == "canonical":
            matches = tuple(match for match in row.matches
                            if match.scope == self.before.scope and match.verified
                            and match.match_kind == "identifier" and match.matched_identifier == key.distinguishing_key
                            and match.issuer_namespace == key.issuer_namespace
                            and match.identity_evidence and any(
                                item.entity_id == match.entity_id and _lookup_identity(item, key)
                                and all(self.before._identity_evidence_visible(evidence, item, self.cut)
                                        for evidence in match.identity_evidence)
                                for item in self.before.entities
                            ))
            if (entity.disposition != "link" or len(matches) != 1 or matches[0].entity_id != reference.entity_id
                    or entity.identity_evidence != matches[0].identity_evidence):
                raise _Withheld("canonical_lookup_binding_mismatch")
            return reference
        if row.matches or entity.disposition != "create" or reference.entity_id != prospective_identity(self.before.scope, key):
            raise _Withheld("prospective_lookup_binding_mismatch")
        namespace = key.issuer_namespace
        identity_parts = ((self.before.scope, item.distinguishing_key) if namespace is None else
                          (self.before.scope, namespace, item.distinguishing_key))
        canonical = EntityReference(kind="canonical", entity_id=f"entity:{_stable(*identity_parts)}")
        prior = next((entry for entry in self.graph.entities if entry.entity_id == canonical.entity_id), None)
        if prior is not None and prior.knowledge_ordinal <= self.before.knowledge_ordinal:
            raise _Withheld("prospective_identity_outside_knowledge_cut")
        if prior is None and not any(entry.entity_id == canonical.entity_id for entry in created):
            created.append(EntityRecord(canonical.entity_id, item.distinguishing_key, name,
                                        item.proposed_type, citation, key_evidence, self.graph.cursor,
                                        item.issuer_namespace, affiliation, self.graph.knowledge_ordinal))
        return canonical

    def _comparisons(self, relationship: ResolvedRelationship, proposal: RelationshipProposal,
                     anchor: EntityReference, entities: list[EntityRecord]) -> None:
        key = relationship.comparison_key
        if key is None:
            if (relationship.prior or proposal.compared
                    or not any(item.entity_id == anchor.entity_id for item in (*entities, *self.graph.entities)
                               if item.knowledge_ordinal == self.graph.knowledge_ordinal)):
                raise _Withheld("prospective_anchor_lookup_unproven")
            return
        row = self.proposition_rows.get(key)
        active = self.before._active_at(self.cut)
        if (key.anchor_id != anchor.entity_id or key.interval != proposal.interval
                or key.slot != relationship.source.slot
                or key.slot is None and key.predicate != proposal.predicate
                or key.value is not None and key.value != relationship.object
                or row is None or row.status != "complete" or row.propositions != relationship.prior
                or tuple(_version(item) for item in row.propositions) != proposal.compared
                or any(item not in active or not _key_matches(item, key)
                       or key.slot is not None
                       and not _prior_orientation_matches(item, self.orientations.get((key.slot, item.predicate)))
                       for item in row.propositions)):
            raise _Withheld("proposition_lookup_binding_mismatch")

    def prepare(self, proposal: RelationshipProposal) -> _BoundEffect:
        self._check_view()
        relationship = self.relationships.get(proposal.member_id)
        if relationship is None or not relationship.endpoints_qualified or relationship.comparison_status != "complete":
            raise _Withheld("relationship_coverage_unproven")
        source = relationship.source
        if (source not in self.source.relationships or source.qualification != "qualified" or source.withdrawal
                or (proposal.span, proposal.subject, proposal.object, proposal.predicate, proposal.interval,
                    proposal.polarity, proposal.modality, proposal.basis, proposal.qualifiers, proposal.qualification,
                    proposal.attributed_to, proposal.attribution_span)
                != (source.span, relationship.subject, relationship.object, source.predicate, source.interval,
                    source.polarity, source.modality, source.basis, source.qualifiers, source.qualification,
                    relationship.attributed_to, relationship.attribution_span)
                or not all(_span_matches(span, self.message) for span in (proposal.span, *proposal.qualifiers))):
            raise _Withheld("relationship_source_binding_mismatch")
        subject_member = self.source_entities.get(source.subject_member_id)
        profile = self.qualification.conversation_proof
        needs_versioned_proof = (source.versioned_slot_proof is not None or proposal.versioned_slot_proof is not None
            or any(source.predicate == form.predicate or source.slot == form.slot for form in self.qualification.versioned_slots))
        object_member = self.source_entities.get(source.object) if isinstance(source.object, str) else None
        if (proposal.source_evidence_id != source.source_evidence_id
                or proposal.predicate in BOOKING_EVIDENCE_PREDICATES and source.source_evidence_id is None):
            raise _Withheld("source_evidence_effect_unbound")
        needs_proof = (needs_versioned_proof or source.source_evidence_id is not None
                       or source.conversation_proof is not None or proposal.conversation_proof is not None
                       or subject_member is not None and subject_member.issuer_namespace is not None
                       or profile is not None and (
                           any(form.predicate == source.predicate for form in profile.forms)
                           or any(measure.predicate == source.predicate
                                  for form in profile.organization_counts for measure in form.measures)
                       ))
        if needs_proof and (subject_member is None or proposal.conversation_proof != source.conversation_proof
                or proposal.versioned_slot_proof != source.versioned_slot_proof
                or needs_versioned_proof and source.versioned_slot_proof is None
                or not self.extractor.source_proof_is_current(
                    self.message, self.qualification, self.policy, subject_member, source, object_entity=object_member,
                )):
            raise _Withheld("versioned_slot_proof_unverified" if needs_versioned_proof else "conversation_proof_unverified")
        proof = source.versioned_slot_proof
        if proof is not None and proof.predecessor is not None:
            previous = self.source_entities.get(source.corrects_member_id or "")
            typed = ScalarValue(kind="versioned_datetime", value=proof.predecessor)
            if (previous is None or previous.span != proof.previous_revision or previous.literal != typed
                    or relationship.corrects != typed):
                raise _Withheld("versioned_slot_predecessor_unbound")
        expected = source_evidence(self.message, proposal.member_id, proposal.span, relationship=source)
        rule = self.policy.for_key(self.before.scope, source.slot or proposal.predicate)
        if self.profile is not None and (self.message.origin is not None and self.message.origin.actor_id not in (
            self.message.actor_id, None,
        ) or any(item.forwarded == self.result.source for item in self.profile.forward_quotes)):
            raise _Withheld("forwarded_source_is_context_only")
        if (rule is None or proposal.evidence != (expected,) or expected not in proposal.assessment.supporting
                or not _eligible(expected, rule, proposal.modality)):
            raise _Withheld("ineligible_source_evidence")
        if source.basis == "attributed" and (
            source.attributed_to_member_id is None or relationship.attributed_to is None
            or relationship.attributed_to.kind != "canonical" or expected.origin is None
            or relationship.attributed_to.entity_id != expected.origin.actor_id
            or self._entity(source.attributed_to_member_id, relationship.attributed_to, source.span, []) != proposal.attributed_to
        ):
            raise _Withheld("attributed_origin_unbound")

        declared = self.slots.get(proposal.predicate, {None})
        if declared != {source.slot} or (source.slot is not None
            and self.orientations.get((source.slot, proposal.predicate)) != source.slot_anchor
        ):
            raise _Withheld("slot_orientation_unproven")
        created: list[EntityRecord] = []
        conversation_proof = source.conversation_proof
        subject = self._entity(source.subject_member_id, proposal.subject, source.span, created,
                               affiliation=conversation_proof.affiliation if conversation_proof is not None else None)
        object_ = (self._entity(source.object, proposal.object, source.span, created)
                   if isinstance(source.object, str) else source.object)
        anchor, value = (object_, subject) if source.slot is not None and source.slot_anchor == "object" else (subject, object_)
        if not isinstance(subject, EntityReference) or not isinstance(anchor, EntityReference):
            raise _Withheld("slot_anchor_unbound")
        self._comparisons(relationship, proposal, anchor, created)

        replaced = relationship.corrects.model_dump_json() if relationship.corrects is not None else ""
        receipt = _stable(self.before.scope, self.message.source_id, self.message.revision, self.message.digest,
                          source.slot or proposal.predicate, anchor.entity_id, value.model_dump_json(),
                          proposal.polarity, proposal.modality, proposal.interval.model_dump_json(), replaced,
                          *(span.model_dump_json() for span in (proposal.span, *proposal.qualifiers)))
        supporting_spans = ()
        if proposal.predicate == BOOKING_EVIDENCE_PREDICATES[1]:
            days = tuple(role.span for item in self.result.source_evidence
                         if item.occurrence_id == proposal.source_evidence_id and item in self.source.source_evidence
                         for role in item.roles if role.role == "day" and role.span in proposal.qualifiers)
            if len(days) != 1:
                raise _Withheld("booking_calendar_citation_missing")
            if not _inside(days[0], proposal.span):
                supporting_spans = (source_evidence(
                    self.message, f"{proposal.member_id}:day", days[0], relationship=source,
                ),)
        return _BoundEffect(proposal, relationship, expected, rule, subject, object_, anchor, value,
                            tuple(created), receipt, supporting_spans)

    def _target(self, target: PropositionVersion | None, bound: _BoundEffect) -> PriorProposition:
        if target is None or target not in bound.proposal.compared:
            raise _Withheld("version_target_not_read")
        eligible = tuple(item for item in bound.relationship.prior if _version(item) == target
                         and item.scope == self.before.scope and item.applicable(self.message.observed_at)
                         and item.interval.overlaps(bound.proposal.interval) and item.status == "supported"
                         and _supports(item, bound.rule))
        if len(eligible) != 1:
            raise _Withheld("version_target_not_applicable")
        if eligible[0] not in self.graph.propositions:
            raise _Withheld("stale_version_target")
        if bound.relationship.source.versioned_slot_proof is not None and (
            self._overlapping_slot(bound) != eligible or eligible[0].predicate != bound.proposal.predicate
            or not eligible[0].interval.includes_timestamp(self.message.observed_at)
        ):
            raise _Withheld("versioned_slot_predecessor_conflict")
        return eligible[0]

    def _overlapping_slot(self, bound: _BoundEffect) -> tuple[PriorProposition, ...]:
        # A delayed record cannot overwrite a head that is already published,
        # even when it was outside that record's known-at read.
        return tuple(item for item in self.graph.propositions if item.scope == self.before.scope
                     and item.slot == bound.slot and item.slot_anchor_id == bound.anchor.entity_id
                     and item.interval.overlaps(bound.proposal.interval))

    def _new(self, bound: _BoundEffect) -> PriorProposition:
        proposal = bound.proposal
        return PriorProposition(proposition_id=f"proposition:{bound.receipt}", version_id=f"version:{bound.receipt}",
                                scope=self.before.scope, subject_id=bound.subject.entity_id,
                                predicate=proposal.predicate, object=bound.object,
                                polarity=proposal.polarity, modality=proposal.modality, status="supported",
                                interval=proposal.interval, evidence=(bound.evidence, *bound.supporting_spans),
                                slot=bound.slot, slot_anchor_id=bound.anchor.entity_id if bound.slot else None,
                                slot_value=bound.value if bound.slot else None, lifecycle_start=self.message.observed_at)

    def _publish(self, bound: _BoundEffect, operation: _Operation, proposition: PriorProposition,
                 predecessor: PriorProposition | None) -> AdmittedEffect:
        lineage = _version(predecessor) if predecessor is not None else None
        versions = self.graph._versions
        if predecessor is not None:
            versions = tuple(replace(item, retirement_cursor=self.graph.cursor, retirement_time=self.message.observed_at,
                                     retirement_ordinal=self.graph.knowledge_ordinal, retired_known_at=self.known_at)
                             if item.proposition == predecessor else item for item in versions)
        if predecessor is not None and operation == "correct":
            overlap = _intersection(predecessor.interval, proposition.interval)
            if overlap is None:
                raise _Withheld("correction_interval_unbound")
            for interval in _subtract(predecessor.interval, overlap):
                remainder = PriorProposition.model_validate({
                    **predecessor.model_dump(), "interval": interval.model_dump(),
                    "version_id": f"version:{_stable(bound.receipt, interval.model_dump_json())}",
                    "lifecycle_start": self.message.observed_at,
                })
                versions += (_Version(remainder, self.graph.cursor, self.known_at, self.graph.knowledge_ordinal, lineage),)
        versions += (_Version(proposition, self.graph.cursor, self.known_at, self.graph.knowledge_ordinal, lineage),)
        entities_by_id = {entry.entity_id: entry for entry in self.graph.entities}
        for entry in bound.entities:
            if entities_by_id.setdefault(entry.entity_id, entry) != entry:
                raise _Withheld("atomic_entity_binding_conflict")
        self.graph = replace(self.graph, entities=tuple(entities_by_id.values()), _versions=versions,
                             _receipts=self.graph._receipts | {bound.receipt})
        return AdmittedEffect(bound.proposal.member_id, operation, proposition, predecessor)

    def admit(self, bound: _BoundEffect) -> AdmittedEffect:
        self._check_view()
        proposal = bound.proposal
        source = bound.relationship.source
        if bound.receipt in self.graph._receipts:
            raise _Withheld("effect_already_applied")
        if proposal.disposition == "add":
            if source.correction or proposal.assessment.projected_status != "supported":
                raise _Withheld("ordinary_add_not_supported")
            if source.versioned_slot_proof is not None and self._overlapping_slot(bound):
                raise _Withheld("versioned_slot_already_defined")
            if any(_matches_assertion(item, bound) and item.polarity == proposal.polarity
                   and (item.interval == proposal.interval or item.interval.overlaps(proposal.interval))
                   for item in self.graph.propositions):
                raise _Withheld("equivalent_assertion_already_active")
            return self._publish(bound, "add", self._new(bound), None)
        if proposal.disposition == "attach_evidence":
            prior = self._target(proposal.attachment_target, bound)
            if (source.correction or proposal.assessment.projected_status != "supported"
                    or not _matches_assertion(prior, bound) or prior.polarity != proposal.polarity):
                raise _Withheld("attachment_intent_mismatch")
            if any(_origin(item) == _origin(bound.evidence) for item in prior.evidence):
                raise _Withheld("origin_already_recorded")
            attached = PriorProposition.model_validate({
                **prior.model_dump(), "version_id": f"version:{bound.receipt}",
                "evidence": tuple(item.model_dump() for item in (*prior.evidence, bound.evidence, *bound.supporting_spans)),
                "lifecycle_start": self.message.observed_at,
            })
            return self._publish(bound, "attach_evidence", attached, prior)
        if proposal.disposition == "correct":
            prior = self._target(proposal.correction_target, bound)
            old_value = prior.slot_value if bound.slot is not None else prior.object
            if (not source.correction or source.corrects_member_id is None or bound.relationship.corrects is None
                    or self.message.actor_id not in bound.rule.correction_actors
                    or (proposal.basis, proposal.modality, proposal.polarity) != ("direct", "asserted", "positive")
                    or prior.polarity != "positive"
                    or old_value != bound.relationship.corrects or old_value == bound.value
                    or self._entity(source.corrects_member_id, bound.relationship.corrects, source.span, []) != old_value
                    or (bound.slot is not None and (prior.slot, prior.slot_anchor_id) != (bound.slot, bound.anchor.entity_id))
                    or bound.slot is None
                    and (prior.subject_id, prior.predicate) != (bound.subject.entity_id, proposal.predicate)):
                raise _Withheld("correction_target_or_authority_unverified")
            if any(_origin(item) == _origin(bound.evidence) for item in prior.evidence):
                raise _Withheld("origin_already_recorded")
            return self._publish(bound, "correct", self._new(bound), prior)
        raise _Withheld("review_has_no_admitted_effect")


    def _opposing_sides(self, bound: _BoundEffect, sources: tuple[_BoundEffect, ...]) -> tuple[AssertionSide, ...]:
        proposal = bound.proposal
        sides = []
        for prior in bound.relationship.prior:
            value = prior.slot_value if bound.slot is not None else prior.object
            if (value is None or not prior.applicable(self.message.observed_at)
                    or not _opposes(bound, value, prior.polarity)
                    or not proposal.interval.overlaps(prior.interval)):
                continue
            for evidence in _supports(prior, bound.rule):
                if evidence in proposal.assessment.opposing:
                    sides.append(AssertionSide(_version(prior), value, prior.polarity, prior.interval, evidence))
        for sibling in sources:
            sibling_proposal = sibling.proposal
            if (sibling.proposal.member_id != proposal.member_id and not sibling.relationship.source.correction
                    and sibling.anchor == bound.anchor
                    and (sibling.slot or sibling_proposal.predicate) == (bound.slot or proposal.predicate)
                    and sibling.evidence in proposal.assessment.opposing
                    and proposal.interval.overlaps(sibling_proposal.interval)
                    and _opposes(bound, sibling.value, sibling_proposal.polarity)):
                sides.append(AssertionSide(None, sibling.value, sibling_proposal.polarity,
                                           sibling_proposal.interval, sibling.evidence))
        return tuple(sides)

    def _open_disputes(self, bound: _BoundEffect, sources: tuple[_BoundEffect, ...]) -> None:
        proposal = bound.proposal
        if (bound.relationship.source.correction or proposal.disposition != "review"
                or proposal.assessment.reason == "source_version_already_applied"
                or proposal.assessment.projected_status != "disputed"):
            return
        slot = bound.slot or proposal.predicate
        asserted = AssertionSide(None, bound.value, proposal.polarity, proposal.interval, bound.evidence)
        records = {item.dispute_id: item for item in self.graph.disputes}
        for prior in self._opposing_sides(bound, sources):
            interval = _intersection(prior.interval, asserted.interval)
            if interval is None or _origin(prior.evidence) == _origin(asserted.evidence):
                continue
            sides = sorted((_assertion_key(prior), _assertion_key(asserted)))
            dispute_id = f"dispute:{_stable(self.before.scope, slot, bound.anchor.entity_id, *sides)}"
            records.setdefault(dispute_id, DisputeRecord(dispute_id, self.before.scope, slot, bound.anchor.entity_id,
                                                         interval, prior, asserted, self.graph.cursor,
                                                         self.known_at, self.graph.knowledge_ordinal))
        self.graph = replace(self.graph, disputes=tuple(records.values()))

    def _lineage(self, target: PriorProposition) -> frozenset[PropositionVersion]:
        # Only versions of the same assertion qualify. A correction's successor has its own ID.
        previous = {_version(item.proposition): item.predecessor for item in self.graph._versions}
        lineage = set()
        version: PropositionVersion | None = _version(target)
        while version is not None and version.proposition_id == target.proposition_id and version not in lineage:
            lineage.add(version)
            version = previous.get(version)
        return frozenset(lineage)

    def _resolve_disputes(self, effect: AdmittedEffect) -> None:
        predecessor = effect.predecessor
        if effect.disposition != "correct" or predecessor is None:
            return
        successor = effect.proposition
        slot = successor.slot or successor.predicate
        anchor = successor.slot_anchor_id or successor.subject_id
        new_value = successor.slot_value if successor.slot is not None else successor.object
        lineage = self._lineage(predecessor)
        effect_interval = _intersection(predecessor.interval, successor.interval)
        if effect_interval is None:
            return
        resolved = []
        for item in self.graph.disputes:
            interval = _intersection(item.interval, effect_interval)
            if (interval is not None and item.slot == slot and item.anchor_id == anchor
                    and ((item.prior.proposition in lineage and item.asserted.value == new_value
                          and item.asserted.polarity == successor.polarity)
                         or (item.asserted.proposition in lineage and item.prior.value == new_value
                             and item.prior.polarity == successor.polarity))):
                entry = DisputeResolution(self.graph.cursor, self.known_at, interval, _version(successor),
                                          self.graph.knowledge_ordinal)
                item = replace(item, resolutions=(*item.resolutions, entry))
            resolved.append(item)
        self.graph = replace(self.graph, disputes=tuple(resolved))

    def _booking_chain(self, booking: PriorProposition) -> tuple[PriorProposition, ...]:
        versions = {(item.proposition.proposition_id, item.proposition.version_id): item
                    for item in self.before._versions
                    if self.cut.includes(item.cursor, item.known_at, item.knowledge_ordinal)}
        chain = [booking]
        current = (booking.proposition_id, booking.version_id)
        seen = {current}
        while (record := versions.get(current)) is not None and record.predecessor is not None:
            parent_key = (record.predecessor.proposition_id, record.predecessor.version_id)
            parent = versions.get(parent_key)
            if parent is None or parent_key in seen:
                raise _Withheld("release_booking_lineage_unbound")
            seen.add(parent_key)
            chain.append(parent.proposition)
            current = parent_key
        return tuple(chain)

    def _release_booking(self, signed: SourceEvidence, asset: EntityReference, config: ReleaseAdmission,
                         context: _Context) -> tuple[PriorProposition, datetime, str]:
        statement = signed.statement
        if statement is None or statement.asset_key is None:
            raise _Withheld("release_source_applicability_unproven")
        active = tuple(item for item in self.before._active_at(self.cut)
                       if item.applicable(self.known_at) and item.interval.includes_timestamp(self.known_at)
                       and item.polarity == "positive" and item.status == "supported")
        assignments_by_booking: dict[str, list[PriorProposition]] = {}
        for item in active:
            if item.predicate == config.booking_asset_predicate:
                assignments_by_booking.setdefault(item.subject_id, []).append(item)
        assignments = {booking: entries[0] for booking, entries in assignments_by_booking.items()
                       if len(entries) == 1 and entries[0].object == asset}
        identities = {item.entity_id: item.distinguishing_key for item in self.before.entities
                      if item.issuer_namespace == config.booking_issuer_namespace
                      and item.entity_id in assignments and item.knowledge_ordinal <= self.cut.ordinal}
        potential = []
        for booking in active:
            booking_key = identities.get(booking.subject_id)
            if booking_key is None or (booking.slot != config.booking_revision_slot
                                       and booking.predicate != config.booking_delivery_predicate):
                continue
            if not (booking.applicable(self.message.observed_at)
                    and booking.interval.includes_timestamp(self.message.observed_at)):
                continue
            if not isinstance(booking.object, ScalarValue):
                continue
            if isinstance(booking.object.value, VersionedDatetime):
                delivery_at = booking.object.value.value
                revision = booking.object.value.revision
            elif isinstance(booking.object.value, datetime):
                delivery_at = booking.object.value
                revision = None
            else:
                continue
            if delivery_at.date() != statement.delivery_day:
                continue
            chain = self._booking_chain(booking)
            potential.append((booking, booking_key, delivery_at, revision, chain))
        proofs = self._read_booking_proofs(context, (
            evidence for booking, _, _, _, chain in potential
            for member in (*chain, assignments[booking.subject_id]) for evidence in member.evidence
        ), config.booking_issuer_namespace)
        candidates = []
        for booking, booking_key, delivery_at, revision, chain in potential:
            current = tuple(item.statement for item in proofs
                            if item.statement is not None and (item.statement.booking_key, item.statement.asset_key,
                                item.statement.delivery_at, item.statement.revision_number)
                            == (booking_key, statement.asset_key, delivery_at, revision)
                            and _statement_cites(booking, item))
            party = {item.statement.booked_party for item in proofs if item.statement is not None
                     and item.statement.booking_key == booking_key and item.statement.delivery_day == statement.delivery_day
                     and item.statement.booked_party is not None and _statement_cites(assignments[booking.subject_id], item)
                     and any(_statement_cites(version, item) for version in chain)}
            if (len(current) == len(party) == 1 and statement.booked_party in party
                    and current[0].booked_party in {None, statement.booked_party}):
                candidates.append((booking, delivery_at, booking_key))
        if len(candidates) != 1:
            raise _Withheld("release_booking_not_unique_or_unproven")
        booking, delivery_at, booking_key = candidates[0]
        if (statement.booking_key not in {None, booking_key}
                or statement.delivery_at not in {None, delivery_at}):
            raise _Withheld("release_booking_key_or_time_mismatch")
        return booking, delivery_at, booking_key

    def _read_booking_proofs(self, context: _Context, evidence: Iterable[EvidenceReference],
                             issuer: str) -> tuple[SourceEvidence, ...]:
        keys = tuple(ContextKey("reply", receipt) for receipt in context.proof_receipts(evidence))
        rows = context.fetch(keys)
        if len(rows) != len(keys):
            raise _Withheld("booking_context_unavailable")
        for key, row in zip(keys, rows, strict=True):
            if (row.key != key or row.status != "complete" or row.prefix_id != self.before.prefix_id
                    or row.snapshot_token != context.request.snapshot_token):
                raise _Withheld(row.reason or "booking_context_unavailable")
        return tuple(item for row in rows for item in row.items if item.statement is not None
                     and item.statement.kind == "booking" and item.statement.booking_issuer_namespace == issuer)

    def _current_reservation(self, statement: SourceStatement, config: ReleaseAdmission,
                             context: _Context) -> tuple[PriorProposition, PriorProposition]:
        subject_ids = {entity.entity_id for entity in self.before.entities
                       if entity.distinguishing_key == statement.booking_key
                       and entity.issuer_namespace == config.booking_issuer_namespace
                       and entity.knowledge_ordinal <= self.cut.ordinal}
        if len(subject_ids) != 1:
            raise _Withheld("prior_booking_identity_unproven")
        active = tuple(item for item in self.before._active_at(self.cut) if item.subject_id in subject_ids
                       and item.polarity == "positive" and item.status == "supported"
                       and item.applicable(self.known_at) and item.interval.includes_timestamp(self.known_at))
        schedules = tuple(item for item in active if item.slot == config.booking_revision_slot
                          or item.predicate == config.booking_delivery_predicate)
        assignments = tuple(item for item in active if item.predicate == config.booking_asset_predicate)
        if len(schedules) != 1 or len(assignments) != 1:
            raise _Withheld("prior_booking_not_unique")
        schedule, = schedules
        assignment, = assignments
        context.require_evidence((*schedule.evidence, *assignment.evidence))
        if not any(isinstance(assignment.object, EntityReference)
                   and entity.entity_id == assignment.object.entity_id and entity.distinguishing_key == statement.asset_key
                   and entity.knowledge_ordinal <= self.cut.ordinal for entity in self.before.entities):
            raise _Withheld("prior_booking_asset_mismatch")
        return schedule, assignment

    def _booking_correction(self, proposals: tuple[RelationshipProposal, ...]) -> tuple[AdmittedEffect, ...]:
        if self.context_failure is not None:
            raise _Withheld(self.context_failure)
        context = self.context
        profile = self.profile
        config = self.release
        if profile is None or config is None or context is None or not context.current():
            raise _Withheld("booking_correction_context_unavailable")
        witnesses = tuple(item for item in self.result.source_evidence if item.statement is not None
                          and item.statement.kind == "booking" and item.statement.previous_revision is not None
                          and item.statement.booking_issuer_namespace == config.booking_issuer_namespace
                          and self.extractor.verify_source_evidence(self.message, item))
        if len(proposals) != 2 or len(witnesses) != 1:
            raise _Withheld("booking_correction_group_incomplete")
        witness, = witnesses
        statement = witness.statement
        if statement is None or statement.revision_number is None or statement.delivery_at is None:
            raise _Withheld("booking_correction_witness_incomplete")
        pointer = next((item for item in proposals if item.disposition == "correct"), None)
        companion = next((item for item in proposals if item.predicate == profile.booking_schedule_predicate
                          and item.disposition == "add"), None)
        if pointer is None or companion is None:
            raise _Withheld("booking_correction_group_incomplete")
        corrected, scalar = (self.prepare(item) for item in (pointer, companion))
        prior, _ = self._current_reservation(statement, config, context)
        if (_version(prior) != pointer.correction_target or corrected.subject.entity_id != prior.subject_id
                or not isinstance(prior.object, ScalarValue) or not isinstance(prior.object.value, VersionedDatetime)
                or (prior.object.value.revision, prior.object.value.value, prior.object.value.value.date())
                != (statement.previous_revision, statement.previous_delivery_at, statement.delivery_day)
                or corrected.value != ScalarValue(kind="versioned_datetime", value=VersionedDatetime(
                    revision=statement.revision_number, value=statement.delivery_at,
                ))
                or scalar.value != ScalarValue(kind="datetime", value=statement.delivery_at)
                or not _inside(companion.span, witness.spans[0])):
            raise _Withheld("booking_correction_roles_unbound")
        preview = self.graph
        try:
            admitted = tuple(self.admit(item) for item in (corrected, scalar))
            if not context.current():
                raise _Withheld("booking_correction_context_unavailable")
        except _Withheld:
            self.graph = preview
            raise
        return admitted

    def preserved_bookings(self) -> tuple[PreservedBooking, ...]:
        config = self.release
        context = self.context
        if config is None or self.target_family not in {None, "booking_preserved"}:
            return ()
        witnesses = tuple(item for item in self.result.source_evidence if item.statement is not None
                          and item.statement.kind == "booking_preserved")
        outcomes = []
        for witness in witnesses:
            statement = witness.statement
            if statement is None:
                continue
            provenance = PreservedBooking(witness.occurrence_id, "unresolved", booking_key=statement.booking_key,
                                          asset_key=statement.asset_key, booked_party=statement.booked_party)
            try:
                if self.context_failure is not None:
                    raise _Withheld(self.context_failure)
                if (context is None or not context.current()
                        or statement.booking_issuer_namespace != config.booking_issuer_namespace
                        or not self.extractor.verify_source_evidence(self.message, witness)):
                    raise _Withheld("booking_preservation_context_unavailable")
                schedule, assignment = self._current_reservation(statement, config, context)
                proofs = self._read_booking_proofs(context, (*schedule.evidence, *assignment.evidence),
                                                   config.booking_issuer_namespace)
                matches = tuple(item for item in proofs if item.statement is not None
                                and (item.statement.booking_key, item.statement.asset_key, item.statement.booked_party)
                                == (statement.booking_key, statement.asset_key, statement.booked_party)
                                and any(role.role == "clock" and role.span.quote.casefold() == (statement.literal or "").casefold()
                                        for role in item.roles)
                                and _statement_cites(schedule, item) and _statement_cites(assignment, item))
                if (len(matches) != 1 or not isinstance(schedule.object, ScalarValue)
                        or not isinstance(schedule.object.value, datetime)):
                    raise _Withheld("booking_preservation_roles_unbound")
                receipt, = tuple(receipt for receipt in context.deliveries if receipt.source == matches[0].source)
                if not context.current():
                    raise _Withheld("booking_preservation_context_unavailable")
                outcomes.append(replace(provenance, status="verified", booking=_version(schedule),
                                        prior_receipt=receipt, delivery_at=schedule.object.value))
            except _Withheld as error:
                outcomes.append(replace(provenance, reason=str(error)))
        return tuple(outcomes)

    def _admit_release(self, proposals: tuple[RelationshipProposal, ...]) -> tuple[AdmittedEffect, ...]:
        config = self.release
        context = self.context
        if self.context_failure is not None:
            raise _Withheld(self.context_failure)
        if config is None or context is None or not context.current():
            raise _Withheld("release_context_unavailable")
        if len(proposals) != 2 or {item.predicate for item in proposals} != config.conditions:
            raise _Withheld("release_condition_group_incomplete")
        witnesses = tuple(item for item in self.result.source_evidence if item.statement is not None
                          and item.statement.kind == "signed_release"
                          and self.extractor.verify_source_evidence(self.message, item))
        if len(witnesses) != 1:
            raise _Withheld("release_source_applicability_unproven")
        witness = witnesses[0]
        statement = witness.statement
        if (statement is None or statement.asset_key is None or statement.card_key is None
                or statement.booked_party is None or statement.delivery_day is None):
            raise _Withheld("release_source_applicability_unproven")
        bounds = tuple(self.prepare(item) for item in proposals)
        asset = bounds[0].subject
        card = bounds[0].object
        entity_keys = {item.entity_id: item.distinguishing_key for item in self.before.entities
                       if item.knowledge_ordinal <= self.cut.ordinal}
        if (not isinstance(card, EntityReference)
                or any((item.subject, item.object) != (asset, card) or item.proposal.polarity != "positive"
                       or item.proposal.modality != "asserted" for item in bounds)
                or (entity_keys.get(asset.entity_id), entity_keys.get(card.entity_id))
                != (statement.asset_key, statement.card_key)):
            raise _Withheld("release_effect_roles_unbound")
        card_rule = self.policy.for_key(self.before.scope, config.card_predicate)
        cards = tuple(item for item in self.before._active_at(self.cut) if card_rule is not None
                      and item.predicate == config.card_predicate and item.polarity == "positive"
                      and (item.subject_id == asset.entity_id or item.object == card) and item.applicable(self.known_at)
                      and (item.interval.precision == "unknown" or item.interval.includes_timestamp(self.known_at))
                      and _supports(item, card_rule))
        context.require_evidence(evidence for item in cards for evidence in item.evidence)
        if ({item.subject_id for item in cards if item.object == card} != {asset.entity_id}
                or any(item.object != card for item in cards if item.subject_id == asset.entity_id)
                or not any(item.applicable(self.message.observed_at) for item in cards)):
            raise _Withheld("release_prior_card_unbound")
        booking, delivery_at, booking_key = self._release_booking(witness, asset, config, context)
        if not context.current() or not self.extractor.source_processing_is_authorized(self.message):
            raise _Withheld("release_context_unavailable")
        prior_graph = self.graph
        try:
            admitted = tuple(self.admit(item) for item in bounds)
            if not context.current():
                raise _Withheld("release_context_unavailable")
        except _Withheld:
            self.graph = prior_graph
            raise
        group = ReleaseGroup(SourceReceipt.from_message(self.message), witness.occurrence_id, _version(booking),
                             booking_key, statement.asset_key, statement.card_key, statement.booked_party,
                             statement.delivery_day, delivery_at, tuple(_version(item.proposition) for item in admitted),
                             self.graph.cursor, self.known_at, self.graph.knowledge_ordinal)
        self.graph = replace(self.graph, release_groups=(*self.graph.release_groups, group))
        return admitted

    def _admit_booking(self, member_id: str, proposals: tuple[RelationshipProposal, ...]) -> tuple[AdmittedEffect, ...]:
        proofs = tuple(item.statement for item in self.result.source_evidence if item.occurrence_id == member_id
                       and item.statement is not None and item.statement.kind == "booking")
        if len(proofs) != 1:
            raise _Withheld("booking_effect_witness_missing")
        proof, = proofs
        predicates = BOOKING_EVIDENCE_PREDICATES if proof.revision_number is None else BOOKING_EVIDENCE_PREDICATES[:1]
        if len(proposals) != len(predicates) or {item.predicate for item in proposals} != set(predicates):
            raise _Withheld("booking_effect_group_incomplete")
        bounds = tuple(self.prepare(item) for item in proposals)
        if any(item.subject != bounds[0].subject for item in bounds):
            raise _Withheld("booking_effect_group_scope_mismatch")
        if any(item.subject_id == bound.subject.entity_id and item.predicate == bound.proposal.predicate
               and item.object != bound.object and item.interval.overlaps(bound.proposal.interval)
               for bound in bounds for item in self.graph.propositions):
            raise _Withheld("booking_effect_group_conflict")
        preview = self.graph
        try:
            return tuple(self.admit(item) for item in bounds)
        except _Withheld:
            self.graph = preview
            raise

    def consume(self) -> tuple[ReplayGraph, tuple[AdmittedEffect, ...], tuple[EffectFailure, ...]]:
        admitted = []
        failures = []
        sources = []
        release_proposals = []
        correction_proposals = []
        booking_proposals: dict[str, list[RelationshipProposal]] = {}
        schedule_predicate = self.profile.booking_schedule_predicate if self.profile is not None else None
        initial_booking = any(item.statement is not None and item.statement.kind == "booking"
                              and item.statement.revision_number is not None and item.statement.previous_revision is None
                              for item in self.result.source_evidence)
        for proposal in self.result.relationships:
            # A review suggestion cannot be a member of an atomic proof group.
            if proposal.disposition == "review" and proposal.qualification == "unverified":
                continue
            if schedule_predicate is not None and (
                proposal.versioned_slot_proof is not None and proposal.versioned_slot_proof.predecessor is not None
                or proposal.predicate == schedule_predicate and not initial_booking
            ):
                correction_proposals.append(proposal)
                continue
            if self.release is not None and proposal.predicate in self.release.conditions:
                release_proposals.append(proposal)
                continue
            if proposal.predicate in BOOKING_EVIDENCE_PREDICATES and proposal.source_evidence_id is not None:
                booking_proposals.setdefault(proposal.source_evidence_id, []).append(proposal)
                continue
            if self.target_family is not None and self.target_family != proposal.predicate:
                continue
            actionable = proposal.disposition in {"add", "attach_evidence", "correct"}
            if not actionable and (proposal.qualification != "qualified" or proposal.basis == "inferred"
                                   or proposal.assessment.projected_status != "disputed"):
                continue
            try:
                bound = self.prepare(proposal)
                if actionable:
                    admitted.append(self.admit(bound))
                sources.append(bound)
            except _Withheld as error:
                failures.append(EffectFailure(proposal.member_id, str(error), proposal.predicate))
        # Use the same original keyed reads after every group's admission has been checked.
        for bound in sources:
            self._open_disputes(bound, tuple(sources))
        for effect in admitted:
            self._resolve_disputes(effect)
        if correction_proposals and self.target_family in {None, "booking_correction"}:
            try:
                correction = self._booking_correction(tuple(correction_proposals))
                admitted.extend(correction)
                for effect in correction:
                    self._resolve_disputes(effect)
            except _Withheld as error:
                failures.extend(EffectFailure(item.member_id, str(error), "booking_correction")
                                for item in correction_proposals)
        for member_id, proposals in booking_proposals.items():
            if self.target_family not in {None, "booking"}:
                continue
            try:
                admitted.extend(self._admit_booking(member_id, tuple(proposals)))
            except _Withheld as error:
                failures.extend(EffectFailure(item.member_id, str(error), "booking") for item in proposals)
        if release_proposals and self.target_family in {None, "release_completion"}:
            try:
                admitted.extend(self._admit_release(tuple(release_proposals)))
            except _Withheld as error:
                failures.extend(EffectFailure(item.member_id, str(error), "release_completion")
                                for item in release_proposals)
        return self.graph, tuple(admitted), tuple(failures)


def _statement_cites(proposition: PriorProposition, item: SourceEvidence) -> bool:
    return any((evidence.source_id, evidence.revision, evidence.digest)
               == (item.source.source_id, item.source.revision, item.source.digest)
               and evidence.span is not None
               and _inside(item.spans[0], evidence.span)
               for evidence in proposition.evidence)


def _opposes(bound: _BoundEffect, value: Endpoint, polarity: str) -> bool:
    proposal = bound.proposal
    if value == bound.value:
        return polarity != proposal.polarity
    return bound.slot is not None and polarity == proposal.polarity == "positive"


def _assertion_key(side: AssertionSide) -> str:
    origin = _origin(side.evidence)
    receipt = ((origin, side.evidence.origin.occurrence_id) if origin and side.evidence.origin
               else (side.evidence.source_id, side.evidence.revision))
    return _stable(*receipt,
                   side.value.model_dump_json(), side.polarity)


def _validate_message(item: SourceMessage, scope: str) -> SourceMessage:
    message = SourceMessage.model_validate(item)
    if message.scope != scope:
        raise ReplayInputError(f"source_scope_mismatch: {message.source_id}/{message.revision}")
    if not message.text or sha256(message.text.encode("utf-8")).hexdigest() != message.digest:
        raise ReplayInputError(f"source_binding_mismatch: {message.source_id}/{message.revision}")
    return message


def _position(graph: ReplayGraph, proposed: datetime) -> datetime:
    if proposed.utcoffset() is None:
        raise ReplayInputError("known_time_requires_offset")
    return max(proposed, graph.cutoff) if graph.cutoff is not None else proposed


def _forwarding_origin(message: SourceMessage) -> AttestedOrigin | None:
    if message.actor_id is None or message.source_class is None:
        return None
    identifier = _stable(message.scope, message.source_id, message.revision, message.digest)
    return AttestedOrigin(origin_id=f"forwarder:{identifier}", occurrence_id=f"forwarded:{identifier}",
                          actor_id=message.actor_id, source_class=message.source_class)


def _inside(span: SourceSpan, passage: SourceSpan) -> bool:
    return passage.start <= span.start and span.end <= passage.end


def _forwarding_entries(message: SourceMessage, mappings: tuple[ForwardQuote, ...], context: _Context | None,
                        graph: ReplayGraph) -> tuple[_EvidenceEntry, ...]:
    forwarding_origin = _forwarding_origin(message)
    if not mappings or forwarding_origin is None or context is None or not context.current():
        return ()
    current = SourceReceipt.from_message(message)
    entries = []
    originals_by_reference = {receipt.source: receipt for receipt in context.deliveries}
    keys = tuple(dict.fromkeys(ContextKey("reply", originals_by_reference[mapping.original]) for mapping in mappings
                               if mapping.original in originals_by_reference))
    rows = {row.key: row for row in context.fetch(keys)}
    if any(row.reason in {"prior_delivery_coverage_limit", "source_evidence_coverage_limit"} for row in rows.values()):
        return ()
    for mapping in mappings:
        if (mapping.original.scope != message.scope or mapping.original == mapping.forwarded
                or mapping.original_span.quote != mapping.forwarded_span.quote
                or not _span_matches(mapping.forwarded_span, message)
                or any(other is not mapping and other.forwarded_span.start < mapping.forwarded_span.end
                       and mapping.forwarded_span.start < other.forwarded_span.end for other in mappings)):
            continue
        original = originals_by_reference.get(mapping.original)
        if original is None:
            continue
        key = ContextKey("reply", original)
        row = rows.get(key)
        if row is None or row.status != "complete" or row.snapshot_token != context.request.snapshot_token:
            continue
        source = context.deliveries[original].message
        if (source.origin is None or source.origin != message.origin or source.origin.actor_id != source.actor_id
                or source.actor_id == message.actor_id or source.origin.source_class != source.source_class
                or not _span_matches(mapping.original_span, source)):
            continue
        evidence = tuple(item.occurrence_id for item, receipt in zip(row.items, row.receipts, strict=True)
                         if receipt == original and item.origin == source.origin
                         and all(_inside(span, mapping.original_span) for span in item.spans))
        forward = ForwardedEvidence(current.source, mapping.forwarded_span, forwarding_origin, original.source,
                                    mapping.original_span, evidence)
        if graph.cutoff is not None:
            entries.append(_EvidenceEntry(current, graph.cursor, graph.cutoff, graph.knowledge_ordinal,
                                          forward=forward, original_receipt=original))
    return tuple(entries) if context.current() else ()


def _record_source_evidence(extractor: BeliefAwareEntityExtractor, source: SourceStage, result: ExtractionResult,
                            graph: ReplayGraph, *, profile: ReplayProfile | None, context: _Context | None,
                            family: str | None = None) -> tuple[ReplayGraph, ExtractionResult, str | None]:
    message = source.message
    if not result.source_evidence or graph.cutoff is None:
        evidence = ()
    else:
        evidence = tuple(item for item in result.source_evidence
                         if item.source == SourceReference.from_message(message)
                         and all(_span_matches(span, message) for span in item.spans)
                         and extractor.verify_source_evidence(message, item)
                         and (family is None or item.statement is not None and item.statement.kind == family))
    receipt = SourceReceipt.from_message(message)
    mappings = tuple(item for item in profile.forward_quotes if item.forwarded == receipt.source) if profile else ()
    foreign_origin = profile is not None and message.origin is not None and message.origin.actor_id not in (
        message.actor_id, None,
    )
    if foreign_origin or mappings:
        # Through the wrapper, only the forwarding act has its own origin.
        evidence = tuple(SourceEvidence(occurrence_id=item.occurrence_id, source=item.source, spans=item.spans)
                         if any(span.start < mapping.forwarded_span.end and mapping.forwarded_span.start < span.end
                                for mapping in mappings for span in item.spans) or not mappings
                         else item.model_copy(update={"origin": _forwarding_origin(message)}) for item in evidence)
    existing = {entry.item.occurrence_id: entry.item for entry in graph._evidence if entry.item is not None}
    entries = tuple(_EvidenceEntry(receipt, graph.cursor, graph.cutoff, graph.knowledge_ordinal, item=item)
                    for item in evidence if graph.cutoff is not None and (
                        item.occurrence_id not in existing
                        or existing[item.occurrence_id].statement is None and item.statement is not None
                    ))
    forwards = _forwarding_entries(message, mappings, context, graph) if family is None else ()
    prior_ids = {entry.item.occurrence_id if entry.item is not None else entry.forward for entry in graph._evidence}
    prior_delivery_ids = {entry.item.occurrence_id if entry.item is not None else entry.forward
                          for entry in graph._evidence if entry.receipt == receipt}
    current_ids = {item.occurrence_id for item in evidence}
    if (source.source_diagnostics.source_evidence_analysis == "coverage_limit"
            or len(current_ids | prior_delivery_ids | {entry.forward for entry in forwards}) > _MAX_DELIVERY_EVIDENCE
            or len(current_ids | prior_ids | {entry.forward for entry in forwards}) > _MAX_REPLAY_EVIDENCE):
        reason = "source_evidence_coverage_limit"
        return graph, result.model_copy(update={
            "source_evidence": (), "unresolved": (*result.unresolved, UnresolvedItem(reason=reason)),
        }), reason
    return replace(graph, _evidence=(*graph._evidence, *entries, *forwards)), result.model_copy(
        update={"source_evidence": evidence},
    ), None


def _denied_step(extractor: BeliefAwareEntityExtractor, reader: _Reader, message: SourceMessage,
                 graph: ReplayGraph, reason: str, *, operation: Literal["duplicate", "reassessment"]) -> ReplayStep:
    source = SourceStage(message=message, outcome="unavailable", source_diagnostics=SourceDiagnostics(reason=reason),
                         provider_dispatch_bounds=ProviderDispatchBounds(lower=0, upper=0),
                         unresolved=(UnresolvedItem(reason=reason),))
    resolved = extractor.resolve(source, reader, context_as_of=reader.as_of)
    result = extractor.assess(resolved)
    return ReplayStep(message, source, resolved, result, graph, graph, (), (EffectFailure(None, reason),),
                      reader.audit(), operation)


def _evaluate(extractor: BeliefAwareEntityExtractor, source: SourceStage, reader: _Reader, graph: ReplayGraph,
              updated: ReplayGraph, qualification: QualificationPack, policy: BeliefPolicy,
              clock: Callable[[], datetime], known_at: datetime, profile: ReplayProfile | None, *,
              family: str | None = None, authorization: _Context | None = None) -> ReplayStep:
    reader.reassessment = authorization
    resolved = extractor.resolve(source, reader, context_as_of=reader.as_of)
    return _continue_evaluation(extractor, resolved, None, reader, graph, updated, qualification, policy,
                                clock, known_at, profile, family=family, authorization=authorization)


def _continue_evaluation(extractor: BeliefAwareEntityExtractor, resolved: ResolvedStage, result: ExtractionResult | None,
                         reader: _Reader, graph: ReplayGraph, updated: ReplayGraph,
                         qualification: QualificationPack, policy: BeliefPolicy, clock: Callable[[], datetime],
                         known_at: datetime, profile: ReplayProfile | None, *, family: str | None = None,
                         authorization: _Context | None = None) -> ReplayStep:
    source = resolved.source
    message = source.message
    audit = reader.audit()
    release = profile.release if profile is not None else None
    needs_release = release is not None and any(item.predicate in release.conditions for item in source.relationships)
    needs_forward = profile is not None and any(item.forwarded == SourceReference.from_message(message)
                                                for item in profile.forward_quotes)
    needs_booking = profile is not None and any(
        item.statement is not None and (
            item.statement.kind == "booking_preserved" or item.statement.previous_revision is not None
        ) for item in source.source_evidence
    )
    context = authorization or (reader.context() if needs_release or needs_forward or needs_booking else None)
    if result is None:
        result = extractor.assess(resolved)
    updated, reported, limit = _record_source_evidence(extractor, source, result, updated, family=family,
                                                      profile=profile, context=context)
    consumer = _Consumer(message, source, resolved, result, audit, graph, updated, qualification, policy, clock,
                         known_at, extractor, context=context, profile=profile, target_family=family,
                         context_failure=limit or reader.coverage_reason)
    updated, admitted, failures = consumer.consume()
    preserved = consumer.preserved_bookings()
    if limit:
        failures = (*failures, EffectFailure(None, limit, "source_evidence"))
    if context is not None and context.coverage_limit:
        failures = (*failures, EffectFailure(None, context.coverage_limit, "context"))
    if context is not None and not context.current():
        updated = replace(updated, _evidence=tuple(entry for entry in updated._evidence
                                                    if entry.forward is None or entry.ordinal != updated.knowledge_ordinal))
    return ReplayStep(message, source, resolved, reported, graph, updated, admitted, failures, audit,
                      preserved_bookings=preserved)


def replay(extractor: BeliefAwareEntityExtractor, messages: Iterable[SourceMessage], *,
           scope: str, qualification: QualificationPack, policy: BeliefPolicy,
           clock: Callable[[], datetime], initial_graph: ReplayGraph | None = None,
           profile: ReplayProfile | None = None, known_at: Callable[[SourceMessage], datetime] | None = None) -> ReplayRun:
    """Replay into an empty graph or fork a previously learned immutable prefix."""
    graph = initial_graph if initial_graph is not None else ReplayGraph(scope=scope)
    if graph.scope != scope or graph.cursor != len(graph.deliveries):
        raise ReplayInputError("initial_graph_binding_mismatch")
    steps = []
    receipts: dict[tuple[str, str], Delivery] = {}
    for cursor, delivery in enumerate(graph.deliveries, 1):
        if delivery.cursor != cursor or delivery.outcome is None:
            raise ReplayInputError("initial_graph_cursor_mismatch")
        message = _validate_message(delivery.message, scope)
        if (message.source_id, message.revision) in receipts:
            raise ReplayInputError("initial_graph_duplicate_envelope")
        receipts[message.source_id, message.revision] = delivery
    for item in messages:
        message = _validate_message(item, scope)
        key = message.source_id, message.revision
        if (original := receipts.get(key)) is not None:
            if original.receipt != SourceReceipt.from_message(message):
                raise ReplayInputError(f"immutable_source_envelope_changed: {message.source_id}/{message.revision}")
            reader = _Reader(graph, message, clock, profile=profile)
            outcome = original.outcome
            if outcome is None:
                raise ReplayInputError("accepted_envelope_outcome_missing")
            if not extractor.source_processing_is_authorized(message):
                steps.append(_denied_step(extractor, reader, message, graph, "source_processing_unauthorized",
                                          operation="duplicate"))
            else:
                steps.append(ReplayStep(message, outcome.source, outcome.resolved, outcome.result, graph, graph,
                                        (), (), reader.audit(), "duplicate", outcome))
            continue

        reader = _Reader(graph, message, clock, profile=profile)
        position = _position(graph, known_at(message) if known_at is not None else message.observed_at)
        delivery = Delivery(graph.cursor + 1, message, position, graph.knowledge_ordinal + 1)
        updated = replace(graph, cursor=delivery.cursor, cutoff=position, knowledge_ordinal=delivery.knowledge_ordinal,
                          deliveries=(*graph.deliveries, delivery))
        source = extractor.extract_source(message)
        step = _evaluate(extractor, source, reader, graph, updated, qualification, policy, clock, position, profile)
        outcome = RecordedOutcome(step.source, step.resolved, step.result, step.admitted, step.failures, step.reads)
        delivery = replace(delivery, outcome=outcome)
        graph = replace(step.after, deliveries=(*graph.deliveries, delivery))
        receipts[key] = delivery
        steps.append(replace(step, after=graph, recorded_outcome=outcome))
    return ReplayRun(tuple(steps), graph)


def reassess(extractor: BeliefAwareEntityExtractor, *, request: Reassessment, graph: ReplayGraph,
             qualification: QualificationPack, policy: BeliefPolicy, profile: ReplayProfile,
             clock: Callable[[], datetime], known_at: datetime | None = None) -> ReplayStep:
    """Retry a recorded withheld family on the same bytes under a new granted view."""
    message = _validate_message(request.message, graph.scope)
    receipt = SourceReceipt.from_message(message)
    if receipt != request.receipt:
        raise ReplayInputError("reassessment_source_binding_mismatch")
    reader = _Reader(graph, message, clock, profile=profile)
    outcome = next((delivery.outcome for delivery in graph.deliveries if delivery.receipt == receipt), None)
    if request.expected_prefix != graph.prefix_id or outcome is None:
        return _denied_step(extractor, reader, message, graph, "reassessment_prefix_or_receipt_stale",
                            operation="reassessment")
    if not extractor.source_processing_is_authorized(message):
        return _denied_step(extractor, reader, message, graph, "source_processing_unauthorized",
                            operation="reassessment")
    authorization = reader.context(target=receipt, family=request.family)
    if (authorization is None or authorization.grant is None or receipt not in authorization.grant.allowed_sources
            or not authorization.current()):
        return _denied_step(extractor, reader, message, graph, "reassessment_context_unavailable",
                            operation="reassessment")
    original_withheld = any(item.family == request.family for item in outcome.failures)
    original_unresolved = any(item.predicate == request.family and item.disposition == "review"
                              for item in outcome.result.relationships)
    source_unavailable = outcome.source.outcome in {"unavailable", "source_only"} or (
        outcome.source.source_diagnostics.source_evidence_analysis == "unavailable"
    )
    if not (original_withheld or original_unresolved or source_unavailable):
        return _denied_step(extractor, reader, message, graph, "reassessment_family_not_withheld",
                            operation="reassessment")
    position = _position(graph, known_at if known_at is not None else clock())
    updated = replace(graph, cutoff=position, knowledge_ordinal=graph.knowledge_ordinal + 1)
    source = extractor.reassess_source(message, outcome.source)
    if not authorization.current():
        return _denied_step(extractor, reader, message, graph, "reassessment_context_unavailable",
                            operation="reassessment")
    step = _evaluate(extractor, source, reader, graph, updated, qualification, policy, clock, position, profile,
                     family=request.family, authorization=authorization)
    if not authorization.current():
        return _denied_step(extractor, reader, message, graph, "reassessment_context_unavailable",
                            operation="reassessment")
    if not step.admitted and step.after._evidence == graph._evidence:
        step = replace(step, after=graph)
    return replace(step, operation="reassessment", recorded_outcome=outcome)

"""Replay one authorized delivery at a time through the belief extractor."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from hashlib import sha256
from typing import Literal

from memorii.core.semantic_ingestion.belief_entity_contracts import (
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
    QualificationPack,
    RelationshipProposal,
    ResolvedRelationship,
    ResolvedStage,
    ScalarValue,
    SlotAnchor,
    SourceEntity,
    SourceMessage,
    SourceReference,
    SourceRelationship,
    SourceSpan,
    SourceStage,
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

_Operation = Literal["add", "attach_evidence", "correct"]
_SNAPSHOT_TTL = timedelta(minutes=1)
_FACTUAL = frozenset({"asserted", "reported", "quoted"})


class ReplayInputError(ValueError):
    """An invalid fixture envelope or knowledge position cannot be replayed."""


@dataclass(frozen=True)
class Delivery:
    cursor: int
    message: SourceMessage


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
    observed_at: datetime
    predecessor: PropositionVersion | None = None
    retirement_cursor: int | None = None
    retirement_time: datetime | None = None


@dataclass(frozen=True)
class _KnowledgeCut:
    cursor: int
    cutoff: datetime | None

    def includes(self, cursor: int, observed_at: datetime) -> bool:
        return cursor <= self.cursor and self.cutoff is not None and observed_at <= self.cutoff


@dataclass(frozen=True)
class ReplayGraph:
    scope: str
    cursor: int = 0
    cutoff: datetime | None = None
    entities: tuple[EntityRecord, ...] = ()
    deliveries: tuple[Delivery, ...] = ()
    disputes: tuple[DisputeRecord, ...] = ()
    _versions: tuple[_Version, ...] = ()
    _receipts: frozenset[str] = frozenset()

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

    def _cut(self, cursor: int | None, cutoff: datetime | None) -> _KnowledgeCut:
        cursor = self.cursor if cursor is None else cursor
        if not 0 <= cursor <= self.cursor or cutoff is not None and cutoff.utcoffset() is None:
            raise ReplayInputError("invalid_knowledge_position")
        if cutoff is None and cursor:
            cutoff = self.deliveries[cursor - 1].message.observed_at
        return _KnowledgeCut(cursor, cutoff)

    def _active_at(self, cut: _KnowledgeCut) -> tuple[PriorProposition, ...]:
        return tuple(item.proposition for item in self._versions
                     if item.proposition.scope == self.scope and cut.includes(item.cursor, item.observed_at)
                     and not (item.retirement_cursor is not None and item.retirement_time is not None
                              and cut.includes(item.retirement_cursor, item.retirement_time))
                     and all(self._evidence_visible(evidence, cut) for evidence in item.proposition.evidence))

    def _evidence_visible(self, evidence: EvidenceReference, cut: _KnowledgeCut) -> bool:
        if evidence.scope != self.scope:
            return False
        return any(cut.includes(item.cursor, item.message.observed_at)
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
                          cursor: int | None = None, cutoff: datetime | None = None) -> tuple[PriorProposition, ...]:
        """Read admitted state at independent knowledge and effective coordinates."""
        if scope != self.scope:
            return ()
        return tuple(item for item in self._active_at(self._cut(cursor, cutoff))
                     if _contains(item.interval, effective_at))

    def read_disputes(self, *, scope: str, slot: str, interval: EffectiveInterval,
                      anchor_id: str | None = None, cursor: int | None = None,
                      cutoff: datetime | None = None) -> tuple[DisputeSlice, ...]:
        """Read visible open/resolved slices without feeding opposition to extraction."""
        if scope != self.scope:
            return ()
        cut = self._cut(cursor, cutoff)
        replies = []
        for item in self.disputes:
            if (item.slot != slot or anchor_id is not None and item.anchor_id != anchor_id
                    or not cut.includes(item.cursor, item.observed_at)
                    or not self._evidence_visible(item.prior.evidence, cut)
                    or not self._evidence_visible(item.asserted.evidence, cut)
                    or (common := _intersection(item.interval, interval)) is None):
                continue
            visible = tuple(entry for entry in item.resolutions if cut.includes(entry.cursor, entry.observed_at))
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


@dataclass(frozen=True)
class ReadAudit:
    snapshot: GraphSnapshot | None
    cursor: int
    cutoff: datetime
    identity: tuple[IdentityCoverage, ...]
    propositions: tuple[PropositionCoverage, ...]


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


class _Reader:
    def __init__(self, graph: ReplayGraph, message: SourceMessage, clock: Callable[[], datetime]) -> None:
        self._graph = graph
        self._clock = clock
        self._message = message
        self._cut = graph._cut(graph.cursor, message.observed_at)
        self.snapshot: GraphSnapshot | None = None
        self.identity: tuple[IdentityCoverage, ...] = ()
        self.propositions: tuple[PropositionCoverage, ...] = ()

    def audit(self) -> ReadAudit:
        return ReadAudit(self.snapshot, self._graph.cursor, self._message.observed_at, self.identity, self.propositions)

    def open_snapshot(self, *, scope: str, as_of: datetime) -> GraphSnapshot:
        if scope != self._graph.scope or scope != self._message.scope or as_of != self._cut.cutoff:
            raise OSError("snapshot_knowledge_binding_mismatch")
        now = self._clock()
        if now.utcoffset() is None:
            raise OSError("snapshot_clock_requires_offset")
        token = _stable(scope, str(self._cut.cursor), now.isoformat(), self._message.model_dump_json(),
                        *(item.message.model_dump_json() for item in self._graph.deliveries),
                        *(item.version_id for item in self._graph.propositions))
        self.snapshot = GraphSnapshot(scope=scope, token=f"replay:{token}", expires_at=now + _SNAPSHOT_TTL)
        return self.snapshot

    def _check(self, snapshot: GraphSnapshot) -> None:
        now = self._clock()
        if snapshot != self.snapshot or now.utcoffset() is None or snapshot.expires_at <= now:
            raise OSError("stale_or_expired_replay_snapshot")

    def resolve_entities(self, *, snapshot: GraphSnapshot, keys: tuple[EntityLookupKey, ...]) -> IdentityRead:
        self._check(snapshot)
        self.identity = tuple(IdentityCoverage(key=key, status="complete", matches=tuple(
            IdentityMatch(entity_id=item.entity_id, scope=snapshot.scope, matched_identifier=item.distinguishing_key,
                          match_kind="identifier", verified=True, issuer_namespace=item.issuer_namespace,
                          identity_evidence=tuple(dict.fromkeys((item.evidence, item.key_evidence))),
                          existence=PriorAssessment(status="supported", evidence=(item.evidence,)))
            for item in self._graph.entities
            if _lookup_identity(item, key) and item.cursor <= self._cut.cursor
            and self._graph._evidence_visible(item.evidence, self._cut)
            and self._graph._identity_evidence_visible(item.key_evidence, item, self._cut)
        )) for key in keys)
        return IdentityRead(scope=snapshot.scope, token=snapshot.token, rows=self.identity)

    def read_propositions(self, *, snapshot: GraphSnapshot, keys: tuple[PropositionKey, ...]) -> PropositionRead:
        self._check(snapshot)
        active = sorted(self._graph._active_at(self._cut), key=lambda item: (item.proposition_id, item.version_id))
        self.propositions = tuple(PropositionCoverage(key=key, status="complete", propositions=tuple(
            item for item in active if _key_matches(item, key)
        )) for key in keys)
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
                 audit: ReadAudit, graph: ReplayGraph, qualification: QualificationPack, policy: BeliefPolicy,
                 clock: Callable[[], datetime],
                 proof_verifier: Callable[[SourceMessage, QualificationPack, BeliefPolicy, SourceEntity, SourceRelationship], bool],
                 ) -> None:
        self.message = message
        self.source = source
        self.resolved = resolved
        self.result = result
        self.audit = audit
        self.before = graph
        self.graph = replace(graph, cursor=graph.cursor + 1, cutoff=message.observed_at,
                             deliveries=(*graph.deliveries, Delivery(graph.cursor + 1, message)))
        self.policy = policy
        self.qualification = qualification
        self.proof_verifier = proof_verifier
        self.clock = clock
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
        self.cut = graph._cut(graph.cursor, message.observed_at)

    def _check_view(self) -> None:
        if (self.source.message != self.message or self.resolved.source != self.source
                or self.result.source != SourceReference.from_message(self.message)
                or self.result.extractor_policy != self.policy.policy_id):
            raise _Withheld("source_result_binding_mismatch")
        snapshot = self.audit.snapshot
        if (snapshot is None or self.resolved.read_context != self.result.read_context
                or self.result.read_context.status == "unavailable"
                or self.result.read_context.scope != self.message.scope
                or self.result.read_context.snapshot != snapshot or snapshot.scope != self.before.scope
                or (self.audit.cursor, self.audit.cutoff) != (self.cut.cursor, self.cut.cutoff)):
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
        identity_parts = ((self.before.scope, key.distinguishing_key) if key.issuer_namespace is None else
                          (self.before.scope, key.issuer_namespace, key.distinguishing_key))
        canonical = EntityReference(kind="canonical", entity_id=f"entity:{_stable(*identity_parts)}")
        prior = next((entry for entry in self.graph.entities if entry.entity_id == canonical.entity_id), None)
        if prior is not None and prior.cursor <= self.before.cursor:
            raise _Withheld("prospective_identity_outside_knowledge_cut")
        if prior is None and not any(entry.entity_id == canonical.entity_id for entry in created):
            created.append(EntityRecord(canonical.entity_id, item.distinguishing_key, name,
                                        item.proposed_type, citation, key_evidence, self.graph.cursor,
                                        item.issuer_namespace, affiliation))
        return canonical

    def _comparisons(self, relationship: ResolvedRelationship, proposal: RelationshipProposal,
                     anchor: EntityReference, entities: list[EntityRecord]) -> None:
        key = relationship.comparison_key
        if key is None:
            if (relationship.prior or proposal.compared
                    or not any(item.entity_id == anchor.entity_id for item in (*entities, *self.graph.entities)
                               if item.cursor == self.graph.cursor)):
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
        needs_proof = (needs_versioned_proof or source.conversation_proof is not None or proposal.conversation_proof is not None
                       or subject_member is not None and subject_member.issuer_namespace is not None
                       or profile is not None and (
                           any(form.predicate == source.predicate for form in profile.forms)
                           or any(measure.predicate == source.predicate
                                  for form in profile.organization_counts for measure in form.measures)
                       ))
        if needs_proof and (subject_member is None or proposal.conversation_proof != source.conversation_proof
                or proposal.versioned_slot_proof != source.versioned_slot_proof
                or needs_versioned_proof and source.versioned_slot_proof is None
                or not self.proof_verifier(self.message, self.qualification, self.policy, subject_member, source)):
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
        return _BoundEffect(proposal, relationship, expected, rule, subject, object_, anchor, value,
                            tuple(created), receipt)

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
                                interval=proposal.interval, evidence=(bound.evidence,),
                                slot=bound.slot, slot_anchor_id=bound.anchor.entity_id if bound.slot else None,
                                slot_value=bound.value if bound.slot else None, lifecycle_start=self.message.observed_at)

    def _publish(self, bound: _BoundEffect, operation: _Operation, proposition: PriorProposition,
                 predecessor: PriorProposition | None) -> AdmittedEffect:
        lineage = _version(predecessor) if predecessor is not None else None
        versions = self.graph._versions
        if predecessor is not None:
            versions = tuple(replace(item, retirement_cursor=self.graph.cursor, retirement_time=self.message.observed_at)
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
                versions += (_Version(remainder, self.graph.cursor, self.message.observed_at, lineage),)
        versions += (_Version(proposition, self.graph.cursor, self.message.observed_at, lineage),)
        self.graph = replace(self.graph, entities=(*self.graph.entities, *bound.entities), _versions=versions,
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
                "evidence": tuple(item.model_dump() for item in (*prior.evidence, bound.evidence)),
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
                                                         self.message.observed_at))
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
                entry = DisputeResolution(self.graph.cursor, self.message.observed_at, interval, _version(successor))
                item = replace(item, resolutions=(*item.resolutions, entry))
            resolved.append(item)
        self.graph = replace(self.graph, disputes=tuple(resolved))

    def consume(self) -> tuple[ReplayGraph, tuple[AdmittedEffect, ...], tuple[EffectFailure, ...]]:
        admitted = []
        failures = []
        sources = []
        for proposal in self.result.relationships:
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
                failures.append(EffectFailure(proposal.member_id, str(error)))
        # Use the same original keyed reads after every group's admission has been checked.
        for bound in sources:
            self._open_disputes(bound, tuple(sources))
        for effect in admitted:
            self._resolve_disputes(effect)
        return self.graph, tuple(admitted), tuple(failures)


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


def replay(extractor: BeliefAwareEntityExtractor, messages: Iterable[SourceMessage], *,
           scope: str, qualification: QualificationPack, policy: BeliefPolicy,
           clock: Callable[[], datetime], initial_graph: ReplayGraph | None = None) -> ReplayRun:
    """Replay into an empty graph or fork a previously learned immutable prefix."""
    graph = initial_graph if initial_graph is not None else ReplayGraph(scope=scope)
    if graph.scope != scope or graph.cursor != len(graph.deliveries):
        raise ReplayInputError("initial_graph_binding_mismatch")
    steps = []
    receipts: dict[tuple[str, str, str], str] = {}

    def record(message: SourceMessage) -> None:
        if message.scope != scope:
            raise ReplayInputError(f"source_scope_mismatch: {message.source_id}/{message.revision}")
        if not message.text or sha256(message.text.encode("utf-8")).hexdigest() != message.digest:
            raise ReplayInputError(f"source_binding_mismatch: {message.source_id}/{message.revision}")
        identity = message.scope, message.source_id, message.revision
        envelope = message.model_dump_json()
        if receipts.setdefault(identity, envelope) != envelope:
            raise ReplayInputError(f"immutable_source_envelope_changed: {message.source_id}/{message.revision}")

    for cursor, delivery in enumerate(graph.deliveries, 1):
        if delivery.cursor != cursor:
            raise ReplayInputError("initial_graph_cursor_mismatch")
        record(delivery.message)
    for item in messages:
        message = SourceMessage.model_validate(item)
        record(message)

        reader = _Reader(graph, message, clock)
        source = extractor.extract_source(message)
        resolved = extractor.resolve(source, reader)
        result = extractor.assess(resolved)
        audit = reader.audit()
        updated, admitted, failures = _Consumer(message, source, resolved, result, audit, graph,
                                                qualification, policy, clock, extractor.source_proof_is_current).consume()
        steps.append(ReplayStep(message, source, resolved, result, graph, updated, admitted, failures, audit))
        graph = updated
    return ReplayRun(tuple(steps), graph)

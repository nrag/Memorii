"""Read scoped identity and proposition evidence on one pinned snapshot."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from hashlib import sha256
from json import dumps
from typing import TypeVar
from unicodedata import normalize

from pydantic import ValidationError

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    CoverageStatus,
    Endpoint,
    EntityBeliefReader,
    EntityLookupKey,
    EntityProposal,
    EntityReference,
    EvidenceReference,
    GraphSnapshot,
    IdentityCoverage,
    IdentityMatch,
    IdentityRead,
    PriorAssessment,
    PriorProposition,
    PropositionCoverage,
    PropositionKey,
    PropositionRead,
    ReadContext,
    ResolvedRelationship,
    ResolvedStage,
    SlotAnchor,
    SourceEntity,
    SourceMessage,
    SourceRelationship,
    SourceSpan,
    SourceStage,
    UnresolvedItem,
)

_MAX_KEYS = 128
_MAX_MATCHES = 64
_PREMISE_PREDICATES = ("action_state", "performed_by", "work_target")
_Row = TypeVar("_Row", IdentityCoverage, PropositionCoverage)
_Key = TypeVar("_Key", EntityLookupKey, PropositionKey)


def source_evidence(message: SourceMessage, member_id: str, span: SourceSpan, *,
                    relationship: SourceRelationship | None = None) -> EvidenceReference:
    identity = "\x00".join((message.source_id, message.revision, message.digest, member_id, str(span.start), str(span.end)))
    return EvidenceReference(evidence_id=f"source:{sha256(identity.encode()).hexdigest()}", scope=message.scope,
        source_id=message.source_id, revision=message.revision, digest=message.digest, source_class=message.source_class,
        actor_id=message.actor_id, origin=message.origin, span=span, basis=relationship.basis if relationship else "direct")


def _key_order(value: EntityLookupKey | PropositionKey) -> str:
    return value.model_dump_json()


def _bounded(keys: Iterable[_Key]) -> tuple[_Key, ...]:
    return tuple(sorted(set(keys), key=_key_order)[:_MAX_KEYS])


def _name(value: str) -> str:
    return " ".join(normalize("NFKC", value).casefold().split())


def _identity_scopes(item: IdentityMatch) -> Iterable[str]:
    yield item.scope
    yield from (value.scope for value in item.identity_evidence if isinstance(value, EvidenceReference))
    if isinstance(item.existence, PriorAssessment):
        yield from (value.scope for value in item.existence.evidence if isinstance(value, EvidenceReference))
    for entry in item.types:
        if isinstance(entry.assessment, PriorAssessment):
            yield from (value.scope for value in entry.assessment.evidence if isinstance(value, EvidenceReference))


def _has_mixed_scope(row: IdentityCoverage | PropositionCoverage, scope: str) -> bool:
    if isinstance(row, IdentityCoverage):
        return any(isinstance(item, IdentityMatch) and any(value != scope for value in _identity_scopes(item))
                   for item in row.matches)
    return any(isinstance(item, PriorProposition) and (
        item.scope != scope or any(isinstance(value, EvidenceReference) and value.scope != scope for value in item.evidence)
    ) for item in row.propositions)


def _rows(reply: IdentityRead | PropositionRead, row_type: type[_Row], snapshot: GraphSnapshot,
          keys: tuple[EntityLookupKey, ...] | tuple[PropositionKey, ...]) -> tuple[tuple[_Row, ...], str | None]:
    if (reply.scope, reply.token) != (snapshot.scope, snapshot.token):
        return (), "graph_batch_binding_mismatch"
    if not isinstance(reply.rows, tuple) or len(reply.rows) > _MAX_KEYS:
        return (), "malformed_graph_batch"
    expected = set(keys)
    rows = {}
    duplicate = set()
    malformed = set()
    for row in reply.rows:
        if not isinstance(row, row_type):
            continue
        try:
            if _has_mixed_scope(row, snapshot.scope):
                return (), "graph_batch_binding_mismatch"
            checked = row_type.model_validate(row)
        except (AttributeError, TypeError, ValidationError):
            raw_key = getattr(row, "key", None)
            if isinstance(raw_key, EntityLookupKey | PropositionKey):
                malformed.add(raw_key)
            continue
        if _has_mixed_scope(checked, snapshot.scope):
            return (), "graph_batch_binding_mismatch"
        if checked.key in expected:
            if checked.key in rows:
                duplicate.add(checked.key)
            rows[checked.key] = checked
    return tuple(rows[key] for key in keys if key in rows and key not in duplicate and key not in malformed), None


def _eligible_identity(item: IdentityMatch, key: EntityLookupKey) -> bool:
    if (not item.verified or not item.identity_evidence or key.distinguishing_key is None
            or item.issuer_namespace != key.issuer_namespace):
        return False
    if item.match_kind == "identifier":
        return item.matched_identifier == key.distinguishing_key
    return _name(item.matched_identifier) == _name(key.name) and item.disambiguator == key.distinguishing_key


def _prior_entity(assessment: PriorAssessment | None) -> PriorAssessment:
    return assessment if assessment is not None and assessment.evidence else PriorAssessment(status="insufficient")


def _entity(message: SourceMessage, item: SourceEntity, key: EntityLookupKey, row: IdentityCoverage | None,
            failure: str | None) -> tuple[EntityProposal, UnresolvedItem | None]:
    evidence = (source_evidence(message, item.member_id, item.span),)
    insufficient = PriorAssessment(status="insufficient")
    local = EntityReference(kind="local", entity_id=f"mention:{item.span.start}:{item.span.end}")
    base = EntityProposal(member_id=item.member_id, span=item.span, proposed_type=item.proposed_type,
        reference=local, identity="unresolved", disposition="unresolved", existence=insufficient,
        type_assessment=insufficient, evidence=evidence, issuer_namespace=item.issuer_namespace)
    if item.literal is not None:
        literal_evidence = PriorAssessment(status="supported", evidence=evidence)
        type_assessment = literal_evidence if item.proposed_type == item.literal.kind else insufficient
        return EntityProposal(member_id=item.member_id, span=item.span, proposed_type=item.proposed_type,
            reference=None, identity="unresolved", disposition="unresolved", existence=literal_evidence,
            type_assessment=type_assessment, evidence=evidence, literal=item.literal), None
    if failure is not None or row is None or row.status != "complete" or len(row.matches) > _MAX_MATCHES:
        reason = failure or ("identity_read_unavailable" if row and row.status == "unavailable" else "identity_read_incomplete")
        return base, UnresolvedItem(member_id=item.member_id, span=item.span, reason=reason)
    matches = tuple(match for match in row.matches if _eligible_identity(match, key))
    if len(matches) == 1:
        match = matches[0]
        matching_types = tuple(entry.assessment for entry in match.types if entry.label == item.proposed_type)
        return base.model_copy(update={"reference": EntityReference(kind="canonical", entity_id=match.entity_id),
            "identity": "linked", "disposition": "link", "existence": _prior_entity(match.existence),
            "type_assessment": _prior_entity(matching_types[0] if len(matching_types) == 1 else None),
            "identity_evidence": match.identity_evidence}), None
    if not row.matches and key.distinguishing_key is not None:
        return base.model_copy(update={"reference": EntityReference(kind="local", entity_id=prospective_identity(message.scope, key)),
                                       "identity": "new_referent", "disposition": "create"}), None
    reason = "identity_ambiguous" if len(matches) > 1 else "identity_lacks_grounded_disambiguation"
    candidates = tuple(EntityReference(kind="canonical", entity_id=identifier)
                       for identifier in sorted({match.entity_id for match in row.matches}))
    return base, UnresolvedItem(member_id=item.member_id, span=item.span, reason=reason, candidates=candidates)


def _endpoint(entity: EntityProposal) -> Endpoint:
    if entity.literal is not None:
        return entity.literal
    if entity.reference is None:
        raise ValueError("nonliteral source entity has no result-local reference")
    return entity.reference


def _resolve_relationship(item: SourceRelationship, entities: dict[str, EntityProposal]) -> ResolvedRelationship:
    subject_entity = entities[item.subject_member_id]
    subject = subject_entity.reference or EntityReference(kind="local", entity_id=f"mention:{subject_entity.span.start}:{subject_entity.span.end}")
    object_entity = entities[item.object] if isinstance(item.object, str) else None
    value = _endpoint(object_entity) if object_entity else item.object
    if isinstance(value, str):
        raise ValueError("unbound relationship object")
    attribution = entities.get(item.attributed_to_member_id) if item.attributed_to_member_id else None
    target = entities.get(item.corrects_member_id) if item.corrects_member_id else None
    base = ResolvedRelationship(source=item, subject=subject, object=value, comparison_status="unavailable",
        comparison_reason="source_semantics_unqualified", attributed_to=attribution.reference if attribution else None,
        attribution_span=attribution.span if attribution else None, corrects=_endpoint(target) if target else None)
    if item.qualification != "qualified":
        return base
    anchor = subject_entity if item.slot is None or item.slot_anchor == "subject" else object_entity
    qualified = subject_entity.identity != "unresolved" and (
        object_entity is None or object_entity.literal is not None or object_entity.identity != "unresolved"
    )
    if (target is not None and target.identity != "linked"
            and not (item.versioned_slot_proof is not None and target.literal is not None)):
        qualified = False
    base = base.model_copy(update={"endpoints_qualified": qualified})
    if anchor is None or anchor.reference is None or anchor.identity == "unresolved":
        return base.model_copy(update={"comparison_reason": "comparison_anchor_unresolved"})
    if anchor.identity == "new_referent":
        return base.model_copy(update={"comparison_status": "complete", "comparison_reason": None})
    precise = value if not isinstance(value, EntityReference) or value.kind == "canonical" else None
    key = (PropositionKey(anchor_id=anchor.reference.entity_id, slot=item.slot, interval=item.interval)
           if item.slot else PropositionKey(anchor_id=anchor.reference.entity_id, predicate=item.predicate,
                                            value=precise, interval=item.interval))
    return base.model_copy(update={"comparison_key": key, "comparison_status": "incomplete",
                                   "comparison_reason": "proposition_read_incomplete"})


def _prior_matches_key(item: PriorProposition, key: PropositionKey,
                       orientations: Mapping[tuple[str, str], SlotAnchor]) -> bool:
    if key.slot is not None:
        orientation = orientations.get((key.slot, item.predicate))
        if orientation is None or item.slot != key.slot or item.slot_anchor_id != key.anchor_id:
            return False
        subject = EntityReference(kind="canonical", entity_id=item.subject_id)
        anchor, value = (subject, item.object) if orientation == "subject" else (item.object, subject)
        return (isinstance(anchor, EntityReference) and anchor.kind == "canonical" and anchor.entity_id == key.anchor_id
                and item.slot_value == value)
    return (item.subject_id == key.anchor_id and item.predicate == key.predicate
            and (key.value is None or item.object == key.value))


def _validated_propositions(row: PropositionCoverage, orientations: Mapping[tuple[str, str], SlotAnchor]) -> PropositionCoverage:
    if (len(row.propositions) > _MAX_MATCHES
            or any(not _prior_matches_key(item, row.key, orientations) for item in row.propositions)
            or len({(item.proposition_id, item.version_id) for item in row.propositions}) != len(row.propositions)):
        return PropositionCoverage(key=row.key, status="incomplete")
    return row.model_copy(update={"propositions": tuple(sorted(row.propositions,
        key=lambda item: (item.proposition_id, item.version_id)))})


def _attach_rows(item: ResolvedRelationship, rows: dict[PropositionKey, PropositionCoverage],
                 failure: str | None) -> ResolvedRelationship:
    if item.comparison_key is None:
        return item
    if failure is not None:
        return item.model_copy(update={"comparison_status": "unavailable", "comparison_reason": failure})
    row = rows.get(item.comparison_key)
    if row is None or row.status == "unavailable":
        if row is None:
            return item
        return item.model_copy(update={"comparison_status": "unavailable", "comparison_reason": "proposition_read_unavailable"})
    return item.model_copy(update={"comparison_status": row.status, "prior": row.propositions,
        "comparison_reason": None if row.status == "complete" else "proposition_read_incomplete"})


def _entities(source: SourceStage, rows: tuple[IdentityCoverage, ...], failure: str | None) -> tuple[
    dict[str, EntityProposal], tuple[UnresolvedItem, ...],
]:
    by_key = {row.key: row for row in rows}
    proposals = {}
    unresolved = []
    for item in source.entities:
        key = identity_key(item)
        proposal, missing = _entity(source.message, item, key, by_key.get(key), failure)
        proposals[item.member_id] = proposal
        if missing is not None:
            unresolved.append(missing)
    return proposals, tuple(unresolved)


def identity_key(item: SourceEntity) -> EntityLookupKey:
    return EntityLookupKey(name=item.span.quote, distinguishing_key=item.distinguishing_key,
                           proposed_type=item.proposed_type, issuer_namespace=item.issuer_namespace)


def prospective_identity(scope: str, key: EntityLookupKey) -> str:
    if key.distinguishing_key is None:
        raise ValueError("a prospective identity requires an exact discriminator")
    value = key.distinguishing_key if key.issuer_namespace is None else dumps((scope, key.issuer_namespace, key.distinguishing_key))
    return f"new:{sha256(value.encode()).hexdigest()}"


def invalidate_snapshot(source: SourceStage, reason: str) -> ResolvedStage:
    entities, unresolved = _entities(source, (), reason)
    relationships = tuple(_resolve_relationship(item, entities) for item in source.relationships)
    return ResolvedStage(source=source, read_context=ReadContext(scope=source.message.scope, status="unavailable", reason=reason),
        entities=tuple(entities.values()), relationships=relationships, unresolved=unresolved)


def resolve_source(source: SourceStage, graph: EntityBeliefReader, clock: Callable[[], datetime], *,
                   orientations: Mapping[tuple[str, str], SlotAnchor], context_as_of: datetime | None = None) -> ResolvedStage:
    """Resolve and compare independently, invalidating all graph facts on snapshot expiry."""
    message = source.message
    if source.outcome in {"unavailable", "source_only"} or not source.entities:
        return ResolvedStage(source=source, read_context=ReadContext(scope=message.scope, status="unavailable",
                                                                    reason="graph_not_needed"))
    identity_keys = _bounded(identity_key(entity) for entity in source.entities if entity.literal is None)
    if not identity_keys:
        entities, unresolved = _entities(source, (), None)
        return ResolvedStage(source=source, read_context=ReadContext(scope=message.scope, status="complete"),
                             entities=tuple(entities.values()), unresolved=unresolved)
    as_of = context_as_of if context_as_of is not None else message.observed_at
    if as_of.utcoffset() is None or as_of < message.observed_at:
        return invalidate_snapshot(source, "graph_snapshot_binding_mismatch")
    try:
        snapshot = GraphSnapshot.model_validate(graph.open_snapshot(scope=message.scope, as_of=as_of))
    except (OSError, ValidationError):
        return invalidate_snapshot(source, "graph_snapshot_unavailable")
    if snapshot.scope != message.scope:
        return invalidate_snapshot(source, "graph_snapshot_binding_mismatch")
    if snapshot.expires_at <= clock():
        return invalidate_snapshot(source, "graph_snapshot_expired")
    try:
        identity_reply = graph.resolve_entities(snapshot=snapshot, keys=identity_keys)
        rows, identity_failure = (_rows(identity_reply, IdentityCoverage, snapshot, identity_keys)
                                  if isinstance(identity_reply, IdentityRead) else ((), "malformed_graph_batch"))
    except OSError:
        rows, identity_failure = (), "identity_read_unavailable"
    if snapshot.expires_at <= clock():
        return invalidate_snapshot(source, "graph_snapshot_expired")
    entities, unresolved = _entities(source, rows, identity_failure)
    relationships = tuple(_resolve_relationship(item, entities) for item in source.relationships)
    premise_keys = _inference_keys(relationships)
    comparison_keys = _bounded((*premise_keys, *(item.comparison_key for item in relationships
                                                 if item.comparison_key is not None)))
    proposition_rows: dict[PropositionKey, PropositionCoverage] = {}
    proposition_failure: str | None = None
    if comparison_keys:
        try:
            reply = graph.read_propositions(snapshot=snapshot, keys=comparison_keys)
            raw_rows, proposition_failure = (_rows(reply, PropositionCoverage, snapshot, comparison_keys)
                                             if isinstance(reply, PropositionRead) else ((), "malformed_graph_batch"))
            proposition_rows = {row.key: _validated_propositions(row, orientations) for row in raw_rows}
        except OSError:
            proposition_failure = "proposition_read_unavailable"
    if snapshot.expires_at <= clock():
        return invalidate_snapshot(source, "graph_snapshot_expired")
    relationships = tuple(_attach_rows(item, proposition_rows, proposition_failure) for item in relationships)
    status: CoverageStatus = "complete"
    if identity_failure or proposition_failure:
        status = "unavailable"
    elif ({_key_order(row.key) for row in rows if row.status == "complete" and len(row.matches) <= _MAX_MATCHES}
          != {_key_order(key) for key in identity_keys}
          or any(item.comparison_key is not None and item.comparison_status != "complete" for item in relationships)):
        status = "incomplete"
    premises = tuple(proposition_rows[key] for key in premise_keys if key in proposition_rows)
    return ResolvedStage(source=source, read_context=ReadContext(scope=message.scope, status=status, snapshot=snapshot,
        reason=identity_failure or proposition_failure), entities=tuple(entities.values()), relationships=relationships,
        unresolved=unresolved, inference_premises=premises)


def _inference_keys(items: tuple[ResolvedRelationship, ...]) -> tuple[PropositionKey, ...]:
    keys = set()
    for item in items:
        if (item.source.qualification != "qualified" or item.subject.kind != "canonical"
                or item.source.predicate not in _PREMISE_PREDICATES):
            continue
        present = {other.source.predicate for other in items if other.subject == item.subject
                   and other.source.qualification == "qualified"}
        keys.update(PropositionKey(anchor_id=item.subject.entity_id, predicate=predicate, interval=item.source.interval)
                    for predicate in _PREMISE_PREDICATES if predicate not in present)
    return _bounded(keys)

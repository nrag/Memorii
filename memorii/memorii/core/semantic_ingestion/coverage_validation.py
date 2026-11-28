"""Core-owned validation for model-reported ontology coverage gaps."""

from __future__ import annotations

import re
import unicodedata
from hashlib import sha256

from memorii.core.memory_evolution.writer_admission import CatalogBundleLocator
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.semantic_ingestion.catalog_authority import (
    AgentLocalCatalogAuthorityScope,
    AuthenticatedPrincipalAgent,
    CatalogAuthorityError,
    CatalogAuthorityScope,
    catalog_version_memory_id,
)
from memorii.core.semantic_ingestion.catalog_capture_pin import (
    PackageIndexedCatalogBundleLocator,
    VerifiedCatalogBundle,
)
from memorii.core.semantic_ingestion.catalog_inspection import (
    CatalogRelationDescriptor,
    has_agent_local_catalog_control,
    project_catalog_relations,
    resolve_learned_catalog_relations,
)
from memorii.core.semantic_ingestion.coverage_observation import (
    CoverageObservation,
    CoverageSourceSpan,
    ObserverBindingIdentity,
)
from memorii.core.semantic_ingestion.coverage_recurrence import (
    EntityTypeGapSignature,
    RelationGapSignature,
)
from memorii.core.semantic_ingestion.default_catalog_corpus import (
    load_default_catalog_acceptance_corpus,
)
from memorii.core.semantic_ingestion.learned_relation import OntologyCatalogVersion

_ALIAS_SEPARATOR = re.compile(r"[^a-z0-9]+")
_DIRECT_ASSERTION = re.compile(
    r"(?P<subject>[A-Z][A-Za-z'-]{0,63}) (?P<relation>mentors|job-shadows) (?P<object>[A-Z][A-Za-z'-]{0,63})\."
)
LOCAL_DIRECT_OBSERVER_BINDING = ObserverBindingIdentity(
    binding_version="memorii.local.direct-relation-observer.v2",
    provider="memorii_local", model="none", prompt_version="direct-relation:v2",
    transport="deterministic_local",
    egress_policy_digest=sha256(b"memorii.local.direct-relation-observer.egress.v2").hexdigest(),
    output_schema_digest=sha256(b"memorii.local.direct-relation-observer.schema.v2").hexdigest(),
)


def direct_relation_grounding(text: str) -> tuple[CoverageSourceSpan, RelationGapSignature] | None:
    """Recognize unambiguous ordered roles in one complete retained assertion."""
    match = _DIRECT_ASSERTION.fullmatch(text)
    if match is None:
        return None
    relation = match["relation"]
    if relation == "job-shadows" and match["subject"].casefold() == match["object"].casefold():
        return None
    return CoverageSourceSpan(start=0, end=len(text) - 1), RelationGapSignature.create(
        normalized_relation_meaning=relation.replace("-", "_"),
        subject_type_id="Person", object_type_id="Person", domain_id="organization",
        evidence_rule_id="direct_assertion:v1",
    )


_RELATION_ROLE_ALIASES = {
    "approved_by": "approver",
    "assigned_to": "assignee",
    "authored_by": "author",
    "cared_for_by": "caregiver",
    "held_by": "holder",
    "made_by": "maker",
    "maintained_by": "maintainer",
    "owed_by": "debtor",
    "owed_to": "creditor",
    "owned_by": "owner",
    "provided_by": "provider",
    "reported_by": "reporter",
    "resolved_by": "resolver",
    "sent_by": "sender",
    "sent_to": "recipient",
}


def _alias_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(part for part in _ALIAS_SEPARATOR.split(normalized) if part)


def _relation_alias_keys(relation_id: str) -> frozenset[str]:
    aliases = {_alias_key(relation_id)}
    for suffix, role in _RELATION_ROLE_ALIASES.items():
        marker = "_" + suffix
        if relation_id.endswith(marker):
            subject = relation_id[: -len(marker)]
            aliases.update(
                {
                    _alias_key(f"{subject} {role}"),
                    _alias_key(f"{role} of {subject}"),
                }
            )
    return frozenset(aliases)


class CoreCoverageGapValidator:
    """Validate a gap against the observation's persisted historical catalog."""

    def __init__(self, memory_plane: MemoryPlaneService, locator: CatalogBundleLocator | None = None) -> None:
        self._memory_plane = memory_plane
        self._locator = locator if locator is not None else PackageIndexedCatalogBundleLocator()

    def covers(self, *, observation: CoverageObservation, signature: RelationGapSignature) -> bool:
        relations = self._pinned_relations(observation)
        return relations is not None and self._represented(signature, relations)

    def validates(
        self,
        *,
        observation: CoverageObservation,
        signature: RelationGapSignature | EntityTypeGapSignature,
    ) -> bool:
        relations = self._pinned_relations(observation)
        if relations is None:
            return False
        corpus = load_default_catalog_acceptance_corpus()
        known_types = {item.type_id for item in corpus.entity_types}
        if isinstance(signature, EntityTypeGapSignature):
            return (
                _alias_key(signature.normalized_type_meaning)
                not in {_alias_key(type_id) for type_id in known_types}
                and signature.proposed_parent_type_id in known_types
                and signature.scope_class in {"G", "P"}
            )
        if (
            signature.subject_type_id not in known_types
            or signature.object_type_id
            not in known_types | {"LocalDate", "Money", "StatusText", "TimeInterval"}
        ):
            return False
        return not self._represented(signature, relations)

    @staticmethod
    def _represented(signature: RelationGapSignature, relations: tuple[CatalogRelationDescriptor, ...]) -> bool:
        meaning = _alias_key(signature.normalized_relation_meaning)
        return any(
            meaning in _relation_alias_keys(row.predicate_id)
            or meaning in {_alias_key(alias) for alias in (row.label, *row.lookup_aliases)}
            for row in relations
        )

    def _pinned_relations(self, observation: CoverageObservation) -> tuple[CatalogRelationDescriptor, ...] | None:
        _, records = self._memory_plane.read_snapshot()
        return pinned_coverage_relations(observation, records=records, locator=self._locator)


def pinned_coverage_relations(
    observation: CoverageObservation, *, records: tuple[CanonicalMemoryRecord, ...], locator: CatalogBundleLocator,
) -> tuple[CatalogRelationDescriptor, ...] | None:
    """Resolve immutable declarations from the exact historical catalog closure."""
    scope = observation.catalog_scope
    digest = observation.catalog_digest
    by_id = {record.memory_id: record for record in records}
    try:
        if isinstance(scope, AgentLocalCatalogAuthorityScope):
            if (observation.principal_id, observation.agent_id) != (scope.principal_id, scope.agent_id):
                return None
            authenticated = AuthenticatedPrincipalAgent(principal_id=scope.principal_id, agent_id=scope.agent_id)
            bundle = locator.locate_historical(
                records, version_id=f"ontology-catalog:{digest}", version_digest=digest,
                scope=scope, authenticated=authenticated,
            )
            if not isinstance(bundle.version, OntologyCatalogVersion):
                return None
            return resolve_learned_catalog_relations(
                bundle.version, record_at=by_id.get, locator=locator, authenticated=authenticated,
            )
        record = by_id.get(catalog_version_memory_id(digest))
        payload = record.content.get("catalog_version") if record is not None else None
        version_id = payload.get("version_id") if isinstance(payload, dict) else None
        if not isinstance(version_id, str):
            return None
        bundle = locator.locate_historical(records, version_id=version_id, version_digest=digest, scope=scope)
        return project_catalog_relations(bundle) if bundle.catalog.catalog_scope == scope else None
    except (CatalogAuthorityError, ValueError):
        return None


def selected_coverage_catalog(
    records: tuple[CanonicalMemoryRecord, ...], *, principal_id: str, agent_id: str | None,
    locator: CatalogBundleLocator,
) -> VerifiedCatalogBundle:
    """Resolve the effective intake catalog before pinning a coverage observation."""
    if agent_id is not None:
        scope = AgentLocalCatalogAuthorityScope(principal_id=principal_id, agent_id=agent_id)
        if has_agent_local_catalog_control(records, scope):
            authenticated = AuthenticatedPrincipalAgent(principal_id=principal_id, agent_id=agent_id)
            bundle, _ = locator.locate_selected(records, scope=scope, authenticated=authenticated)
            if not isinstance(bundle.version, OntologyCatalogVersion):
                raise CatalogAuthorityError("selected learned coverage catalog is unavailable")
            by_id = {record.memory_id: record for record in records}
            resolve_learned_catalog_relations(bundle.version, record_at=by_id.get, locator=locator, authenticated=authenticated)
            return bundle
    return locator.locate_selected(records, scope=CatalogAuthorityScope(schema_version=1, kind="base"))[0]



__all__ = ["CoreCoverageGapValidator"]

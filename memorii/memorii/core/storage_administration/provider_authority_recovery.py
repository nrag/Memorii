"""Content-free recovery inventory for mutable provider authority records."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.persistence.contracts import RuntimePublicationState, canonical_json_digest
from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
from memorii.stores.sqlite.partition import PartitionDataRepository

if TYPE_CHECKING:
    from memorii.core.harness_state.native_memory_authority import NativeMemoryDeployment
    from memorii.core.semantic_ingestion.catalog_authority import SourceScopeGrant
    from memorii.core.storage_administration.service import StorageAdministrationService

LEARNED_CATALOG_AUTHORITY_SOURCE_KINDS = frozenset({
    "learned_ontology_activation_attempt_v1",
    "learned_ontology_catalog_pointer_v1",
    "learned_ontology_catalog_version_v1",
})
PROVIDER_AUTHORITY_SOURCE_KINDS = LEARNED_CATALOG_AUTHORITY_SOURCE_KINDS | {
    "catalog_management_policy_v1",
    "semantic_ingestion_capability_status",
    "semantic_ingestion_catalog_selection_pointer",
    "semantic_ingestion_observation_ledger_activation",
    "semantic_ingestion_structured_grant_state",
    "semantic_ingestion_writer_admission",
    "user_preference_delegation_v1",
}

_MAX_ROWS = 16_384
_MAX_ROW_BYTES = 64 << 10
_DIGEST = r"^[0-9a-f]{64}$"


class ProviderAuthorityCoordinate(BaseModel):
    """An identity and immutable evidence coordinate, with no grant material."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_kind: str
    record_id_digest: str = Field(pattern=_DIGEST)
    record_digest: str = Field(pattern=_DIGEST)
    grant_scope_digest: str | None = Field(default=None, pattern=_DIGEST)
    terminally_revoked: bool | None = None

    @model_validator(mode="after")
    def require_owner(self) -> ProviderAuthorityCoordinate:
        if self.source_kind not in PROVIDER_AUTHORITY_SOURCE_KINDS:
            raise ValueError("provider authority recovery owner is unknown")
        structured_grant = self.source_kind == "semantic_ingestion_structured_grant_state"
        if any((value is not None) != structured_grant for value in (self.terminally_revoked, self.grant_scope_digest)):
            raise ValueError("terminal revocation must belong to a typed structured grant")
        return self


class ProviderAuthorityInventory(BaseModel):
    """The bounded authority coordinates captured at a verified publication."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    records: tuple[ProviderAuthorityCoordinate, ...] = Field(default=(), max_length=_MAX_ROWS)

    @model_validator(mode="after")
    def require_canonical_order(self) -> ProviderAuthorityInventory:
        keys = tuple(record.record_id_digest for record in self.records)
        if keys != tuple(sorted(set(keys))):
            raise ValueError("provider authority inventory is unordered or contains duplicate identities")
        return self

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    def require_historical_coverage(self, historical: ProviderAuthorityInventory) -> None:
        retained = {item.record_id_digest: item for item in self.records}
        for old in historical.records:
            latest = retained.get(old.record_id_digest)
            if latest is None or latest.source_kind != old.source_kind:
                raise RecoveryAuthorityError("integrity_error: archive provider authority is outside retained inventory")
            if latest.grant_scope_digest != old.grant_scope_digest:
                raise RecoveryAuthorityError("integrity_error: retained provider grant changed its immutable scope")
            if old.terminally_revoked and not latest.terminally_revoked:
                raise RecoveryAuthorityError("integrity_error: retained provider authority would undo a terminal denial")

    def merge_verified_terminal_denials(self, observed: ProviderAuthorityInventory) -> ProviderAuthorityInventory:
        """Keep archived authority inert and adopt only additional verified denials."""
        combined = {item.record_id_digest: item for item in self.records}
        for record in observed.records:
            retained = combined.get(record.record_id_digest)
            if retained is None or (retained.source_kind, retained.grant_scope_digest) != (record.source_kind, record.grant_scope_digest):
                raise RecoveryAuthorityError("integrity_error: current provider authority is outside retained scope")
            if record.terminally_revoked and not retained.terminally_revoked:
                combined[record.record_id_digest] = record
        return ProviderAuthorityInventory(records=tuple(combined[key] for key in sorted(combined)))

    def require_structured_denials_materialized(self, observed: ProviderAuthorityInventory) -> None:
        """Reject an archive grant that would reauthorize an independently sealed denial."""
        denied = {record.record_id_digest for record in self.records if record.terminally_revoked}
        if any(record.record_id_digest in denied and record.terminally_revoked is not True for record in observed.records):
            raise RecoveryAuthorityError("needs_reconciliation: a retained structured grant denial is absent from the serving image")

    def require_learned_catalog_materialized(self, observed: ProviderAuthorityInventory) -> None:
        """Refuse serving until the retained learned catalog is present exactly."""
        retained = tuple(row for row in self.records if row.source_kind in LEARNED_CATALOG_AUTHORITY_SOURCE_KINDS)
        current = tuple(row for row in observed.records if row.source_kind in LEARNED_CATALOG_AUTHORITY_SOURCE_KINDS)
        if current != retained:
            raise RecoveryAuthorityError("needs_reconciliation: retained learned catalog authority differs from the serving image")


def require_retained_provider_coverage(
    retained: ProviderAuthorityInventory | None, historical: ProviderAuthorityInventory,
) -> None:
    if retained is not None:
        retained.require_historical_coverage(historical)
    elif historical.records:
        raise RecoveryAuthorityError("needs_reconciliation: retained recovery bundle lacks historical provider authority")


def require_exact_provider_grant_issuance(
    retained: ProviderAuthorityInventory,
    before: ProviderAuthorityInventory,
    after: ProviderAuthorityInventory,
    issued: tuple[ProviderAuthorityCoordinate, ProviderAuthorityCoordinate],
) -> ProviderAuthorityInventory:
    """Bind an observed pair of new grants to its complete retained predecessor."""
    issued_ids = {item.record_id_digest for item in issued}
    if len(issued) != 2 or len(issued_ids) != 2 or any(
        item.source_kind != "semantic_ingestion_structured_grant_state" or item.terminally_revoked is not False
        for item in issued
    ):
        raise RecoveryAuthorityError("denied: provider grant issuance requires two distinct active grant rows")
    return _require_provider_grant_addition(retained, before, after, issued)


def require_exact_native_processing_source_grant_issuance(
    retained: ProviderAuthorityInventory,
    before: ProviderAuthorityInventory,
    after: ProviderAuthorityInventory,
    issued: CanonicalMemoryRecord, *, deployment_digest: str,
) -> ProviderAuthorityInventory:
    """Admit exactly one positive typed source grant into an independent successor."""
    from memorii.core.semantic_ingestion.catalog_authority import SourceScopeGrant, StructuredGrantState

    coordinate = provider_authority_coordinate(issued)
    state = StructuredGrantState.model_validate(issued.content["state"])
    if (
        not isinstance(state.grant, SourceScopeGrant) or not state.active
        or not _matches_native_processing_scope(state.grant, deployment_digest)
    ):
        raise RecoveryAuthorityError("denied: native processing issuance requires one active native source grant")
    return _require_provider_grant_addition(retained, before, after, (coordinate,))


def _matches_native_processing_scope(grant: SourceScopeGrant, deployment_digest: str) -> bool:
    from memorii.core.persistence.runtime_contracts import canonical_runtime_digest

    return (
        grant.grant_version == 1 and re.fullmatch(r"session:[0-9a-f]{64}", grant.source_scope) is not None
        and grant.grant_id == "native-processing-source:" + canonical_runtime_digest((deployment_digest, grant.source_scope))
    )


def _require_provider_grant_addition(
    retained: ProviderAuthorityInventory,
    before: ProviderAuthorityInventory,
    after: ProviderAuthorityInventory,
    issued: tuple[ProviderAuthorityCoordinate, ...],
) -> ProviderAuthorityInventory:
    if retained.merge_verified_terminal_denials(before) != retained:
        raise RecoveryAuthorityError("needs_reconciliation: provider grant issuance has unsealed terminal denials")
    retained.require_structured_denials_materialized(before)
    retained.require_learned_catalog_materialized(before)
    issued_ids = {item.record_id_digest for item in issued}
    if any(row.record_id_digest in issued_ids for row in (*retained.records, *before.records)):
        raise RecoveryAuthorityError("denied: issued provider grant identities must be absent from retained and selected authority")
    if after.records != tuple(sorted((*before.records, *issued), key=lambda row: row.record_id_digest)):
        raise RecoveryAuthorityError("needs_reconciliation: provider grant issuance changed other selected authority")
    return ProviderAuthorityInventory(records=tuple(sorted((*retained.records, *issued), key=lambda row: row.record_id_digest)))


def read_provider_authority_inventory(
    connection: sqlite3.Connection, partition: PartitionDataRepository,
) -> ProviderAuthorityInventory:
    """Project authority from an exact SQLite view verified by the caller."""
    coordinates = (
        provider_authority_coordinate(record)
        for record in _read_authority_records(
            connection, partition, source_kinds=tuple(sorted(PROVIDER_AUTHORITY_SOURCE_KINDS)),
        )
    )
    return ProviderAuthorityInventory(records=tuple(sorted(coordinates, key=lambda item: item.record_id_digest)))


def _read_authority_records(
    connection: sqlite3.Connection, partition: PartitionDataRepository, *, source_kinds: tuple[str, ...],
) -> Iterator[CanonicalMemoryRecord]:
    for index, (key, kind, raw) in enumerate(partition.iter_memory_authority_rows(
        connection, source_kinds=source_kinds, limit=_MAX_ROWS + 1, row_bytes=_MAX_ROW_BYTES,
    )):
        if index == _MAX_ROWS or raw is None:
            raise RecoveryAuthorityError("resource_exhausted: provider authority inventory exceeds its bound")
        record = CanonicalMemoryRecord.model_validate_json(raw)
        if (record.memory_id, record.source_kind) != (key, kind):
            raise RecoveryAuthorityError("integrity_error: provider authority row has substituted identity")
        yield record


def stage_structured_grant_denials(partition: PartitionDataRepository, retained: ProviderAuthorityInventory) -> None:
    """Reapply only authenticated terminal decisions to a private archive image."""
    from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
    from memorii.core.memory_evolution.writer_admission import (
        SemanticWriterAdmissionStore,
        bounded_preplanning_ownership_manifest,
    )
    from memorii.core.memory_plane.service import MemoryPlaneService
    from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
    from memorii.core.semantic_ingestion.catalog_authority import StructuredGrantState

    denied = {record.record_id_digest: record for record in retained.records if record.terminally_revoked}
    if not denied:
        return
    with partition.transaction(write=False) as connection:
        prior_records = tuple(_read_authority_records(
            connection, partition, source_kinds=("semantic_ingestion_structured_grant_state",),
        ))
    affected = []
    for record in prior_records:
        coordinate = provider_authority_coordinate(record)
        denial = denied.get(coordinate.record_id_digest)
        if denial is None:
            continue
        if coordinate.grant_scope_digest != denial.grant_scope_digest:
            raise RecoveryAuthorityError("integrity_error: retained structured denial has a different grant scope")
        if not coordinate.terminally_revoked:
            affected.append(record)
    if not affected:
        return
    plane = MemoryPlaneService(record_store=SqliteMemoryPlaneStore(partition))
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
    atomic = SemanticIngestionAtomicStore(plane, writers)
    binding = writers.commit_binding(writers.current())
    restored_at = datetime.now(UTC)
    for record in affected:
        state = StructuredGrantState.model_validate(record.content["state"])
        prepared = atomic.prepare_existing_structured_grant_revocation(
            grant_kind=state.grant_kind, grant_id=state.grant.grant_id, writer_binding=binding, timestamp=restored_at,
        )
        if prepared.prior != record:
            raise RecoveryAuthorityError("needs_reconciliation: captured archived grant changed during staging")
        plane.conditionally_write_records(
            (prepared.replacement,), preconditions=prepared.preconditions, authorization=prepared.authorization,
        )
    with partition.transaction(write=False) as connection:
        retained.require_structured_denials_materialized(read_provider_authority_inventory(connection, partition))


def provider_authority_coordinate(record: CanonicalMemoryRecord) -> ProviderAuthorityCoordinate:
    from memorii.core.semantic_ingestion.catalog_authority import StructuredGrantState, structured_grant_state_record_id

    revoked, scope = None, None
    if record.source_kind == "semantic_ingestion_structured_grant_state":
        state = StructuredGrantState.model_validate(record.content.get("state"))
        if structured_grant_state_record_id(state.grant_kind, state.grant.grant_id) != record.memory_id:
            raise RecoveryAuthorityError("integrity_error: structured grant has substituted identity")
        revoked = not state.active
        scope = canonical_json_digest(state.grant.model_dump(mode="json"))
    elif record.source_kind in LEARNED_CATALOG_AUTHORITY_SOURCE_KINDS:
        _require_learned_catalog_identity(record)
    return ProviderAuthorityCoordinate(
        source_kind=record.source_kind, record_id_digest=hashlib.sha256(record.memory_id.encode()).hexdigest(),
        record_digest=canonical_json_digest(record.model_dump(mode="json")),
        grant_scope_digest=scope, terminally_revoked=revoked,
    )


def _require_learned_catalog_identity(record: CanonicalMemoryRecord) -> None:
    from memorii.core.semantic_ingestion.learned_relation import (
        CatalogPointer,
        OntologyActivation,
        OntologyCatalogVersion,
        learned_catalog_pointer_memory_id,
        learned_catalog_version_memory_id,
    )
    from memorii.core.semantic_ingestion.ontology_index import KIND_POINTER, KIND_VERSION
    from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

    try:
        if record.source_kind == KIND_POINTER:
            pointer = CatalogPointer.model_validate(record.content["pointer"])
            identity = learned_catalog_pointer_memory_id(pointer.catalog_scope)
        elif record.source_kind == KIND_VERSION:
            version = OntologyCatalogVersion.model_validate(record.content["version"])
            identity = learned_catalog_version_memory_id(version)
        else:
            identity = OntologyActivation.model_validate(record.content["activation"]).attempt_id
    except (KeyError, ValueError) as exc:
        raise RecoveryAuthorityError("integrity_error: learned catalog authority record is malformed") from exc
    if (
        record.memory_id != identity or record.domain is not MemoryDomain.EXECUTION
        or record.status is not CommitStatus.COMMITTED or record.visibility is not MemoryRecordVisibility.INTERNAL_CONTROL
    ):
        raise RecoveryAuthorityError("integrity_error: learned catalog authority row has substituted identity")


def pin_provider_authority_inventory(
    service: StorageAdministrationService, publication: RuntimePublicationState,
) -> ProviderAuthorityInventory:
    """Capture mutable provider authority under an already-held publication fence."""
    with service._verified_recovery_view(publication) as (partition, connection):
        return read_provider_authority_inventory(connection, partition)


def pin_native_processing_source_grant_coordinates(
    service: StorageAdministrationService, publication: RuntimePublicationState, deployment: NativeMemoryDeployment,
) -> dict[str, ProviderAuthorityCoordinate]:
    """Classify exact typed source rows for one current native deployment."""
    from memorii.core.semantic_ingestion.catalog_authority import (
        AuthenticatedPrincipalAgent,
        SourceScopeGrant,
        StructuredGrantState,
    )

    authenticated = AuthenticatedPrincipalAgent(principal_id=deployment.principal, agent_id=deployment.agent_id)
    coordinates = {}
    with service._verified_recovery_view(publication) as (partition, connection):
        for record in _read_authority_records(
            connection, partition, source_kinds=("semantic_ingestion_structured_grant_state",),
        ):
            state = StructuredGrantState.model_validate(record.content["state"])
            grant = state.grant
            if (
                not isinstance(grant, SourceScopeGrant) or grant.authenticated != authenticated
                or not _matches_native_processing_scope(grant, deployment.deployment_id)
            ):
                continue
            coordinate = provider_authority_coordinate(record)
            coordinates[coordinate.record_id_digest] = coordinate
    return coordinates

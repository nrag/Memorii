"""Restore exact local catalog consent from independent encrypted custody."""

from __future__ import annotations

import hashlib
import sqlite3
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.memory_plane.store import (
    MemoryPlanePrecondition,
    RecordAbsentPrecondition,
    RecordDigestPrecondition,
    record_digest,
)
from memorii.core.persistence.contracts import RuntimePublicationState, canonical_json_digest
from memorii.core.semantic_ingestion.catalog_authority import CatalogAuthorityScope, catalog_selection_pointer_memory_id
from memorii.core.semantic_ingestion.catalog_management import (
    CATALOG_MANAGEMENT_POLICY_KIND,
    CatalogManagementPolicy,
    read_catalog_management_policy_record,
)
from memorii.core.storage_administration.base_catalog_recovery import (
    RecoveredBaseCatalog,
    read_recovered_base_catalog,
    stage_recovered_base_catalog,
)
from memorii.core.storage_administration.provider_authority_recovery import (
    ProviderAuthorityInventory,
    provider_authority_coordinate,
)
from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
from memorii.stores.sqlite.partition import PartitionDataRepository

if TYPE_CHECKING:
    from memorii.core.storage_administration.service import StorageAdministrationService

CATALOG_POLICY_MEMBER = ("provider-catalog-policy", "authority_commitment")
_MAX_POLICY_ROWS = 1024
_MAX_ROW_BYTES = 64 << 10
_MAX_POLICY_BYTES = 2 << 20
_BASE_POINTER_ID = catalog_selection_pointer_memory_id(CatalogAuthorityScope(schema_version=1, kind="base"))
_BASE_POINTER_ID_DIGEST = hashlib.sha256(_BASE_POINTER_ID.encode()).hexdigest()


class CatalogPolicyRecoverySnapshot(BaseModel):
    """Exact committed standing consent records, with no host enrollment grants."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    protocol_version: Literal[1] = 1
    repository_id: str = Field(min_length=1)
    records: tuple[CanonicalMemoryRecord, ...] = Field(max_length=_MAX_POLICY_ROWS)
    base_catalog: RecoveredBaseCatalog | None = None

    @model_validator(mode="after")
    def require_canonical_scope(self) -> CatalogPolicyRecoverySnapshot:
        ids = tuple(record.memory_id for record in self.records)
        if ids != tuple(sorted(set(ids))):
            raise ValueError("catalog policy recovery identities are unordered or duplicated")
        for record in self.records:
            if not isinstance(read_catalog_management_policy_record(record), CatalogManagementPolicy):
                raise ValueError("catalog policy recovery cannot import managed enrollment")
        if len(self.model_dump_json().encode()) > _MAX_POLICY_BYTES:
            raise ValueError("catalog policy recovery exceeds its byte bound")
        return self

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    def require_partition(self, repository_id: str) -> None:
        if self.repository_id != repository_id:
            raise RecoveryAuthorityError("integrity_error: retained catalog policy belongs to another repository")

    def require_inventory(self, inventory: ProviderAuthorityInventory | None) -> None:
        if inventory is None:
            raise RecoveryAuthorityError("integrity_error: retained catalog policy lacks provider authority")
        coordinates = (provider_authority_coordinate(record) for record in self.records)
        if {coordinate.record_id_digest: coordinate for coordinate in coordinates} != {
            coordinate.record_id_digest: coordinate for coordinate in inventory.records
            if coordinate.source_kind == CATALOG_MANAGEMENT_POLICY_KIND
        }:
            raise RecoveryAuthorityError("integrity_error: catalog policy bytes differ from retained provider authority")
        if self.base_catalog is None:
            if any(coordinate.record_id_digest == _BASE_POINTER_ID_DIGEST for coordinate in inventory.records):
                raise RecoveryAuthorityError("integrity_error: retained catalog omits its signed base selection")
        else:
            self.base_catalog.require_inventory(inventory)


def read_catalog_policy_snapshot(
    connection: sqlite3.Connection, partition: PartitionDataRepository, *, repository_id: str,
) -> CatalogPolicyRecoverySnapshot | None:
    """Return the bounded complete local policy family from the verified view."""
    records = []
    payload_bytes = 0
    for key, kind, raw in partition.iter_memory_authority_rows(
        connection, source_kinds=(CATALOG_MANAGEMENT_POLICY_KIND,), limit=_MAX_POLICY_ROWS + 1, row_bytes=_MAX_ROW_BYTES,
    ):
        if len(records) == _MAX_POLICY_ROWS or raw is None:
            raise RecoveryAuthorityError("resource_exhausted: catalog policy recovery exceeds its row bound")
        payload_bytes += len(raw.encode())
        if payload_bytes > _MAX_POLICY_BYTES:
            raise RecoveryAuthorityError("resource_exhausted: catalog policy recovery exceeds its byte bound")
        try:
            record = CanonicalMemoryRecord.model_validate_json(raw)
            if (record.memory_id, record.source_kind) != (key, kind):
                raise ValueError("substituted policy identity")
            policy = read_catalog_management_policy_record(record)
        except ValueError as exc:
            raise RecoveryAuthorityError("integrity_error: catalog policy is invalid") from exc
        if not isinstance(policy, CatalogManagementPolicy):
            # Other host owners need their own recovery proof.
            return None
        records.append(record)
    base_catalog = read_recovered_base_catalog(connection, partition)
    if base_catalog is None and partition.read_current_record_row(connection, _BASE_POINTER_ID) is not None:
        return None
    return CatalogPolicyRecoverySnapshot(repository_id=repository_id, records=tuple(records), base_catalog=base_catalog)


def pin_catalog_policy_snapshot(
    service: StorageAdministrationService, publication: RuntimePublicationState,
) -> CatalogPolicyRecoverySnapshot | None:
    with service._verified_recovery_view(publication) as (partition, connection):
        return read_catalog_policy_snapshot(connection, partition, repository_id=publication.repository_id)


def stage_catalog_policy_in_transaction(
    connection: sqlite3.Connection, partition: PartitionDataRepository, snapshot: CatalogPolicyRecoverySnapshot,
    *, repository_id: str,
) -> None:
    """Advance the older private data image through the canonical memory journal."""
    snapshot.require_partition(repository_id)
    historical = read_catalog_policy_snapshot(connection, partition, repository_id=repository_id)
    if historical is None:
        raise RecoveryAuthorityError("unsupported_configuration: catalog policy restore requires local consent")
    old = {record.memory_id: record for record in historical.records}
    current = {record.memory_id: record for record in snapshot.records}
    if old.keys() - current.keys():
        raise RecoveryAuthorityError("integrity_error: historical catalog scope is absent from current consent")
    changed = []
    preconditions: list[MemoryPlanePrecondition] = []
    for key, latest in current.items():
        previous = old.get(key)
        if previous is None:
            changed.append(latest)
            preconditions.append(RecordAbsentPrecondition(memory_id=key))
        elif previous != latest:
            old_policy = read_catalog_management_policy_record(previous)
            latest_policy = read_catalog_management_policy_record(latest)
            if latest_policy.generation <= old_policy.generation:
                raise RecoveryAuthorityError("integrity_error: catalog consent is not a monotonic successor")
            changed.append(latest)
            preconditions.append(RecordDigestPrecondition(memory_id=key, expected_digest=record_digest(previous)))
    if changed:
        SqliteMemoryPlaneStore(partition).apply_batch_in_transaction(
            connection, tuple(changed), expected_revision=None, preconditions=tuple(preconditions),
        )
    if snapshot.base_catalog is not None:
        stage_recovered_base_catalog(connection, partition, snapshot.base_catalog)

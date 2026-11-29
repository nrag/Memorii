"""Recovery for the installed seed and its packaged default selection."""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING, Self

from pydantic import BaseModel, ConfigDict, model_validator

from memorii.core.memory_evolution.writer_admission import (
    SemanticCatalogAuthorityAdministrationAuthorization,
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.memory_plane.store import RecordAbsentPrecondition, RecordDigestPrecondition, record_digest
from memorii.core.semantic_ingestion.catalog_authority import (
    CatalogSelectionPointer,
    CatalogVersion,
    _catalog_selection_pointer_record,
    catalog_selection_pointer_memory_id,
    catalog_version_memory_id,
)
from memorii.core.semantic_ingestion.catalog_capture_pin import (
    PackageIndexedCatalogBundleLocator,
    SeedCatalogBundleLocator,
)
from memorii.core.semantic_ingestion.default_catalog_package import load_packaged_default_catalog_release
from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
from memorii.stores.sqlite.partition import PartitionDataRepository

if TYPE_CHECKING:
    from memorii.core.storage_administration.provider_authority_recovery import ProviderAuthorityInventory


class RecoveredBaseCatalog(BaseModel):
    """Exact immutable versions and the current pointer authenticated by custody."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    seed: CanonicalMemoryRecord
    pointer: CanonicalMemoryRecord
    selected_child: CanonicalMemoryRecord | None = None

    @model_validator(mode="after")
    def require_packaged_selection(self) -> Self:
        seed = SeedCatalogBundleLocator().locate().version
        versions = (self.seed,) if self.selected_child is None else (self.seed, self.selected_child)
        locator = PackageIndexedCatalogBundleLocator()
        locator.locate_historical(versions, version_id=seed.version_id, version_digest=seed.version_digest)
        selected, pointer = locator.locate_selected((*versions, self.pointer), scope=seed.catalog_scope)
        genesis = CatalogSelectionPointer.genesis(version=seed)
        if not isinstance(pointer, CatalogSelectionPointer):
            raise ValueError("retained base selection is invalid")
        if self.selected_child is None:
            valid = pointer == genesis and selected.version == seed
        else:
            child = load_packaged_default_catalog_release().child_version
            valid = (
                selected.version == child and self.selected_child.memory_id == catalog_version_memory_id(child)
                and pointer.pointer_revision == 2 and pointer.predecessor_pointer_digest == genesis.pointer_digest
            )
        if not valid:
            raise ValueError("retained base selection is outside the packaged default lineage")
        return self

    def require_inventory(self, inventory: ProviderAuthorityInventory) -> None:
        from memorii.core.storage_administration.provider_authority_recovery import provider_authority_coordinate

        if provider_authority_coordinate(self.pointer) not in inventory.records:
            raise RecoveryAuthorityError("integrity_error: retained base selection differs from signed authority")


def _read_record(connection: sqlite3.Connection, partition: PartitionDataRepository, key: str) -> CanonicalMemoryRecord | None:
    row = partition.read_current_record_row(connection, key)
    if row is None:
        return None
    data = row["record_json"]
    if not isinstance(data, str) or len(data.encode()) > 64 << 10:
        raise RecoveryAuthorityError("integrity_error: retained base catalog row exceeds its bound")
    return CanonicalMemoryRecord.model_validate_json(data)


def read_recovered_base_catalog(connection: sqlite3.Connection, partition: PartitionDataRepository) -> RecoveredBaseCatalog | None:
    """Capture a supported base selection and its installed package closure."""
    from memorii.core.semantic_ingestion.catalog_authority import CatalogAuthorityScope

    scope = CatalogAuthorityScope(schema_version=1, kind="base")
    pointer = _read_record(connection, partition, catalog_selection_pointer_memory_id(scope))
    if pointer is None:
        return None
    selected = CatalogSelectionPointer.model_validate(pointer.content.get("catalog_selection_pointer"))
    seed_version = SeedCatalogBundleLocator().locate().version
    child = None
    if selected != CatalogSelectionPointer.genesis(version=seed_version):
        default = load_packaged_default_catalog_release().child_version
        if selected.selected_version_id != default.version_id or selected.selected_version_digest != default.version_digest:
            # Other historical package profiles still use the maintenance path.
            return None
        child = _read_record(connection, partition, catalog_version_memory_id(default))
        if child is None:
            raise RecoveryAuthorityError("integrity_error: selected packaged catalog version is missing")
    seed = _read_record(connection, partition, catalog_version_memory_id(seed_version))
    if seed is None:
        raise RecoveryAuthorityError("integrity_error: packaged catalog seed version is missing")
    return RecoveredBaseCatalog(seed=seed, pointer=pointer, selected_child=child)


def stage_recovered_base_catalog(
    connection: sqlite3.Connection, partition: PartitionDataRepository, snapshot: RecoveredBaseCatalog,
) -> None:
    """Replay supported catalog administration steps inside the inert partition."""
    existing = _read_record(connection, partition, snapshot.pointer.memory_id)
    recorded_seed = _read_record(connection, partition, snapshot.seed.memory_id)
    if existing == snapshot.pointer:
        if read_recovered_base_catalog(connection, partition) != snapshot:
            raise RecoveryAuthorityError("integrity_error: archived immutable catalog version differs from custody")
        return
    seed = CatalogVersion.model_validate(snapshot.seed.content.get("catalog_version"))
    genesis = CatalogSelectionPointer.genesis(version=seed)
    store = SqliteMemoryPlaneStore(partition)
    admissions = SemanticWriterAdmissionStore(
        MemoryPlaneService(record_store=store), bounded_preplanning_ownership_manifest(),
    )
    authorization = SemanticCatalogAuthorityAdministrationAuthorization(owner=admissions.claim_catalog_authority_administration(owner=object()))
    if existing is None:
        if recorded_seed is not None:
            raise RecoveryAuthorityError("integrity_error: archived catalog has a seed without its selection")
        seed_pointer = snapshot.pointer if snapshot.selected_child is None else _catalog_selection_pointer_record(genesis).model_copy(
            update={"timestamp": snapshot.seed.timestamp},
        )
        store.apply_batch_in_transaction(
            connection, (snapshot.seed, seed_pointer), expected_revision=None, verified_partition=True,
            preconditions=tuple(RecordAbsentPrecondition(memory_id=record.memory_id) for record in (snapshot.seed, seed_pointer)),
            authorization=authorization, created_at=seed_pointer.timestamp,
        )
        existing = seed_pointer
    elif recorded_seed != snapshot.seed or CatalogSelectionPointer.model_validate(existing.content.get("catalog_selection_pointer")) != genesis:
        raise RecoveryAuthorityError("integrity_error: archived catalog is outside the retained selection lineage")
    if snapshot.selected_child is None:
        if existing != snapshot.pointer:
            raise RecoveryAuthorityError("integrity_error: archived seed selection differs from custody")
    else:
        store.apply_batch_in_transaction(
            connection, (snapshot.selected_child, snapshot.pointer), expected_revision=None, verified_partition=True,
            preconditions=(
                RecordAbsentPrecondition(memory_id=snapshot.selected_child.memory_id),
                RecordDigestPrecondition(memory_id=existing.memory_id, expected_digest=record_digest(existing)),
            ), authorization=authorization, created_at=snapshot.pointer.timestamp,
        )
    if read_recovered_base_catalog(connection, partition) != snapshot:
        raise RecoveryAuthorityError("integrity_error: staged catalog selection differs from custody")

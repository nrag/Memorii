"""Content-free recovery inventory for mutable provider authority records."""

from __future__ import annotations

import hashlib
import sqlite3
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.persistence.contracts import RuntimePublicationState, canonical_json_digest
from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
from memorii.stores.sqlite.partition import PartitionDataRepository

if TYPE_CHECKING:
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


def require_retained_provider_coverage(
    retained: ProviderAuthorityInventory | None, historical: ProviderAuthorityInventory,
) -> None:
    if retained is not None:
        retained.require_historical_coverage(historical)
    elif historical.records:
        raise RecoveryAuthorityError("needs_reconciliation: retained recovery bundle lacks historical provider authority")


def read_provider_authority_inventory(
    connection: sqlite3.Connection, partition: PartitionDataRepository,
) -> ProviderAuthorityInventory:
    """Project authority from an exact SQLite view verified by the caller."""
    coordinates = []
    for key, kind, raw in partition.iter_memory_authority_rows(
        connection, source_kinds=tuple(sorted(PROVIDER_AUTHORITY_SOURCE_KINDS)),
        limit=_MAX_ROWS + 1, row_bytes=_MAX_ROW_BYTES,
    ):
        if len(coordinates) == _MAX_ROWS or raw is None:
            raise RecoveryAuthorityError("resource_exhausted: provider authority inventory exceeds its bound")
        record = CanonicalMemoryRecord.model_validate_json(raw)
        if (record.memory_id, record.source_kind) != (key, kind):
            raise RecoveryAuthorityError("integrity_error: provider authority row has substituted identity")
        coordinates.append(provider_authority_coordinate(record))
    return ProviderAuthorityInventory(records=tuple(sorted(coordinates, key=lambda item: item.record_id_digest)))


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

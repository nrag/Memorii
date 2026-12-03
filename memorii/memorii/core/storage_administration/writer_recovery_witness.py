"""Exact activated semantic writer evidence retained by recovery custody."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import SemanticWriterAdmission, SemanticWriterCommitBinding
from memorii.core.memory_evolution.writer_admission import (
    observation_ledger_ownership_manifest,
    writer_admission_from_record,
    writer_admission_memory_id,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.persistence.contracts import RuntimePublicationState, canonical_json_digest
from memorii.core.storage_administration.provider_authority_recovery import (
    ProviderAuthorityInventory,
    provider_authority_coordinate,
)
from memorii.core.storage_administration.recovery_authority import (
    InstallationControlRecoveryBundle,
    RecoveryAuthorityError,
    decode_recovery_json,
)
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility
from memorii.stores.sqlite.partition import PartitionDataRepository
from memorii.stores.sqlite.private_storage import read_private_file

if TYPE_CHECKING:
    from memorii.core.storage_administration.service import StorageAdministrationService

SEMANTIC_WRITER_MEMBER = ("semantic-writer", "authority_commitment")
_WRITER_KIND = "semantic_ingestion_writer_admission"
_MAX_BYTES = 128 << 10


def _require_canonical_writer_record(record: CanonicalMemoryRecord) -> None:
    content = record.content
    if (
        record != CanonicalMemoryRecord(
            memory_id=writer_admission_memory_id(), domain=MemoryDomain.EXECUTION, text="",
            content=content, source_kind=_WRITER_KIND, status=CommitStatus.COMMITTED,
            timestamp=record.timestamp, visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        )
        or set(content) - {
            "semantic_ingestion_kind", "admission", "manifest", "draining",
            "migration_activation_digest", "policy_activation_digest", "activation_predecessor_binding",
        }
        or ("draining" in content and type(content["draining"]) is not bool)
    ):
        raise ValueError("retained writer witness requires the canonical writer record")
    for name in ("migration_activation_digest", "policy_activation_digest"):
        value = content.get(name)
        if value is not None and (not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None):
            raise ValueError("retained writer witness has an invalid activation coordinate")
    if "activation_predecessor_binding" in content:
        SemanticWriterCommitBinding.model_validate(content["activation_predecessor_binding"])


class SemanticWriterRecoveryWitness(BaseModel):
    """Custody's exact observed writer record, without graph rows or keys."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    repository_id: str = Field(min_length=1, max_length=512)
    record: CanonicalMemoryRecord

    @model_validator(mode="after")
    def require_activated_writer(self) -> SemanticWriterRecoveryWitness:
        _require_canonical_writer_record(self.record)
        admission, manifest = writer_admission_from_record(self.record)
        if (
            admission.activation_digest is None
            or manifest != observation_ledger_ownership_manifest()
            or self.record.content.get("draining") is not False
        ):
            raise ValueError("retained writer witness must be the canonical activated writer record")
        return self

    @property
    def admission(self) -> SemanticWriterAdmission:
        return writer_admission_from_record(self.record)[0]

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    def require_inventory(self, repository_id: str, inventory: ProviderAuthorityInventory | None) -> None:
        if (
            self.repository_id != repository_id or inventory is None
            or provider_authority_coordinate(self.record) not in inventory.records
        ):
            raise RecoveryAuthorityError("integrity_error: retained writer witness differs from provider authority")

    def require_historical_coverage(self, archived: CanonicalMemoryRecord | None, *, repository_id: str) -> None:
        if self.repository_id != repository_id:
            raise RecoveryAuthorityError("integrity_error: retained writer belongs to a different repository")
        if archived is None:
            return
        current_epoch = self.admission.writer_epoch
        _require_canonical_writer_record(archived)
        archived_epoch = writer_admission_from_record(archived)[0].writer_epoch
        if (
            current_epoch < archived_epoch
            or (
                current_epoch == archived_epoch
                and provider_authority_coordinate(self.record) != provider_authority_coordinate(archived)
            )
        ):
            raise RecoveryAuthorityError("integrity_error: retained writer is older than or divergent from the archive")


def read_observed_writer_record(
    connection: sqlite3.Connection, partition: PartitionDataRepository,
) -> CanonicalMemoryRecord | None:
    """Read the exact writer row from the caller's verified partition snapshot."""
    rows = tuple(partition.iter_memory_authority_rows(
        connection, source_kinds=(_WRITER_KIND,), limit=2, row_bytes=_MAX_BYTES // 2,
    ))
    if not rows:
        return None
    if len(rows) != 1 or rows[0][0] != writer_admission_memory_id() or rows[0][2] is None:
        raise RecoveryAuthorityError("integrity_error: semantic writer inventory is unexpected")
    return CanonicalMemoryRecord.model_validate_json(rows[0][2])


def read_observed_writer_witness(
    connection: sqlite3.Connection, partition: PartitionDataRepository, *, repository_id: str,
) -> SemanticWriterRecoveryWitness | None:
    """Capture an activated writer from the caller's verified partition snapshot."""
    record = read_observed_writer_record(connection, partition)
    if record is None:
        return None
    admission, _ = writer_admission_from_record(record)
    if admission.activation_digest is None or record.content.get("draining") is not False:
        return None
    return SemanticWriterRecoveryWitness(repository_id=repository_id, record=record)


def pin_observed_writer_witness(
    service: StorageAdministrationService, publication: RuntimePublicationState,
) -> SemanticWriterRecoveryWitness | None:
    with service._verified_recovery_view(publication) as (partition, connection):
        return read_observed_writer_witness(connection, partition, repository_id=publication.repository_id)


def read_retained_writer_witness(path: Path) -> SemanticWriterRecoveryWitness:
    payload = read_private_file(path, limit=_MAX_BYTES + 1)
    if len(payload) > _MAX_BYTES:
        raise RecoveryAuthorityError("resource_exhausted: retained writer witness exceeds its byte bound")
    return SemanticWriterRecoveryWitness.model_validate(decode_recovery_json(payload))


def read_writer_witness_member(
    manifest: InstallationControlRecoveryBundle, directory: Path, inventory: ProviderAuthorityInventory | None,
) -> SemanticWriterRecoveryWitness | None:
    """Read the witness only from a verified encrypted bundle extraction."""
    for position, member in enumerate(manifest.members):
        if (member.owner_id, member.kind) == SEMANTIC_WRITER_MEMBER:
            if member.schema_version != 1:
                raise RecoveryAuthorityError("unsupported_configuration: retained writer witness codec is unknown")
            witness = read_retained_writer_witness(directory / f"member-{position:03d}.snapshot")
            if member.source_coordinate != witness.digest():
                raise RecoveryAuthorityError("integrity_error: retained writer witness coordinate differs")
            witness.require_inventory(manifest.repository_id, inventory)
            return witness
    return None

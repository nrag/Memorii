"""Provider-owned durable release of exact runtime source references."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Sequence
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    ValidationError,
    model_serializer,
    model_validator,
)

from memorii.core.consolidation.runtime_outputs import MAX_CONSOLIDATION_SOURCE_REFERENCES, ConsolidationSourceReference
from memorii.core.memory_evolution.admission import (
    source_admission_index_record_id,
    source_admission_record_content_digest,
    source_admission_source_digest,
)
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedIngressContext, OperationFenceBinding
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import record_digest
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.key_owner import INSTALLATION_RECOVERY_HEAD_SIGNATURE_PURPOSE, LocalSigningKeyOwner
from memorii.core.persistence.runtime_api import operation_origin_namespace, operation_origin_proof_digest
from memorii.core.persistence.runtime_contracts import (
    OperationOrigin,
    OperationOriginCoordinate,
    RuntimeSourceAdmissionReceipt,
    canonical_runtime_digest,
)
from memorii.core.persistence.runtime_repository import RuntimeStateRepository, publish_runtime_change
from memorii.core.provider.runtime_source_authority import (
    RuntimeSourceAuthorityError,
    RuntimeSourceTaskBinding,
    resolve_runtime_source,
)
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.recovery_authority import (
    InstallationRecoveryHead,
    RecoveryParticipantExpectation,
    SealedRecoveryHead,
    decode_recovery_json,
)
from memorii.core.storage_administration.revoked_identity_view import (
    RefreshingRevokedIdentityView,
    RevokedIdentityServingGate,
)
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility, TemporalValidityStatus
from memorii.stores.sqlite.partition import PartitionDataRepository, RuntimeRowChange
from memorii.stores.sqlite.private_storage import (
    read_private_file,
    require_private_directory,
    require_private_file,
    write_private_file,
)

_GrantID = Annotated[str, Field(pattern=r"^runtime-source-release:[0-9a-f]{64}:[0-9a-f]{64}$")]
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_MAX_ACTIVE_PER_TASK = MAX_CONSOLIDATION_SOURCE_REFERENCES
_MAX_RECOVERY_ENTRIES = 32_768
_MAX_RECOVERY_BYTES = 16 << 20
_MAX_RECOVERY_ROW_BYTES = 64 << 10
_MAX_SEAL_RECEIPT_BYTES = 512 << 10


class RuntimeSourceReleaseDenial(BaseModel):
    """A generation-bound historical identity with no reusable source authority."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    grant_digest: _Digest
    generation_id: str = Field(min_length=1, max_length=512)
    scope_digest: _Digest
    terminally_revoked: bool = Field(strict=True)


class RuntimeSourceReleaseDenialSnapshot(BaseModel):
    """A bounded, ordered inventory of current and previously retired release identities."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    denials: tuple[RuntimeSourceReleaseDenial, ...] = Field(default=(), max_length=_MAX_RECOVERY_ENTRIES)

    @model_validator(mode="after")
    def ordered_unique_denials(self) -> Self:
        ids = tuple(item.grant_digest for item in self.denials)
        if ids != tuple(sorted(set(ids))):
            raise ValueError("source release recovery identities must be ordered and unique")
        if len(json.dumps(self.model_dump(mode="json")).encode("utf-8")) > _MAX_RECOVERY_BYTES:
            raise ValueError("source release recovery inventory exceeds its byte bound")
        return self

    def digest(self) -> str:
        return canonical_runtime_digest(self.model_dump(mode="json"))

    def with_revocation(self, grant_id: str, *, revoked: bool) -> RuntimeSourceReleaseDenialSnapshot:
        key = canonical_runtime_digest(grant_id)
        if not any(entry.grant_digest == key for entry in self.denials):
            raise RuntimeSourceAuthorityError("integrity_error: source release denial identity is missing")
        return RuntimeSourceReleaseDenialSnapshot(denials=tuple(
            entry.model_copy(update={"terminally_revoked": revoked}) if entry.grant_digest == key else entry
            for entry in self.denials
        ))

    def require_historical_coverage(self, archived: RuntimeSourceReleaseDenialSnapshot, *, new_generation_id: str) -> None:
        retained = {item.grant_digest: item for item in self.denials}
        if any(item.generation_id == new_generation_id for item in self.denials):
            raise RuntimeSourceAuthorityError("integrity_error: replacement source release authority names the new generation")
        for item in archived.denials:
            known = retained.get(item.grant_digest)
            if known not in (item, item.model_copy(update={"terminally_revoked": True})):
                raise RuntimeSourceAuthorityError("integrity_error: archived source release is outside independently retained history")

    def merge(self, observed: RuntimeSourceReleaseDenialSnapshot, *, current_generation_id: str) -> RuntimeSourceReleaseDenialSnapshot:
        combined = {item.grant_digest: item for item in self.denials}
        for item in observed.denials:
            previous = combined.get(item.grant_digest)
            if previous is None or previous == item:
                combined[item.grant_digest] = item
            elif previous.model_copy(update={"terminally_revoked": item.terminally_revoked}) != item or (
                previous.terminally_revoked and item.generation_id == current_generation_id
            ):
                raise RuntimeSourceAuthorityError("integrity_error: source release recovery identity or denial changed")
            elif item.terminally_revoked:
                combined[item.grant_digest] = item
        return RuntimeSourceReleaseDenialSnapshot(denials=tuple(combined[key] for key in sorted(combined)))


class SourceReleaseRecoveryEffect(BaseModel):
    """The canonical row and deny-inventory effect of one source revocation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    grant_id: _GrantID
    before_row_digest: _Digest
    after_row_digest: _Digest
    revoked_at: AwareDatetime
    before_count: int = Field(ge=1, strict=True)
    before_inventory_digest: _Digest
    after_inventory_digest: _Digest

    def participant(self) -> RecoveryParticipantExpectation:
        return RecoveryParticipantExpectation(
            participant_id="runtime-source-release", revision=self.before_count,
            pre_state_digest=self.before_inventory_digest, effect_digest=self.after_inventory_digest,
        )

    def require_exact_changes(self, changes: Sequence[RuntimeRowChange]) -> None:
        if len(changes) != 1:
            raise RuntimeSourceAuthorityError("integrity_error: recovery publication changed more than its exact source grant")
        change, = changes
        if (
            change.operation != "update" or change.row.catalog != "runtime_source_release_grants"
            or change.row.key != (self.grant_id,) or change.row.indexed
            or canonical_runtime_digest(change.prior_record_json) != self.before_row_digest
            or canonical_runtime_digest(change.row.record_json) != self.after_row_digest
        ):
            raise RuntimeSourceAuthorityError("integrity_error: recovery publication differs from its exact source grant")


class SourceReleaseRecoveryRevocation(BaseModel):
    """An exact signed-custody operation and the runtime publisher's candidate."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    operation_id: str = Field(min_length=1, max_length=512)
    predecessor: _Digest
    local_authority_digest: _Digest
    prior_publication: RuntimePublicationState
    publication: RuntimePublicationState
    effect: SourceReleaseRecoveryEffect

    def digest(self) -> str:
        return canonical_runtime_digest(self.model_dump(mode="json"))


class RuntimeSourceReleaseGrant(BaseModel):
    """Exact source, observation, task, and provider authority in one signed row."""

    grant_id: _GrantID
    task_id: str = Field(min_length=1, max_length=512)
    task_project: str | None
    binding: RuntimeSourceTaskBinding
    observation_origin: OperationOriginCoordinate
    observation_proof_digest: _Digest
    source: RuntimeSourceAdmissionReceipt
    source_index_record_digest: _Digest
    issued_at: AwareDatetime
    status: Literal["active", "revoked"] = "active"
    version: Literal[1, 2] = 1
    revoked_at: AwareDatetime | None = None
    custody_operation: _Digest | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_serializer(mode="wrap")
    def encode_grant(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        value = handler(self)
        if self.custody_operation is None:
            value.pop("custody_operation", None)
        return value

    @model_validator(mode="after")
    def verify_scope(self) -> Self:
        binding = self.binding
        origin = self.observation_origin
        if (
            binding.installation_id != origin.installation_id
            or binding.repository_id != origin.repository_id
            or binding.generation_id != origin.generation_id
            or binding.runtime_principal != origin.principal
            or binding.client_namespace != origin.client_namespace
            or binding.runtime_task_id != self.task_id or self.source.task_id != self.task_id
            or self.source.delivery_key_digest != binding.delivery_key_digest
            or self.grant_id != _grant_id(origin.generation_id, self.task_id, origin.principal, self.source.source_id)
        ):
            raise ValueError("source release grant scope does not match its admission")
        if (self.status == "active" and (self.version != 1 or self.revoked_at is not None)) or (
            self.status == "revoked" and (self.version != 2 or self.revoked_at is None or self.revoked_at < self.issued_at)
        ):
            raise ValueError("source release grant revocation is invalid")
        return self

    def source_ref(self) -> ConsolidationSourceReference:
        return ConsolidationSourceReference(source_id=self.source.source_id, source_digest=self.source.source_record_digest)


class SourceReleaseRecoveryIssuanceEffect(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    grant: RuntimeSourceReleaseGrant
    before_count: int = Field(ge=0, strict=True)
    before_inventory_digest: _Digest
    after_inventory_digest: _Digest

    @model_validator(mode="after")
    def require_active_custody_grant(self) -> Self:
        if self.grant.status != "active" or self.grant.custody_operation is None:
            raise ValueError("source issuance requires an exact active grant with a custody operation")
        return self

    def participant(self) -> RecoveryParticipantExpectation:
        return RecoveryParticipantExpectation(
            participant_id="runtime-source-release", revision=self.before_count,
            pre_state_digest=self.before_inventory_digest, effect_digest=self.after_inventory_digest,
        )

    def require_exact_changes(self, changes: Sequence[RuntimeRowChange]) -> None:
        if len(changes) != 1:
            raise RuntimeSourceAuthorityError("integrity_error: source issuance must publish one exact row")
        change, = changes
        if (
            change.operation != "create" or change.row.catalog != "runtime_source_release_grants"
            or change.row.key != (self.grant.grant_id,) or change.row.indexed or change.prior_record_json is not None
            or change.row.record_json != self.grant.model_dump_json()
        ):
            raise RuntimeSourceAuthorityError("integrity_error: source issuance publication differs from custody")


class SourceReleaseRecoveryIssuance(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    predecessor: _Digest
    local_authority_digest: _Digest
    prior_journal_ordinal: int = Field(ge=1, strict=True)
    prior_journal_tip: _Digest
    prior_publication: RuntimePublicationState
    publication: RuntimePublicationState
    effect: SourceReleaseRecoveryIssuanceEffect

    def digest(self) -> str:
        return canonical_runtime_digest(self.model_dump(mode="json"))


class SourceReleaseSealReceipt(BaseModel):
    """Local acknowledgement written only after independent issuance sealing."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    plan: SourceReleaseRecoveryIssuance
    head: InstallationRecoveryHead

    @model_validator(mode="after")
    def require_exact_seal(self) -> Self:
        seal = self.head.payload
        publication = self.plan.publication
        if (
            not isinstance(seal, SealedRecoveryHead) or seal.outcome != "applied"
            or seal.predecessor != self.plan.predecessor or seal.operation_digest != self.plan.digest()
            or seal.anchor.publication_digest != publication.payload_digest()
            or (seal.anchor.installation_id, seal.anchor.repository_id) != (publication.installation_id, publication.repository_id)
        ):
            raise ValueError("source issuance receipt lacks the exact independent seal")
        return self

    @staticmethod
    def path(control: Path, operation: str) -> Path:
        return control / "source-release-recovery" / f"{operation}.seal.json"

    @classmethod
    def verifies(cls, control: Path, grant: RuntimeSourceReleaseGrant) -> bool:
        operation = grant.custody_operation
        if operation is None:
            return True
        try:
            raw = read_private_file(cls.path(control, operation), limit=_MAX_SEAL_RECEIPT_BYTES + 1)
            if len(raw) > _MAX_SEAL_RECEIPT_BYTES:
                return False
            receipt = cls.model_validate(decode_recovery_json(raw))
            key_id = receipt.head.signer_key_id
            if receipt.plan.effect.grant != grant or key_id.startswith(".") or not all(
                char.isascii() and (char.isalnum() or char in "_.-") for char in key_id
            ):
                return False
            keys = control / "keys"
            require_private_directory(keys)
            require_private_file(keys / f"{key_id}.key")
            signer = LocalSigningKeyOwner(keys)
            seal = receipt.head.payload
            return (
                isinstance(seal, SealedRecoveryHead)
                and signer.public_key_fingerprint(key_id) == seal.anchor.signer_fingerprint
                and signer.verify(key_id, INSTALLATION_RECOVERY_HEAD_SIGNATURE_PURPOSE, receipt.head.unsigned_digest(), receipt.head.signature)
            )
        except (OSError, ValueError):
            return False


def _task_prefix(generation_id: str, task_id: str, principal: str) -> str:
    return "runtime-source-release:" + canonical_runtime_digest((generation_id, task_id, principal)) + ":"


def _grant_id(generation_id: str, task_id: str, principal: str, source_id: str) -> str:
    return _task_prefix(generation_id, task_id, principal) + canonical_runtime_digest(source_id)


def validate_runtime_source_release_event(
    record_json: str, *, grant_id: str | int, previous_json: str | None,
) -> None:
    """Bind replayed grant state to the owner transition and physical key."""
    grant = RuntimeSourceReleaseGrant.model_validate_json(record_json)
    if grant.grant_id != grant_id:
        raise ValueError("source release grant key differs from its catalog identity")
    if previous_json is None:
        if grant.status != "active":
            raise ValueError("source release grant must begin active")
        return
    previous = RuntimeSourceReleaseGrant.model_validate_json(previous_json)
    if (
        previous.status != "active"
        or grant.status != "revoked"
        or grant.model_dump(exclude={"status", "version", "revoked_at"})
        != previous.model_dump(exclude={"status", "version", "revoked_at"})
    ):
        raise ValueError("source release grant can only be revoked without changing its scope")


def _observation_matches(
    connection: sqlite3.Connection, repository: RuntimeStateRepository, grant: RuntimeSourceReleaseGrant,
) -> bool:
    origin = grant.observation_origin
    row = repository.get_command_receipt_in(connection, operation_origin_namespace(origin), origin.operation_id)
    return row is not None and (
        row.status == "committed"
        and row.operation_origin == origin
        and row.origin_proof_digest == grant.observation_proof_digest
        and row.source_admission == grant.source
        and row.result_digest == grant.source.digest()
    )


def _record(
    connection: sqlite3.Connection, repository: RuntimeStateRepository, memory_id: str,
) -> CanonicalMemoryRecord | None:
    row = repository.partition.read_current_record_row(connection, memory_id)
    return None if row is None else CanonicalMemoryRecord.model_validate_json(row["record_json"])


def _release_is_current(
    connection: sqlite3.Connection,
    repository: RuntimeStateRepository,
    grant: RuntimeSourceReleaseGrant,
    *,
    generation_id: str,
    task_id: str,
    principal: str,
    revoked: RevokedIdentityServingGate,
    now: datetime,
) -> bool:
    binding = grant.binding
    admission = grant.source
    if (
        grant.status != "active"
        or binding.generation_id != generation_id or grant.task_id != task_id or binding.runtime_principal != principal
        or now.utcoffset() is None or now < grant.issued_at
        or revoked.is_revoked_task(task_id) or revoked.is_revoked_task(binding.provider_task_id)
        or revoked.is_revoked_source(admission.source_id) or revoked.is_revoked_record(admission.source_id)
    ):
        return False
    task = repository.get_task_in(connection, task_id)
    if task is None or task.principal != principal or task.project != grant.task_project:
        return False
    try:
        if not SourceReleaseSealReceipt.verifies(repository.partition.protected_storage_root.parent / "control", grant):
            return False
        if not _observation_matches(connection, repository, grant):
            return False
        source = _record(connection, repository, admission.source_id)
        index = _record(connection, repository, source_admission_index_record_id(admission.delivery_key_digest))
        return (
            source is not None and index is not None
            and source.memory_id == admission.source_id
            and source.task_id == binding.provider_task_id and source.session_id == binding.provider_session_id
            and source.source_kind == "semantic_ingestion_source"
            and source.domain == MemoryDomain.TRANSCRIPT and source.is_raw_event
            and source.status == CommitStatus.COMMITTED and source.visibility == MemoryRecordVisibility.INTERNAL_CONTROL
            and source.validity_status not in (TemporalValidityStatus.EXPIRED, TemporalValidityStatus.INVALIDATED)
            and (source.valid_from is None or (source.valid_from.utcoffset() is not None and source.valid_from <= now))
            and (source.valid_to is None or (source.valid_to.utcoffset() is not None and now < source.valid_to))
            and record_digest(source) == admission.source_record_digest
            and source_admission_source_digest(source) == admission.provider_source_digest
            and index.source_kind == "semantic_ingestion_admission_index"
            and record_digest(index) == grant.source_index_record_digest
            and source_admission_record_content_digest(index) == admission.admission_index_digest
            and revoked.keeps_record(source) and revoked.keeps_record(index)
        )
    except (TypeError, ValueError):
        return False


def _generation(connection: sqlite3.Connection, repository: RuntimeStateRepository) -> str | None:
    if not repository.partition.supports_runtime_source_release(connection):
        return None
    row = repository.partition.read_publication_row(connection)
    return None if row is None else str(row["generation_id"])


def get_current_source_release(
    connection: sqlite3.Connection,
    repository: RuntimeStateRepository,
    *,
    task_id: str,
    principal: str,
    source_ref: ConsolidationSourceReference,
    now: datetime,
    revoked: RevokedIdentityServingGate,
) -> RuntimeSourceAdmissionReceipt | None:
    """Return metadata only, from the caller's fenced and verified partition snapshot."""
    generation_id = _generation(connection, repository)
    if generation_id is None:
        return None
    grant_id = _grant_id(generation_id, task_id, principal, source_ref.source_id)
    raw = repository.partition.read_runtime_source_release_grant(connection, grant_id)
    if raw is None:
        return None
    try:
        grant = RuntimeSourceReleaseGrant.model_validate_json(raw)
    except ValidationError:
        return None
    if grant.grant_id != grant_id or grant.source_ref() != source_ref:
        return None
    return grant.source if _release_is_current(
        connection, repository, grant, generation_id=generation_id, task_id=task_id,
        principal=principal, revoked=revoked, now=now,
    ) else None


def list_runtime_released_sources(
    connection: sqlite3.Connection,
    repository: RuntimeStateRepository,
    *,
    task_id: str,
    principal: str,
    now: datetime,
    revoked: RevokedIdentityServingGate,
    limit: int = _MAX_ACTIVE_PER_TASK,
) -> tuple[ConsolidationSourceReference, ...]:
    """Resolve a bounded, stable set for the caller's exact task."""
    if not 1 <= limit <= _MAX_ACTIVE_PER_TASK:
        raise ValueError("runtime source release limit is outside the supported bound")
    generation_id = _generation(connection, repository)
    if generation_id is None:
        return ()
    values: list[ConsolidationSourceReference] = []
    for raw in repository.partition.read_active_runtime_source_release_grants(
        connection, task_prefix=_task_prefix(generation_id, task_id, principal), limit=_MAX_ACTIVE_PER_TASK,
    ):
        try:
            grant = RuntimeSourceReleaseGrant.model_validate_json(raw)
        except ValidationError:
            continue
        if _release_is_current(
            connection, repository, grant, generation_id=generation_id, task_id=task_id,
            principal=principal, revoked=revoked, now=now,
        ):
            values.append(grant.source_ref())
            if len(values) == limit:
                break
    return tuple(values)


class RuntimeSourceReleaseAuthority:
    """Mutate release grants only through the installation publication owner."""

    def __init__(self, administration: StorageAdministrationService) -> None:
        self._administration = administration
        self._retained_path = administration.installation_root / "control" / "retained-source-release-denials.json"

    @staticmethod
    def recovery_rows_in(
        connection: sqlite3.Connection, partition: PartitionDataRepository, publication: RuntimePublicationState,
    ) -> RuntimeSourceReleaseDenialSnapshot:
        """Project typed deny metadata from a caller-verified partition view."""
        if not partition.supports_runtime_source_release(connection):
            return RuntimeSourceReleaseDenialSnapshot()
        generations = {publication.data_generation_id, *(item.generation_id for item in publication.runtime_history_ancestry)}
        entries = []
        for key, raw in partition.iter_runtime_source_release_recovery_rows(
            connection, limit=_MAX_RECOVERY_ENTRIES + 1, row_bytes=_MAX_RECOVERY_ROW_BYTES,
        ):
            if len(entries) >= _MAX_RECOVERY_ENTRIES or raw is None:
                raise RuntimeSourceAuthorityError("resource_exhausted: source release recovery inventory exceeds its bound")
            grant = RuntimeSourceReleaseGrant.model_validate_json(raw)
            if grant.grant_id != key or (
                (grant.binding.installation_id, grant.binding.repository_id) != (publication.installation_id, publication.repository_id)
                or grant.binding.generation_id not in generations
            ):
                raise RuntimeSourceAuthorityError("integrity_error: source release recovery row has foreign authority")
            entries.append(RuntimeSourceReleaseDenial(
                grant_digest=canonical_runtime_digest(key), generation_id=grant.binding.generation_id,
                scope_digest=canonical_runtime_digest(grant.model_dump(mode="json", exclude={"status", "version", "revoked_at"})),
                terminally_revoked=grant.status == "revoked",
            ))
        return RuntimeSourceReleaseDenialSnapshot(denials=tuple(sorted(entries, key=lambda item: item.grant_digest)))

    def recovery_snapshot(self, publication: RuntimePublicationState) -> RuntimeSourceReleaseDenialSnapshot:
        """Read and authenticate the selected SQLite image under the owner publication fence."""
        from memorii.core.storage_administration.replacement_restore import expected_replacement_source_release_denials

        service = self._administration
        path, _ = service._active_partition_selection(recovery_publication=publication)
        # SQLite verification cookies are connection-local. Reuse the
        # canonical handle in normal maintenance; privately reopen and fully
        # verify during exact mode-recovery quarantine.
        with ExitStack() as stack:
            canonical = not service.mode_recovery_pending()
            if canonical:
                partition = service.partition()
            else:
                partition = stack.enter_context(PartitionDataRepository(
                    path, require_existing=True, protected_storage_root=service.installation_root / "partition",
                ))
            connection = stack.enter_context(partition.transaction(write=False))
            row = partition.read_publication_row(connection)
            cookie = partition.verification_cookie(connection)
            digest = publication.payload_digest()
            verified = (
                canonical and service._verified_tuples.get(digest) == cookie
                and partition.has_verified_manifest_base(connection, publication.manifest_digest)
            )
            if (
                row is None or row["tuple_digest"] != digest
                or (partition.supports_runtime_history(connection) and not service._matches_signed_publication(row, publication))
                or (not verified and not service._matches_materialization(connection, publication, partition=partition, cookie=cookie))
            ):
                raise RuntimeSourceAuthorityError("integrity_error: source release recovery catalog is unverified")
            observed = self.recovery_rows_in(connection, partition, publication)
            if partition.verification_cookie(connection) != cookie:
                raise RuntimeSourceAuthorityError("integrity_error: source release recovery catalog changed")
            if canonical:
                service._verified_tuples = {digest: cookie}
        expected = expected_replacement_source_release_denials(service, publication)
        retained = self.retained_recovery_snapshot(expected_digest=expected)
        return observed if retained is None else retained.merge(observed, current_generation_id=publication.data_generation_id)

    def retained_recovery_snapshot(self, *, expected_digest: str | None) -> RuntimeSourceReleaseDenialSnapshot | None:
        from memorii.core.storage_administration.recovery_authority import decode_recovery_json

        try:
            content = read_private_file(self._retained_path, limit=_MAX_RECOVERY_BYTES + 1)
        except FileNotFoundError as exc:
            if expected_digest is not None:
                raise RuntimeSourceAuthorityError("integrity_error: retained source release denials are missing") from exc
            return None
        if len(content) > _MAX_RECOVERY_BYTES:
            raise RuntimeSourceAuthorityError("resource_exhausted: retained source release denials exceed their byte bound")
        snapshot = RuntimeSourceReleaseDenialSnapshot.model_validate(decode_recovery_json(content))
        if expected_digest != snapshot.digest():
            raise RuntimeSourceAuthorityError("integrity_error: retained source release denials do not match the replacement proof")
        return snapshot

    def restore_recovery_snapshot(self, snapshot: RuntimeSourceReleaseDenialSnapshot) -> None:
        """Retain opaque denial history only inside a private, quarantined replacement."""
        from memorii.core.storage_administration.service import REPLACEMENT_RECOVERY_QUARANTINE

        if self._administration._control_state().quarantined_reason != REPLACEMENT_RECOVERY_QUARANTINE:
            raise RuntimeSourceAuthorityError("denied: source release denial restore requires an inert replacement")
        contents = snapshot.model_dump_json().encode("utf-8")
        if len(contents) > _MAX_RECOVERY_BYTES:
            raise RuntimeSourceAuthorityError("resource_exhausted: retained source release denials exceed their byte bound")
        write_private_file(self._retained_path, contents, exclusive=True)

    def plan_recovery_effect(
        self, grant_id: str, *, publication: RuntimePublicationState, before: RuntimeSourceReleaseDenialSnapshot,
        revoked_at: datetime,
    ) -> SourceReleaseRecoveryEffect:
        """Plan a terminal revocation without mutating or releasing the source."""
        partition = self._administration.partition()
        with partition.transaction(write=False) as connection:
            if not partition.supports_runtime_source_release(connection):
                raise _denied()
            raw = partition.read_runtime_source_release_grant(connection, grant_id)
        if raw is None:
            raise _denied()
        previous = RuntimeSourceReleaseGrant.model_validate_json(raw)
        if (
            previous.status != "active" or previous.grant_id != grant_id
            or previous.binding.installation_id != publication.installation_id
            or previous.binding.repository_id != publication.repository_id
            or previous.binding.generation_id != publication.data_generation_id
        ):
            raise _denied()
        when = max(previous.issued_at, revoked_at)
        revoked = self._revoked(previous, when)
        return SourceReleaseRecoveryEffect(
            grant_id=grant_id, before_row_digest=canonical_runtime_digest(raw),
            after_row_digest=canonical_runtime_digest(revoked.model_dump_json()), revoked_at=when,
            before_count=len(before.denials), before_inventory_digest=before.digest(),
            after_inventory_digest=before.with_revocation(grant_id, revoked=True).digest(),
        )

    @staticmethod
    def _revoked(previous: RuntimeSourceReleaseGrant, now: datetime) -> RuntimeSourceReleaseGrant:
        return previous.model_copy(update={
            "version": 2, "status": "revoked", "revoked_at": max(previous.issued_at, now),
        })

    @classmethod
    def apply_recovery_effect(
        cls, connection: sqlite3.Connection, partition: PartitionDataRepository, effect: SourceReleaseRecoveryEffect,
    ) -> None:
        raw = partition.read_runtime_source_release_grant(connection, effect.grant_id)
        if raw is None or canonical_runtime_digest(raw) != effect.before_row_digest:
            raise RuntimeSourceAuthorityError("needs_reconciliation: prior source release grant changed")
        revoked = cls._revoked(RuntimeSourceReleaseGrant.model_validate_json(raw), effect.revoked_at)
        encoded = revoked.model_dump_json()
        if canonical_runtime_digest(encoded) != effect.after_row_digest:
            raise RuntimeSourceAuthorityError("needs_reconciliation: source release revocation differs from its reviewed effect")
        partition.write_runtime_source_release_grant(
            connection, grant_id=effect.grant_id, record_json=encoded, previous_json=raw,
        )

    def require_recovery_effect(self, effect: SourceReleaseRecoveryEffect) -> None:
        partition = self._administration.partition()
        with partition.transaction(write=False) as connection:
            raw = partition.read_runtime_source_release_grant(connection, effect.grant_id)
        if raw is None or canonical_runtime_digest(raw) != effect.after_row_digest:
            raise RuntimeSourceAuthorityError("needs_reconciliation: committed source release revocation differs from custody")

    @staticmethod
    def require_issuance_capacity(connection: sqlite3.Connection, partition: PartitionDataRepository, grant: RuntimeSourceReleaseGrant) -> None:
        if len(partition.read_active_runtime_source_release_grants(
            connection, task_prefix=_task_prefix(grant.binding.generation_id, grant.task_id, grant.binding.runtime_principal),
            limit=_MAX_ACTIVE_PER_TASK,
        )) >= _MAX_ACTIVE_PER_TASK:
            raise RuntimeSourceAuthorityError("resource_exhausted: task runtime source release limit reached")

    def issue(
        self,
        *,
        capability: OwnerCapability,
        observation_origin: OperationOrigin,
        binding: RuntimeSourceTaskBinding,
        operation_fence: OperationFenceBinding,
        resolve_ingress: Callable[[], AuthenticatedIngressContext | None],
    ) -> RuntimeSourceReleaseGrant:
        committed: list[RuntimeSourceReleaseGrant] = []
        publication: list[RuntimePublicationState] = []
        origin = observation_origin.coordinate
        administration = self._administration
        require_owner_capability(administration, capability)

        def authorize(state: InstallationControlState, finalized: RuntimePublicationState) -> None:
            require_owner_capability(administration, capability)
            administration.require_unregistered_recovery()
            if (
                state.mode != "active" or origin.generation_id != finalized.data_generation_id
                or not administration.verify_operation_origin(observation_origin)
            ):
                raise _denied()
            publication.append(finalized)

        def apply(connection: sqlite3.Connection, repository: RuntimeStateRepository) -> None:
            grant = self._plan_issuance(
                connection, repository, publication=publication[0], observation_origin=observation_origin,
                binding=binding, operation_fence=operation_fence, resolve_ingress=resolve_ingress, now=datetime.now(UTC),
            )
            grant_id = grant.grant_id
            raw = repository.partition.read_runtime_source_release_grant(connection, grant_id)
            if raw is not None:
                previous = RuntimeSourceReleaseGrant.model_validate_json(raw)
                if previous != grant.model_copy(update={"issued_at": previous.issued_at}):
                    raise _denied()
                committed.append(previous)
                return
            self.require_issuance_capacity(connection, repository.partition, grant)
            repository.partition.write_runtime_source_release_grant(
                connection, grant_id=grant_id, record_json=grant.model_dump_json(), previous_json=None,
            )
            committed.append(grant)

        publish_runtime_change(administration, apply, validate_authority=authorize)
        return committed[0]

    def _plan_issuance(
        self, connection: sqlite3.Connection, repository: RuntimeStateRepository, *,
        publication: RuntimePublicationState, observation_origin: OperationOrigin,
        binding: RuntimeSourceTaskBinding, operation_fence: OperationFenceBinding,
        resolve_ingress: Callable[[], AuthenticatedIngressContext | None], now: datetime,
        custody_operation: str | None = None,
    ) -> RuntimeSourceReleaseGrant:
        origin = observation_origin.coordinate
        proof_digest = operation_origin_proof_digest(observation_origin)
        revoked = RefreshingRevokedIdentityView(self._administration.installation_root / "control")
        if not repository.partition.supports_runtime_source_release(connection):
            raise RuntimeSourceAuthorityError("unsupported_configuration: runtime source release catalog upgrade required")
        task = repository.get_task_in(connection, binding.runtime_task_id)
        observation = repository.get_command_receipt_in(connection, operation_origin_namespace(origin), origin.operation_id)
        if (
            task is None or task.principal != origin.principal or revoked.is_revoked_task(task.task_id)
            or observation is None or observation.status != "committed" or observation.operation_origin != origin
            or observation.origin_proof_digest != proof_digest
            or observation.source_admission is None
        ):
            raise _denied()
        source = observation.source_admission
        evidence = resolve_runtime_source(
            connection, repository.partition, finalized=publication, origin=origin, runtime_task_id=task.task_id,
            source_digest=source.provider_source_digest, operation_fence=operation_fence, resolve_ingress=resolve_ingress,
            binding=binding, revoked=revoked, now=now,
        )
        if (
            evidence.source_ref != ConsolidationSourceReference(
                source_id=source.source_id, source_digest=source.source_record_digest,
            )
            or evidence.admission_index_digest != source.admission_index_digest
            or evidence.delivery_key_digest != source.delivery_key_digest
            or evidence.source_write_revision != source.source_write_revision
            or evidence.source_type != source.source_type or evidence.modalities != source.modalities
            or evidence.retained_at != source.retained_at
        ):
            raise _denied()
        index = _record(connection, repository, source_admission_index_record_id(source.delivery_key_digest))
        if index is None:
            raise _denied()
        grant_id = _grant_id(origin.generation_id, task.task_id, origin.principal, source.source_id)
        grant = RuntimeSourceReleaseGrant(
            grant_id=grant_id, task_id=task.task_id, task_project=task.project, binding=binding,
            observation_origin=origin, observation_proof_digest=proof_digest, source=source,
            source_index_record_digest=record_digest(index), issued_at=now, custody_operation=custody_operation,
        )
        return grant

    def revoke(self, *, capability: OwnerCapability, grant_id: str) -> RuntimeSourceReleaseGrant:
        """Revoke terminally. The replay chain retains the active-to-revoked transition."""
        administration = self._administration
        committed: list[RuntimeSourceReleaseGrant] = []
        publication: list[RuntimePublicationState] = []
        require_owner_capability(administration, capability)

        def authorize(_state: InstallationControlState, finalized: RuntimePublicationState) -> None:
            require_owner_capability(administration, capability)
            administration.require_unregistered_recovery()
            publication.append(finalized)

        def apply(connection: sqlite3.Connection, repository: RuntimeStateRepository) -> None:
            if not repository.partition.supports_runtime_source_release(connection):
                raise _denied()
            raw = repository.partition.read_runtime_source_release_grant(connection, grant_id)
            if raw is None:
                raise _denied()
            previous = RuntimeSourceReleaseGrant.model_validate_json(raw)
            if previous.grant_id != grant_id or previous.binding.generation_id != publication[0].data_generation_id:
                raise _denied()
            if previous.status == "revoked":
                committed.append(previous)
                return
            revoked = self._revoked(previous, datetime.now(UTC))
            repository.partition.write_runtime_source_release_grant(
                connection, grant_id=grant_id, record_json=revoked.model_dump_json(), previous_json=raw,
            )
            committed.append(revoked)

        publish_runtime_change(administration, apply, validate_authority=authorize)
        return committed[0]


def _denied() -> RuntimeSourceAuthorityError:
    return RuntimeSourceAuthorityError("denied: governed runtime source release is unavailable")

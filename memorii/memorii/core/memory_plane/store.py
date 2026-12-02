"""Memory-plane storage contracts and in-memory/JSONL implementations."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_bytes
from threading import RLock
from typing import Annotated, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_plane.file_lock import locked_file
from memorii.core.memory_plane.models import CanonicalMemoryRecord, MemoryRecordFence
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

SEMANTIC_CHECKPOINT_SECRET_PURPOSE = "semantic-ingestion-replay-checkpoint-signing"
_SEMANTIC_RECOVERY_CHECKPOINT_SECRET_PREFIX = SEMANTIC_CHECKPOINT_SECRET_PURPOSE + ":recovery:"
_SEMANTIC_CHECKPOINT_KEY_ID = "semantic-ingestion-checkpoint-key"
_SEMANTIC_CHECKPOINT_SIGNATURE_DOMAIN = b"memorii.semantic-replay-checkpoint-signature.v1\0"
RUNTIME_WRITEBACK_CANDIDATE_SOURCE_KIND = "runtime_writeback_candidate"
RUNTIME_WRITEBACK_CANDIDATE_ID_PREFIX = "cand:runtime:"


def semantic_recovery_checkpoint_secret_purpose(recovery_id: str) -> str:
    if len(recovery_id) != 64 or any(character not in "0123456789abcdef" for character in recovery_id):
        raise ValueError("semantic checkpoint recovery identity is invalid")
    return _SEMANTIC_RECOVERY_CHECKPOINT_SECRET_PREFIX + recovery_id


def is_semantic_recovery_checkpoint_secret_purpose(purpose: str) -> bool:
    return purpose.startswith(_SEMANTIC_RECOVERY_CHECKPOINT_SECRET_PREFIX)


@runtime_checkable
class CheckpointSignatureAuthority(Protocol):
    """Opaque backend-owned signer/verifier without raw-key access."""

    @property
    def key_id(self) -> str: ...

    @property
    def public_key_fingerprint(self) -> str: ...

    def sign_checkpoint_digest(self, checkpoint_digest: str) -> str: ...

    def verify_checkpoint_signature(
        self,
        checkpoint_digest: str,
        signature: str,
    ) -> bool: ...


class CatalogMetadataSnapshot(Protocol):
    """Transaction-local canonical rows for protected catalog selection."""

    def record(self, memory_id: str) -> CanonicalMemoryRecord | None: ...

    def activation_attempts(self, *, principal_id: str, agent_id: str) -> Iterable[CanonicalMemoryRecord]: ...


@runtime_checkable
class ManagedCatalogMetadataStore(Protocol):
    def read_catalog_metadata_linearized(
        self, callback: Callable[[int, CatalogMetadataSnapshot], object],
    ) -> object: ...

    def read_exact_catalog_snapshot(
        self, callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object: ...


class BackendCheckpointSignatureAuthority:
    __slots__ = ("_key_id", "_secret")

    def __init__(self, secret: bytes, *, recovery_id: str | None = None) -> None:
        self._secret = secret
        self._key_id = _SEMANTIC_CHECKPOINT_KEY_ID
        if recovery_id is not None:
            semantic_recovery_checkpoint_secret_purpose(recovery_id)
            self._key_id += f":recovery:{recovery_id}"

    @property
    def key_id(self) -> str:
        return self._key_id

    @property
    def public_key_fingerprint(self) -> str:
        return hashlib.sha256(self._secret).hexdigest()

    def sign_checkpoint_digest(self, checkpoint_digest: str) -> str:
        return hmac.new(
            self._secret,
            _SEMANTIC_CHECKPOINT_SIGNATURE_DOMAIN + checkpoint_digest.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()

    def verify_checkpoint_signature(
        self,
        checkpoint_digest: str,
        signature: str,
    ) -> bool:
        return hmac.compare_digest(
            self.sign_checkpoint_digest(checkpoint_digest),
            signature,
        )


class MemoryPlaneRevisionConflictError(RuntimeError):
    """Raised when a unit of work commits against a stale store revision."""


class MemoryPlaneCorruptionError(RuntimeError):
    """Raised when persisted memory cannot be replayed without data loss."""


def read_protected_secret_file(path: Path, *, length: int) -> bytes:
    """Read an immutable protected key without taking a write lock."""
    try:
        mode = path.stat().st_mode & 0o777
        secret = path.read_bytes()
    except OSError as exc:
        raise MemoryPlaneCorruptionError("protected secret is unreadable") from exc
    if mode & 0o077 or len(secret) != length:
        raise MemoryPlaneCorruptionError("protected secret permissions or length are invalid")
    return secret


class MemoryPlaneGovernedWritePolicyRequiredError(RuntimeError):
    """A governed namespace was written without its installed policy."""


class MemoryPlaneWriteAuthorization:
    """Opaque authorization owned by a feature policy, not the memory plane."""


@dataclass(frozen=True)
class RuntimeCandidateWriteAuthorization(MemoryPlaneWriteAuthorization):
    """In-process authorization for one exact immutable candidate effect."""

    memory_id: str
    digest: str


@dataclass(frozen=True)
class NonsemanticSuppressionWriteAuthorization(MemoryPlaneWriteAuthorization):
    """Authorize one immutable directive after the custody owner proves its scope."""

    suppression_id: str
    digest: str


def is_runtime_writeback_candidate(record: CanonicalMemoryRecord) -> bool:
    return (
        record.source_kind == RUNTIME_WRITEBACK_CANDIDATE_SOURCE_KIND
        or record.memory_id.startswith(RUNTIME_WRITEBACK_CANDIDATE_ID_PREFIX)
    )


@dataclass(frozen=True)
class MemoryPlaneTimedWriteSnapshot:
    """One detached full-write snapshot with backend-atomic UTC creation time."""

    write_revision: int
    records: tuple[CanonicalMemoryRecord, ...]
    created_at: datetime

    def __post_init__(self) -> None:
        if type(self.write_revision) is not int or self.write_revision < 0:
            raise ValueError("snapshot write revision must be a nonnegative integer")
        if self.created_at.tzinfo is None or self.created_at.utcoffset() != timedelta(0):
            raise ValueError("snapshot created_at must be timezone-aware UTC")
        object.__setattr__(self, "created_at", self.created_at.astimezone(UTC))


class GovernedWritePolicy(Protocol):
    def validate(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        current: tuple[CanonicalMemoryRecord, ...],
        authorization: MemoryPlaneWriteAuthorization | None,
    ) -> None: ...


@runtime_checkable
class IndexedGovernedWritePolicy(GovernedWritePolicy, Protocol):
    """A policy that can identify its complete read set for a closed write shape."""

    def required_current_record_ids(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        authorization: MemoryPlaneWriteAuthorization | None,
    ) -> frozenset[str] | None:
        """Name every record used by validate, or require the full snapshot."""
        ...


class RecordAbsentPrecondition(BaseModel):
    kind: Literal["record_absent"] = "record_absent"
    memory_id: str = Field(min_length=1)

    model_config = ConfigDict(extra="forbid", frozen=True)


class RecordDigestPrecondition(BaseModel):
    kind: Literal["record_digest"] = "record_digest"
    memory_id: str = Field(min_length=1)
    expected_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    model_config = ConfigDict(extra="forbid", frozen=True)


class RecordFencePrecondition(BaseModel):
    kind: Literal["record_fence"] = "record_fence"
    memory_id: str = Field(min_length=1)
    expected_fence: MemoryRecordFence

    model_config = ConfigDict(extra="forbid", frozen=True)


MemoryPlanePrecondition = Annotated[
    RecordAbsentPrecondition | RecordDigestPrecondition | RecordFencePrecondition,
    Field(discriminator="kind"),
]


class PersistedBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int
    data_revision: int = Field(ge=0)
    records: tuple[CanonicalMemoryRecord, ...]
    checksum: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def create(
        cls,
        *,
        revision: int,
        data_revision: int,
        records: tuple[CanonicalMemoryRecord, ...],
    ) -> PersistedBatch:
        return cls(
            revision=revision,
            data_revision=data_revision,
            records=records,
            checksum=_batch_checksum(revision, data_revision, records),
        )

    @model_validator(mode="after")
    def validate_checksum(self) -> PersistedBatch:
        if self.checksum != _batch_checksum(self.revision, self.data_revision, self.records):
            raise ValueError("memory-plane batch checksum mismatch")
        return self


class MemoryPlaneStore(Protocol):
    @property
    def durable(self) -> bool: ...

    def load_or_create_protected_secret(self, *, purpose: str, length: int) -> bytes: ...

    def write_records(
        self, records: tuple[CanonicalMemoryRecord, ...], *, authorization: MemoryPlaneWriteAuthorization | None = None
    ) -> int: ...

    def stage_record(
        self,
        record: CanonicalMemoryRecord,
        *,
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> None: ...

    def upsert_record(
        self,
        record: CanonicalMemoryRecord,
        *,
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> None: ...

    def install_governed_write_policy(self, policy: GovernedWritePolicy) -> None: ...

    def revision(self) -> int: ...

    def apply_batch(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        *,
        expected_revision: int | None,
        expected_write_revision: int | None = None,
        preconditions: tuple[MemoryPlanePrecondition, ...] = (),
        authorization: MemoryPlaneWriteAuthorization | None = None,
        transaction_precondition: Callable[[], None] | None = None,
    ) -> int: ...

    def read_snapshot(self) -> tuple[int, tuple[CanonicalMemoryRecord, ...]]: ...

    def read_snapshot_linearized(
        self,
        callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object: ...

    def read_verified_write_snapshot_linearized(
        self, callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object: ...

    def read_write_snapshot(self) -> tuple[int, tuple[CanonicalMemoryRecord, ...]]: ...

    def read_timed_write_snapshot(
        self, *, now: Callable[[], datetime]
    ) -> MemoryPlaneTimedWriteSnapshot: ...

    def get_record(self, memory_id: str) -> CanonicalMemoryRecord | None: ...

    def list_records(
        self,
        *,
        status: CommitStatus | None = None,
        domains: list[MemoryDomain] | None = None,
        source_kind: str | None = None,
    ) -> list[CanonicalMemoryRecord]: ...


class InMemoryMemoryPlaneStore:
    def __init__(self) -> None:
        self._records: dict[str, CanonicalMemoryRecord] = {}
        self._revision = 0
        self._write_revision = 0
        self._lock = RLock()
        self._governed_write_policy: GovernedWritePolicy | None = None
        self._protected_secrets: dict[str, bytes] = {}
        self._checkpoint_signature_owner: object | None = None
        self._checkpoint_signature_authority: BackendCheckpointSignatureAuthority | None = None

    @property
    def durable(self) -> bool:
        return False

    def load_or_create_protected_secret(self, *, purpose: str, length: int) -> bytes:
        if purpose == SEMANTIC_CHECKPOINT_SECRET_PURPOSE or is_semantic_recovery_checkpoint_secret_purpose(purpose):
            raise PermissionError("checkpoint signing material is backend-private")
        return self._load_or_create_protected_secret(
            purpose=purpose,
            length=length,
        )

    def _load_or_create_protected_secret(
        self,
        *,
        purpose: str,
        length: int,
    ) -> bytes:
        if not purpose or length < 32:
            raise ValueError("protected secret purpose or length is invalid")
        with self._lock:
            secret = self._protected_secrets.get(purpose)
            if secret is None:
                secret = token_bytes(length)
                self._protected_secrets[purpose] = secret
            if len(secret) != length:
                raise MemoryPlaneCorruptionError("protected secret length changed")
            return bytes(secret)

    def _claim_semantic_checkpoint_signature_authority(
        self,
        *,
        owner: object,
        existing_only: bool = False,
    ) -> CheckpointSignatureAuthority:
        with self._lock:
            if self._checkpoint_signature_owner is None:
                self._checkpoint_signature_owner = owner
            elif self._checkpoint_signature_owner is not owner:
                raise PermissionError("checkpoint signing authority is already owned")
            if self._checkpoint_signature_authority is None:
                if existing_only:
                    secret = self._protected_secrets.get(SEMANTIC_CHECKPOINT_SECRET_PURPOSE)
                    if secret is None or len(secret) != 32:
                        raise MemoryPlaneCorruptionError("protected checkpoint key is unavailable")
                else:
                    secret = self._load_or_create_protected_secret(
                        purpose=SEMANTIC_CHECKPOINT_SECRET_PURPOSE,
                        length=32,
                    )
                self._checkpoint_signature_authority = BackendCheckpointSignatureAuthority(secret)
            return self._checkpoint_signature_authority

    def install_governed_write_policy(self, policy: GovernedWritePolicy) -> None:
        self._governed_write_policy = policy

    def stage_record(
        self,
        record: CanonicalMemoryRecord,
        *,
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> None:
        self.write_records((record,), authorization=authorization)

    def upsert_record(
        self,
        record: CanonicalMemoryRecord,
        *,
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> None:
        self.write_records((record,), authorization=authorization)

    def write_records(
        self, records: tuple[CanonicalMemoryRecord, ...], *, authorization: MemoryPlaneWriteAuthorization | None = None
    ) -> int:
        with self._lock:
            return self._apply_locked(records, preconditions=(), authorization=authorization)

    def revision(self) -> int:
        with self._lock:
            return self._revision

    def apply_batch(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        *,
        expected_revision: int | None,
        expected_write_revision: int | None = None,
        preconditions: tuple[MemoryPlanePrecondition, ...] = (),
        authorization: MemoryPlaneWriteAuthorization | None = None,
        transaction_precondition: Callable[[], None] | None = None,
    ) -> int:
        with self._lock:
            validate_expected_write_revision(expected_write_revision)
            if transaction_precondition is not None:
                transaction_precondition()
            if expected_revision is not None and expected_revision != self._revision:
                raise MemoryPlaneRevisionConflictError(
                    f"memory-plane revision changed: expected {expected_revision}, actual {self._revision}"
                )
            if expected_write_revision is not None and expected_write_revision != self._write_revision:
                raise MemoryPlaneRevisionConflictError(
                    "memory-plane write revision changed: "
                    f"expected {expected_write_revision}, actual {self._write_revision}"
                )
            return self._apply_locked(records, preconditions=preconditions, authorization=authorization)

    def _apply_locked(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        *,
        preconditions: tuple[MemoryPlanePrecondition, ...],
        authorization: MemoryPlaneWriteAuthorization | None,
    ) -> int:
        validate_preconditions(self._records, preconditions)
        validate_governed_write(
            self._governed_write_policy,
            records,
            tuple(self._records.values()),
            authorization,
        )
        updated = dict(self._records)
        for record in records:
            updated[record.memory_id] = clone_record(record)
        self._records = updated
        if contains_runtime_context(records):
            self._revision += 1
        self._write_revision += 1
        return self._revision

    def read_snapshot(self) -> tuple[int, tuple[CanonicalMemoryRecord, ...]]:
        with self._lock:
            return self._revision, tuple(clone_record(record) for record in self._records.values())

    def read_snapshot_linearized(
        self,
        callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object:
        """Keep the read decision ordered with in-process store writers."""
        with self._lock:
            return callback(
                self._revision,
                tuple(clone_record(record) for record in self._records.values()),
            )

    def read_write_snapshot(self) -> tuple[int, tuple[CanonicalMemoryRecord, ...]]:
        with self._lock:
            return self._write_revision, tuple(clone_record(record) for record in self._records.values())

    def read_verified_write_snapshot_linearized(
        self, callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object:
        with self._lock:
            return callback(self._write_revision, tuple(clone_record(record) for record in self._records.values()))

    def read_timed_write_snapshot(self, *, now: Callable[[], datetime]) -> MemoryPlaneTimedWriteSnapshot:
        with self._lock:
            records = tuple(clone_record(record) for record in self._records.values())
            return MemoryPlaneTimedWriteSnapshot(self._write_revision, records, now())

    def get_record(self, memory_id: str) -> CanonicalMemoryRecord | None:
        with self._lock:
            record = self._records.get(memory_id)
            return clone_record(record) if record is not None else None

    def list_records(
        self,
        *,
        status: CommitStatus | None = None,
        domains: list[MemoryDomain] | None = None,
        source_kind: str | None = None,
    ) -> list[CanonicalMemoryRecord]:
        domain_set = set(domains) if domains is not None else None
        with self._lock:
            return [
                clone_record(item)
                for item in self._records.values()
                if (status is None or item.status == status)
                and (domain_set is None or item.domain in domain_set)
                and (source_kind is None or item.source_kind == source_kind)
            ]


class ReadOnlyMemoryPlaneSnapshotStore(InMemoryMemoryPlaneStore):
    """Detached inventory for canonical readers that must never consult live state."""

    def __init__(self, *, write_revision: int, records: tuple[CanonicalMemoryRecord, ...]) -> None:
        if type(write_revision) is not int or write_revision < 0:
            raise ValueError("snapshot write revision must be a nonnegative integer")
        if len({record.memory_id for record in records}) != len(records):
            raise MemoryPlaneCorruptionError("snapshot contains duplicate record identities")
        super().__init__()
        self._records = {record.memory_id: clone_record(record) for record in records}
        self._write_revision = write_revision

    def revision(self) -> int:
        raise PermissionError("detached inventory has no data-revision authority")

    def read_snapshot(self) -> tuple[int, tuple[CanonicalMemoryRecord, ...]]:
        raise PermissionError("detached inventory has no data-revision authority")

    def read_snapshot_linearized(
        self,
        callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object:
        return callback(
            self._revision,
            tuple(clone_record(record) for record in self._records.values()),
        )

    def read_timed_write_snapshot(self, *, now: Callable[[], datetime]) -> MemoryPlaneTimedWriteSnapshot:
        del now
        raise PermissionError("detached memory-plane snapshot has no timed write authority")

    def write_records(
        self, records: tuple[CanonicalMemoryRecord, ...], *,
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> int:
        raise PermissionError("detached memory-plane snapshot is read-only")

    def apply_batch(
        self, records: tuple[CanonicalMemoryRecord, ...], *,
        expected_revision: int | None, expected_write_revision: int | None = None,
        preconditions: tuple[MemoryPlanePrecondition, ...] = (),
        authorization: MemoryPlaneWriteAuthorization | None = None,
        transaction_precondition: Callable[[], None] | None = None,
    ) -> int:
        raise PermissionError("detached memory-plane snapshot is read-only")

    def install_governed_write_policy(self, policy: GovernedWritePolicy) -> None:
        raise PermissionError("detached memory-plane snapshot has no writer authority")

    def load_or_create_protected_secret(self, *, purpose: str, length: int) -> bytes:
        raise PermissionError("detached memory-plane snapshot has no secret authority")

    def _claim_semantic_checkpoint_signature_authority(
        self, *, owner: object, existing_only: bool = False,
    ) -> CheckpointSignatureAuthority:
        raise PermissionError("detached memory-plane snapshot has no signing authority")


class JsonlMemoryPlaneStore:
    def __init__(self, path: str | Path) -> None:
        self._base_path = Path(path)
        self._records_path = self._base_path / "memory_records.jsonl"
        self._lock_path = self._base_path / "memory_records.lock"
        self._base_path.mkdir(parents=True, exist_ok=True)
        self._governed_write_policy: GovernedWritePolicy | None = None
        self._checkpoint_signature_owner: object | None = None
        self._checkpoint_signature_authority: BackendCheckpointSignatureAuthority | None = None
        # Repeated control-plane reads happen under the existing file lock.
        # Cache only a fully validated snapshot and key it to identity metadata
        # so a second store handle's replace is observed immediately.
        self._validated_batches: list[PersistedBatch] | None = None
        self._validated_batches_identity: tuple[int, int, int, int] | None = None
        self._materialized_records: dict[str, CanonicalMemoryRecord] | None = None
        self._materialized_records_identity: tuple[int, int, int, int] | None = None

    @property
    def durable(self) -> bool:
        return True

    def load_or_create_protected_secret(self, *, purpose: str, length: int) -> bytes:
        if purpose == SEMANTIC_CHECKPOINT_SECRET_PURPOSE or is_semantic_recovery_checkpoint_secret_purpose(purpose):
            raise PermissionError("checkpoint signing material is backend-private")
        return self._load_or_create_protected_secret(
            purpose=purpose,
            length=length,
        )

    def _load_or_create_protected_secret(
        self,
        *,
        purpose: str,
        length: int,
    ) -> bytes:
        if not purpose or length < 32:
            raise ValueError("protected secret purpose or length is invalid")
        protected = self._base_path / ".protected"
        secret_path = protected / f"{hashlib.sha256(purpose.encode('utf-8')).hexdigest()}.key"
        with self._locked(exclusive=True):
            protected.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.chmod(protected, 0o700)
            if secret_path.exists():
                return read_protected_secret_file(secret_path, length=length)
            secret = token_bytes(length)
            descriptor = os.open(
                secret_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            try:
                written = os.write(descriptor, secret)
                if written != len(secret):
                    raise OSError("partial protected-secret write")
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            _fsync_directory(protected)
            return secret

    def _claim_semantic_checkpoint_signature_authority(
        self,
        *,
        owner: object,
        existing_only: bool = False,
    ) -> CheckpointSignatureAuthority:
        if self._checkpoint_signature_owner is None:
            self._checkpoint_signature_owner = owner
        elif self._checkpoint_signature_owner is not owner:
            raise PermissionError("checkpoint signing authority is already owned")
        if self._checkpoint_signature_authority is None:
            purpose = SEMANTIC_CHECKPOINT_SECRET_PURPOSE
            if existing_only:
                name = hashlib.sha256(purpose.encode("utf-8")).hexdigest() + ".key"
                secret = read_protected_secret_file(self._base_path / ".protected" / name, length=32)
            else:
                secret = self._load_or_create_protected_secret(purpose=purpose, length=32)
            self._checkpoint_signature_authority = BackendCheckpointSignatureAuthority(secret)
        return self._checkpoint_signature_authority

    def install_governed_write_policy(self, policy: GovernedWritePolicy) -> None:
        self._governed_write_policy = policy

    def stage_record(
        self,
        record: CanonicalMemoryRecord,
        *,
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> None:
        self.write_records((record,), authorization=authorization)

    def upsert_record(
        self,
        record: CanonicalMemoryRecord,
        *,
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> None:
        self.write_records((record,), authorization=authorization)

    def write_records(
        self, records: tuple[CanonicalMemoryRecord, ...], *, authorization: MemoryPlaneWriteAuthorization | None = None
    ) -> int:
        with self._locked(exclusive=True):
            batches, current_records = self._current_records_unlocked()
            validate_governed_write(
                self._governed_write_policy,
                records,
                tuple(current_records.values()),
                authorization,
            )
            next_revision = batches[-1].revision + 1 if batches else 1
            current_data_revision = batches[-1].data_revision if batches else 0
            next_data_revision = current_data_revision + int(contains_runtime_context(records))
            self._replace_batches(
                [
                    *batches,
                    PersistedBatch.create(
                        revision=next_revision,
                        data_revision=next_data_revision,
                        records=records,
                    ),
                ]
            )
            return next_data_revision

    def revision(self) -> int:
        with self._locked(exclusive=False):
            batches = self._read_batches_unlocked()
            return batches[-1].data_revision if batches else 0

    def apply_batch(
        self,
        records: tuple[CanonicalMemoryRecord, ...],
        *,
        expected_revision: int | None,
        expected_write_revision: int | None = None,
        preconditions: tuple[MemoryPlanePrecondition, ...] = (),
        authorization: MemoryPlaneWriteAuthorization | None = None,
        transaction_precondition: Callable[[], None] | None = None,
    ) -> int:
        with self._locked(exclusive=True):
            validate_expected_write_revision(expected_write_revision)
            if transaction_precondition is not None:
                transaction_precondition()
            batches, current_records = self._current_records_unlocked()
            actual_revision = batches[-1].revision if batches else 0
            actual_data_revision = batches[-1].data_revision if batches else 0
            if expected_revision is not None and expected_revision != actual_data_revision:
                raise MemoryPlaneRevisionConflictError(
                    f"memory-plane revision changed: expected {expected_revision}, actual {actual_data_revision}"
                )
            if expected_write_revision is not None and expected_write_revision != actual_revision:
                raise MemoryPlaneRevisionConflictError(
                    "memory-plane write revision changed: "
                    f"expected {expected_write_revision}, actual {actual_revision}"
                )
            validate_preconditions(current_records, preconditions)
            validate_governed_write(
                self._governed_write_policy,
                records,
                tuple(current_records.values()),
                authorization,
            )
            next_revision = actual_revision + 1
            next_data_revision = actual_data_revision + int(contains_runtime_context(records))
            self._replace_batches(
                [
                    *batches,
                    PersistedBatch.create(
                        revision=next_revision,
                        data_revision=next_data_revision,
                        records=records,
                    ),
                ]
            )
            return next_data_revision

    def read_snapshot(self) -> tuple[int, tuple[CanonicalMemoryRecord, ...]]:
        with self._locked(exclusive=False):
            batches, latest_by_id = self._current_records_unlocked()
            revision = batches[-1].data_revision if batches else 0
            return revision, tuple(clone_record(record) for record in latest_by_id.values())

    def read_snapshot_linearized(
        self,
        callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object:
        """Hold the cross-process store lock through protected read release."""
        with self._locked(exclusive=False):
            batches, latest_by_id = self._current_records_unlocked()
            revision = batches[-1].data_revision if batches else 0
            return callback(
                revision,
                tuple(clone_record(record) for record in latest_by_id.values()),
            )

    def read_write_snapshot(self) -> tuple[int, tuple[CanonicalMemoryRecord, ...]]:
        with self._locked(exclusive=False):
            batches, latest_by_id = self._current_records_unlocked()
            revision = batches[-1].revision if batches else 0
            return revision, tuple(clone_record(record) for record in latest_by_id.values())

    def read_verified_write_snapshot_linearized(
        self, callback: Callable[[int, tuple[CanonicalMemoryRecord, ...]], object],
    ) -> object:
        """Validate the JSONL chain and hold its lock through the release."""
        with self._locked(exclusive=False):
            batches, latest_by_id = self._current_records_unlocked()
            revision = batches[-1].revision if batches else 0
            return callback(revision, tuple(clone_record(record) for record in latest_by_id.values()))

    def read_timed_write_snapshot(self, *, now: Callable[[], datetime]) -> MemoryPlaneTimedWriteSnapshot:
        with self._locked(exclusive=False):
            batches, latest_by_id = self._current_records_unlocked()
            revision = batches[-1].revision if batches else 0
            records = tuple(clone_record(record) for record in latest_by_id.values())
            return MemoryPlaneTimedWriteSnapshot(revision, records, now())

    def get_record(self, memory_id: str) -> CanonicalMemoryRecord | None:
        with self._locked(exclusive=False):
            _, latest_by_id = self._current_records_unlocked()
            record = latest_by_id.get(memory_id)
            return clone_record(record) if record is not None else None

    def list_records(
        self,
        *,
        status: CommitStatus | None = None,
        domains: list[MemoryDomain] | None = None,
        source_kind: str | None = None,
    ) -> list[CanonicalMemoryRecord]:
        domain_set = set(domains) if domains is not None else None
        with self._locked(exclusive=False):
            _, latest_by_id = self._current_records_unlocked()
            return [
                clone_record(item)
                for item in latest_by_id.values()
                if (status is None or item.status == status)
                and (domain_set is None or item.domain in domain_set)
                and (source_kind is None or item.source_kind == source_kind)
            ]

    def _current_records_unlocked(self) -> tuple[list[PersistedBatch], dict[str, CanonicalMemoryRecord]]:
        try:
            batches = self._read_batches_unlocked()
            identity = self._validated_batches_identity
            if self._materialized_records is not None and self._materialized_records_identity == identity:
                return batches, self._materialized_records
            latest_by_id = _records_from_batches(batches)
        except BaseException:
            self._validated_batches = None
            self._validated_batches_identity = None
            self._materialized_records = None
            self._materialized_records_identity = None
            raise
        self._materialized_records = latest_by_id
        self._materialized_records_identity = identity
        return batches, latest_by_id

    def _read_batches_unlocked(self) -> list[PersistedBatch]:
        identity = self._records_identity_unlocked()
        if (
            self._validated_batches is not None
            and self._validated_batches_identity == identity
        ):
            return self._validated_batches
        batches: list[PersistedBatch] = []
        expected_revision = 1
        for line_number, line in enumerate(self._iter_jsonl_lines_unlocked(), start=1):
            try:
                batch = PersistedBatch.model_validate_json(line)
            except ValueError as exc:
                raise MemoryPlaneCorruptionError(f"invalid memory-plane batch at line {line_number}: {exc}") from exc
            if batch.revision != expected_revision:
                raise MemoryPlaneCorruptionError(
                    f"non-contiguous memory-plane revision: expected {expected_revision}, got {batch.revision}"
                )
            previous_data_revision = batches[-1].data_revision if batches else 0
            expected_data_revision = previous_data_revision + int(contains_runtime_context(batch.records))
            if batch.data_revision != expected_data_revision:
                raise MemoryPlaneCorruptionError(
                    f"invalid memory-plane data revision: expected {expected_data_revision}, got {batch.data_revision}"
                )
            batches.append(batch)
            expected_revision += 1
        # Never cache an exception or incomplete tail: only this fully
        # parsed, checksum-validated sequence is reusable under the lock.
        self._validated_batches = batches
        self._validated_batches_identity = identity
        return batches

    def _records_identity_unlocked(self) -> tuple[int, int, int, int] | None:
        if not self._records_path.exists():
            return None
        try:
            stat = self._records_path.stat()
        except OSError as exc:
            raise MemoryPlaneCorruptionError("cannot stat memory-plane log") from exc
        return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)

    def _iter_jsonl_lines_unlocked(self) -> list[str]:
        if not self._records_path.exists():
            return []
        try:
            content = self._records_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise MemoryPlaneCorruptionError(f"cannot read memory-plane log: {exc}") from exc
        if content and not content.endswith("\n"):
            raise MemoryPlaneCorruptionError("memory-plane log ends with an incomplete batch")
        return [line for line in content.splitlines() if line.strip()]

    def _replace_batches(self, batches: list[PersistedBatch]) -> None:
        detached_batches = [batch.model_copy(deep=True) for batch in batches]
        materialized_records = _records_from_batches(detached_batches)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=self._base_path,
            prefix=f".{self._records_path.name}.",
            suffix=".tmp",
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                for batch in detached_batches:
                    handle.write(batch.model_dump_json())
                    handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, self._records_path)
            _fsync_directory(self._base_path)
            # Serialize and cache the same detached value graph so caller
            # mutation cannot diverge same-handle reads from durable bytes.
            # Refresh identity after replace so subsequent local reads reuse
            # the already prepared map, while other handles detect the inode.
            self._validated_batches = detached_batches
            self._validated_batches_identity = self._records_identity_unlocked()
            self._materialized_records = materialized_records
            self._materialized_records_identity = self._validated_batches_identity
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            self._validated_batches = None
            self._validated_batches_identity = None
            self._materialized_records = None
            self._materialized_records_identity = None
            raise

    def _locked(self, *, exclusive: bool) -> AbstractContextManager[None]:
        return locked_file(self._lock_path, exclusive=exclusive)


def clone_record(record: CanonicalMemoryRecord) -> CanonicalMemoryRecord:
    return record.model_copy(deep=True)


def validate_governed_write(
    policy: GovernedWritePolicy | None,
    records: tuple[CanonicalMemoryRecord, ...],
    current: tuple[CanonicalMemoryRecord, ...],
    authorization: MemoryPlaneWriteAuthorization | None,
) -> None:
    if isinstance(authorization, NonsemanticSuppressionWriteAuthorization):
        if len(records) != 1:
            raise MemoryPlaneGovernedWritePolicyRequiredError("suppression enforcement requires one exact directive")
        record = records[0]
        if (
            len(authorization.suppression_id) != 64
            or any(char not in "0123456789abcdef" for char in authorization.suppression_id)
            or record.memory_id != f"semantic_ingestion:revocation:{authorization.suppression_id}"
            or record.source_kind != "semantic_ingestion_revocation_directive"
            or record.domain != MemoryDomain.SEMANTIC
            or record.status != CommitStatus.COMMITTED
            or record.text != f"revoked:{authorization.suppression_id}"
            or record.content.get("suppression_id") != authorization.suppression_id
            or record_digest(record) != authorization.digest
            or any(existing.memory_id == record.memory_id for existing in current)
        ):
            raise MemoryPlaneGovernedWritePolicyRequiredError("suppression enforcement directive differs from its authority")
        return
    reserved = tuple(record for record in records if is_runtime_writeback_candidate(record))
    if reserved:
        record = reserved[0]
        if (
            len(records) != 1
            or not isinstance(authorization, RuntimeCandidateWriteAuthorization)
            or record.source_kind != RUNTIME_WRITEBACK_CANDIDATE_SOURCE_KIND
            or not record.memory_id.startswith(RUNTIME_WRITEBACK_CANDIDATE_ID_PREFIX)
            or record.status != CommitStatus.CANDIDATE
            or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
            or record.is_raw_event
            or authorization.memory_id != record.memory_id
            or authorization.digest != record_digest(record)
            or any(existing.memory_id == record.memory_id for existing in current)
        ):
            raise MemoryPlaneGovernedWritePolicyRequiredError(
                "runtime writeback staging requires exact candidate owner authorization"
            )
    if policy is not None:
        policy.validate(records, current, authorization)
        return
    from memorii.core.memory_plane.semantic_control import (
        SEMANTIC_PUBLIC_NON_AUTHORITY_SOURCE_KINDS,
        is_semantic_control_record,
    )

    writer_exists = any(existing.memory_id == "semantic_ingestion:writer_admission:current" for existing in current)
    if any(
        is_semantic_control_record(record)
        and not (not writer_exists and record.source_kind in SEMANTIC_PUBLIC_NON_AUTHORITY_SOURCE_KINDS)
        for record in records
    ):
        raise MemoryPlaneGovernedWritePolicyRequiredError(
            "semantic-ingestion governed write requires its installed policy"
        )


def record_digest(record: CanonicalMemoryRecord) -> str:
    payload = json.dumps(record.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _batch_checksum(
    revision: int,
    data_revision: int,
    records: tuple[CanonicalMemoryRecord, ...],
) -> str:
    payload = json.dumps(
        {
            "revision": revision,
            "data_revision": data_revision,
            "records": [record.model_dump(mode="json") for record in records],
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def contains_runtime_context(records: tuple[CanonicalMemoryRecord, ...]) -> bool:
    return any(record.visibility == MemoryRecordVisibility.RUNTIME_CONTEXT for record in records)


def validate_expected_write_revision(expected_write_revision: int | None) -> None:
    if expected_write_revision is None:
        return
    if type(expected_write_revision) is not int:
        raise ValueError("expected write revision must be a nonnegative integer")
    if expected_write_revision < 0:
        raise ValueError("expected write revision must be a nonnegative integer")


def _records_from_batches(batches: list[PersistedBatch]) -> dict[str, CanonicalMemoryRecord]:
    latest_by_id: dict[str, CanonicalMemoryRecord] = {}
    for batch in batches:
        for record in batch.records:
            latest_by_id[record.memory_id] = record
    return latest_by_id


def validate_preconditions(
    records: dict[str, CanonicalMemoryRecord],
    preconditions: tuple[MemoryPlanePrecondition, ...],
) -> None:
    for precondition in preconditions:
        current = records.get(precondition.memory_id)
        if isinstance(precondition, RecordAbsentPrecondition):
            satisfied = current is None
        elif isinstance(precondition, RecordDigestPrecondition):
            satisfied = current is not None and record_digest(current) == precondition.expected_digest
        else:
            satisfied = current is not None and current.mutation_fence == precondition.expected_fence
        if not satisfied:
            raise MemoryPlaneRevisionConflictError(
                f"memory-plane precondition failed: {precondition.kind}:{precondition.memory_id}"
            )


def _fsync_directory(path: Path) -> None:
    if os.name == "nt":
        return
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)

"""All-writer enrollment barrier for one installation.

The design contract: every production composition root registers its
actual writers, and an installation with an unregistered writer refuses
active service rather than making best-effort consistency claims. The
registry is durable control state; unknown writers fail closed with the
closed unsupported_configuration reason, and mode/backup guarantees can
rely on the enrollment being complete.
"""
from __future__ import annotations

import json
import os
import time
from hashlib import sha256
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from memorii.stores.sqlite.private_storage import (
    ensure_private_directory,
    read_private_file,
    require_private_directory,
    write_private_file,
)

_REGISTRY_FILENAME = "writers.json"
_MAX_REPLACEMENT_REGISTRY_BYTES = 64 * 1024


class WriterEnrollmentError(RuntimeError):
    """Enrollment refusal; the closed reason carries the cause."""


class WriterRecord(BaseModel):
    """One registered durable writer."""

    writer_id: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    enrolled_at_unix: int = Field(ge=0)

    model_config = ConfigDict(extra="forbid", frozen=True)


class WriterEnrollmentRegistry:
    """File-backed, owner-only writer enrollment under control state."""

    def __init__(self, enrollment_directory: str | Path) -> None:
        self._directory = Path(enrollment_directory)
        self._directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self._directory, 0o700)
        self._registry_path = self._directory / _REGISTRY_FILENAME

    @staticmethod
    def stage_builtin_replacement(enrollment_directory: Path, writer_ids: tuple[str, ...]) -> str:
        """Create only canonical built-in membership in an unpublished replacement."""
        if not writer_ids or any(not writer_id for writer_id in writer_ids) or len(set(writer_ids)) != len(writer_ids):
            raise WriterEnrollmentError("replacement built-in writer identities must be unique and nonempty")
        enrolled_at = int(time.time())
        records = [
            WriterRecord(writer_id=writer_id, kind="builtin", enrolled_at_unix=enrolled_at)
            for writer_id in sorted(writer_ids)
        ]
        contents = _encode_writers(records).encode("utf-8")
        if len(contents) > _MAX_REPLACEMENT_REGISTRY_BYTES:
            raise WriterEnrollmentError("replacement built-in writer enrollment exceeds its bound")
        ensure_private_directory(enrollment_directory)
        write_private_file(enrollment_directory / _REGISTRY_FILENAME, contents, exclusive=True)
        return sha256(contents).hexdigest()

    @staticmethod
    def require_builtin_replacement(
        enrollment_directory: Path, writer_ids: tuple[str, ...], expected_digest: str,
    ) -> None:
        """Verify the exact staged enrollment bytes and closed built-in membership."""
        try:
            require_private_directory(enrollment_directory)
            contents = read_private_file(
                enrollment_directory / _REGISTRY_FILENAME, limit=_MAX_REPLACEMENT_REGISTRY_BYTES + 1,
            )
            if len(contents) > _MAX_REPLACEMENT_REGISTRY_BYTES or sha256(contents).hexdigest() != expected_digest:
                raise WriterEnrollmentError("replacement writer enrollment differs from the signed digest")
            records = _decode_writers(contents)
        except (OSError, ValueError) as exc:
            raise WriterEnrollmentError("replacement writer enrollment is unavailable or invalid") from exc
        if tuple(record.writer_id for record in records) != tuple(sorted(writer_ids)) or any(
            record.kind != "builtin" for record in records
        ):
            raise WriterEnrollmentError("replacement writer enrollment has unexpected membership")

    def enroll(self, writer_id: str, *, kind: str) -> WriterRecord:
        """Register one writer; re-enrollment is idempotent by identity."""
        if not writer_id or not kind:
            raise WriterEnrollmentError("writer id and kind must be nonempty")
        records = self._read()
        for record in records:
            if record.writer_id == writer_id:
                if record.kind != kind:
                    raise WriterEnrollmentError(
                        f"conflict: writer {writer_id} already enrolled as"
                        f" {record.kind}; refusing silent kind drift"
                    )
                return record
        record = WriterRecord(
            writer_id=writer_id,
            kind=kind,
            enrolled_at_unix=int(time.time()),
        )
        records.append(record)
        self._write(records)
        return record

    def require_enrolled(self, writer_id: str) -> WriterRecord:
        """Fail closed for unknown writers before any active service."""
        for record in self._read():
            if record.writer_id == writer_id:
                return record
        raise WriterEnrollmentError(
            f"unsupported_configuration: writer {writer_id} is not enrolled;"
            " register every production writer before serving active traffic"
        )

    def writers(self) -> tuple[WriterRecord, ...]:
        return tuple(self._read())

    def _read(self) -> list[WriterRecord]:
        if not self._registry_path.exists():
            return []
        return _decode_writers(self._registry_path.read_text())

    def _write(self, records: list[WriterRecord]) -> None:
        temporary = self._directory / ".writers.tmp"
        temporary.write_text(_encode_writers(records))
        os.chmod(temporary, 0o600)
        os.replace(temporary, self._registry_path)


def _decode_writers(contents: str | bytes) -> list[WriterRecord]:
    value = json.loads(contents)
    if not isinstance(value, list):
        raise WriterEnrollmentError("writer enrollment registry is corrupt")
    return [WriterRecord.model_validate(item) for item in value]


def _encode_writers(records: list[WriterRecord]) -> str:
    return json.dumps([record.model_dump() for record in records], sort_keys=True)


__all__ = ["WriterEnrollmentError", "WriterEnrollmentRegistry", "WriterRecord"]

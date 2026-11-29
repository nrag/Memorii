"""Content-free commitments to active, generation-local authority files."""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, model_serializer

from memorii.core.persistence.contracts import RuntimePublicationState, canonical_json_digest
from memorii.core.storage_administration.recovery_authority import (
    InstallationControlRecoveryBundle,
    RecoveryAuthorityError,
    decode_recovery_json,
)
from memorii.stores.sqlite.private_storage import read_private_file, require_private_directory

if TYPE_CHECKING:
    from memorii.core.storage_administration.service import StorageAdministrationService

ACTIVE_AUTHORITY_MEMBER = ("active-installation-authority", "authority_commitment")
_MAX_MEMBER_BYTES = 4096
_MAX_OWNER_BYTES = 16 << 20
_MAX_ENROLLMENT_FILES = 4096
_ENROLLMENTS = "native-host-enrollments"
_ENROLLMENT_FILE = re.compile(r"[0-9a-f]{64}\.json\Z")
NATIVE_MEMORY_AUTHORITY_DIRECTORY = "native-memory-authority"
_NATIVE_MEMORY_FILE = re.compile(r"(?:deployment|grant-[0-9a-f]{64})\.json\Z")
CREDENTIAL_INDEX = "runtime-credentials/credentials.json"
COMMAND_INDEX = "runtime-write-grants/grants.json"
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class ActiveAuthorityCommitments(BaseModel):
    """Digest-only authority; never restores credentials or grants into a new generation."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    protocol_version: Literal[1] = 1
    generation_id: str = Field(min_length=1, max_length=512)
    credentials: _Digest
    command_grants: _Digest
    native_enrollments: _Digest
    writers: _Digest
    native_memory: _Digest | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, serialize: SerializerFunctionWrapHandler) -> dict[str, object]:
        payload = serialize(self)
        if self.native_memory is None:
            payload.pop("native_memory", None)
        return payload

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    @classmethod
    def capture(
        cls, service: StorageAdministrationService, publication: RuntimePublicationState,
        *, planned_files: Mapping[str, bytes] | None = None,
    ) -> ActiveAuthorityCommitments:
        """Pin exact bytes under the publication fence, without another participant lease."""
        control = service.installation_root / "control"
        prospective = {} if planned_files is None else planned_files
        if any(
            name not in (COMMAND_INDEX, CREDENTIAL_INDEX)
            and not _matches_owner_file(name, _ENROLLMENTS, _ENROLLMENT_FILE)
            and not _matches_owner_file(name, NATIVE_MEMORY_AUTHORITY_DIRECTORY, _NATIVE_MEMORY_FILE)
            for name in prospective
        ):
            raise RecoveryAuthorityError("invalid_request: planned active authority file is unknown")
        try:
            enrollments = _owner_paths(control / _ENROLLMENTS, _ENROLLMENT_FILE, prospective)
            native_memory = _owner_paths(control / NATIVE_MEMORY_AUTHORITY_DIRECTORY, _NATIVE_MEMORY_FILE, prospective)
            return cls(
                generation_id=publication.data_generation_id,
                credentials=_owner_digest(control, (CREDENTIAL_INDEX, "credentials/credentials.json"), prospective),
                command_grants=_owner_digest(control, (COMMAND_INDEX, "runtime-write-grants/retained-denials.json"), prospective),
                native_enrollments=_owner_digest(control, enrollments, prospective),
                writers=_owner_digest(control, ("writers/writers.json",), prospective),
                native_memory=_owner_digest(control, native_memory, prospective) if native_memory else None,
            )
        except (OSError, ValueError) as exc:
            raise RecoveryAuthorityError("integrity_error: active authority inventory is unavailable") from exc

    def require_current(self, service: StorageAdministrationService, publication: RuntimePublicationState) -> None:
        if self != self.capture(service, publication):
            raise RecoveryAuthorityError("needs_reconciliation: active authority differs from its independent commitment")

    @classmethod
    def capture_inert_replacement(
        cls, service: StorageAdministrationService, publication: RuntimePublicationState,
    ) -> ActiveAuthorityCommitments:
        control = service.installation_root / "control"
        if (
            _owner_paths(control / _ENROLLMENTS, _ENROLLMENT_FILE, {})
            or _owner_paths(control / NATIVE_MEMORY_AUTHORITY_DIRECTORY, _NATIVE_MEMORY_FILE, {})
            or any(
                path.exists() or path.is_symlink()
                for path in (control / CREDENTIAL_INDEX, control / "credentials/credentials.json", control / COMMAND_INDEX)
            )
        ):
            raise RecoveryAuthorityError("integrity_error: inert replacement contains active credentials or grants")
        return cls.capture(service, publication)

class ActiveAuthorityTransition(BaseModel):
    """Opaque complete before/after commitments bound by a signed pending operation."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    before: ActiveAuthorityCommitments
    after: ActiveAuthorityCommitments

    def require_current_partial(
        self, service: StorageAdministrationService, publication: RuntimePublicationState,
        *, retained: ActiveAuthorityCommitments | None,
    ) -> None:
        """Each sealed owner effect is either entirely old or entirely new."""
        if retained is not None and retained != self.before:
            raise RecoveryAuthorityError("needs_reconciliation: active authority predecessor differs")
        observed = ActiveAuthorityCommitments.capture(service, publication)
        before, after, current = (item.model_dump() for item in (self.before, self.after, observed))
        if (
            self.before.generation_id != publication.data_generation_id or self.after.generation_id != publication.data_generation_id
            or any(current.get(field) not in (before.get(field), after.get(field)) for field in before.keys() | after.keys() | current.keys())
        ):
            raise RecoveryAuthorityError("needs_reconciliation: active authority contains an unplanned partial effect")

    def require_unapplied(
        self, service: StorageAdministrationService, publication: RuntimePublicationState,
        *, retained: ActiveAuthorityCommitments | None,
    ) -> None:
        if retained is not None and retained != self.before:
            raise RecoveryAuthorityError("needs_reconciliation: active authority predecessor differs")
        self.before.require_current(service, publication)


def read_active_authority_member(
    manifest: InstallationControlRecoveryBundle, directory: Path,
) -> ActiveAuthorityCommitments | None:
    for index, member in enumerate(manifest.members):
        if (member.owner_id, member.kind) != ACTIVE_AUTHORITY_MEMBER:
            continue
        if member.schema_version != 1 or not 0 < member.size_bytes <= _MAX_MEMBER_BYTES:
            raise RecoveryAuthorityError("unsupported_configuration: active authority commitment format is unknown")
        try:
            content = read_private_file(directory / f"member-{index:03d}.snapshot", limit=_MAX_MEMBER_BYTES + 1)
            commitment = ActiveAuthorityCommitments.model_validate(decode_recovery_json(content))
        except (OSError, ValueError) as exc:
            raise RecoveryAuthorityError("integrity_error: active authority commitment is unavailable") from exc
        if (
            len(content) != member.size_bytes or commitment.digest() != member.source_coordinate
            or commitment.generation_id != manifest.generation_id
        ):
            raise RecoveryAuthorityError("integrity_error: active authority commitment differs from its signed coordinate")
        return commitment
    return None


def _matches_owner_file(name: str, directory: str, pattern: re.Pattern[str]) -> bool:
    parent, _, filename = name.partition("/")
    return parent == directory and pattern.fullmatch(filename) is not None


def _owner_paths(directory: Path, pattern: re.Pattern[str], prospective: Mapping[str, bytes]) -> tuple[str, ...]:
    candidates = {name for name in prospective if _matches_owner_file(name, directory.name, pattern)}
    if len(candidates) > _MAX_ENROLLMENT_FILES:
        raise RecoveryAuthorityError("resource_exhausted: active authority inventory exceeds its count bound")
    try:
        require_private_directory(directory)
    except FileNotFoundError:
        return tuple(sorted(candidates))
    with os.scandir(directory) as entries:
        for index, entry in enumerate(entries, 1):
            if index > _MAX_ENROLLMENT_FILES + 1:
                raise RecoveryAuthorityError("resource_exhausted: active authority directory exceeds its count bound")
            if entry.name.endswith(".json"):
                if pattern.fullmatch(entry.name) is None:
                    raise RecoveryAuthorityError("integrity_error: active authority file identity is malformed")
                candidates.add(f"{directory.name}/{entry.name}")
                if len(candidates) > _MAX_ENROLLMENT_FILES:
                    raise RecoveryAuthorityError("resource_exhausted: active authority inventory exceeds its count bound")
    return tuple(sorted(candidates))


def _owner_digest(control: Path, names: tuple[str, ...], prospective: Mapping[str, bytes]) -> str:
    remaining = _MAX_OWNER_BYTES
    coordinates = []
    for name in names:
        path = control / name
        try:
            if name in prospective:
                content = prospective[name]
            else:
                require_private_directory(path.parent)
                content = read_private_file(path, limit=remaining + 1)
        except FileNotFoundError:
            coordinates.append((name, None))
            continue
        remaining -= len(content)
        if remaining < 0:
            raise RecoveryAuthorityError("resource_exhausted: active authority inventory exceeds its byte bound")
        coordinates.append((name, hashlib.sha256(content).hexdigest()))
    return canonical_json_digest({"files": coordinates})

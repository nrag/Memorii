"""Independent, purpose-specific native processing authority for active replacements."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.grant_registry import GrantEpochRegistry
from memorii.core.harness_state.native_memory_authority import (
    NativeMemoryAuthority,
    NativeMemoryAuthorityError,
    NativeMemoryDeployment,
)
from memorii.core.harness_state.native_sources import native_source_ingress
from memorii.core.harness_state.write_authority import (
    NativeCaptureProfile,
    NativeSourceScope,
    ResolvedHostCommandAuthority,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import MemoryPlaneCorruptionError
from memorii.core.persistence.key_owner import NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE
from memorii.core.persistence.runtime_contracts import canonical_runtime_digest
from memorii.core.semantic_ingestion.catalog_authority import (
    ResolvedStructuredSubmissionAuthority,
    StructuredGrantState,
    structured_grant_state_record_id,
)
from memorii.core.storage_administration.active_authority import NATIVE_MEMORY_AUTHORITY_DIRECTORY
from memorii.core.storage_administration.recovery_authority import decode_recovery_json
from memorii.core.storage_administration.service import StorageAdministrationError
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility
from memorii.stores.sqlite.private_storage import read_private_file

if TYPE_CHECKING:
    from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
    from memorii.core.storage_administration.service import StorageAdministrationService

_Coordinate = Annotated[str, Field(min_length=1, max_length=512)]
_PREFIX = "native-processing-grant"
_GrantId = Annotated[str, Field(pattern=r"^native-processing-grant:[0-9a-f]{64}$")]
_LIMIT = 16 << 10


def _grant_id(deployment: NativeMemoryDeployment, credential_id: str) -> str:
    return f"{_PREFIX}:{canonical_runtime_digest((_PREFIX, deployment.deployment_id, credential_id))}"


class NativeProcessingGrant(BaseModel):
    """Allow one enrolled producer to submit independently governed source claims."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["native_processing"] = "native_processing"
    protocol_version: Literal[1] = 1
    grant_id: _GrantId
    deployment: NativeMemoryDeployment
    credential_id: _Coordinate
    command_grant_id: _Coordinate
    command_grant_epoch: int = Field(ge=1)
    source: NativeSourceScope
    profile: NativeCaptureProfile
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def _require_exact_scope(self) -> Self:
        if (
            self.grant_id != _grant_id(self.deployment, self.credential_id)
            or self.command_grant_id != self.credential_id
            or not self.deployment.issued_at < self.expires_at <= self.deployment.expires_at
            or self.profile.agent_id != self.deployment.agent_id
            or self.profile.local_producer is None
            or self.profile.local_producer.catalog_digest != self.deployment.catalog_digest
        ):
            raise ValueError("native processing grant scope is inconsistent")
        return self


class _SignedNativeProcessingGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    payload: NativeProcessingGrant
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")


def require_native_processing_provider_grants(
    administration: StorageAdministrationService, publication: RuntimePublicationState,
    submission: ResolvedStructuredSubmissionAuthority,
) -> None:
    """Check the three current grants in one signed view under the publication fence."""
    expected_grants = (
        StructuredGrantState(schema_version=1, grant_kind="source", grant=submission.source_grant, active=True),
        StructuredGrantState(schema_version=1, grant_kind="fact", grant=submission.fact_grant, active=True),
        StructuredGrantState(
            schema_version=1, grant_kind="catalog_visibility", grant=submission.catalog_visibility_grant, active=True,
        ),
    )
    with administration._verified_recovery_view(publication) as (partition, connection):
        for expected in expected_grants:
            key = structured_grant_state_record_id(expected.grant_kind, expected.grant.grant_id)
            row = partition.read_current_record_row(connection, key)
            try:
                record = None if row is None else CanonicalMemoryRecord.model_validate_json(row["record_json"])
            except ValueError as exc:
                raise MemoryPlaneCorruptionError("invalid native processing provider grant record") from exc
            if (
                record is None or record.memory_id != key or record.source_kind != "semantic_ingestion_structured_grant_state"
                or record.status is not CommitStatus.COMMITTED or record.domain is not MemoryDomain.EXECUTION
                or record.visibility is not MemoryRecordVisibility.INTERNAL_CONTROL
                or record.content != {"state": expected.model_dump(mode="json")}
            ):
                raise NativeMemoryAuthorityError("denied: exact native processing provider grants are unavailable")


class NativeProcessingAuthority:
    """Check purpose grant, exact command enrollment, epoch and current canonical grants."""

    def __init__(
        self, administration: StorageAdministrationService, *, live_recovery: LiveRecoveryAuthority | None = None,
    ) -> None:
        if live_recovery is not None and live_recovery.administration is not administration:
            raise NativeMemoryAuthorityError("denied: native processing custody belongs to another installation owner")
        self._administration = administration
        self._live_recovery = live_recovery
        self._native = NativeMemoryAuthority(administration)
        control = administration.installation_root / "control"
        self._root = control / NATIVE_MEMORY_AUTHORITY_DIRECTORY
        self._epochs = GrantEpochRegistry(control / "grants")

    def _plan_grant(
        self, command_grant_id: str, *, state: InstallationControlState, publication: RuntimePublicationState,
    ) -> NativeProcessingGrant:
        planned = self._native._plan_grant(command_grant_id, ("process",), state=state, publication=publication)
        task_id = planned.deployment.task_id
        command = self._native._resolve_command(
            IssuedCredential(principal=planned.deployment.principal, credential_id=planned.credential_id),
            task_id, state, publication,
        )
        profile = command.native_capture_profile
        if profile is None or profile.local_producer is None or profile.local_producer.catalog_digest != planned.deployment.catalog_digest:
            raise NativeMemoryAuthorityError("denied: native processing requires the enrolled local producer")
        require_native_processing_provider_grants(
            self._administration, publication,
            planned.deployment.structured_submission_authority(native_source_ingress(command, task_id)),
        )
        return NativeProcessingGrant(
            grant_id=_grant_id(planned.deployment, planned.credential_id), deployment=planned.deployment,
            credential_id=planned.credential_id, command_grant_id=planned.command_grant_id,
            command_grant_epoch=planned.command_grant_epoch, source=planned.source, profile=profile,
            expires_at=planned.expires_at,
        )

    def resolve_in_fence(
        self, command: ResolvedHostCommandAuthority, task_id: str,
        state: InstallationControlState, publication: RuntimePublicationState,
    ) -> NativeProcessingGrant:
        live = self._live_recovery
        if live is None or not live.has_native_processing_writer:
            raise NativeMemoryAuthorityError("denied: native processing requires an active sealed writer")
        grant = None if live.has_recovered_semantics else self.resolve_sealed_scope(command, task_id, state, publication)
        revoked = live.require_active_native_writer_in_fence(state, publication)
        if revoked.is_revoked_task(task_id):
            raise NativeMemoryAuthorityError("denied: native processing task is suppressed")
        if grant is None:
            grant = self.resolve_sealed_scope(command, task_id, state, publication)
        require_native_processing_provider_grants(
            self._administration, publication,
            grant.deployment.structured_submission_authority(native_source_ingress(command, task_id)),
        )
        return grant

    def resolve_sealed_scope(
        self, command: ResolvedHostCommandAuthority, task_id: str,
        state: InstallationControlState, publication: RuntimePublicationState,
    ) -> NativeProcessingGrant:
        """Recheck immutable control bindings without opening a partition read during SQL CAS."""
        live = self._live_recovery
        if live is None or not live.has_native_processing_writer or not live._holds_current_lease() or state.mode != "active":
            raise NativeMemoryAuthorityError("denied: native processing requires a current active seal lease")
        deployment = self._native._read_current_deployment(publication)
        if (deployment.task_id, deployment.principal) != (task_id, command.principal):
            raise NativeMemoryAuthorityError("denied: native processing is outside the enrolled task")
        identity = _grant_id(deployment, command.credential_id)
        grant = self._load(self._grant_file(identity))
        if (
            grant is None or grant.grant_id != identity or grant.deployment != deployment
            or (grant.credential_id, grant.command_grant_id, grant.command_grant_epoch, grant.source, grant.profile)
            != (command.credential_id, command.grant_id, command.grant_epoch, command.native_source, command.native_capture_profile)
            or command.client_namespace != grant.credential_id or datetime.now(UTC) >= grant.expires_at
            or self._epochs.current_epoch(grant.grant_id) != 1
        ):
            raise NativeMemoryAuthorityError("denied: current native processing grant is unavailable")
        current = self._native._resolve_command(
            IssuedCredential(principal=command.principal, credential_id=command.credential_id), task_id, state, publication,
        )
        if current != command:
            raise NativeMemoryAuthorityError("denied: native processing command binding changed")
        return grant

    @staticmethod
    def _grant_file(grant_id: str) -> str:
        prefix, _, digest = grant_id.partition(":")
        if prefix != _PREFIX or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise NativeMemoryAuthorityError("invalid_request: native processing grant identity is invalid")
        return f"grant-{digest}.json"

    def _load(self, name: str) -> NativeProcessingGrant | None:
        administration = self._administration
        try:
            raw = read_private_file(self._root / name, limit=_LIMIT + 1)
            if len(raw) > _LIMIT:
                raise ValueError("native processing authority exceeds its byte limit")
            envelope = _SignedNativeProcessingGrant.model_validate(decode_recovery_json(raw))
            if not administration._signing.verify(
                administration._signer_key_id, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE,
                canonical_runtime_digest(envelope.payload.model_dump(mode="json")), envelope.signature,
            ):
                raise ValueError("native processing authority signature is invalid")
            return envelope.payload
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            raise StorageAdministrationError("integrity_error: native processing authority is invalid") from exc

    def _signed_payload(self, payload: NativeProcessingGrant) -> bytes:
        administration = self._administration
        signature = administration._signing.sign(
            administration._signer_key_id, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE,
            canonical_runtime_digest(payload.model_dump(mode="json")),
        )
        return _SignedNativeProcessingGrant(payload=payload, signature=signature).model_dump_json().encode()

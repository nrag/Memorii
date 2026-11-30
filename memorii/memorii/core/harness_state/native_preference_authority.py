"""Owner-issued preference permissions independent of native semantic grants."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.grant_registry import GrantEpochRegistry
from memorii.core.harness_state.managed_enrollment import HostEnrollmentError
from memorii.core.harness_state.native_memory_preferences import (
    NativePreferencePermission,
    ResolvedNativePreferenceGrant,
)
from memorii.core.harness_state.write_authority import (
    ManagedHostCommandAuthority,
    NativeSourceScope,
    ResolvedHostCommandAuthority,
)
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.key_owner import NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE
from memorii.core.persistence.runtime_contracts import RuntimeCommandRequest, canonical_runtime_digest
from memorii.core.storage_administration.active_authority import NATIVE_MEMORY_AUTHORITY_DIRECTORY
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.recovery_authority import decode_recovery_json
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.core.user_context.preferences import PreferenceHolderAuthority
from memorii.stores.sqlite.private_storage import ensure_private_directory, read_private_file, write_private_file

if TYPE_CHECKING:
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority

_Coordinate = Annotated[str, Field(min_length=1, max_length=512)]
_GrantId = Annotated[str, Field(pattern=r"^native-preference-grant:[0-9a-f]{64}$")]
_MAX_GRANT_BYTES = 16 << 10


class NativePreferenceAuthorityError(HostEnrollmentError):
    """Independently enrolled native preference authority is unavailable."""


class NativePreferenceGrantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    command_grant_id: _Coordinate
    holder: PreferenceHolderAuthority
    permissions: tuple[NativePreferencePermission, ...] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def _validate_permissions(self) -> Self:
        if len(self.permissions) != len(set(self.permissions)):
            raise ValueError("native preference permissions contain a duplicate")
        return self


class NativePreferenceGrant(NativePreferenceGrantRequest):
    kind: Literal["native_preference"] = "native_preference"
    protocol_version: Literal[1] = 1
    grant_id: _GrantId
    installation_id: _Coordinate
    repository_id: _Coordinate
    generation_id: _Coordinate
    task_id: _Coordinate
    source: NativeSourceScope
    credential_id: _Coordinate
    command_grant_epoch: int = Field(ge=1)
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def _validate_coordinate(self) -> Self:
        if self.grant_id != _grant_id(self.repository_id, self.generation_id, self.credential_id):
            raise ValueError("native preference grant identity differs")
        return self


class _SignedNativePreferenceGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    grant: NativePreferenceGrant
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")


def _grant_id(repository_id: str, generation_id: str, credential_id: str) -> str:
    return "native-preference-grant:" + canonical_runtime_digest(
        ("native-preference", repository_id, generation_id, credential_id)
    )


class NativePreferenceAuthority:
    """Bind preference operations to the same authenticated holder's exact chat."""

    def __init__(
        self, administration: StorageAdministrationService, *, live_recovery: LiveRecoveryAuthority | None = None,
        write_capability: OwnerCapability | None = None,
    ) -> None:
        if live_recovery is not None and live_recovery.administration is not administration:
            raise NativePreferenceAuthorityError("denied: preference custody belongs to another installation owner")
        if write_capability is not None:
            require_owner_capability(administration, write_capability)
        self._administration = administration
        self._live_recovery = live_recovery
        self._write_capability = write_capability
        control = administration.installation_root / "control"
        self._root = control / NATIVE_MEMORY_AUTHORITY_DIRECTORY
        self._commands = ManagedHostCommandAuthority(administration)
        self._epochs = GrantEpochRegistry(control / "grants")

    def issue(self, request: NativePreferenceGrantRequest, *, capability: OwnerCapability) -> NativePreferenceGrant:
        administration = self._administration
        require_owner_capability(administration, capability)
        with administration.verified_operation_context() as (state, publication):
            administration.require_unregistered_recovery()
            grant = self._plan_grant(request, state=state, publication=publication)
            self._epochs.require_current(grant.grant_id, 1)
            path = self._file(grant.grant_id)
            previous = self._load(path)
            if previous is not None:
                if previous != grant:
                    raise NativePreferenceAuthorityError("conflict: preference enrollment intent differs")
                return previous
            self._store(path, grant, exclusive=True)
            return grant

    def _plan_grant(
        self, request: NativePreferenceGrantRequest, *, state: InstallationControlState,
        publication: RuntimePublicationState,
    ) -> NativePreferenceGrant:
        """Resolve the exact closed grant inside the caller's verified fence."""
        payload = self._commands._read_payload()
        enrolled = next((grant for grant in payload.grants if grant.grant_id == request.command_grant_id), None)
        if enrolled is None:
            raise NativePreferenceAuthorityError("denied: preference enrollment is unavailable")
        epoch = payload.revoked.get(enrolled.grant_id, enrolled.epoch)
        source = enrolled.native_source
        if source is None or len(enrolled.allowed_task_ids) != 1 or enrolled.principal != request.holder.holder_user_id:
            raise NativePreferenceAuthorityError("denied: preference requires the holder's exact enrolled chat")
        task_id = enrolled.allowed_task_ids[0]
        credential = IssuedCredential(principal=enrolled.principal, credential_id=enrolled.credential_id)
        current = self._command(credential, task_id, source, state, publication)
        profile = current.native_capture_profile
        if profile is None or (
            current.grant_id, current.grant_epoch, profile.agent_id
        ) != (request.command_grant_id, epoch, request.holder.primary_agent_id):
            raise NativePreferenceAuthorityError("denied: preference holder agent is outside the enrollment")
        return NativePreferenceGrant(
            command_grant_id=request.command_grant_id, holder=request.holder,
            permissions=tuple(sorted(request.permissions)),
            grant_id=_grant_id(publication.repository_id, publication.data_generation_id, credential.credential_id),
            installation_id=publication.installation_id, repository_id=publication.repository_id,
            generation_id=publication.data_generation_id, task_id=task_id, source=source,
            credential_id=credential.credential_id, command_grant_epoch=epoch, expires_at=enrolled.expires_at,
        )

    def revoke(self, grant_id: str, *, capability: OwnerCapability) -> int:
        administration = self._administration
        require_owner_capability(administration, capability)
        with administration.verified_operation_context() as (_, publication):
            administration.require_unregistered_recovery()
            grant = self._load(self._file(grant_id))
            if grant is None or grant.grant_id != grant_id or (grant.repository_id, grant.generation_id) != (
                publication.repository_id, publication.data_generation_id,
            ):
                raise NativePreferenceAuthorityError("denied: preference grant is unavailable")
            epoch = self._epochs.current_epoch(grant_id)
            if epoch == 1:
                return self._epochs.revoke(grant_id, reason="owner revoked native preference authority").epoch
            return epoch

    def resolve_in_fence(
        self, credential: IssuedCredential, task_id: str, source: NativeSourceScope,
        permission: NativePreferencePermission, state: InstallationControlState, publication: RuntimePublicationState,
    ) -> ResolvedNativePreferenceGrant:
        live = self._live_recovery
        if live is not None:
            if permission != "preference_read":
                if self._write_capability is None:
                    raise NativePreferenceAuthorityError("denied: registered preference write requires its owner")
                require_owner_capability(self._administration, self._write_capability)
            live.validate_in_fence(state, publication)
        else:
            self._administration.require_unregistered_recovery()
        command = self._command(credential, task_id, source, state, publication)
        grant_id = _grant_id(publication.repository_id, publication.data_generation_id, credential.credential_id)
        grant = self._load(self._file(grant_id))
        profile = command.native_capture_profile
        if (
            grant is None or grant.grant_id != grant_id or grant.credential_id != credential.credential_id
            or (grant.installation_id, grant.repository_id, grant.generation_id)
            != (publication.installation_id, publication.repository_id, publication.data_generation_id)
            or grant.task_id != task_id or grant.source != source or grant.holder.holder_user_id != credential.principal
            or (grant.command_grant_id, grant.command_grant_epoch) != (command.grant_id, command.grant_epoch)
            or profile is None or profile.agent_id != grant.holder.primary_agent_id
            or permission not in grant.permissions or datetime.now(UTC) >= grant.expires_at
        ):
            raise NativePreferenceAuthorityError("denied: current preference grant is unavailable")
        self._epochs.require_current(grant_id, 1)
        return ResolvedNativePreferenceGrant(
            grant_id=grant_id, grant_epoch=1, installation_id=grant.installation_id, repository_id=grant.repository_id,
            generation_id=grant.generation_id, task_id=task_id, source=source, principal=credential.principal,
            credential_id=credential.credential_id, agent_id=profile.agent_id, holder_authority=grant.holder,
            permission=permission, expires_at=grant.expires_at,
        )

    def _command(
        self, credential: IssuedCredential, task_id: str, source: NativeSourceScope,
        state: InstallationControlState, publication: RuntimePublicationState,
    ) -> ResolvedHostCommandAuthority:
        current = self._commands.resolve_for_credential_in_verified_context(
            credential=credential, state=state, finalized=publication,
            request=RuntimeCommandRequest(
                kind="record_observation", task_id=task_id, operation_id="native-preference-authorization",
                source_digest="0" * 64, expected_revision=0,
            ),
        )
        if state.mode != "active" or current.native_source != source or current.client_namespace != credential.credential_id:
            raise NativePreferenceAuthorityError("denied: preference chat scope differs from its enrollment")
        return current

    def _file(self, grant_id: str) -> Path:
        prefix, _, digest = grant_id.partition(":")
        if prefix != "native-preference-grant" or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise NativePreferenceAuthorityError("invalid_request: native preference grant identity is invalid")
        return self._root / f"grant-{digest}.json"

    def _signed_payload(self, grant: NativePreferenceGrant) -> bytes:
        administration = self._administration
        signature = administration._signing.sign(
            administration._signer_key_id, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE,
            canonical_runtime_digest(grant.model_dump(mode="json")),
        )
        return _SignedNativePreferenceGrant(grant=grant, signature=signature).model_dump_json().encode()

    def _store(self, path: Path, grant: NativePreferenceGrant, *, exclusive: bool) -> None:
        ensure_private_directory(self._root)
        write_private_file(path, self._signed_payload(grant), exclusive=exclusive)

    def _load(self, path: Path) -> NativePreferenceGrant | None:
        administration = self._administration
        try:
            body = read_private_file(path, limit=_MAX_GRANT_BYTES + 1)
            if len(body) > _MAX_GRANT_BYTES:
                raise ValueError("native preference grant exceeds its byte bound")
            envelope = _SignedNativePreferenceGrant.model_validate(decode_recovery_json(body))
            if not administration._signing.verify(
                administration._signer_key_id, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE,
                canonical_runtime_digest(envelope.grant.model_dump(mode="json")), envelope.signature,
            ):
                raise ValueError("native preference grant signature is invalid")
            return envelope.grant
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            raise NativePreferenceAuthorityError("integrity_error: native preference grant is invalid") from exc

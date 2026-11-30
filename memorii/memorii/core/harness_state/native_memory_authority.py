"""Owner-issued native semantic deployment and independent chat permissions."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.grant_registry import GrantEpochRegistry
from memorii.core.harness_state.managed_enrollment import HostEnrollmentError, ManagedHostEnrollment
from memorii.core.harness_state.write_authority import (
    HostCommandAuthorityError,
    ManagedHostCommandAuthority,
    NativeSourceScope,
    ResolvedHostCommandAuthority,
)
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedIngressContext
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.key_owner import NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE, verify_public_signature
from memorii.core.persistence.runtime_contracts import (
    RuntimeCommandRequest,
    canonical_runtime_digest,
)
from memorii.core.persistence.runtime_repository import RuntimeStateRepository
from memorii.core.semantic_ingestion.catalog_authority import (
    AuthenticatedPrincipalAgent,
    CatalogAuthorityScope,
    CatalogOwnerVisibilityGrant,
    FactScopeGrant,
    ResolvedStructuredSubmissionAuthority,
    SourceScopeGrant,
    StructuredFactReadAuthority,
    ThreePredicateSeedCatalogAuthorityRepository,
)
from memorii.core.storage_administration.active_authority import NATIVE_MEMORY_AUTHORITY_DIRECTORY
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.recovery_authority import decode_recovery_json
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.stores.sqlite.private_storage import (
    ensure_private_directory,
    read_private_file,
    write_private_file,
)

if TYPE_CHECKING:
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority

NativeMemoryPermission = Literal["process", "recall"]
_Coordinate = Annotated[str, Field(min_length=1, max_length=512)]
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_GrantId = Annotated[str, Field(pattern=r"^native-memory-grant:[0-9a-f]{64}$")]


class NativeMemoryAuthorityError(HostEnrollmentError):
    """Native derived memory is unavailable under current owner authority."""


class _ClosedAuthority(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class NativeMemoryDeploymentRequest(_ClosedAuthority):
    task_id: _Coordinate
    principal: _Coordinate
    agent_id: _Coordinate
    expires_at: AwareDatetime


class NativeMemoryDeployment(NativeMemoryDeploymentRequest):
    """One dedicated local no-egress semantic deployment, signed by its owner."""

    kind: Literal["deployment"] = "deployment"
    protocol_version: Literal[1] = 1
    deployment_id: _Digest
    installation_id: _Coordinate
    repository_id: _Coordinate
    generation_id: _Coordinate
    package_digest: _Digest
    catalog_digest: _Digest
    issued_at: AwareDatetime

    @model_validator(mode="after")
    def _check_identity(self) -> Self:
        if self.expires_at <= self.issued_at:
            raise ValueError("native memory deployment lifetime is invalid")
        if self.deployment_id != canonical_runtime_digest(self.model_dump(mode="json", exclude={"deployment_id"})):
            raise ValueError("native memory deployment identity differs from the signed scope")
        return self

    def structured_read_authority(self) -> StructuredFactReadAuthority:
        authenticated = AuthenticatedPrincipalAgent(principal_id=self.principal, agent_id=self.agent_id)
        return StructuredFactReadAuthority(
            authenticated=authenticated,
            fact_grant=FactScopeGrant(
                grant_id=f"native-fact:{self.deployment_id}", grant_version=1,
                fact_scope=f"task:{self.task_id}", authenticated=authenticated,
            ),
            catalog_visibility_grant=CatalogOwnerVisibilityGrant(
                grant_id=f"native-catalog:{self.deployment_id}", grant_version=1,
                catalog_scope=CatalogAuthorityScope(schema_version=1, kind="base"),
                authenticated=authenticated, purpose="visibility_status",
            ),
        )

    def structured_submission_authority(
        self, ingress: AuthenticatedIngressContext,
    ) -> ResolvedStructuredSubmissionAuthority:
        binding = ingress.delivery_principal_binding
        required = ingress.required_outcome_scopes.scopes
        source_scopes = tuple(scope for scope in required if scope.startswith("session:"))
        if (
            binding.principal_subject_id != self.principal or binding.tenant_partition_id != self.installation_id
            or not binding.provider_identity.startswith("memorii.native-source:")
            or ingress.authenticated_agent_id != self.agent_id or len(source_scopes) != 1
            or set(required) != {source_scopes[0], f"user:{self.principal}"}
            or ingress.language_declaration != "en" or ingress.language_evidence_trust != "trusted"
        ):
            raise NativeMemoryAuthorityError("denied: native source authority is outside the deployment")
        read = self.structured_read_authority()
        return ResolvedStructuredSubmissionAuthority(
            authenticated=read.authenticated,
            source_grant=SourceScopeGrant(
                grant_id=f"native-processing-source:{canonical_runtime_digest((self.deployment_id, source_scopes[0]))}",
                grant_version=1, source_scope=source_scopes[0], authenticated=read.authenticated,
            ),
            fact_grant=read.fact_grant,
            catalog_visibility_grant=read.catalog_visibility_grant,
            catalog=ThreePredicateSeedCatalogAuthorityRepository().resolve_base(expected_catalog_digest=self.catalog_digest),
        )


class NativeMemoryGrant(_ClosedAuthority):
    """Current use of the dedicated deployment by one separately enrolled chat."""

    kind: Literal["grant"] = "grant"
    protocol_version: Literal[1] = 1
    grant_id: _GrantId
    deployment: NativeMemoryDeployment
    credential_id: _Coordinate
    command_grant_id: _Coordinate
    command_grant_epoch: int = Field(ge=1)
    source: NativeSourceScope
    permissions: tuple[NativeMemoryPermission, ...] = Field(min_length=1, max_length=2)
    expires_at: AwareDatetime
    revoked: bool = False

    @model_validator(mode="after")
    def _check_identity(self) -> Self:
        if (
            self.grant_id != _grant_id(self.deployment.deployment_id, self.credential_id)
            or tuple(sorted(set(self.permissions))) != self.permissions
            or self.expires_at > self.deployment.expires_at
        ):
            raise ValueError("native memory grant scope is inconsistent")
        return self


class _SignedNativeMemoryAuthority(_ClosedAuthority):
    payload: Annotated[NativeMemoryDeployment | NativeMemoryGrant, Field(discriminator="kind")]
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")


def _grant_id(deployment_id: str, credential_id: str) -> str:
    return f"native-memory-grant:{canonical_runtime_digest((deployment_id, credential_id))}"


def _authority_digest(payload: NativeMemoryDeployment | NativeMemoryGrant) -> str:
    return canonical_runtime_digest(payload.model_dump(mode="json"))


def verify_signed_native_deployment(raw: bytes, *, public_key: bytes) -> NativeMemoryDeployment:
    """Authenticate a retained native deployment using the independently selected historical public key."""
    if not 0 < len(raw) <= 16 << 10:
        raise NativeMemoryAuthorityError("invalid_request: historical native deployment is empty or oversized")
    try:
        envelope = _SignedNativeMemoryAuthority.model_validate(decode_recovery_json(raw))
    except ValueError as exc:
        raise NativeMemoryAuthorityError("integrity_error: historical native deployment is invalid") from exc
    if not isinstance(envelope.payload, NativeMemoryDeployment):
        raise NativeMemoryAuthorityError("invalid_request: historical native deployment requires a deployment envelope")
    if not verify_public_signature(
        public_key, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE, _authority_digest(envelope.payload), envelope.signature,
    ):
        raise NativeMemoryAuthorityError("integrity_error: historical native deployment signature is invalid")
    return envelope.payload


class NativeMemoryAuthority:
    """Verify immutable signed scope under the current installation publication fence."""

    def __init__(
        self, administration: StorageAdministrationService, *, live_recovery: LiveRecoveryAuthority | None = None,
    ) -> None:
        self._administration = administration
        if live_recovery is not None and live_recovery.administration is not administration:
            raise NativeMemoryAuthorityError("denied: native memory custody belongs to another installation owner")
        self._live_recovery = live_recovery
        self._root = administration.installation_root / "control" / NATIVE_MEMORY_AUTHORITY_DIRECTORY
        self._commands = ManagedHostCommandAuthority(administration)
        self._epochs = GrantEpochRegistry(administration.installation_root / "control" / "grants")

    def configure(
        self, request: NativeMemoryDeploymentRequest, *, capability: OwnerCapability,
    ) -> NativeMemoryDeployment:
        from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import native_bootstrap_package_digest

        require_owner_capability(self._administration, capability)
        package_digest = native_bootstrap_package_digest()
        catalog = ThreePredicateSeedCatalogAuthorityRepository().resolve_base()
        with self._administration.verified_operation_context() as (state, publication):
            self._require_unregistered_active(state)
            deployment = self._plan_deployment(
                request, publication, package_digest=package_digest, catalog_digest=catalog.catalog_digest, issued_at=datetime.now(UTC),
            )
            path = "deployment.json"
            previous = self._load(path)
            if previous is not None:
                if (
                    not isinstance(previous, NativeMemoryDeployment)
                    or previous.model_dump(include=set(NativeMemoryDeploymentRequest.model_fields)) != request.model_dump()
                    or previous.package_digest != package_digest or previous.catalog_digest != catalog.catalog_digest
                ):
                    raise NativeMemoryAuthorityError("conflict: native memory deployment is already configured")
                return self.deployment_in_fence(state, publication)
            self._store(path, deployment, exclusive=True)
            return deployment

    def _plan_deployment(
        self, request: NativeMemoryDeploymentRequest, publication: RuntimePublicationState, *,
        package_digest: str, catalog_digest: str, issued_at: datetime,
    ) -> NativeMemoryDeployment:
        task = RuntimeStateRepository(self._administration.partition()).get_task(request.task_id)
        if task is None or task.principal != request.principal or task.lifecycle != "active" or issued_at >= request.expires_at:
            raise NativeMemoryAuthorityError("denied: native memory requires a current owned task")
        body = {
            **request.model_dump(mode="json"), "kind": "deployment", "protocol_version": 1,
            "installation_id": publication.installation_id, "repository_id": publication.repository_id,
            "generation_id": publication.data_generation_id, "package_digest": package_digest,
            "catalog_digest": catalog_digest, "issued_at": issued_at.isoformat().replace("+00:00", "Z"),
        }
        return NativeMemoryDeployment.model_validate({**body, "deployment_id": canonical_runtime_digest(body)})

    def issue(
        self, command_grant_id: str, permissions: tuple[NativeMemoryPermission, ...], *, capability: OwnerCapability,
    ) -> NativeMemoryGrant:
        require_owner_capability(self._administration, capability)
        with self._administration.verified_operation_context() as (state, publication):
            self._require_unregistered_active(state)
            grant = self._plan_grant(
                command_grant_id, permissions, state=state, publication=publication,
            )
            name = self._grant_file(grant.grant_id)
            if self._epochs.current_epoch(grant.grant_id) != 1:
                raise NativeMemoryAuthorityError("conflict: native memory grant is already issued or revoked")
            previous = self._load(name)
            if previous is not None:
                if previous != grant:
                    raise NativeMemoryAuthorityError("conflict: native memory grant is already issued or revoked")
                return grant
            self._store(name, grant, exclusive=True)
            return grant

    def _plan_grant(
        self, command_grant_id: str, permissions: tuple[NativeMemoryPermission, ...], *,
        state: InstallationControlState, publication: RuntimePublicationState,
    ) -> NativeMemoryGrant:
        deployment = self._read_current_deployment(publication)
        credential = IssuedCredential(principal=deployment.principal, credential_id=command_grant_id)
        current = self._resolve_command(credential, deployment.task_id, state, publication)
        profile, source = current.native_capture_profile, current.native_source
        if (
            current.grant_id != command_grant_id or current.client_namespace != command_grant_id
            or source is None or profile is None
            or profile.agent_id != deployment.agent_id
        ):
            raise NativeMemoryAuthorityError("denied: native enrollment is outside the deployment")
        enrollment = ManagedHostEnrollment(self._administration).resolve_read(
            credential=credential, task_id=deployment.task_id, state=state, finalized=publication, source=source,
        )
        return NativeMemoryGrant(
            grant_id=_grant_id(deployment.deployment_id, credential.credential_id), deployment=deployment,
            credential_id=credential.credential_id, command_grant_id=current.grant_id, command_grant_epoch=current.grant_epoch,
            source=source, permissions=tuple(sorted(permissions)),
            expires_at=min(enrollment.expires_at, deployment.expires_at),
        )

    def revoke(self, grant_id: str, *, capability: OwnerCapability) -> NativeMemoryGrant:
        require_owner_capability(self._administration, capability)
        with self._administration.verified_operation_context() as (state, publication):
            self._require_unregistered_active(state)
            deployment = self.deployment_in_fence(state, publication)
            name = self._grant_file(grant_id)
            grant = self._load(name)
            if not isinstance(grant, NativeMemoryGrant) or grant.grant_id != grant_id or grant.deployment != deployment:
                raise NativeMemoryAuthorityError("denied: native memory grant is unavailable")
            if self._epochs.current_epoch(grant_id) == 1:
                self._epochs.revoke(grant_id, reason="owner revoked native memory authority")
            if grant.revoked:
                return grant
            revoked = grant.model_copy(update={"revoked": True})
            self._store(name, revoked, exclusive=False)
            return revoked

    def deployment_in_fence(
        self, state: InstallationControlState, publication: RuntimePublicationState,
    ) -> NativeMemoryDeployment:
        if self._live_recovery is None:
            self._require_unregistered_active(state)
        else:
            self._live_recovery.validate_in_fence(state, publication)
        return self._read_current_deployment(publication)

    def _read_current_deployment(self, publication: RuntimePublicationState) -> NativeMemoryDeployment:
        deployment = self._load("deployment.json")
        now = datetime.now(UTC)
        if (
            not isinstance(deployment, NativeMemoryDeployment)
            or (deployment.installation_id, deployment.repository_id, deployment.generation_id)
            != (publication.installation_id, publication.repository_id, publication.data_generation_id)
            or not deployment.issued_at <= now < deployment.expires_at
        ):
            raise NativeMemoryAuthorityError("denied: current native memory deployment is unavailable")
        return deployment

    def resolve_in_fence(
        self, credential: IssuedCredential, task_id: str, source: NativeSourceScope,
        state: InstallationControlState, finalized: RuntimePublicationState,
        *, permission: NativeMemoryPermission = "recall",
    ) -> NativeMemoryGrant:
        if self._live_recovery is not None and permission != "recall":
            raise NativeMemoryAuthorityError("denied: registered native memory only supports independent recall")
        deployment = self.deployment_in_fence(state, finalized)
        if (deployment.task_id, deployment.principal) != (task_id, credential.principal):
            raise NativeMemoryAuthorityError("denied: native memory is outside the enrolled task")
        coordinate = _grant_id(deployment.deployment_id, credential.credential_id)
        grant = self._load(self._grant_file(coordinate))
        command = self._resolve_command(credential, task_id, state, finalized)
        profile = command.native_capture_profile
        if (
            not isinstance(grant, NativeMemoryGrant) or grant.revoked or grant.grant_id != coordinate
            or grant.credential_id != credential.credential_id or grant.deployment != deployment
            or grant.source != source or command.native_source != source or profile is None
            or profile.agent_id != deployment.agent_id or permission not in grant.permissions
            or (grant.command_grant_id, grant.command_grant_epoch) != (command.grant_id, command.grant_epoch)
            or datetime.now(UTC) >= grant.expires_at
            or self._epochs.current_epoch(grant.grant_id) != 1
        ):
            raise NativeMemoryAuthorityError("denied: current native memory grant is unavailable")
        return grant

    def resolve_processing_in_fence(
        self, credential: IssuedCredential, task_id: str,
        state: InstallationControlState, finalized: RuntimePublicationState,
    ) -> NativeMemoryGrant:
        command = self._resolve_command(credential, task_id, state, finalized)
        if command.native_source is None or command.client_namespace != credential.credential_id:
            raise NativeMemoryAuthorityError("denied: native observation does not bind an enrolled source")
        return self.resolve_in_fence(
            credential, task_id, command.native_source, state, finalized, permission="process",
        )

    def _resolve_command(
        self, credential: IssuedCredential, task_id: str,
        state: InstallationControlState, publication: RuntimePublicationState,
    ) -> ResolvedHostCommandAuthority:
        try:
            return self._commands.resolve_for_credential_in_verified_context(
                credential=credential, state=state, finalized=publication,
                request=RuntimeCommandRequest(
                    kind="record_observation", task_id=task_id, operation_id="native-memory-authorization",
                    source_digest="0" * 64, expected_revision=0,
                ),
            )
        except HostCommandAuthorityError as exc:
            raise NativeMemoryAuthorityError("denied: current native command authority is unavailable") from exc

    def _require_unregistered_active(self, state: InstallationControlState) -> None:
        self._administration.require_unregistered_recovery()
        if state.mode != "active":
            raise NativeMemoryAuthorityError("denied: native memory requires active publication")

    @staticmethod
    def _grant_file(grant_id: str) -> str:
        prefix, _, digest = grant_id.partition(":")
        if prefix != "native-memory-grant" or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise NativeMemoryAuthorityError("invalid_request: native memory grant identity is invalid")
        return f"grant-{digest}.json"

    def _load(self, name: str) -> NativeMemoryDeployment | NativeMemoryGrant | None:
        try:
            cap = 16 << 10
            raw = read_private_file(self._root / name, limit=cap + 1)
            if len(raw) > cap:
                raise NativeMemoryAuthorityError("integrity_error: native memory authority exceeds its byte limit")
            envelope = _SignedNativeMemoryAuthority.model_validate(decode_recovery_json(raw))
            if not self._administration._signing.verify(
                self._administration._signer_key_id, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE,
                _authority_digest(envelope.payload), envelope.signature,
            ):
                raise NativeMemoryAuthorityError("integrity_error: native memory authority signature is invalid")
            return envelope.payload
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            raise NativeMemoryAuthorityError("integrity_error: native memory authority is invalid") from exc

    def _signed_payload(self, payload: NativeMemoryDeployment | NativeMemoryGrant) -> bytes:
        signature = self._administration._signing.sign(
            self._administration._signer_key_id, NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE, _authority_digest(payload),
        )
        envelope = _SignedNativeMemoryAuthority(payload=payload, signature=signature)
        return envelope.model_dump_json().encode()

    def _store(self, name: str, payload: NativeMemoryDeployment | NativeMemoryGrant, *, exclusive: bool) -> None:
        ensure_private_directory(self._root)
        write_private_file(self._root / name, self._signed_payload(payload), exclusive=exclusive)

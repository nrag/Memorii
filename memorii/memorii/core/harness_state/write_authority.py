"""Control-owned finite authority for managed host runtime commands.

This is deliberately distinct from read grants and operation-origin proofs.
A bearer credential identifies a host credential, while this registry decides
which *finite* commands that credential may request.  Resolution happens
under the installation publication barrier, so a grant revoked while a worker
is waiting can never be accepted by a later target transaction.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, model_serializer, model_validator

from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.persistence.contracts import canonical_json_digest
from memorii.core.persistence.key_owner import COMMAND_GRANT_TOMBSTONES_SIGNATURE_PURPOSE
from memorii.core.persistence.managed_delivery import DeliveryAuthorityBinding, WorkStateProjectionScope
from memorii.core.persistence.runtime_contracts import RuntimeCommandRequest
from memorii.core.persistence.writeback_decisions import CandidateScope, WritebackDecisionRequest
from memorii.core.storage_administration.active_authority import ActiveAuthorityTransition
from memorii.core.storage_administration.operator import (
    OwnerCapability,
    require_owner_capability,
)
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    PendingRecoveryHead,
    RecoveryParticipantExpectation,
    decode_recovery_json,
)
from memorii.core.storage_administration.service import (
    REPLACEMENT_RECOVERY_QUARANTINE,
    InstallationControlState,
    RuntimePublicationState,
    StorageAdministrationService,
)
from memorii.stores.sqlite.private_storage import (
    ensure_private_directory,
    open_private_file,
    read_private_file,
    write_private_file,
)

RuntimeCommandKind = Literal[
    "start_task",
    "resume_task",
    "record_observation",
    "propose_state_change",
    "record_action_dispatch",
    "record_action_result",
    "checkpoint_task",
    "replan_task",
    "complete_task",
    "pause_task",
    "abort_task",
]
COMMAND_GRANT_OWNER_ID = "command-grants"


class HostCommandAuthorityError(RuntimeError):
    """Managed command authority was absent, stale, or outside its scope."""


class NativeSourceScope(BaseModel):
    """One operator-selected source in a dedicated local harness session."""

    kind: Literal["pi", "openclaw"]
    session_id: str = Field(min_length=1, max_length=512, pattern=r"^[^\x00]+$")

    model_config = ConfigDict(extra="forbid", frozen=True)


class NativeLocalProjectProducerProfile(BaseModel):
    """Prospective opt-in to the installed, non-model project assertion rules."""

    mode: Literal["local_project_assertions_v1"]
    catalog_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    model_config = ConfigDict(extra="forbid", frozen=True)


class NativeCaptureProfile(BaseModel):
    """Owner attestation of the agent and language of one enrolled chat."""

    protocol_version: Literal[1] = 1
    agent_id: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
    language: Literal["en"]
    local_producer: NativeLocalProjectProducerProfile | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_serializer(mode="wrap")
    def _serialize(self, serialize: SerializerFunctionWrapHandler) -> dict[str, object]:
        payload = serialize(self)
        if self.local_producer is None:
            payload.pop("local_producer", None)
        return payload


class NativeCaptureProfileBinding(BaseModel):
    """Carry prospective capture metadata without changing legacy signed bytes."""

    native_capture_profile: NativeCaptureProfile | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_serializer(mode="wrap")
    def _serialize(self, serialize: SerializerFunctionWrapHandler) -> dict[str, object]:
        payload = serialize(self)
        if self.native_capture_profile is None:
            payload.pop("native_capture_profile", None)
        return payload


class HostCommandGrant(NativeCaptureProfileBinding):
    """One finite command grant, persisted in installation control state."""

    grant_id: str = Field(min_length=1)
    credential_id: str = Field(min_length=1)
    principal: str = Field(min_length=1)
    client_namespace: str = Field(min_length=1, max_length=512)
    allowed_kinds: tuple[RuntimeCommandKind, ...] = ()
    allowed_operation_ids: tuple[str, ...] = ()
    allowed_task_ids: tuple[str, ...] = ()
    allowed_projection_task_ids: tuple[str, ...] = ()
    allowed_writeback_scopes: tuple[CandidateScope, ...] = ()
    native_source: NativeSourceScope | None = None
    epoch: int = Field(default=1, ge=1)
    expires_at: datetime
    installation_id: str = Field(min_length=1)
    data_generation_id: str = Field(min_length=1)

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def finite_scope_is_complete(self) -> HostCommandGrant:
        if len(set(self.allowed_kinds)) != len(self.allowed_kinds):
            raise ValueError("allowed_kinds must not contain duplicates")
        if len(set(self.allowed_operation_ids)) != len(self.allowed_operation_ids):
            raise ValueError("allowed_operation_ids must not contain duplicates")
        if len(set(self.allowed_task_ids)) != len(self.allowed_task_ids):
            raise ValueError("allowed_task_ids must not contain duplicates")
        if any(not item for item in self.allowed_operation_ids + self.allowed_task_ids):
            raise ValueError("grant coordinates must be nonempty")
        non_start_kinds = tuple(kind for kind in self.allowed_kinds if kind != "start_task")
        if non_start_kinds and not self.allowed_task_ids:
            raise ValueError("non-start commands require explicit task scope")
        if "start_task" in self.allowed_kinds and (
            non_start_kinds or self.allowed_task_ids
        ):
            raise ValueError("start_task authority must be granted separately")
        if self.expires_at.tzinfo is None:
            raise ValueError("expires_at must be timezone-aware")
        _validate_projection_tasks(self.allowed_task_ids, self.allowed_projection_task_ids)
        _validate_writeback_scopes(self.allowed_kinds, self.allowed_writeback_scopes)
        _validate_native_source(
            self.native_source, self.allowed_kinds, self.allowed_task_ids, self.allowed_operation_ids,
            self.native_capture_profile,
        )
        return self


class HostCommandGrantRequest(NativeCaptureProfileBinding):
    """Owner-supplied finite scope used to issue one managed grant."""

    grant_id: str = Field(min_length=1)
    credential_id: str = Field(min_length=1)
    principal: str = Field(min_length=1)
    client_namespace: str = Field(min_length=1, max_length=512)
    allowed_kinds: tuple[RuntimeCommandKind, ...] = ()
    allowed_operation_ids: tuple[str, ...] = ()
    allowed_task_ids: tuple[str, ...] = ()
    allowed_projection_task_ids: tuple[str, ...] = ()
    allowed_writeback_scopes: tuple[CandidateScope, ...] = ()
    native_source: NativeSourceScope | None = None
    expires_at: datetime

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def finite_scope_is_complete(self) -> HostCommandGrantRequest:
        if len(set(self.allowed_kinds)) != len(self.allowed_kinds):
            raise ValueError("allowed_kinds must not contain duplicates")
        if len(set(self.allowed_operation_ids)) != len(self.allowed_operation_ids):
            raise ValueError("allowed_operation_ids must not contain duplicates")
        if len(set(self.allowed_task_ids)) != len(self.allowed_task_ids):
            raise ValueError("allowed_task_ids must not contain duplicates")
        if any(not item for item in self.allowed_operation_ids + self.allowed_task_ids):
            raise ValueError("grant coordinates must be nonempty")
        non_start_kinds = tuple(kind for kind in self.allowed_kinds if kind != "start_task")
        if non_start_kinds and not self.allowed_task_ids:
            raise ValueError("non-start commands require explicit task scope")
        if "start_task" in self.allowed_kinds and (
            non_start_kinds or self.allowed_task_ids
        ):
            raise ValueError("start_task authority must be granted separately")
        if self.expires_at.tzinfo is None:
            raise ValueError("expires_at must be timezone-aware")
        _validate_projection_tasks(self.allowed_task_ids, self.allowed_projection_task_ids)
        _validate_writeback_scopes(self.allowed_kinds, self.allowed_writeback_scopes)
        _validate_native_source(
            self.native_source, self.allowed_kinds, self.allowed_task_ids, self.allowed_operation_ids,
            self.native_capture_profile,
        )
        return self


class ResolvedHostCommandAuthority(NativeCaptureProfileBinding):
    """In-process result after credential and finite-scope validation."""

    grant_id: str
    grant_epoch: int = Field(ge=1)
    credential_id: str
    principal: str
    client_namespace: str
    installation_id: str
    data_generation_id: str
    allowed_projection_task_ids: tuple[str, ...] = ()
    allowed_writeback_scopes: tuple[CandidateScope, ...] = ()
    native_source: NativeSourceScope | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)

    def permits_work_projection(self, task_id: str) -> bool:
        return task_id in self.allowed_projection_task_ids

    def permits_writeback(self, scope: CandidateScope) -> bool:
        return scope in self.allowed_writeback_scopes


def _validate_writeback_scopes(
    allowed_kinds: tuple[RuntimeCommandKind, ...], scopes: tuple[CandidateScope, ...],
) -> None:
    if not allowed_kinds and not scopes:
        raise ValueError("a grant requires command kinds or writeback scopes")
    if len(set(scopes)) != len(scopes):
        raise ValueError("writeback scopes must be unique")
    if scopes and "start_task" in allowed_kinds:
        raise ValueError("start_task authority must be granted separately")


def _validate_projection_tasks(command_tasks: tuple[str, ...], projection_tasks: tuple[str, ...]) -> None:
    if (
        len(set(projection_tasks)) != len(projection_tasks)
        or not set(projection_tasks).issubset(command_tasks)
    ):
        raise ValueError("projection scope must be unique and inside the explicit command task scope")


def _validate_native_source(
    source: NativeSourceScope | None,
    kinds: tuple[RuntimeCommandKind, ...],
    tasks: tuple[str, ...],
    operations: tuple[str, ...],
    capture_profile: NativeCaptureProfile | None,
) -> None:
    if capture_profile is not None and source is None:
        raise ValueError("native capture profile requires an exact enrolled native source")
    if source is not None and ("record_observation" not in kinds or len(tasks) != 1 or operations):
        raise ValueError("native source enrollment requires one exact task and observation authority")


class _RegistryPayload(BaseModel):
    grants: tuple[HostCommandGrant, ...] = ()
    revoked: dict[str, Annotated[int, Field(ge=2, strict=True)]] = Field(default_factory=dict)

    model_config = ConfigDict(extra="forbid", frozen=True)


class CommandGrantTombstone(BaseModel):
    """Reserve a former grant identity without retaining its reusable scope."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    grant_id_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    epoch: int = Field(ge=1, strict=True)


class CommandGrantDenialSnapshot(BaseModel):
    """The closed command-grant identity and effective epoch inventory."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    tombstones: tuple[CommandGrantTombstone, ...] = ()

    @model_validator(mode="after")
    def ordered_unique_ids(self) -> CommandGrantDenialSnapshot:
        ids = tuple(entry.grant_id_digest for entry in self.tombstones)
        if ids != tuple(sorted(set(ids))):
            raise ValueError("command grant tombstones must be ordered and unique")
        return self

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json"))

    def with_epoch(self, identity: str, epoch: int) -> CommandGrantDenialSnapshot:
        if not any(entry.grant_id_digest == identity for entry in self.tombstones):
            raise HostCommandAuthorityError("integrity_error: command grant recovery identity is missing")
        return CommandGrantDenialSnapshot(tombstones=tuple(
            CommandGrantTombstone(grant_id_digest=identity, epoch=epoch) if entry.grant_id_digest == identity else entry
            for entry in self.tombstones
        ))


class CommandGrantRevocationEffect(BaseModel):
    """The exact scoped grant and epoch transition authorized by independent custody."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    grant_id_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    scope_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    before_epoch: int = Field(ge=1, strict=True)
    before_count: int = Field(ge=1, strict=True)
    before_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    effect_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    def matches_grant(self, grant_id: str) -> bool:
        return self.grant_id_digest == _grant_id_digest(grant_id)

    def prior_snapshot(self, current: CommandGrantDenialSnapshot) -> CommandGrantDenialSnapshot:
        digest = current.digest()
        if digest not in (self.before_digest, self.effect_digest) or len(current.tombstones) != self.before_count:
            raise HostCommandAuthorityError("needs_reconciliation: command grant inventory differs from its planned effect")
        before = current.with_epoch(self.grant_id_digest, self.before_epoch)
        if before.digest() != self.before_digest:
            raise HostCommandAuthorityError("needs_reconciliation: command grant recovery does not match its predecessor")
        return before

    def participant(self) -> RecoveryParticipantExpectation:
        return RecoveryParticipantExpectation(
            participant_id=COMMAND_GRANT_OWNER_ID, revision=self.before_count,
            pre_state_digest=self.before_digest, effect_digest=self.effect_digest,
        )


class CommandGrantRecoveryRevocation(BaseModel):
    """Private exact intent shared by the custody and command registry owners."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    operation_id: str = Field(min_length=1, max_length=512)
    predecessor: str = Field(pattern=r"^[0-9a-f]{64}$")
    local_authority_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    effect: CommandGrantRevocationEffect
    active_transition: ActiveAuthorityTransition | None = None

    def digest(self) -> str:
        return canonical_json_digest(self.model_dump(
            mode="json", exclude={"active_transition"} if self.active_transition is None else None,
        ))


class CommandGrantEnrollmentEffect(BaseModel):
    """An exact fresh scope and its independently committed inventory change."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    grant: HostCommandGrant
    before_count: int = Field(ge=0, strict=True)
    before_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    inventory_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    retired: HostCommandGrant | None = None
    active_publication_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    def canonical_payload(self) -> dict[str, object]:
        omitted = {field for field in ("retired", "active_publication_digest") if getattr(self, field) is None}
        return self.model_dump(mode="json", exclude=omitted)

    def participant(self) -> RecoveryParticipantExpectation:
        return RecoveryParticipantExpectation(
            participant_id=COMMAND_GRANT_OWNER_ID, revision=self.before_count,
            pre_state_digest=self.before_digest,
            effect_digest=canonical_json_digest(self.canonical_payload()),
        )

    def prior_snapshot(self, current: CommandGrantDenialSnapshot) -> CommandGrantDenialSnapshot:
        if current.digest() not in (self.before_digest, self.inventory_digest):
            raise HostCommandAuthorityError("needs_reconciliation: command enrollment inventory changed")
        identity = _grant_id_digest(self.grant.grant_id)
        before = CommandGrantDenialSnapshot(tombstones=tuple(
            item for item in current.tombstones if item.grant_id_digest != identity
        ))
        if self.retired is not None:
            before = before.with_epoch(_grant_id_digest(self.retired.grant_id), self.retired.epoch)
        if len(before.tombstones) != self.before_count or before.digest() != self.before_digest:
            raise HostCommandAuthorityError("needs_reconciliation: command enrollment predecessor changed")
        return before


class _RetainedCommandGrantDenials(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    installation_id: str = Field(min_length=1)
    repository_id: str = Field(min_length=1)
    denials: CommandGrantDenialSnapshot
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")

    def unsigned_digest(self) -> str:
        return canonical_json_digest(self.model_dump(mode="json", exclude={"signature"}))


def _grant_id_digest(grant_id: str) -> str:
    return hashlib.sha256(grant_id.encode("utf-8")).hexdigest()


class ManagedHostCommandAuthority:
    """Installation-control registry for finite managed host command grants.

    Public resolution opens ``verified_operation_context`` itself.  Target
    owners that already hold that context must call
    :meth:`resolve_in_verified_context`; this avoids re-acquiring the
    non-reentrant publication fence while preserving the same linearization
    point as target commit.
    """

    def __init__(self, administration: StorageAdministrationService) -> None:
        self._administration = administration
        self._directory = administration.installation_root / "control" / "runtime-write-grants"
        ensure_private_directory(self._directory)
        self._path = self._directory / "grants.json"
        self._lock_path = self._directory / "grants.lock"
        self._denial_path = self._directory / "retained-denials.json"

    def recovery_snapshot(
        self, *, installation_id: str, repository_id: str, require_deny_only: bool = False,
    ) -> CommandGrantDenialSnapshot:
        """Pin a complete deny-only projection under the canonical registry lease."""
        with self._locked():
            payload = self._read_payload_locked()
            return self._recovery_snapshot_locked(
                payload, installation_id=installation_id, repository_id=repository_id, require_deny_only=require_deny_only,
            )

    def _recovery_snapshot_locked(
        self, payload: _RegistryPayload, *, installation_id: str, repository_id: str, require_deny_only: bool = False,
    ) -> CommandGrantDenialSnapshot:
        retained = self._read_denials_locked(installation_id, repository_id, required=require_deny_only)
        issued = {grant.grant_id: grant for grant in payload.grants}
        if (
            (require_deny_only and (payload.grants or payload.revoked))
            or len(issued) != len(payload.grants)
            or any(grant.installation_id != installation_id for grant in issued.values())
            or any(identity not in issued or epoch <= issued[identity].epoch for identity, epoch in payload.revoked.items())
        ):
            raise HostCommandAuthorityError("integrity_error: command grant registry has an invalid recovery inventory")
        tombstones = {entry.grant_id_digest: entry for entry in retained.tombstones}
        for identity, grant in issued.items():
            digest = _grant_id_digest(identity)
            if digest in tombstones:
                raise HostCommandAuthorityError("integrity_error: retained command grant identity was reused")
            tombstones[digest] = CommandGrantTombstone(
                grant_id_digest=digest, epoch=payload.revoked.get(identity, grant.epoch),
            )
        return CommandGrantDenialSnapshot(tombstones=tuple(tombstones[key] for key in sorted(tombstones)))

    @staticmethod
    def _current_recovery_grant(payload: _RegistryPayload, publication: RuntimePublicationState, grant_id: str) -> HostCommandGrant:
        for grant in payload.grants:
            if grant.grant_id == grant_id:
                if (
                    grant.installation_id != publication.installation_id
                    or grant.data_generation_id != publication.data_generation_id
                ):
                    raise HostCommandAuthorityError("denied: command grant is outside the current generation")
                return grant
        raise HostCommandAuthorityError("not_found: command grant does not exist")

    def plan_recovery_revocation(
        self, grant_id: str, *, publication: RuntimePublicationState,
    ) -> CommandGrantRevocationEffect:
        """Read one grant and compute a complete before/after recovery effect."""
        with self._locked():
            payload = self._read_payload_locked()
            before = self._recovery_snapshot_locked(
                payload, installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            grant = self._current_recovery_grant(payload, publication, grant_id)
            epoch = payload.revoked.get(grant_id, grant.epoch)
            identity = _grant_id_digest(grant_id)
            return CommandGrantRevocationEffect(
                grant_id_digest=identity, scope_digest=canonical_json_digest(grant.model_dump(mode="json")),
                before_epoch=epoch, before_count=len(before.tombstones), before_digest=before.digest(),
                effect_digest=before.with_epoch(identity, epoch + 1).digest(),
            )

    def _apply_recovery_revocation(
        self, grant_id: str, *, publication: RuntimePublicationState, plan: CommandGrantRecoveryRevocation,
        custody: IndependentRecoveryCustody,
    ) -> CommandGrantDenialSnapshot:
        """Apply only a matching signed pending effect with custody and publication held."""
        from memorii.core.storage_administration.operator_backup import fsync_directory

        pending = custody._read().payload
        state, current_publication = self._administration.current_publication_in_fence()
        effect = plan.effect
        if (
            not isinstance(pending, PendingRecoveryHead) or pending.operation != "grant"
            or pending.operation_digest != plan.digest() or pending.predecessor != plan.predecessor
            or pending.participants != (effect.participant(),)
            or pending.prior_anchor.installation_id != publication.installation_id
            or pending.prior_anchor.repository_id != publication.repository_id
            or state.mode != "read_only" or current_publication != publication
        ):
            raise HostCommandAuthorityError("needs_reconciliation: command grant revocation lacks its exact pending authority")
        with self._locked():
            payload = self._read_payload_locked()
            current = self._recovery_snapshot_locked(
                payload, installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            grant = self._current_recovery_grant(payload, publication, grant_id)
            if not effect.matches_grant(grant_id) or canonical_json_digest(grant.model_dump(mode="json")) != effect.scope_digest:
                raise HostCommandAuthorityError("needs_reconciliation: command grant recovery scope changed")
            before = effect.prior_snapshot(current)
            successor = before.with_epoch(effect.grant_id_digest, effect.before_epoch + 1)
            if successor.digest() != effect.effect_digest:
                raise HostCommandAuthorityError("integrity_error: command grant recovery effect is invalid")
            if current == before:
                self._write_payload_locked(payload.model_copy(update={
                    "revoked": {**payload.revoked, grant_id: effect.before_epoch + 1},
                }))
            elif current != successor:
                raise HostCommandAuthorityError("needs_reconciliation: command grant recovery effect is unexpected")
            else:
                # A previously observed replace can precede its directory
                # fsync. Make the local effect durable before it can seal.
                fsync_directory(self._directory)
            return successor

    def _planned_recovery_revocation_bytes(self, grant_id: str, effect: CommandGrantRevocationEffect) -> bytes:
        with self._locked():
            payload = self._read_payload_locked()
            successor = payload.model_copy(update={"revoked": {**payload.revoked, grant_id: effect.before_epoch + 1}})
            return successor.model_dump_json().encode("utf-8")

    def plan_recovery_enrollment(
        self, request: HostCommandGrantRequest, *, publication: RuntimePublicationState,
        replaces_grant_id: str | None = None, active_primary: bool = False,
    ) -> CommandGrantEnrollmentEffect:
        """Plan issuance without changing the registry or exposing the bearer."""
        if request.native_source is None or request.grant_id != request.credential_id:
            raise HostCommandAuthorityError("denied: fresh native command enrollment is required")
        with self._locked():
            payload = self._read_payload_locked()
            before = self._recovery_snapshot_locked(
                payload, installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            identity = _grant_id_digest(request.grant_id)
            if any(entry.grant_id_digest == identity for entry in before.tombstones):
                raise HostCommandAuthorityError("conflict: command enrollment identity already exists")
            if any(item.client_namespace == request.client_namespace for item in payload.grants):
                raise HostCommandAuthorityError("conflict: command enrollment namespace already exists")
            grant = HostCommandGrant(
                **request.model_dump(), installation_id=publication.installation_id,
                data_generation_id=publication.data_generation_id,
            )
            retired = (
                self._current_recovery_grant(payload, publication, replaces_grant_id)
                if replaces_grant_id is not None else None
            )
            if retired is not None:
                scope = set(HostCommandGrantRequest.model_fields) - {
                    "grant_id", "credential_id", "client_namespace", "expires_at",
                }
                if (
                    retired.grant_id in payload.revoked or retired.grant_id != retired.credential_id
                    or retired.client_namespace != retired.credential_id
                    or retired.model_dump(include=scope) != grant.model_dump(include=scope)
                ):
                    raise HostCommandAuthorityError("denied: prior command grant is unavailable for exact rotation")
            successor = self._recovery_snapshot_locked(
                self._enrollment_successor_payload(payload, grant, retired),
                installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            return CommandGrantEnrollmentEffect(
                grant=grant, before_count=len(before.tombstones), before_digest=before.digest(),
                inventory_digest=successor.digest(), retired=retired,
                active_publication_digest=publication.payload_digest() if active_primary else None,
            )

    def apply_recovery_enrollment(
        self, effect: CommandGrantEnrollmentEffect, *, publication: RuntimePublicationState,
        custody: IndependentRecoveryCustody, operation_digest: str, predecessor: str,
    ) -> CommandGrantDenialSnapshot:
        """Apply an exact independently prepared command grant before handoff."""
        from memorii.core.storage_administration.operator_backup import fsync_directory

        pending = custody._read().payload
        state, current = self._administration.current_publication_in_fence()
        grant = effect.grant
        if (
            not isinstance(pending, PendingRecoveryHead) or pending.operation != "grant"
            or pending.operation_digest != operation_digest or pending.predecessor != predecessor
            or effect.participant() not in pending.participants or current != publication
            or grant.installation_id != publication.installation_id
            or grant.data_generation_id != publication.data_generation_id
        ):
            raise HostCommandAuthorityError("needs_reconciliation: command enrollment lacks its pending authority")
        publication_digest = publication.payload_digest()
        if effect.active_publication_digest is None:
            if state.mode != "read_only" or pending.prior_anchor.publication_digest != publication_digest:
                raise HostCommandAuthorityError("needs_reconciliation: replacement enrollment publication changed")
        elif state.mode != "active" or effect.active_publication_digest != publication_digest:
            raise HostCommandAuthorityError("needs_reconciliation: active enrollment publication changed")
        with self._locked():
            payload = self._read_payload_locked()
            current_snapshot = self._recovery_snapshot_locked(
                payload, installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            prior = effect.prior_snapshot(current_snapshot)
            if current_snapshot != prior:
                self._require_issued_enrollment(payload, effect)
                fsync_directory(self._directory)
                return current_snapshot
            if any(item.client_namespace == grant.client_namespace for item in payload.grants):
                raise HostCommandAuthorityError("conflict: command enrollment namespace already exists")
            successor_payload = self._enrollment_successor_payload(payload, grant, effect.retired)
            successor = self._recovery_snapshot_locked(
                successor_payload, installation_id=publication.installation_id, repository_id=publication.repository_id,
            )
            if successor.digest() != effect.inventory_digest:
                raise HostCommandAuthorityError("integrity_error: command enrollment effect differs")
            self._write_payload_locked(successor_payload)
            return successor

    def _planned_recovery_enrollment_bytes(self, effect: CommandGrantEnrollmentEffect) -> bytes:
        with self._locked():
            payload = self._enrollment_successor_payload(self._read_payload_locked(), effect.grant, effect.retired)
            return payload.model_dump_json().encode("utf-8")

    def require_issued_enrollment(self, effect: CommandGrantEnrollmentEffect) -> None:
        """Verify sealed issuance without recreating a revoked or missing grant."""
        with self._locked():
            self._require_issued_enrollment(self._read_payload_locked(), effect)

    @staticmethod
    def _require_issued_enrollment(payload: _RegistryPayload, effect: CommandGrantEnrollmentEffect) -> None:
        grant = effect.grant
        if grant not in payload.grants or grant.grant_id in payload.revoked:
            raise HostCommandAuthorityError("denied: sealed command enrollment is unavailable")
        retired = effect.retired
        if retired is not None and (
            retired not in payload.grants or payload.revoked.get(retired.grant_id) != retired.epoch + 1
        ):
            raise HostCommandAuthorityError("integrity_error: sealed command rotation retirement differs")

    @staticmethod
    def _enrollment_successor_payload(
        payload: _RegistryPayload, grant: HostCommandGrant, retired: HostCommandGrant | None,
    ) -> _RegistryPayload:
        revoked = payload.revoked
        if retired is not None:
            if retired not in payload.grants or retired.grant_id in revoked:
                raise HostCommandAuthorityError("denied: prior command grant differs from planned rotation")
            revoked = {**revoked, retired.grant_id: retired.epoch + 1}
        return payload.model_copy(update={"grants": (*payload.grants, grant), "revoked": revoked})

    def restore_recovery_snapshot(
        self, snapshot: CommandGrantDenialSnapshot, *, installation_id: str, repository_id: str,
    ) -> None:
        """Install signed identity tombstones in an otherwise empty command registry."""
        if (
            (state := self._administration._control_state()).installation_id != installation_id
            or self._administration._repository_id() != repository_id
        ):
            raise HostCommandAuthorityError("denied: command deny state belongs to another installation")
        if state.quarantined_reason != REPLACEMENT_RECOVERY_QUARANTINE:
            raise HostCommandAuthorityError("denied: command deny restore requires an inert replacement")
        with self._locked():
            payload = self._read_payload_locked()
            if payload.grants or payload.revoked or self._denial_path.exists() or self._denial_path.is_symlink():
                raise HostCommandAuthorityError("conflict: command deny state requires a fresh empty registry")
            retained = _RetainedCommandGrantDenials(
                installation_id=installation_id, repository_id=repository_id, denials=snapshot, signature="0" * 128,
            )
            service = self._administration
            retained = retained.model_copy(update={"signature": service._signing.sign(
                service._signer_key_id, COMMAND_GRANT_TOMBSTONES_SIGNATURE_PURPOSE, retained.unsigned_digest(),
            )})
            write_private_file(self._denial_path, retained.model_dump_json().encode("utf-8"), exclusive=True)

    def issue(
        self,
        request: HostCommandGrantRequest,
        *,
        capability: OwnerCapability,
        expected_generation_id: str | None = None,
    ) -> HostCommandGrant:
        """Owner-authorize a new finite grant for the current generation."""
        require_owner_capability(self._administration, capability)
        with self._administration.verified_operation_context() as (state, finalized), self._locked():
            self._administration.require_unregistered_recovery()
            if expected_generation_id is not None and (
                finalized.data_generation_id != expected_generation_id or state.mode != "active"
            ):
                raise HostCommandAuthorityError("needs_reconciliation: enrollment authority changed")
            if request.native_source is not None:
                from memorii.core.persistence.runtime_repository import RuntimeStateRepository

                task = RuntimeStateRepository(self._administration.partition()).get_task(request.allowed_task_ids[0])
                if task is None or task.principal != request.principal or datetime.now(UTC) >= request.expires_at:
                    raise HostCommandAuthorityError("denied: native source task or expiry is unavailable")
            if any(scope.partition_id != finalized.repository_id for scope in request.allowed_writeback_scopes):
                raise HostCommandAuthorityError("denied: writeback scope is outside the installation partition")
            payload = self._read_payload_locked()
            retained = self._read_denials_locked(state.installation_id, finalized.repository_id)
            requested_id = _grant_id_digest(request.grant_id)
            if any(item.grant_id == request.grant_id for item in payload.grants) or any(
                item.grant_id_digest == requested_id for item in retained.tombstones
            ):
                raise HostCommandAuthorityError("conflict: grant id already exists")
            if any(
                item.client_namespace == request.client_namespace
                and item.installation_id == state.installation_id
                and item.data_generation_id == finalized.data_generation_id
                for item in payload.grants
            ):
                raise HostCommandAuthorityError(
                    "conflict: client namespace is already bound in this generation"
                )
            grant = HostCommandGrant(
                **request.model_dump(),
                installation_id=state.installation_id,
                data_generation_id=finalized.data_generation_id,
            )
            self._write_payload_locked(
                payload.model_copy(update={"grants": (*payload.grants, grant)})
            )
            return grant

    def revoke(self, grant_id: str, *, capability: OwnerCapability) -> int:
        """Owner-authorize an append-only epoch advance for one grant."""
        if not grant_id:
            raise HostCommandAuthorityError("invalid_request: grant id must be nonempty")
        require_owner_capability(self._administration, capability)
        with self._administration.verified_operation_context(), self._locked():
            self._administration.require_unregistered_recovery()
            payload = self._read_payload_locked()
            if not any(item.grant_id == grant_id for item in payload.grants):
                raise HostCommandAuthorityError("not_found: grant does not exist")
            next_epoch = int(payload.revoked.get(grant_id, 1)) + 1
            self._write_payload_locked(
                payload.model_copy(
                    update={"revoked": {**payload.revoked, grant_id: next_epoch}}
                )
            )
            return next_epoch

    def inspect_grant(
        self, grant_id: str, *, capability: OwnerCapability,
    ) -> tuple[HostCommandGrant, int] | None:
        """Resolve the immutable grant and its epoch for an owner retry."""
        require_owner_capability(self._administration, capability)
        with self._administration.verified_operation_context():
            payload = self._read_payload()
            for grant in payload.grants:
                if grant.grant_id == grant_id:
                    return grant, payload.revoked.get(grant_id, grant.epoch)
        return None

    def resolve(
        self,
        *,
        credential: IssuedCredential,
        request: RuntimeCommandRequest,
        grant_id: str,
        grant_epoch: int,
        now: datetime | None = None,
    ) -> ResolvedHostCommandAuthority:
        """Resolve one host-selected grant under the installation barrier."""
        with self._administration.verified_operation_context() as (state, finalized):
            return self.resolve_in_verified_context(
                credential=credential,
                request=request,
                grant_id=grant_id,
                grant_epoch=grant_epoch,
                state=state,
                finalized=finalized,
                now=now,
            )

    def resolve_for_credential(
        self,
        *,
        credential: IssuedCredential,
        request: RuntimeCommandRequest,
        now: datetime | None = None,
    ) -> ResolvedHostCommandAuthority:
        """Resolve exactly one live grant without client-selected authority."""
        with self._administration.verified_operation_context() as (state, finalized):
            return self.resolve_for_credential_in_verified_context(
                credential=credential,
                request=request,
                state=state,
                finalized=finalized,
                now=now,
            )

    def resolve_for_credential_in_verified_context(
        self,
        *,
        credential: IssuedCredential,
        request: RuntimeCommandRequest,
        state: InstallationControlState,
        finalized: RuntimePublicationState,
        now: datetime | None = None,
    ) -> ResolvedHostCommandAuthority:
        """Server resolution under the caller's existing verified context."""
        payload = self._read_payload()
        moment = now or datetime.now(UTC)
        matches: list[HostCommandGrant] = []
        for grant in payload.grants:
            if grant.credential_id != credential.credential_id:
                continue
            if payload.revoked.get(grant.grant_id, grant.epoch) != grant.epoch:
                continue
            if moment >= grant.expires_at:
                continue
            if (
                grant.installation_id != state.installation_id
                or grant.data_generation_id != finalized.data_generation_id
                or request.kind not in grant.allowed_kinds
            ):
                continue
            if grant.allowed_operation_ids and request.operation_id not in grant.allowed_operation_ids:
                continue
            if request.kind != "start_task" and request.task_id not in grant.allowed_task_ids:
                continue
            matches.append(grant)
        if not matches:
            raise HostCommandAuthorityError("denied: no active grant authorizes command")
        if len(matches) != 1:
            raise HostCommandAuthorityError(
                "unsupported_configuration: credential has ambiguous command grants"
            )
        grant = matches[0]
        if grant.principal != credential.principal:
            raise HostCommandAuthorityError("denied: credential does not match grant")
        return self._resolved(grant)

    def resolve_persisted_binding_in_verified_context(
        self,
        *,
        credential_id: str,
        principal: str,
        grant_id: str,
        grant_epoch: int,
        request: RuntimeCommandRequest,
        state: InstallationControlState,
        finalized: RuntimePublicationState,
        now: datetime | None = None,
    ) -> ResolvedHostCommandAuthority:
        """Revalidate an already-authorized spool/receipt binding.

        This accepts no bearer and must only be used after the caller has
        verified its persisted origin/binding proof.  It is intentionally not
        a sidecar admission method: network request fields may not choose the
        credential, grant, or epoch.
        """
        return self.resolve_in_verified_context(
            credential=IssuedCredential(
                credential_id=credential_id, principal=principal
            ),
            request=request,
            grant_id=grant_id,
            grant_epoch=grant_epoch,
            state=state,
            finalized=finalized,
            now=now,
        )

    def resolve_consolidation_reader_in_verified_context(
        self,
        *,
        credential: IssuedCredential,
        task_id: str,
        origin_operation_id: str,
        state: InstallationControlState,
        finalized: RuntimePublicationState,
        now: datetime,
    ) -> ResolvedHostCommandAuthority:
        """Resolve the origin namespace after the caller checks its read grant."""
        payload = self._read_payload()
        matches = tuple(
            grant for grant in payload.grants
            if grant.credential_id == credential.credential_id
            and grant.principal == credential.principal
            and grant.installation_id == state.installation_id
            and grant.data_generation_id == finalized.data_generation_id
            and grant.expires_at > now
            and payload.revoked.get(grant.grant_id, grant.epoch) == grant.epoch
            and task_id in grant.allowed_task_ids
            and (not grant.allowed_operation_ids or origin_operation_id in grant.allowed_operation_ids)
            and {"pause_task", "complete_task"}.intersection(grant.allowed_kinds)
        )
        if not matches:
            raise HostCommandAuthorityError("denied: consolidation origin authority is unavailable")
        if len(matches) != 1:
            raise HostCommandAuthorityError("unsupported_configuration: ambiguous consolidation origin authority")
        return self._resolved(matches[0])

    def resolve_writeback_in_verified_context(
        self,
        *,
        credential: IssuedCredential,
        request: WritebackDecisionRequest,
        state: InstallationControlState,
        finalized: RuntimePublicationState,
        now: datetime | None = None,
    ) -> ResolvedHostCommandAuthority:
        """Authorize the bound host and task before looking up an offer.

        The decision owner must also check ``permits_writeback(scope)``
        against the exact candidate scope derived from the sealed output.
        """
        binding = request.host_binding
        if binding.installation_id != state.installation_id or binding.task_id != request.task_id:
            raise HostCommandAuthorityError("denied: writeback host binding does not match")
        return self._resolve_writeback_scope(
            credential=credential,
            client_namespace=binding.client_namespace,
            task_id=request.task_id,
            operation_id=request.operation_id,
            state=state,
            finalized=finalized,
            now=now or datetime.now(UTC),
        )

    def resolve_persisted_writeback_in_verified_context(
        self,
        *,
        binding: DeliveryAuthorityBinding,
        operation_id: str,
        state: InstallationControlState,
        finalized: RuntimePublicationState,
        now: datetime | None = None,
    ) -> ResolvedHostCommandAuthority:
        """Recheck a verified acceptance's exact grant under the worker fence."""
        if (
            isinstance(binding.scope, WorkStateProjectionScope)
            or binding.installation_id != state.installation_id
            or binding.host_binding_id != binding.client_namespace
        ):
            raise HostCommandAuthorityError("denied: writeback target binding does not match")
        grant = self._resolve_writeback_scope(
            credential=IssuedCredential(credential_id=binding.credential_id, principal=binding.principal),
            client_namespace=binding.client_namespace,
            task_id=binding.scope.task_id,
            operation_id=operation_id,
            state=state,
            finalized=finalized,
            now=now or datetime.now(UTC),
        )
        if (
            grant.grant_id != binding.grant_id
            or grant.grant_epoch != binding.grant_epoch
            or not grant.permits_writeback(binding.scope)
        ):
            raise HostCommandAuthorityError("denied: writeback grant or target scope no longer matches")
        return grant

    def _resolve_writeback_scope(
        self,
        *,
        credential: IssuedCredential,
        client_namespace: str,
        task_id: str,
        operation_id: str,
        state: InstallationControlState,
        finalized: RuntimePublicationState,
        now: datetime,
    ) -> ResolvedHostCommandAuthority:
        payload = self._read_payload()
        matches = tuple(
            grant for grant in payload.grants
            if grant.credential_id == credential.credential_id
            and grant.principal == credential.principal
            and grant.client_namespace == client_namespace
            and grant.installation_id == state.installation_id
            and grant.data_generation_id == finalized.data_generation_id
            and grant.expires_at > now
            and payload.revoked.get(grant.grant_id, grant.epoch) == grant.epoch
            and (not grant.allowed_operation_ids or operation_id in grant.allowed_operation_ids)
            and any(
                scope.partition_id == finalized.repository_id and scope.task_id == task_id
                for scope in grant.allowed_writeback_scopes
            )
        )
        if not matches:
            raise HostCommandAuthorityError("denied: no active grant authorizes writeback")
        if len(matches) != 1:
            raise HostCommandAuthorityError("unsupported_configuration: writeback namespace is not unique")
        return self._resolved(matches[0])

    def resolve_persisted_namespace_in_verified_context(
        self,
        *,
        principal: str,
        client_namespace: str,
        request: RuntimeCommandRequest,
        state: InstallationControlState,
        finalized: RuntimePublicationState,
        now: datetime | None = None,
    ) -> ResolvedHostCommandAuthority:
        """Resolve replay authority from an immutable signed origin namespace.

        The caller verifies the origin proof first.  Namespace uniqueness is
        enforced at issuance across the generation, so this cannot choose
        between grants or be redirected by spool-provided grant coordinates.
        """
        matches = tuple(
            grant
            for grant in self._read_payload().grants
            if grant.principal == principal
            and grant.client_namespace == client_namespace
            and grant.installation_id == state.installation_id
            and grant.data_generation_id == finalized.data_generation_id
        )
        if not matches:
            raise HostCommandAuthorityError("denied: origin namespace has no grant")
        if len(matches) != 1:
            raise HostCommandAuthorityError(
                "unsupported_configuration: origin namespace is not unique"
            )
        grant = matches[0]
        return self.resolve_in_verified_context(
            credential=IssuedCredential(
                credential_id=grant.credential_id, principal=principal
            ),
            request=request,
            grant_id=grant.grant_id,
            grant_epoch=grant.epoch,
            state=state,
            finalized=finalized,
            now=now,
        )

    def resolve_in_verified_context(
        self,
        *,
        credential: IssuedCredential,
        request: RuntimeCommandRequest,
        grant_id: str,
        grant_epoch: int,
        state: InstallationControlState,
        finalized: RuntimePublicationState,
        now: datetime | None = None,
    ) -> ResolvedHostCommandAuthority:
        """Resolve while the caller holds ``verified_operation_context``.

        This intentionally does not acquire the publication fence.  It is the
        target-commit form: mode/generation/revocation checks and effect must
        share the caller's existing installation barrier.
        """
        grant = self._grant_for(grant_id)
        if grant.epoch != grant_epoch:
            raise HostCommandAuthorityError("denied: grant epoch does not match")
        current_epoch = self._read_payload().revoked.get(grant_id, grant.epoch)
        if current_epoch != grant_epoch:
            raise HostCommandAuthorityError("denied: grant is revoked or stale")
        moment = now or datetime.now(UTC)
        if moment >= grant.expires_at:
            raise HostCommandAuthorityError("denied: grant is expired")
        if grant.credential_id != credential.credential_id or grant.principal != credential.principal:
            raise HostCommandAuthorityError("denied: credential does not match grant")
        if grant.installation_id != state.installation_id:
            raise HostCommandAuthorityError("denied: grant belongs to another installation")
        if grant.data_generation_id != finalized.data_generation_id:
            raise HostCommandAuthorityError("needs_reconciliation: grant belongs to another generation")
        if request.kind not in grant.allowed_kinds:
            raise HostCommandAuthorityError("denied: command kind is outside grant scope")
        if grant.allowed_operation_ids and request.operation_id not in grant.allowed_operation_ids:
            raise HostCommandAuthorityError("denied: operation id is outside grant scope")
        if request.kind == "start_task":
            if grant.allowed_task_ids:
                raise HostCommandAuthorityError("denied: start task scope is invalid")
        elif request.task_id not in grant.allowed_task_ids:
            raise HostCommandAuthorityError("denied: task id is outside grant scope")
        return self._resolved(grant)

    @staticmethod
    def _resolved(grant: HostCommandGrant) -> ResolvedHostCommandAuthority:
        return ResolvedHostCommandAuthority(
            grant_id=grant.grant_id,
            grant_epoch=grant.epoch,
            credential_id=grant.credential_id,
            principal=grant.principal,
            client_namespace=grant.client_namespace,
            installation_id=grant.installation_id,
            data_generation_id=grant.data_generation_id,
            allowed_projection_task_ids=grant.allowed_projection_task_ids,
            allowed_writeback_scopes=grant.allowed_writeback_scopes,
            native_source=grant.native_source,
            native_capture_profile=grant.native_capture_profile,
        )

    def _grant_for(self, grant_id: str) -> HostCommandGrant:
        for grant in self._read_payload().grants:
            if grant.grant_id == grant_id:
                return grant
        raise HostCommandAuthorityError("not_found: grant does not exist")

    def _read_payload(self) -> _RegistryPayload:
        with self._locked():
            return self._read_payload_locked()

    def _read_payload_locked(self) -> _RegistryPayload:
        try:
            with open_private_file(self._path) as source:
                return _RegistryPayload.model_validate(decode_recovery_json(source.read()))
        except FileNotFoundError:
            return _RegistryPayload()
        except (OSError, ValueError) as exc:
            raise HostCommandAuthorityError("integrity_error: host command grant registry is corrupt") from exc

    def _read_denials_locked(
        self, installation_id: str, repository_id: str, *, required: bool = False,
    ) -> CommandGrantDenialSnapshot:
        from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
        from memorii.core.storage_administration.replacement_restore import expected_replacement_command_denials

        try:
            expected = expected_replacement_command_denials(
                self._administration, installation_id=installation_id, repository_id=repository_id,
            )
        except (OSError, ValueError, RecoveryAuthorityError) as exc:
            raise HostCommandAuthorityError("integrity_error: replacement command grant proof is invalid") from exc
        try:
            limit = (16 << 20) + (4 << 10)
            content = read_private_file(self._denial_path, limit=limit + 1)
            if len(content) > limit:
                raise HostCommandAuthorityError("resource_exhausted: retained command grant denials exceed their byte limit")
            record = _RetainedCommandGrantDenials.model_validate(decode_recovery_json(content))
        except FileNotFoundError as exc:
            if required or expected is not None:
                raise HostCommandAuthorityError("integrity_error: retained command grant denials are missing") from exc
            return CommandGrantDenialSnapshot()
        except (OSError, ValueError) as exc:
            raise HostCommandAuthorityError("integrity_error: retained command grant denials are corrupt") from exc
        service = self._administration
        if (record.installation_id, record.repository_id) != (installation_id, repository_id) or not service._signing.verify(
            service._signer_key_id, COMMAND_GRANT_TOMBSTONES_SIGNATURE_PURPOSE, record.unsigned_digest(), record.signature,
        ):
            raise HostCommandAuthorityError("integrity_error: retained command grant denials have invalid authority")
        if expected is None or expected != record.denials.digest():
            raise HostCommandAuthorityError("integrity_error: retained command grant denials do not match the replacement proof")
        return record.denials

    def _write_payload_locked(self, payload: _RegistryPayload) -> None:
        write_private_file(self._path, payload.model_dump_json().encode("utf-8"))

    @contextmanager
    def _locked(self) -> Iterator[None]:
        from memorii.core.memory_plane.file_lock import locked_file

        # Historical lock files may have a less restrictive mode inside this
        # owner-only directory. Preserve the canonical lease across upgrades.
        with locked_file(self._lock_path, exclusive=True):
            yield


__all__ = [
    "HostCommandAuthorityError",
    "HostCommandGrant",
    "HostCommandGrantRequest",
    "ManagedHostCommandAuthority",
    "ResolvedHostCommandAuthority",
    "RuntimeCommandKind",
]

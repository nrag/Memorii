"""Fresh exact native enrollment at a sealed, stopped replacement."""

from __future__ import annotations

import hashlib
import re
import secrets
import tempfile
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.harness_state.credentials import CredentialError, IssuedCredential, RecoveryCredentialRetirement
from memorii.core.harness_state.grant_registry import GrantDenial, GrantDenialSnapshot, GrantRegistryError
from memorii.core.harness_state.managed_enrollment import (
    HostEnrollmentError,
    HostEnrollmentReceipt,
    HostEnrollmentRequest,
    ManagedEnrollmentRecord,
    ManagedHostEnrollment,
)
from memorii.core.harness_state.write_authority import (
    CommandGrantEnrollmentEffect,
    HostCommandAuthorityError,
    HostCommandGrantRequest,
    ManagedHostCommandAuthority,
)
from memorii.core.memory_evolution.writer_admission import SemanticWriterAdmissionError
from memorii.core.persistence.contracts import RuntimePublicationState, canonical_json_digest
from memorii.core.persistence.runtime_contracts import canonical_runtime_digest
from memorii.core.storage_administration.active_authority import (
    COMMAND_INDEX,
    CREDENTIAL_INDEX,
    ActiveAuthorityCommitments,
    ActiveAuthorityTransition,
)
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.operator_backup import backup_lifetime_guard, fsync_directory
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    InstallationRecoveryHead,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    RecoveryParticipantExpectation,
    SealedRecoveryHead,
    decode_recovery_json,
)
from memorii.core.storage_administration.replacement_restore import load_replacement_activation_for_authority
from memorii.stores.sqlite.private_storage import (
    ensure_private_directory,
    finish_private_handoff,
    read_private_file,
    require_private_directory,
    write_private_file,
)

_NATIVE_ENROLLMENT_OWNER = "native-enrollment"
_PLAN_LIMIT = 256 << 10
_BEARER = re.compile(rb"mri_[A-Za-z0-9_-]{43}\Z")


class _NativeEnrollmentPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_version: Literal[1] = 1
    predecessor: str = Field(pattern=r"^[0-9a-f]{64}$")
    watermark_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_id: str = Field(min_length=1, max_length=512)
    handoff_path: str = Field(min_length=1, max_length=4096)
    record: ManagedEnrollmentRecord
    credential: IssuedCredential
    secret_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    command: CommandGrantEnrollmentEffect
    rotation: _NativeEnrollmentRotation | None = None
    active_transition: ActiveAuthorityTransition | None = None

    def digest(self) -> str:
        omitted = {field for field in ("rotation", "active_transition") if getattr(self, field) is None}
        value = self.model_dump(mode="json", exclude=omitted)
        value["command"] = self.command.canonical_payload()
        return canonical_json_digest(value)

    def participants(self) -> tuple[RecoveryParticipantExpectation, ...]:
        prior: dict[str, object] = {"credential_id": self.credential.credential_id, "issued": False}
        effect: dict[str, object] = {
            "record": self.record.model_dump(mode="json"),
            "credential": self.credential.model_dump(mode="json"),
            "secret_digest": self.secret_digest,
        }
        if self.rotation is not None:
            prior["retirement"] = self.rotation.credential.model_dump(mode="json")
            effect["retired_credential_id"] = self.rotation.credential.credential_id
        participants = self.command.participant(), RecoveryParticipantExpectation(
            participant_id=_NATIVE_ENROLLMENT_OWNER, revision=0,
            pre_state_digest=canonical_json_digest(prior),
            effect_digest=canonical_json_digest(effect),
        )
        return participants if self.rotation is None else (*participants, self.rotation.participant())

    @property
    def retirement(self) -> RecoveryCredentialRetirement | None:
        return None if self.rotation is None else self.rotation.credential


class _NativeEnrollmentRotation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    credential: RecoveryCredentialRetirement
    read_denial: GrantDenial
    read_before_count: int = Field(ge=0, strict=True)
    read_before_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    read_effect_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    def participant(self) -> RecoveryParticipantExpectation:
        return RecoveryParticipantExpectation(
            participant_id="read-grants", revision=self.read_before_count,
            pre_state_digest=self.read_before_digest, effect_digest=self.read_effect_digest,
        )


def _read_plan(path: Path) -> _NativeEnrollmentPlan | None:
    try:
        content = read_private_file(path, limit=_PLAN_LIMIT + 1)
    except FileNotFoundError:
        return None
    if len(content) > _PLAN_LIMIT:
        raise RecoveryAuthorityError("integrity_error: command enrollment plan exceeds its byte limit")
    return _NativeEnrollmentPlan.model_validate(decode_recovery_json(content))


def _bearer(path: Path) -> bytes | None:
    try:
        value = read_private_file(path, limit=256)
    except FileNotFoundError:
        return None
    if _BEARER.fullmatch(value) is None:
        raise RecoveryAuthorityError("integrity_error: host credential handoff has invalid bytes")
    return value


def _stage_bearer(path: Path) -> bytes:
    contents = _bearer(path)
    if contents is None:
        contents = ("mri_" + secrets.token_urlsafe(32)).encode("ascii")
        write_private_file(path, contents)
    return contents


def _require_handoff_location(
    destination: Path, *, installation_root: Path, custody: IndependentRecoveryCustody,
) -> None:
    require_private_directory(destination.parent)
    if destination != destination.resolve() or any(
        destination.is_relative_to(root.resolve()) for root in (installation_root, custody.directory)
    ):
        raise RecoveryAuthorityError("denied: credential handoff must be outside recovery ownership")


def _require_replacement(owner: ReadGrantRecoveryOwner, publication: RuntimePublicationState) -> None:
    service = owner._service
    marker = load_replacement_activation_for_authority(
        service, installation_id=publication.installation_id, repository_id=publication.repository_id,
    )
    if (
        marker is None or marker.plan.destination != str(service.installation_root.absolute())
        or marker.command_grant_denials_digest is None
        or marker.plan.custody_id != owner._custody._identity[0]
    ):
        raise RecoveryAuthorityError("denied: enrollment requires a sealed replacement with command denial custody")
    service._control.validate_journal()
    journal = service._control.read_journal()
    if marker.activation_journal not in journal:
        raise RecoveryAuthorityError("denied: replacement activation is absent from signed control history")


def _verify_plan(
    plan: _NativeEnrollmentPlan, request: HostEnrollmentRequest, *, request_digest: str,
    destination: Path, task_id: str, publication: RuntimePublicationState,
    prior_scope: HostCommandGrantRequest | None, active_primary: bool,
) -> None:
    record = plan.record
    scope = record.command_scope()
    retired_command = plan.command.retired
    retired_credential = plan.retirement
    if (
        plan.operation_id != request.operation_id or plan.handoff_path != str(destination)
        or active_primary != (plan.command.active_publication_digest is not None)
        or record.request_digest != request_digest or record.handoff_ready != (plan.active_transition is not None)
        or record.principal != request.principal or record.source != request.source or record.task_id != task_id
        or record.native_capture_profile != request.native_capture_profile
        or record.expires_at != request.expires_at or record.read_epoch != 1
        or not ManagedHostEnrollment._in_generation(record, publication)
        or plan.credential != IssuedCredential(principal=record.principal, credential_id=scope.credential_id)
        or plan.command.grant.model_dump(include=set(type(scope).model_fields)) != scope.model_dump()
        or (None if retired_credential is None else retired_credential.credential_id) != request.replaces_grant_id
        or (None if retired_command is None else retired_command.grant_id) != request.replaces_grant_id
        or (retired_command is not None and (
            prior_scope is None
            or retired_command.model_dump(include=set(HostCommandGrantRequest.model_fields)) != prior_scope.model_dump()
        ))
        or (retired_credential is not None and retired_credential.principal != request.principal)
        or (plan.rotation is not None and (
            plan.rotation.read_denial.grant_id != f"read:{request.replaces_grant_id}" or plan.rotation.read_denial.epoch != 2
        ))
    ):
        raise RecoveryAuthorityError("conflict: operation id identifies a different native enrollment")


def _handoff(
    plan: _NativeEnrollmentPlan, enrollment: ManagedHostEnrollment, *,
    enrollment_path: Path, staged: Path, destination: Path, custody: IndependentRecoveryCustody,
    sealed: InstallationRecoveryHead,
) -> HostEnrollmentReceipt:
    guard = custody.native_enrollment_handoff_path
    try:
        contents = read_private_file(guard, limit=_PLAN_LIMIT + 1)
    except FileNotFoundError:
        claim = None
    else:
        if len(contents) > _PLAN_LIMIT:
            raise RecoveryAuthorityError("integrity_error: native enrollment handoff claim exceeds its byte limit")
        claim = InstallationRecoveryHead.model_validate(decode_recovery_json(contents))
        custody._verify(claim)
        if (
            not isinstance(claim.payload, PendingRecoveryHead)
            or not isinstance(sealed.payload, SealedRecoveryHead)
            or claim.digest() != sealed.payload.pending_digest
            or claim.payload.operation_digest != plan.digest()
        ):
            raise RecoveryAuthorityError("integrity_error: native enrollment handoff claim differs")
    enrollment.credentials.require_recovery_credential(
        plan.credential, secret_digest=plan.secret_digest, retirement=plan.retirement,
    )
    ready = plan.record.model_copy(update={"handoff_ready": True})
    current = enrollment._read_record(enrollment_path)
    if current not in (plan.record, ready):
        raise RecoveryAuthorityError("integrity_error: sealed native enrollment record is unavailable")
    if datetime.now(UTC) >= plan.record.expires_at:
        # An interrupted operation still needs its exact seal. An expired
        # enrollment has no usable handoff and no reason to retain its bearer.
        staged.unlink(missing_ok=True)
        fsync_directory(staged.parent)
        guard.unlink(missing_ok=True)
        fsync_directory(custody.directory)
        raise RecoveryAuthorityError("denied: sealed native enrollment has expired")
    _require_handoff_location(destination, installation_root=enrollment._administration.installation_root, custody=custody)
    if claim is None and (current != ready or staged.exists() or staged.is_symlink()):
        raise RecoveryAuthorityError("integrity_error: unfinished native enrollment handoff claim is unavailable")
    finish_private_handoff(destination)
    previous = _bearer(destination)
    if previous is None:
        contents = _bearer(staged)
        if contents is None or hashlib.sha256(contents).hexdigest() != plan.secret_digest:
            raise RecoveryAuthorityError("needs_reconciliation: sealed credential handoff is unavailable")
        write_private_file(destination, contents, exclusive=True)
    elif hashlib.sha256(previous).hexdigest() != plan.secret_digest:
        raise RecoveryAuthorityError("conflict: host credential destination already exists")
    fsync_directory(destination.parent)
    if current != ready:
        enrollment._write_record(enrollment_path, ready)
    else:
        fsync_directory(enrollment_path.parent)
    staged.unlink(missing_ok=True)
    fsync_directory(staged.parent)
    guard.unlink(missing_ok=True)
    fsync_directory(custody.directory)
    return enrollment._receipt(plan.operation_id, ready)


def enroll_replacement_native(
    owner: ReadGrantRecoveryOwner, request: HostEnrollmentRequest, *,
    capability: OwnerCapability, credential_file: Path,
) -> HostEnrollmentReceipt:
    """Seal one fresh exact scope before completing its owner-only handoff."""
    return _enroll_native(
        owner, request, capability=capability, credential_file=credential_file, active_primary=False,
    )


def enroll_registered_primary_native(
    owner: ReadGrantRecoveryOwner, request: HostEnrollmentRequest, *,
    capability: OwnerCapability, credential_file: Path,
) -> HostEnrollmentReceipt:
    """Seal an exact chat enrollment for an existing task on the active primary."""
    return _enroll_native(
        owner, request, capability=capability, credential_file=credential_file, active_primary=True,
    )


def _enroll_native(
    owner: ReadGrantRecoveryOwner, request: HostEnrollmentRequest, *,
    capability: OwnerCapability, credential_file: Path, active_primary: bool,
) -> HostEnrollmentReceipt:
    service, custody, registry = owner._service, owner._custody, owner._registry
    require_owner_capability(service, capability)
    destination = credential_file.absolute()
    enrollment = ManagedHostEnrollment(service)
    authority = ManagedHostCommandAuthority(service)
    key = canonical_runtime_digest({"operation": request.operation_id})
    request_digest = canonical_runtime_digest({"request": request.model_dump(mode="json"), "handoff": str(destination)})
    operations = owner._control / "native-enrollment-recovery"
    path = operations / f"{key}.json"
    staged = operations / f"{key}.bearer"
    enrollment_path = enrollment._root / f"{key}.json"
    try:
        with (
            backup_lifetime_guard(service, exclusive=False),
            tempfile.TemporaryDirectory(prefix=".native-enrollment-recovery-", dir=owner._control) as scratch,
            custody._writer_lease(),
            ExitStack() as pins,
        ):
            workspace = Path(scratch)
            current = custody._read(allow_native_enrollment_handoff=True)
            retained = owner._retained_grant_proof(workspace, current)
            with service._publication_fence(), registry.recovery_lease():
                watermark = owner._settled_watermark(capability, read_only=not active_primary, native_handoff_head=current)
                service._verified_snapshot_locked()
                if active_primary:
                    marker = load_replacement_activation_for_authority(
                        service, installation_id=watermark.publication.installation_id,
                        repository_id=watermark.publication.repository_id,
                    )
                    if (
                        watermark.state.mode != "active" or marker is not None
                        or service._control.read_latest_replacement_activation() is not None
                        or retained.replacement_activation is not None or retained.active_authority is None
                    ):
                        raise RecoveryAuthorityError("denied: enrollment requires a sealed active primary")
                else:
                    _require_replacement(owner, watermark.publication)
                registry.require_recovery_custody(custody._identity[0])
                task_id = enrollment.validate_replacement_task(request)
                prior_scope = (
                    enrollment.require_replacement_rotation(request, publication=watermark.publication)
                    if request.replaces_grant_id is not None else None
                )
                plan = _read_plan(path)
                if plan is not None:
                    _verify_plan(
                        plan, request, request_digest=request_digest, destination=destination,
                        task_id=task_id, publication=watermark.publication, prior_scope=prior_scope,
                        active_primary=active_primary,
                    )
                    registry.require_current(f"read:{plan.credential.credential_id}", 1)
                if isinstance(current.payload, SealedRecoveryHead):
                    if active_primary:
                        owner._require_ordinary_watermark(retained, watermark)
                    else:
                        owner._require_retained_watermark(retained, watermark)
                    read_denials = registry.recovery_snapshot()
                    if read_denials.digest() != retained.denial_digest:
                        raise RecoveryAuthorityError("denied: current read authority is unavailable")
                    if (
                        plan is not None and current.payload.outcome == "applied"
                        and current.payload.operation_digest == plan.digest()
                    ):
                        authority.require_issued_enrollment(plan.command)
                        if plan.rotation is not None:
                            denial = plan.rotation.read_denial
                            registry.require_current(denial.grant_id, denial.epoch)
                            if read_denials.digest() != plan.rotation.read_effect_digest:
                                raise RecoveryAuthorityError("integrity_error: sealed read grant retirement differs")
                        return _handoff(
                            plan, enrollment, enrollment_path=enrollment_path, staged=staged, destination=destination,
                            custody=custody, sealed=current,
                        )
                    if datetime.now(UTC) >= request.expires_at:
                        raise RecoveryAuthorityError("denied: native enrollment has expired")
                    _require_handoff_location(destination, installation_root=service.installation_root, custody=custody)
                    if destination.exists() or destination.is_symlink() or enrollment._read_record(enrollment_path) is not None:
                        raise RecoveryAuthorityError("conflict: native enrollment destination or operation already exists")
                    if plan is None:
                        ensure_private_directory(operations)
                        credential = IssuedCredential(
                            principal=request.principal, credential_id=f"native-host-{key}.{secrets.token_hex(16)}",
                        )
                        registry.require_current(f"read:{credential.credential_id}", 1)
                        record = ManagedEnrollmentRecord(
                            installation_id=watermark.state.installation_id, repository_id=watermark.publication.repository_id,
                            generation_id=watermark.publication.data_generation_id, request_digest=request_digest,
                            principal=request.principal, source=request.source, task_id=task_id, expires_at=request.expires_at,
                            native_capture_profile=request.native_capture_profile,
                            credential_id=credential.credential_id, handoff_ready=True,
                        )
                        rotation = None
                        if prior_scope is not None:
                            read_id = f"read:{prior_scope.credential_id}"
                            registry.require_current(read_id, 1)
                            denial = GrantDenial(grant_id=read_id, epoch=2, revoked_at_unix=int(datetime.now(UTC).timestamp()))
                            rotation = _NativeEnrollmentRotation(
                                credential=enrollment.credentials.plan_recovery_retirement(IssuedCredential(
                                    principal=prior_scope.principal, credential_id=prior_scope.credential_id,
                                )),
                                read_denial=denial, read_before_count=len(read_denials.denials),
                                read_before_digest=read_denials.digest(),
                                read_effect_digest=GrantDenialSnapshot(denials=(*read_denials.denials, denial)).digest(),
                            )
                        secret_digest = hashlib.sha256(_stage_bearer(staged)).hexdigest()
                        command = authority.plan_recovery_enrollment(
                            record.command_scope(), publication=watermark.publication,
                            replaces_grant_id=request.replaces_grant_id, active_primary=active_primary,
                        )
                        active_transition = ActiveAuthorityTransition(
                            before=ActiveAuthorityCommitments.capture(service, watermark.publication),
                            after=ActiveAuthorityCommitments.capture(service, watermark.publication, planned_files={
                                CREDENTIAL_INDEX: enrollment.credentials._planned_recovery_credential_bytes(
                                    credential, secret_digest=secret_digest, retirement=None if rotation is None else rotation.credential,
                                ),
                                COMMAND_INDEX: authority._planned_recovery_enrollment_bytes(command),
                                str(enrollment_path.relative_to(owner._control)): record.model_dump_json().encode(),
                            }),
                        )
                        plan = _NativeEnrollmentPlan(
                            predecessor=current.digest(), watermark_digest=watermark.digest(), operation_id=request.operation_id,
                            handoff_path=str(destination), record=record, credential=credential,
                            secret_digest=secret_digest, command=command, rotation=rotation,
                            active_transition=active_transition,
                        )
                        _verify_plan(
                            plan, request, request_digest=request_digest, destination=destination, task_id=task_id,
                            publication=watermark.publication, prior_scope=prior_scope, active_primary=active_primary,
                        )
                        write_private_file(path, plan.model_dump_json().encode())
                    elif plan.predecessor != current.digest() or plan.watermark_digest != watermark.digest():
                        raise RecoveryAuthorityError("conflict: native enrollment predecessor changed")
                    staged_secret = _bearer(staged)
                    if staged_secret is None or hashlib.sha256(staged_secret).hexdigest() != plan.secret_digest:
                        raise RecoveryAuthorityError("needs_reconciliation: private enrollment staging differs")
                    enrollment.credentials.require_fresh_recovery_credential(
                        plan.credential, secret_digest=plan.secret_digest, retirement=plan.retirement,
                    )
                    if plan.active_transition is not None:
                        plan.active_transition.require_unapplied(
                            service, watermark.publication, retained=retained.active_authority,
                        )
                    fsync_directory(operations)
                    fsync_directory(owner._control)
                    pending = owner._sign(PendingRecoveryHead(
                        predecessor=plan.predecessor, prior_anchor=retained.anchor, operation="grant",
                        operation_digest=plan.digest(), participants=plan.participants(),
                    ))
                    custody._prepare_locked(pending)
                else:
                    pending = current
                    if plan is None:
                        raise RecoveryAuthorityError("needs_reconciliation: exact pending native enrollment is unavailable")
                payload = pending.payload
                if not isinstance(payload, PendingRecoveryHead) or (
                    payload.operation != "grant" or payload.operation_digest != plan.digest()
                    or payload.predecessor != plan.predecessor or payload.participants != plan.participants()
                ):
                    raise RecoveryAuthorityError("needs_reconciliation: pending operation is not this native enrollment")
                guard = custody.native_enrollment_handoff_path
                exact_claim = pending.model_dump_json().encode()
                try:
                    recorded_claim = read_private_file(guard, limit=_PLAN_LIMIT + 1)
                except FileNotFoundError:
                    write_private_file(guard, exact_claim)
                else:
                    if recorded_claim != exact_claim:
                        raise RecoveryAuthorityError("integrity_error: concurrent native enrollment handoff claim differs")
                    fsync_directory(custody.directory)
                before = watermark._replace(command_denials=plan.command.prior_snapshot(watermark.command_denials))
                if plan.active_transition is not None:
                    plan.active_transition.require_current_partial(service, watermark.publication, retained=retained.active_authority)
                if active_primary:
                    if plan.active_transition is None:
                        raise RecoveryAuthorityError("needs_reconciliation: active enrollment lacks exact commitments")
                    owner._require_ordinary_watermark(
                        retained, before, require_read_denials=False, planned_active_change=True,
                    )
                else:
                    owner._require_retained_watermark(retained, before, planned_active_change=plan.active_transition is not None)
                if before.digest() != plan.watermark_digest:
                    raise RecoveryAuthorityError("needs_reconciliation: enrollment predecessor differs")
                previous = enrollment._read_record(enrollment_path)
                staged_secret = _bearer(staged)
                if datetime.now(UTC) < plan.record.expires_at:
                    _require_handoff_location(destination, installation_root=service.installation_root, custody=custody)
                    if destination.exists() or destination.is_symlink():
                        raise RecoveryAuthorityError("conflict: pending native enrollment destination already exists")
                if (
                    previous not in (None, plan.record)
                    or staged_secret is None or hashlib.sha256(staged_secret).hexdigest() != plan.secret_digest
                ):
                    raise RecoveryAuthorityError("needs_reconciliation: pending native enrollment storage changed")
                if plan.rotation is None:
                    read_denials = registry.recovery_snapshot()
                    if read_denials.digest() != retained.denial_digest:
                        raise RecoveryAuthorityError("denied: current read authority is unavailable")
                else:
                    rotation = plan.rotation
                    if rotation.read_before_digest != retained.denial_digest:
                        raise RecoveryAuthorityError("needs_reconciliation: read rotation predecessor differs")
                    read_denials = registry.apply_recovery_denial(
                        rotation.read_denial, before_digest=rotation.read_before_digest,
                        before_count=rotation.read_before_count, effect_digest=rotation.read_effect_digest,
                        operation_digest=plan.digest(),
                    )
                    fsync_directory(registry._directory)
                enrollment.credentials.apply_recovery_credential(
                    plan.credential, secret_digest=plan.secret_digest, retirement=plan.retirement,
                )
                if previous is None:
                    enrollment._write_record(enrollment_path, plan.record)
                fsync_directory(enrollment_path.parent)
                fsync_directory(owner._control)
                commands = authority.apply_recovery_enrollment(
                    plan.command, publication=watermark.publication, custody=custody,
                    operation_digest=plan.digest(), predecessor=plan.predecessor,
                )
                applied = watermark._replace(command_denials=commands)
                if plan.active_transition is not None:
                    plan.active_transition.after.require_current(service, watermark.publication)
                pinned = owner._pin_control(pins, include_active=plan.active_transition is not None)
            anchor = owner._retain_bundle(workspace, pinned, applied, read_denials, receipt_issuer=retained.receipt_issuer)
            successor = owner._sign(SealedRecoveryHead(
                anchor=anchor, outcome="applied", predecessor=plan.predecessor,
                pending_digest=pending.digest(), operation_digest=plan.digest(),
            ))
            with service._publication_fence(), registry.recovery_lease():
                if (
                    owner._settled_watermark(capability, read_only=not active_primary) != applied
                    or registry.recovery_snapshot() != read_denials
                ):
                    raise RecoveryAuthorityError("conflict: native enrollment advanced before its independent seal")
                authority.require_issued_enrollment(plan.command)
                enrollment.credentials.require_recovery_credential(
                    plan.credential, secret_digest=plan.secret_digest, retirement=plan.retirement,
                )
                if enrollment._read_record(enrollment_path) != plan.record:
                    raise RecoveryAuthorityError("integrity_error: pending native enrollment record changed")
                pinned.require_current(service, applied.publication)
                custody._seal_locked(successor, effects={
                    item.participant_id: item.effect_digest for item in plan.participants()
                })
                return _handoff(
                    plan, enrollment, enrollment_path=enrollment_path, staged=staged, destination=destination,
                    custody=custody, sealed=successor,
                )
    except (CredentialError, GrantRegistryError, HostCommandAuthorityError, HostEnrollmentError, SemanticWriterAdmissionError) as exc:
        raise RecoveryAuthorityError("denied: exact native enrollment authority is unavailable") from exc

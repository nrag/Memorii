"""Exercise native source capture on a sealed semantic replacement."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from pathlib import Path
from typing import Literal
from unittest.mock import patch
from urllib.parse import urlsplit

from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_sources import (
    NativeSourceCaptureRequest,
    NativeSourceRecall,
    NativeSourceRecallRequest,
)
from memorii.core.harness_state.sidecar import RuntimeSidecar, serve_loopback
from memorii.core.harness_state.write_authority import NativeSourceScope
from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.persistence.runtime_contracts import RuntimeCommandReceipt
from memorii.core.persistence.runtime_repository import RuntimeStateRepository
from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
from memorii.core.storage_administration.native_enrollment_recovery import enroll_replacement_native
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.operator_governance import ForgetTargetSelector, GovernanceOperator
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody
from memorii.core.storage_administration.replacement_restore import HistoricalReplayConfiguration
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.core.storage_administration.suppression_journal import read_suppression_records
from memorii.core.storage_administration.suppression_recovery import (
    apply_suppression_with_recovery,
    enforce_nonsemantic_suppression_with_recovery,
)
from memorii.stores.sqlite.private_storage import read_private_file

_CAPTURE = "/v1/runtime/source/capture"
_RECALL = "/v1/runtime/source/recall"


def _post(url: str, route: str, secret: str, payload: str) -> tuple[int, bytes]:
    endpoint = urlsplit(url)
    assert endpoint.hostname == "127.0.0.1" and endpoint.port is not None
    connection = HTTPConnection(endpoint.hostname, endpoint.port, timeout=20)
    try:
        connection.request("POST", route, body=payload.encode(), headers={
            "Authorization": f"Bearer {secret}", "Content-Type": "application/json",
        })
        response = connection.getresponse()
        return response.status, response.read(1 << 20)
    finally:
        connection.close()


def rehearse_recovered_native_capture(
    destination: Path, *, tmp_path: Path, custody: IndependentRecoveryCustody, public_key: bytes,
    recovery_key: bytes, historical_replay: HistoricalReplayConfiguration, owner_principal: str, task_id: str,
    before_revocation: Callable[[], None] | None = None,
) -> None:
    """Capture both enrolled sources, reopen, suppress one and revoke its reader."""

    def owner(administration: StorageAdministrationService) -> ReadGrantRecoveryOwner:
        return ReadGrantRecoveryOwner(
            administration, custody=custody, public_key=public_key, recovery_key=recovery_key,
        )

    @contextmanager
    def listener() -> Iterator[str]:
        with StorageAdministrationService(destination, use_registered_writers=True) as administration:
            live = LiveRecoveryAuthority.acquire(
                owner(administration), capability=mint_owner_capability(administration, owner_principal),
                historical_replay=historical_replay,
            )
            enrollment = ManagedHostEnrollment(administration)
            sidecar = RuntimeSidecar.for_managed_installation(
                administration, credentials=enrollment.credentials, spool=open_managed_spool(administration),
                enrollment=enrollment, live_recovery=live,
            )
            url, server = serve_loopback(sidecar)
            try:
                yield url
            finally:
                server.shutdown()
                server.server_close()

    def change_mode(
        administration: StorageAdministrationService, target_mode: Literal["active", "read_only"], operation_id: str,
    ) -> None:
        revision = StorageAdministrationOperator(administration).status().control_revision
        assert revision is not None
        change_mode_with_recovery(
            owner(administration), ModeChangeRequest(
                target_mode=target_mode, expected_control_revision=revision,
                reason="Rehearse active native capture on the sealed semantic generation",
            ),
            operation_id=operation_id, capability=mint_owner_capability(administration, owner_principal),
        )

    pi = NativeSourceScope(kind="pi", session_id="recovered-pi")
    claw = NativeSourceScope(kind="openclaw", session_id="recovered-openclaw")
    scopes = (pi, claw)
    with StorageAdministrationService(destination, use_registered_writers=True) as administration:
        task = RuntimeStateRepository(administration.partition()).get_task(task_id)
        assert task is not None
        capability = mint_owner_capability(administration, owner_principal)
        enrollments = []
        for scope in scopes:
            handoff = tmp_path / f"recovered-native-{scope.kind}-bearer"
            receipt = enroll_replacement_native(
                owner(administration), HostEnrollmentRequest(
                    operation_id=f"recovered-native-{scope.kind}", task_id=task_id, principal=task.principal,
                    source=scope, expires_at=datetime.now(UTC) + timedelta(hours=1),
                ),
                capability=capability, credential_file=handoff,
            )
            enrollments.append((scope, receipt, read_private_file(handoff, limit=256).decode("ascii")))
        change_mode(administration, "active", "enable-recovered-native-actors")

    sealed = custody.current_sealed()
    captured = []
    with (
        listener() as url,
        patch.object(
            SqliteMemoryPlaneStore, "read_write_snapshot",
            side_effect=AssertionError("native capture must use bounded lookups after startup"),
        ),
        patch.object(
            SemanticIngestionAtomicStore, "semantic_replay_state",
            side_effect=AssertionError("native capture must not replay the semantic graph"),
        ),
    ):
        for scope, _, secret in enrollments:
            capture = NativeSourceCaptureRequest(
                task_id=task_id, source=scope, delivery_id=f"native-semantic-{scope.kind}-turn",
                text=f"synthetic {scope.kind} replacement observation",
            )
            status, body = _post(url, _CAPTURE, secret, capture.model_dump_json())
            assert status == 200, body
            receipt = RuntimeCommandReceipt.model_validate_json(body)
            assert receipt.status == "committed" and receipt.source_admission is not None
            status, retry = _post(url, _CAPTURE, secret, capture.model_dump_json())
            assert status == 200 and RuntimeCommandReceipt.model_validate_json(retry) == receipt
            captured.append((capture, receipt.source_admission.source_id))
    assert custody.current_sealed() == sealed

    with StorageAdministrationService(destination, use_registered_writers=True) as administration:
        proof = owner(administration).verify_ordinary_publications(
            capability=mint_owner_capability(administration, owner_principal),
        )
        assert proof.publication_digest == administration.acquire_verified_snapshot().tuple_digest

    def recall(url: str, scope: NativeSourceScope, secret: str) -> tuple[int, bytes]:
        return _post(url, _RECALL, secret, NativeSourceRecallRequest(task_id=task_id, source=scope).model_dump_json())

    with listener() as url:
        for (scope, _, secret), (capture, source_id) in zip(enrollments, captured, strict=True):
            status, body = recall(url, scope, secret)
            assert status == 200, body
            message, = NativeSourceRecall.model_validate_json(body).messages
            assert (message.source_id, message.text) == (source_id, capture.text)
            other_scope = claw if scope == pi else pi
            assert recall(url, other_scope, secret)[0] == 403

    if before_revocation is not None:
        before_revocation()

    (pi_capture, pi_source_id), (claw_capture, _) = captured
    (_, pi_grant, pi_secret), (_, _, claw_secret) = enrollments
    with StorageAdministrationService(destination, use_registered_writers=True) as administration:
        recovery = owner(administration)
        capability = mint_owner_capability(administration, owner_principal)
        change_mode(administration, "read_only", "maintenance-recovered-native-suppression")
        plan = GovernanceOperator(StorageAdministrationOperator(administration)).plan_forget(
            capability=capability, scope_note="Suppress an exact enrolled native source",
            selectors=(ForgetTargetSelector(selector_kind="record", selector_id=pi_source_id),),
        )
        before = {record.suppression_id for record in read_suppression_records(destination / "control")}
        apply_suppression_with_recovery(recovery, plan, operation_id="suppress-native-pi", capability=capability)
        suppression, = {
            record.suppression_id for record in read_suppression_records(destination / "control")
        } - before
        enforce_nonsemantic_suppression_with_recovery(
            recovery, suppression, operation_id="enforce-native-pi-suppression", capability=capability,
        )
        change_mode(administration, "active", "resume-recovered-native-after-suppression")
    with listener() as url:
        status, body = recall(url, pi, pi_secret)
        assert status == 200 and NativeSourceRecall.model_validate_json(body).messages == ()
        assert pi_capture.text.encode() not in body
        status, body = recall(url, claw, claw_secret)
        assert status == 200 and claw_capture.text.encode() in body

    with StorageAdministrationService(destination, use_registered_writers=True) as administration:
        owner(administration).revoke(
            pi_grant.read_grant_id, operation_id="revoke-active-native-pi",
            capability=mint_owner_capability(administration, owner_principal), allow_active=True,
        )
    with listener() as url:
        assert recall(url, pi, pi_secret)[0] == 403
        assert recall(url, claw, claw_secret)[0] == 200

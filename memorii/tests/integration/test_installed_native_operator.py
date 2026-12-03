"""Installed operator wiring and failure cuts through managed native owners."""

from __future__ import annotations

import json
import selectors
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, tzinfo
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import pytest
from memorii.core.harness_state import native_sources
from memorii.core.harness_state.grant_registry import GrantEpochRegistry, GrantRegistryError
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_sources import (
    NativeSourceCaptureRequest,
    NativeSourceRecall,
    NativeSourceRecallRequest,
)
from memorii.core.harness_state.sidecar import RuntimeSidecar
from memorii.core.harness_state.write_authority import ManagedHostCommandAuthority, NativeSourceScope
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import SEMANTIC_CHECKPOINT_SECRET_PURPOSE
from memorii.core.persistence.runtime_api import ManagedRuntimeCommandService, operation_origin_namespace
from memorii.core.persistence.runtime_contracts import OperationOrigin, RuntimeCommandReceipt, RuntimeCommandRequest
from memorii.core.persistence.runtime_repository import RuntimeStateRepository
from memorii.core.provider.runtime_source_release import RuntimeSourceReleaseGrant
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool, register_managed_spool
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.operator_backup import BackupRestoreOperator
from memorii.core.storage_administration.operator_governance import ForgetTargetSelector, GovernanceOperator
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService
from memorii.core.storage_administration.suppression_journal import read_suppression_records
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.stores.sqlite import control
from memorii.stores.sqlite.private_storage import finish_private_handoff, read_private_file, write_private_file
from memorii.tools.runtime_operator import main


def _managed_sidecar(administration: StorageAdministrationService) -> RuntimeSidecar:
    enrollment = ManagedHostEnrollment(administration)
    return RuntimeSidecar.for_managed_installation(
        administration, credentials=enrollment.credentials, enrollment=enrollment,
        spool=open_managed_spool(administration),
    )


def _state(sidecar: RuntimeSidecar, credential: str, task_id: str) -> int:
    status, _ = sidecar.handle_state_request(
        bearer_token=credential, origin=None, body=json.dumps({"task_id": task_id}).encode(),
    )
    return status


def _source(
    sidecar: RuntimeSidecar, credential: str, task_id: str, source: NativeSourceScope,
    *, capture: bool = False,
) -> tuple[int, bytes]:
    payload: dict[str, object] = {"task_id": task_id, "source": source.model_dump(mode="json")}
    if capture:
        payload.update(delivery_id="turn:one", text="test native captured text")
    return sidecar.handle_native_source_request(
        bearer_token=credential, origin=None, host=None, body=json.dumps(payload).encode(), capture=capture,
    )


@contextmanager
def _running_recovery_sidecar(arguments: list[str]) -> Iterator[tuple[str, subprocess.Popen[bytes]]]:
    with subprocess.Popen(
        [sys.executable, "-m", "memorii.tools.runtime_operator", *arguments],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ) as process:
        try:
            assert process.stdout is not None
            with selectors.DefaultSelector() as readiness:
                readiness.register(process.stdout, selectors.EVENT_READ)
                assert readiness.select(timeout=30), "registered sidecar startup timed out"
                line = process.stdout.readline()
            if not line:
                _, diagnostic = process.communicate(timeout=5)
                pytest.fail(f"registered sidecar refused startup: {diagnostic.decode()}")
            ready = json.loads(line)
            assert ready["status"] == "ready"
            yield str(ready["url"]), process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate(timeout=5)


def _recovery_socket_post(
    url: str, route: str, bearer_file: Path, payload: str, *, proof: bytes | None = None,
) -> tuple[int, bytes]:
    endpoint = urlsplit(url)
    assert endpoint.hostname == "127.0.0.1" and endpoint.port is not None
    connection = HTTPConnection(endpoint.hostname, endpoint.port, timeout=15)
    try:
        headers = {
            "Authorization": f"Bearer {bearer_file.read_text()}", "Content-Type": "application/json",
        }
        if proof is not None:
            headers["Memorii-Operation-Origin"] = proof.decode("ascii")
        connection.request("POST", route, body=payload.encode(), headers=headers)
        response = connection.getresponse()
        return response.status, response.read(1 << 20)
    finally:
        connection.close()


def test_running_operator_prevents_cutover_of_legacy_managed_spool(tmp_path: Path) -> None:
    installation = tmp_path / "installation"
    capability_file = tmp_path / "owner-capability"
    with StorageAdministrationService(installation) as administration:
        administration.initialize()
        capability = mint_owner_capability(administration, "owner")
        write_private_file(capability_file, capability.capability_digest.encode("ascii"), exclusive=True)
        operator = StorageAdministrationOperator(administration)
        revision = operator.status().control_revision
        assert revision is not None
        operator.change_mode(
            ModeChangeRequest(
                target_mode="read_only", expected_control_revision=revision,
                reason="stage a managed spool",
            ),
            capability=capability,
        )
    owner = [
        sys.executable, "-m", "memorii.tools.runtime_operator", "--installation-root", str(installation),
        "--owner-principal", "owner", "--capability-file", str(capability_file),
    ]
    register = [*owner, "runtime-spool", "register"]
    with subprocess.Popen([*owner, "serve", "--port", "0"], stdout=subprocess.PIPE, text=True) as serving:
        try:
            assert serving.stdout is not None
            with selectors.DefaultSelector() as readiness:
                readiness.register(serving.stdout, selectors.EVENT_READ)
                assert readiness.select(timeout=15), "foreground operator did not report ready"
            assert json.loads(serving.stdout.readline())["status"] == "ready"
            refused = subprocess.run(register, capture_output=True, text=True, timeout=15, check=False)
            assert refused.returncode == 3
            assert "conflict" in refused.stderr
        finally:
            serving.terminate()
            serving.wait(timeout=15)
    subprocess.run(register, capture_output=True, text=True, timeout=15, check=True)


def test_operator_enrolls_distinct_credentials_for_the_same_principal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    installation = tmp_path / "installation"
    capability_file = tmp_path / "owner-capability"
    owner = ["--installation-root", str(installation), "--owner-principal", "owner:test"]
    assert main([*owner, "init", "--capability-output", str(capability_file)]) == 0
    assert capability_file.stat().st_mode & 0o777 == 0o600
    assert capability_file.read_text() not in capsys.readouterr().out
    owner.extend(("--capability-file", str(capability_file)))
    expires_at = (datetime.now(UTC) + timedelta(hours=1)).isoformat()

    def enroll(
        operation: str, source: NativeSourceScope, destination: Path, *task_arguments: str,
    ) -> tuple[dict[str, str], list[str]]:
        args = [
            *owner, "runtime-grant", "enroll-native", "--operation-id", operation,
            "--principal", "operator-shared-principal", "--native-source", source.model_dump_json(),
            "--expires-at", expires_at, "--credential-output", str(destination), *task_arguments,
        ]
        assert main(args) == 0
        output = capsys.readouterr().out
        assert destination.read_text() not in output
        assert destination.stat().st_mode & 0o777 == 0o600
        return json.loads(output), args

    pi_source = NativeSourceScope(kind="pi", session_id="pi-session")
    openclaw_source = NativeSourceScope(kind="openclaw", session_id="gateway-session")
    pi_file = tmp_path / "pi-credential"
    openclaw_file = tmp_path / "openclaw-credential"
    pi, pi_args = enroll("provision-pi", pi_source, pi_file, "--goal", "Pi task")
    openclaw, _ = enroll("provision-openclaw", openclaw_source, openclaw_file, "--goal", "OpenClaw task")
    pi_secret, openclaw_secret = pi_file.read_text(), openclaw_file.read_text()
    assert main(pi_args) == 0
    assert json.loads(capsys.readouterr().out) == pi
    assert pi_file.read_text() == pi_secret
    assert main([*pi_args[:-1], "Different goal"]) == 3
    assert not capsys.readouterr().out

    with StorageAdministrationService(installation) as administration:
        sidecar = _managed_sidecar(administration)
        assert _state(sidecar, pi_secret, pi["task_id"]) == 200
        assert _state(sidecar, openclaw_secret, openclaw["task_id"]) == 200
        assert _state(sidecar, pi_secret, openclaw["task_id"]) == 403
        assert _state(sidecar, openclaw_secret, pi["task_id"]) == 403
        prepare = json.dumps({
            "kind": "resume_task", "operation_id": "crossed-resume",
            "task_id": openclaw["task_id"], "expected_revision": 1,
        }).encode()
        assert sidecar.handle_prepare_request(bearer_token=pi_secret, origin=None, body=prepare)[0] == 403
        status, proof = sidecar.handle_prepare_request(bearer_token=openclaw_secret, origin=None, body=prepare)
        assert status == 200
        intake = json.dumps({"command": json.loads(prepare)}).encode()
        assert sidecar.handle_intake_request(
            bearer_token=pi_secret, origin=None, body=intake, operation_origin=proof.decode(),
        )[0] == 403
        assert sidecar.handle_consolidation_read_request(
            bearer_token=pi_secret, origin=None,
            body=json.dumps({"task_id": openclaw["task_id"], "origin_operation_id": "close"}).encode(),
        )[0] == 403
        assert _source(sidecar, pi_secret, openclaw["task_id"], openclaw_source)[0] == 403
        assert _source(sidecar, pi_secret, pi["task_id"], openclaw_source)[0] == 403
        assert _source(sidecar, pi_secret, pi["task_id"], pi_source, capture=True)[0] == 200

    with StorageAdministrationService(installation) as administration:
        sidecar = _managed_sidecar(administration)
        status, payload = _source(sidecar, pi_secret, pi["task_id"], pi_source)
        assert status == 200
        assert json.loads(payload)["messages"][0]["text"] == "test native captured text"

    replacement = tmp_path / "rotated-pi"
    rotated, _ = enroll(
        "rotate-pi", pi_source, replacement, "--task-id", pi["task_id"],
        "--replaces-grant-id", pi["command_grant_id"],
    )
    assert rotated["task_id"] == pi["task_id"]
    assert rotated["credential_id"] != pi["credential_id"]
    with StorageAdministrationService(installation) as administration:
        sidecar = _managed_sidecar(administration)
        assert _state(sidecar, pi_secret, pi["task_id"]) == 401
        assert _state(sidecar, replacement.read_text(), pi["task_id"]) == 200
        assert main([*owner, "runtime-grant", "revoke", "--grant-id", rotated["command_grant_id"]]) == 0
        assert _state(sidecar, replacement.read_text(), pi["task_id"]) == 403
        assert _state(sidecar, openclaw_secret, openclaw["task_id"]) == 200


def test_enrollment_crash_cuts_preserve_one_task_and_withhold_unhanded_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    installation = tmp_path / "installation"
    request = HostEnrollmentRequest(
        operation_id="provision-retry", principal="native", source=NativeSourceScope(kind="pi", session_id="native"),
        goal="One task despite retries", expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    credential_file = tmp_path / "credential"
    issued: list[str] = []
    with StorageAdministrationService(installation) as administration:
        administration.initialize()
        capability = mint_owner_capability(administration, "owner")
        enrollment = ManagedHostEnrollment(administration)
        dispatch = ManagedRuntimeCommandService.dispatch

        def fail_after_task(
            service: ManagedRuntimeCommandService, command: RuntimeCommandRequest, *, operation_origin: OperationOrigin,
        ) -> None:
            dispatch(service, command, operation_origin=operation_origin)
            raise OSError("simulated process exit after signed task")

        with monkeypatch.context() as interruption:
            interruption.setattr(ManagedRuntimeCommandService, "dispatch", fail_after_task)
            with pytest.raises(OSError, match="simulated process exit"):
                enrollment.enroll(request, capability=capability, credential_file=credential_file)
        assert not credential_file.exists()
        issue = enrollment.credentials.issue

        def fail_after_issue(principal: str, *, credential_id: str | None = None) -> None:
            _, secret = issue(principal, credential_id=credential_id)
            issued.append(secret)
            raise OSError("simulated process exit after issuing the digest")

        with monkeypatch.context() as interruption:
            interruption.setattr(enrollment.credentials, "issue", fail_after_issue)
            with pytest.raises(OSError, match="simulated process exit"):
                enrollment.enroll(request, capability=capability, credential_file=credential_file)
        assert not credential_file.exists()
        repository = RuntimeStateRepository(administration.partition())
        task_id, = tuple(task.task_id for task in repository.list_tasks())
        assert _state(_managed_sidecar(administration), issued[0], task_id) == 403

    def fail_before_activation(*args: object, **kwargs: object) -> None:
        raise OSError("simulated process exit after private handoff")

    with StorageAdministrationService(installation) as administration:
        enrollment = ManagedHostEnrollment(administration)
        with monkeypatch.context() as interruption:
            interruption.setattr(native_sources, "enroll_native_source", fail_before_activation)
            with pytest.raises(OSError, match="simulated process exit"):
                enrollment.enroll(request, capability=capability, credential_file=credential_file)
        handed_off = credential_file.read_text()
        sidecar = _managed_sidecar(administration)
        assert _state(sidecar, issued[0], task_id) == 401
        assert _state(sidecar, handed_off, task_id) == 403
        assert _source(sidecar, handed_off, task_id, request.source, capture=True)[0] == 403

    with StorageAdministrationService(installation) as administration:
        result = ManagedHostEnrollment(administration).enroll(
            request, capability=capability, credential_file=credential_file,
        )
        assert result.task_id == task_id
        assert credential_file.read_text() == handed_off
        assert _state(_managed_sidecar(administration), handed_off, task_id) == 200
        assert len(RuntimeStateRepository(administration.partition()).list_tasks()) == 1


def test_backup_pins_signed_pending_managed_intake_and_verifies_restore_stage(tmp_path: Path) -> None:
    credential_file = tmp_path / "credential"
    archive = tmp_path / "archive"
    staging = tmp_path / "stage"
    key = b"k" * 32
    with StorageAdministrationService(tmp_path / "installation") as administration:
        administration.initialize()
        capability = mint_owner_capability(administration, "owner")
        operator = StorageAdministrationOperator(administration)

        def set_mode(mode: str) -> None:
            operator.change_mode(ModeChangeRequest.model_validate({
                "target_mode": mode, "expected_control_revision": operator.status().control_revision,
                "reason": "backup pending native intake",
            }), capability=capability)

        set_mode("read_only")
        binding = register_managed_spool(administration, capability=capability, store_id="1" * 32)
        set_mode("active")
        enrollment = ManagedHostEnrollment(administration).enroll(
            HostEnrollmentRequest(
                operation_id="enroll", principal="principal", goal="Task created by owner",
                source=NativeSourceScope(kind="pi", session_id="scope"),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            ),
            capability=capability, credential_file=credential_file,
        )
        secret = credential_file.read_text()
        sidecar = _managed_sidecar(administration)
        command = {
            "kind": "resume_task", "operation_id": "pending-resume",
            "task_id": enrollment.task_id, "expected_revision": 1,
        }
        status, proof = sidecar.handle_prepare_request(
            bearer_token=secret, origin=None, body=json.dumps(command).encode(),
        )
        assert status == 200
        intake = sidecar.handle_intake_request(
            bearer_token=secret, origin=None, body=json.dumps({"command": command}).encode(),
            operation_origin=proof.decode(),
        )
        assert intake[0] == 200
        spool = open_managed_spool(administration)
        assert len(spool.pending()) == 1

        set_mode("read_only")
        backups = BackupRestoreOperator(operator)
        manifest = backups.create_backup(
            capability=capability, archive_root=archive, reason="pending intake cut", recovery_key=key,
        )
        assert manifest.manifest_version == 3
        assert manifest.managed_spool is not None
        assert manifest.managed_spool.store_id == binding.store_id
        assert manifest.managed_spool.high_water_mark == 1
        plan = backups.plan_restore(capability=capability, archive_root=archive, data_loss_acknowledged=False)
        backups.apply_restore(capability=capability, plan=plan, staging_root=staging, recovery_key=key)
        attestation = backups.verify_staged_restore(capability=capability, plan=plan, staging_root=staging)
        assert attestation.spool_snapshot_digest is not None
        assert (staging / "managed-spool.sqlite3").is_file()
        assert len(open_managed_spool(administration).pending()) == 1


def test_exclusive_credential_publication_recovers_after_process_exit(tmp_path: Path) -> None:
    target = tmp_path / "handoff"
    program = """
import os
import sys
from pathlib import Path
from memorii.stores.sqlite.private_storage import write_private_file

link = os.link
def stop_after_link(source, destination):
    link(source, destination)
    os._exit(23)
os.link = stop_after_link
write_private_file(Path(sys.argv[1]), b'private bytes', exclusive=True)
"""
    child = subprocess.run([sys.executable, "-c", program, str(target)], check=False, timeout=20)
    assert child.returncode == 23
    assert target.stat().st_nlink == 2
    with pytest.raises(OSError):
        read_private_file(target, limit=64)
    finish_private_handoff(target)
    assert target.stat().st_nlink == 1
    assert read_private_file(target, limit=64) == b"private bytes"


@pytest.mark.parametrize("source_kind", ["pi", "openclaw"])
def test_registered_primary_serves_restarts_and_backs_up(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
    source_kind: Literal["pi", "openclaw"],
) -> None:
    from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody

    root, custody, signing = (tmp_path / name for name in ("installation", "custody", "signing"))
    for directory in (custody, signing):
        directory.mkdir(mode=0o700)
    cap, trust, key, bearer = (tmp_path / name for name in ("capability", "trust", "key", "bearer"))
    write_private_file(key, b"c" * 32)
    scope = NativeSourceScope(kind=source_kind, session_id="primary-session")
    args = ["--installation-root", str(root), "--owner-principal", "operator"]

    def invoke(*command: str) -> dict[str, object]:
        assert main([*args, *command]) == 0
        result = capsys.readouterr()
        assert not result.err
        return json.loads(result.out)

    invoke("init", "--capability-output", str(cap))
    args.extend(("--capability-file", str(cap)))
    enrollment = invoke(
        "runtime-grant", "enroll-native", "--operation-id", "enroll-primary",
        "--principal", "native", "--native-source", scope.model_dump_json(),
        "--expires-at", (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "--goal", "Remember a primary session", "--credential-output", str(bearer),
    )
    initial = invoke("status")
    assert initial["ordinary_publication_budget"] is None
    invoke(
        "mode", "--target", "read_only", "--expected-revision", str(initial["control_revision"]),
        "--reason", "register custody",
    )
    invoke(
        "recovery", "register", "--custody-root", str(custody), "--custody-id", "primary",
        "--trust-output", str(trust), "--retained-signing-keys", str(signing),
        "--control-recovery-key-file", str(key),
    )
    media = ["--custody-root", str(custody), "--trust-file", str(trust), "--control-recovery-key-file", str(key)]
    revision = invoke("status")["control_revision"]
    invoke(
        "recovery", "change-mode", *media, "--operation-id", "activate-primary", "--target-mode", "active",
        "--expected-control-revision", str(revision), "--reason", "activate registered primary",
    )
    full_budget = {"journal_entries_used": 0, "journal_entry_limit": 4096, "publication_attempts_remaining": 2048}
    assert invoke("status")["ordinary_publication_budget"] == full_budget
    assert main([*args, "serve", "--port", "0"]) == 3
    capsys.readouterr()
    serve = [*args, "serve", *media, "--port", "0"]
    task_id = str(enrollment["task_id"])
    capture = NativeSourceCaptureRequest(
        task_id=task_id, source=scope, delivery_id="primary-turn", text="durable primary message",
    )
    recall = NativeSourceRecallRequest(task_id=task_id, source=scope)
    with _running_recovery_sidecar(serve) as (endpoint, _):
        code, body = _recovery_socket_post(endpoint, "/v1/runtime/source/capture", bearer, capture.model_dump_json())
        assert code == 200, body
    fresh_source = NativeSourceScope(kind=source_kind, session_id="primary-fresh")
    fresh_bearer = tmp_path / "fresh-bearer"
    fresh_enrollment = [
        "recovery", "enroll-native-primary", *media, "--operation-id", "enroll-fresh-primary",
        "--task-id", task_id, "--principal", "native", "--native-source", fresh_source.model_dump_json(),
        "--expires-at", (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "--credential-output", str(fresh_bearer),
    ]

    def stop_before_enrollment_seal(*_args: object, **_kwargs: object) -> None:
        raise OSError("interrupted before primary native enrollment seal")

    with _running_recovery_sidecar(serve) as (_, process):
        with monkeypatch.context() as patch:
            patch.setattr(IndependentRecoveryCustody, "_seal_locked", stop_before_enrollment_seal)
            assert main([*args, *fresh_enrollment]) == 3
        capsys.readouterr()
        assert not fresh_bearer.exists()
        process.wait(timeout=15)
    fresh_receipt = invoke(*fresh_enrollment)
    assert fresh_receipt["task_id"] == task_id
    assert fresh_receipt["command_grant_id"] != enrollment["command_grant_id"]
    assert invoke(*fresh_enrollment) == fresh_receipt
    with _running_recovery_sidecar(serve) as (endpoint, _):
        code, body = _recovery_socket_post(endpoint, "/v1/runtime/source/recall", bearer, recall.model_dump_json())
        assert code == 200, body
        assert b"durable primary message" in body
        code, body = _recovery_socket_post(endpoint, "/v1/runtime/source/recall", fresh_bearer, recall.model_dump_json())
        assert code == 403, body
        fresh_recall = NativeSourceRecallRequest(task_id=task_id, source=fresh_source)
        code, body = _recovery_socket_post(endpoint, "/v1/runtime/source/recall", fresh_bearer, fresh_recall.model_dump_json())
        assert code == 200 and json.loads(body)["messages"] == [], body
        wrong = recall.model_copy(update={"source": NativeSourceScope(kind=source_kind, session_id="other")})
        code, body = _recovery_socket_post(endpoint, "/v1/runtime/source/recall", bearer, wrong.model_dump_json())
        assert code == 403, body
        assert b"durable primary message" not in body

    revision = invoke("status")["control_revision"]
    invoke(
        "recovery", "change-mode", *media, "--operation-id", "pause-for-backup", "--target-mode", "read_only",
        "--expected-control-revision", str(revision), "--reason", "back up registered primary",
    )
    archive = tmp_path / "registered-archive"
    data_key = tmp_path / "data-key"
    write_private_file(data_key, b"d" * 32)
    backup = [
        "backup", "create", "--archive-root", str(archive), "--recovery-key-file", str(data_key),
        "--reason", "capture registered primary writes",
    ]
    assert main([*args, *backup]) == 3
    capsys.readouterr()
    assert not archive.exists()

    def stop_after_prepare(*_args: object, **_kwargs: object) -> None:
        raise OSError("interrupted before backup seal")

    with monkeypatch.context() as patch:
        patch.setattr(IndependentRecoveryCustody, "_seal_locked", stop_after_prepare)
        assert main([*args, *backup, *media]) == 3
    capsys.readouterr()
    assert not archive.exists()
    pending = json.loads((custody / "head.json").read_bytes())["payload"]
    assert pending["state"] == "pending" and pending["operation"] == "backup"
    different_archive = backup.copy()
    different_archive[3] = str(tmp_path / "other-archive")
    assert main([*args, *different_archive, *media]) == 3
    capsys.readouterr()
    assert not (tmp_path / "other-archive").exists()
    manifest = invoke(*backup, *media)
    sealed = json.loads((custody / "head.json").read_bytes())["payload"]
    assert sealed["state"] == "sealed" and sealed["operation_digest"] == pending["operation_digest"]
    assert sealed["anchor"]["publication_digest"] == manifest["publication_digest"]
    assert invoke("backup", "verify", "--archive-root", str(archive)) == manifest
    revision = invoke("status")["control_revision"]
    invoke(
        "recovery", "change-mode", *media, "--operation-id", "resume-after-backup", "--target-mode", "active",
        "--expected-control-revision", str(revision), "--reason", "test revocation after a fresh backup",
    )
    assert invoke("status")["ordinary_publication_budget"] == full_budget
    fresh_capture = NativeSourceCaptureRequest(
        task_id=task_id, source=fresh_source, delivery_id="fresh-turn", text="unaffected scope message",
    )
    with _running_recovery_sidecar(serve) as (endpoint, process):
        code, body = _recovery_socket_post(
            endpoint, "/v1/runtime/source/capture", fresh_bearer, fresh_capture.model_dump_json(),
        )
        assert code == 200, body
        used_budget = {"journal_entries_used": 4, "journal_entry_limit": 4096, "publication_attempts_remaining": 2046}
        assert invoke("status")["ordinary_publication_budget"] == used_budget
        invoke(
            "recovery", "revoke-read-grant", *media, "--grant-id", str(enrollment["read_grant_id"]),
            "--operation-id", "retire-primary-read",
        )
        process.wait(timeout=15)
    assert invoke("status")["ordinary_publication_budget"] == used_budget
    with _running_recovery_sidecar(serve) as (endpoint, _):
        code, body = _recovery_socket_post(endpoint, "/v1/runtime/source/recall", bearer, recall.model_dump_json())
        assert code == 403, body
        assert b"durable primary message" not in body

    with monkeypatch.context() as patch:
        patch.setattr(control, "_MAX_ORDINARY_SUFFIX_ENTRIES", 4)
        exhausted = invoke("status")
        assert exhausted["readiness"] == "ready"
        assert exhausted["ordinary_publication_budget"] == {
            "journal_entries_used": 4,
            "journal_entry_limit": 4,
            "publication_attempts_remaining": 0,
        }
        with StorageAdministrationService(root) as administration:
            position = administration._control.next_journal_position()
            record = CanonicalMemoryRecord(
                memory_id="memory:outside-publication-budget", domain=MemoryDomain.TRANSCRIPT,
                status=CommitStatus.COMMITTED, text="blocked ordinary write",
            )
            with pytest.raises(StorageAdministrationError, match="ordinary publication requires a new maintenance seal"):
                administration.publish_memory_plane_batch((record,))
            assert administration._control.next_journal_position() == position
            assert administration.memory_plane_store().get_record(record.memory_id) is None
        invoke(
            "recovery", "change-mode", *media, "--operation-id", "pause-for-renewal", "--target-mode", "read_only",
            "--expected-control-revision", str(exhausted["control_revision"]),
            "--reason", "renew ordinary publication budget",
        )
        maintenance = invoke("status")
        assert maintenance["ordinary_publication_budget"] is None
        invoke(
            "recovery", "change-mode", *media, "--operation-id", "activate-renewed", "--target-mode", "active",
            "--expected-control-revision", str(maintenance["control_revision"]), "--reason", "activate renewed budget",
        )
        assert invoke("status")["ordinary_publication_budget"] == {
            "journal_entries_used": 0,
            "journal_entry_limit": 4,
            "publication_attempts_remaining": 2,
        }
    assert invoke("status")["ordinary_publication_budget"] == full_budget
    with _running_recovery_sidecar(serve) as (endpoint, _):
        code, body = _recovery_socket_post(endpoint, "/v1/runtime/source/recall", bearer, recall.model_dump_json())
        assert code == 403, body
        assert b"durable primary message" not in body
        code, body = _recovery_socket_post(endpoint, "/v1/runtime/source/recall", fresh_bearer, fresh_recall.model_dump_json())
        assert code == 200 and b"unaffected scope message" in body, body
        next_turn = fresh_capture.model_copy(update={"delivery_id": "fresh-next"})
        code, body = _recovery_socket_post(
            endpoint, "/v1/runtime/source/capture", fresh_bearer, next_turn.model_dump_json(),
        )
        assert code == 200, body
        assert invoke("status")["ordinary_publication_budget"] == used_budget
        code, body = _recovery_socket_post(endpoint, "/v1/runtime/state", fresh_bearer, json.dumps({
            "task_id": task_id, "view": "summary", "include_task_version": True,
        }))
        assert code == 200, body
        resume = RuntimeCommandRequest(
            kind="resume_task", task_id=task_id, operation_id="drain-registered-primary",
            expected_revision=json.loads(body)["task_version"],
        )
        code, signed_resume = _recovery_socket_post(
            endpoint, "/v1/operations/prepare", fresh_bearer, resume.model_dump_json(),
        )
        assert code == 200, signed_resume
        origin = OperationOrigin.model_validate_json(signed_resume)
        code, body = _recovery_socket_post(endpoint, "/v1/runtime/intake", fresh_bearer, json.dumps({
            "command": resume.model_dump(mode="json"),
        }), proof=signed_resume)
        assert code == 200 and json.loads(body)["state"] == "pending", body
    drained = subprocess.run(
        [str(Path(sys.executable).with_name("memorii-consume")), *args, *media, "--managed", "--drain"],
        capture_output=True, timeout=30, check=True,
    )
    assert json.loads(drained.stdout) == {"committed": 1, "refused": 0}
    with StorageAdministrationService(root, use_registered_writers=True) as administration:
        entry = open_managed_spool(administration).find(origin.coordinate)
        assert entry is not None and entry.state == "committed"
        receipt = RuntimeStateRepository(administration.partition()).get_command_receipt(
            operation_origin_namespace(origin.coordinate), resume.operation_id,
        )
        assert receipt is not None and receipt.status == "committed"
        assert receipt.operation_origin == origin.coordinate and receipt.origin_proof_digest == origin.proof_digest()


@pytest.mark.parametrize("expires_while_pending,source_kind", [(False, "pi"), (False, "openclaw"), (True, "pi")])
def test_stopped_replacement_enrolls_only_after_sealing_exact_fresh_authority(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch, expires_while_pending: bool, source_kind: Literal["pi", "openclaw"],
) -> None:
    source = tmp_path / "original"
    receiver = tmp_path / "replacement"
    custody = tmp_path / "custody"
    signing = tmp_path / "signing"
    archive = tmp_path / "archive"
    trust = tmp_path / "trust.json"
    control_key = tmp_path / "control-key"
    data_key = tmp_path / "data-key"
    original_cap = tmp_path / "original-cap"
    replacement_cap = tmp_path / "receiver-cap"
    old_bearer = tmp_path / "old-bearer"
    handoff_root = tmp_path / "owner-handoff"
    handoff_root.mkdir(mode=0o700)
    fresh_bearer = handoff_root / "fresh-bearer"
    isolation = tmp_path / "prior-isolation.json"
    plan_file = tmp_path / "replacement-plan.json"
    custody.mkdir(mode=0o700)
    signing.mkdir(mode=0o700)
    write_private_file(control_key, b"c" * 32)
    write_private_file(data_key, b"d" * 32)
    expires = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    scope = NativeSourceScope(kind=source_kind, session_id="recovered-session")
    source_args = ["--installation-root", str(source), "--owner-principal", "operator"]
    receiver_args = ["--installation-root", str(receiver), "--owner-principal", "operator"]
    provision = [
        "--principal", "native", "--native-source", scope.model_dump_json(), "--expires-at", expires,
    ]

    def invoke(*args: str) -> dict[str, object]:
        capsys.readouterr()
        assert main(list(args)) == 0
        output = capsys.readouterr()
        assert not output.err
        assert "mri_" not in output.out
        return json.loads(output.out)

    invoke(*source_args, "init", "--capability-output", str(original_cap))
    source_args.extend(("--capability-file", str(original_cap)))
    original = invoke(
        *source_args, "runtime-grant", "enroll-native", "--operation-id", "original", *provision,
        "--goal", "Retain a previously enrolled native task", "--credential-output", str(old_bearer),
    )
    task_id = str(original["task_id"])
    status = invoke(*source_args, "status")
    invoke(
        *source_args, "mode", "--target", "read_only", "--expected-revision", str(status["control_revision"]),
        "--reason", "rehabilitate the clean replacement",
    )
    invoke(
        *source_args, "backup", "create", "--archive-root", str(archive),
        "--recovery-key-file", str(data_key), "--reason", "retain exact data",
    )
    invoke(
        *source_args, "recovery", "register", "--custody-root", str(custody), "--custody-id", "independent",
        "--trust-output", str(trust), "--retained-signing-keys", str(signing),
        "--control-recovery-key-file", str(control_key),
    )
    coordinates = json.loads(trust.read_bytes())
    write_private_file(isolation, json.dumps({
        "installation_id": coordinates["installation_id"], "repository_id": coordinates["repository_id"],
        "method": "decommissioned", "evidence_digest": "a" * 64,
    }).encode())
    authority = ["--custody-root", str(custody), "--trust-file", str(trust), "--control-recovery-key-file", str(control_key)]
    invoke(
        *source_args, "recovery", "revoke-read-grant", *authority,
        "--grant-id", str(original["read_grant_id"]), "--operation-id", "retire-old-read",
    )
    invoke(
        *source_args, "recovery", "revoke-command-grant", *authority,
        "--grant-id", str(original["command_grant_id"]), "--operation-id", "retire-old-command",
    )
    source.rename(tmp_path / "offline-original")
    media = ["--archive-root", str(archive), "--isolation-evidence-file", str(isolation)]
    preview = invoke(*receiver_args, "backup", "replacement-plan", *authority, *media, "--data-loss-acknowledged")
    write_private_file(plan_file, json.dumps(preview["plan"]).encode())
    invoke(
        *receiver_args, "backup", "replacement-stage", *authority, *media, "--plan-file", str(plan_file),
        "--plan-digest", str(preview["plan_digest"]), "--retained-signing-keys", str(signing),
        "--data-recovery-key-file", str(data_key),
    )
    invoke(*receiver_args, "backup", "replacement-seal", *authority)
    invoke(*receiver_args, "backup", "replacement-activate", *authority, "--capability-output", str(replacement_cap))
    receiver_args.extend(("--capability-file", str(replacement_cap)))
    arguments = [
        *receiver_args, "recovery", "enroll-native", *authority, "--operation-id", "replacement-native",
        *provision, "--task-id", task_id, "--credential-output", str(fresh_bearer),
    ]
    cut_after_effect = """
import os
import signal
import sys
from memorii.core.harness_state.write_authority import ManagedHostCommandAuthority
from memorii.tools.runtime_operator import main
apply = ManagedHostCommandAuthority.apply_recovery_enrollment
def cut(self, *args, **kwargs):
    apply(self, *args, **kwargs)
    os.kill(os.getpid(), signal.SIGKILL)
ManagedHostCommandAuthority.apply_recovery_enrollment = cut
raise SystemExit(main(sys.argv[1:]))
"""
    cut_after_seal = """
import os
import signal
import sys
from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody
from memorii.tools.runtime_operator import main
seal = IndependentRecoveryCustody._seal_locked
def cut(self, *args, **kwargs):
    seal(self, *args, **kwargs)
    os.kill(os.getpid(), signal.SIGKILL)
IndependentRecoveryCustody._seal_locked = cut
raise SystemExit(main(sys.argv[1:]))
"""
    cuts = (cut_after_effect,) if expires_while_pending else (cut_after_effect, cut_after_seal)
    for cut in cuts:
        attempt = subprocess.run([sys.executable, "-c", cut, *arguments], capture_output=True, timeout=60, check=False)
        assert attempt.returncode == -9, attempt.stderr
        assert not attempt.stdout
        assert not fresh_bearer.exists()
    if not expires_while_pending:
        before = (custody / "head.json").read_bytes()
        assert main([
            *receiver_args, "recovery", "revoke-read-grant", *authority,
            "--grant-id", "unrelated-read", "--operation-id", "unrelated-revocation",
        ]) == 3
        assert (custody / "head.json").read_bytes() == before
    if expires_while_pending:
        from memorii.core.storage_administration import native_enrollment_recovery

        class AfterExpiry(datetime):
            @classmethod
            def now(cls, tz: tzinfo | None = None) -> datetime:
                after = datetime.fromisoformat(expires) + timedelta(seconds=1)
                return after.astimezone(tz) if tz is not None else after.replace(tzinfo=None)

        monkeypatch.setattr(native_enrollment_recovery, "datetime", AfterExpiry)
        handoff_root.rename(tmp_path / "unmounted-handoff")
        assert main(arguments) == 3
        assert not fresh_bearer.exists()
        assert json.loads((custody / "head.json").read_bytes())["payload"]["state"] == "sealed"
        assert not (custody / "native-enrollment-handoff.json").exists()
        assert tuple((receiver / "control" / "native-enrollment-recovery").glob("*.bearer")) == ()
        return
    completed = subprocess.run(
        [sys.executable, "-m", "memorii.tools.runtime_operator", *arguments],
        capture_output=True, timeout=60, check=True,
    )
    fresh = json.loads(completed.stdout)
    assert fresh["task_id"] == task_id
    assert fresh["credential_id"] != original["credential_id"]
    assert fresh_bearer.read_bytes() not in completed.stdout
    assert fresh_bearer.stat().st_mode & 0o777 == 0o600
    assert not (custody / "native-enrollment-handoff.json").exists()
    assert invoke(*arguments) == fresh
    assert main([*arguments[:-1], str(tmp_path / "substituted-bearer")]) == 3
    assert main([*receiver_args, "serve", "--port", "0"]) == 3
    drain = subprocess.run(
        [sys.executable, "-m", "memorii.tools.runtime_consume", "--installation-root", str(receiver), "--managed", "--drain"],
        capture_output=True, timeout=15, check=False,
    )
    assert drain.returncode == 3
    assert drain.stdout == b""

    with StorageAdministrationService(receiver) as service:
        with pytest.raises(StorageAdministrationError, match="requires independent recovery custody"):
            _managed_sidecar(service)
        enrolled = ManagedHostEnrollment(service)
        with service.verified_operation_context() as (state, publication):
            assert state.mode == "read_only"
            assert enrolled.credentials.credential_for(old_bearer.read_text()) is None
            credential = enrolled.credentials.credential_for(fresh_bearer.read_text())
            assert credential is not None
            grant = enrolled.resolve_read(
                credential=credential, task_id=task_id, state=state, finalized=publication, source=scope,
            )
            assert grant.grant_id == fresh["read_grant_id"]
            with pytest.raises(RuntimeError, match="enrolled read authority"):
                enrolled.resolve_read(
                    credential=credential, task_id=task_id, state=state, finalized=publication,
                    source=NativeSourceScope(kind="pi", session_id="unrelated"),
                )

    rotated_bearer = handoff_root / "rotated-bearer"
    rotation = [
        *receiver_args, "recovery", "enroll-native", *authority, "--operation-id", "replace-native-credential",
        *provision, "--task-id", task_id, "--replaces-grant-id", str(fresh["command_grant_id"]),
        "--credential-output", str(rotated_bearer),
    ]
    wrong_scope = rotation.copy()
    wrong_scope[wrong_scope.index("--native-source") + 1] = NativeSourceScope(kind="pi", session_id="other").model_dump_json()
    before = (custody / "head.json").read_bytes()
    assert main(wrong_scope) == 3
    assert (custody / "head.json").read_bytes() == before

    cut_before_read_audit = """
import os
import signal
import sys
from memorii.core.harness_state.grant_registry import GrantEpochRegistry
from memorii.tools.runtime_operator import main
write = GrantEpochRegistry._write_epochs
def cut(self, *args, **kwargs):
    write(self, *args, **kwargs)
    os.kill(os.getpid(), signal.SIGKILL)
GrantEpochRegistry._write_epochs = cut
raise SystemExit(main(sys.argv[1:]))
"""
    for cut in (cut_before_read_audit, cut_after_effect, cut_after_seal):
        result = subprocess.run([sys.executable, "-c", cut, *rotation], capture_output=True, timeout=60, check=False)
        assert result.returncode == -9, result.stderr
        assert not result.stdout
        assert not rotated_bearer.exists()
        if cut == cut_after_effect:
            with StorageAdministrationService(receiver) as interrupted:
                assert ManagedHostEnrollment(interrupted).credentials.credential_for(fresh_bearer.read_text()) is None
            with pytest.raises(GrantRegistryError, match="stale_grant"):
                GrantEpochRegistry(receiver / "control" / "grants").require_current(str(fresh["read_grant_id"]), 1)
    finished = subprocess.run(
        [sys.executable, "-m", "memorii.tools.runtime_operator", *rotation],
        capture_output=True, timeout=60, check=True,
    )
    rotated = json.loads(finished.stdout)
    assert rotated["task_id"] == task_id
    assert rotated["credential_id"] not in (original["credential_id"], fresh["credential_id"])
    assert rotated_bearer.read_bytes() not in finished.stdout
    assert rotated_bearer.stat().st_mode & 0o777 == 0o600
    assert invoke(*rotation) == rotated
    assert main([*receiver_args, "serve", "--port", "0"]) == 3

    registry = GrantEpochRegistry(receiver / "control" / "grants")
    with pytest.raises(GrantRegistryError, match="stale_grant"):
        registry.require_current(str(fresh["read_grant_id"]), 1)
    registry.require_current(str(fresh["read_grant_id"]), 2)
    registry.require_current(str(rotated["read_grant_id"]), 1)
    with StorageAdministrationService(receiver) as service:
        enrolled = ManagedHostEnrollment(service)
        assert enrolled.credentials.credential_for(fresh_bearer.read_text()) is None
        credential = enrolled.credentials.credential_for(rotated_bearer.read_text())
        assert credential is not None
        grant_authority = ManagedHostCommandAuthority(service)
        owner = mint_owner_capability(service, "operator")
        retired = grant_authority.inspect_grant(str(fresh["command_grant_id"]), capability=owner)
        assert retired is not None and retired[1] == 2
        with service.verified_operation_context() as (state, publication):
            assert state.mode == "read_only"
            assert enrolled.resolve_read(
                credential=credential, task_id=task_id, state=state, finalized=publication, source=scope,
            ).grant_id == rotated["read_grant_id"]
            with pytest.raises(RuntimeError, match="enrolled read authority"):
                enrolled.resolve_read(
                    credential=credential, task_id=task_id, state=state, finalized=publication,
                    source=NativeSourceScope(kind="pi", session_id="unrelated"),
                )

    def change_storage_mode(target: str, operation_id: str) -> None:
        with StorageAdministrationService(receiver) as service:
            revision = service._control_state().control_revision
        invoke(
            *receiver_args, "recovery", "change-mode", *authority, "--operation-id", operation_id,
            "--target-mode", target, "--expected-control-revision", str(revision), "--reason", "verify replacement authority",
        )

    change_storage_mode("active", "activate-for-native-proof")
    requested_capture = NativeSourceCaptureRequest(
        task_id=task_id, source=scope, delivery_id="replacement-turn", text="new replacement-generation message",
    )
    requested_recall = NativeSourceRecallRequest(task_id=task_id, source=scope)
    unaffected = requested_capture.model_copy(update={"delivery_id": "unaffected-turn", "text": "unaffected replacement message"})
    serve = [*receiver_args, "serve", *authority, "--port", "0"]
    capture_route, recall_route = "/v1/runtime/source/capture", "/v1/runtime/source/recall"
    checkpoint_key = receiver / "partition" / ".protected" / f"{sha256(SEMANTIC_CHECKPOINT_SECRET_PURPOSE.encode()).hexdigest()}.key"
    assert not checkpoint_key.exists()
    with _running_recovery_sidecar(serve) as (endpoint, _):
        status, content = _recovery_socket_post(endpoint, "/v1/runtime/state", rotated_bearer, json.dumps({
            "task_id": task_id, "view": "summary", "include_task_version": True,
        }))
        assert status == 200, content
        resume = RuntimeCommandRequest(
            kind="resume_task", task_id=task_id, operation_id=f"{source_kind}:resume:restored",
            expected_revision=json.loads(content)["task_version"],
        )
        status, signed_resume = _recovery_socket_post(endpoint, "/v1/operations/prepare", rotated_bearer, resume.model_dump_json())
        assert status == 200, signed_resume
        resume_origin = OperationOrigin.model_validate_json(signed_resume)
        status, admitted = _recovery_socket_post(endpoint, "/v1/runtime/intake", rotated_bearer, json.dumps({
            "command": resume.model_dump(mode="json"),
        }), proof=signed_resume)
        assert status == 200 and json.loads(admitted)["state"] == "pending", admitted
        drained = subprocess.run(
            [
                sys.executable, "-m", "memorii.tools.runtime_consume", *receiver_args, *authority,
                "--managed", "--drain",
            ],
            capture_output=True, timeout=30, check=True,
        )
        assert json.loads(drained.stdout) == {"committed": 1, "refused": 0}
        status, content = _recovery_socket_post(endpoint, capture_route, rotated_bearer, requested_capture.model_dump_json())
        assert status == 200, content
        receipt = RuntimeCommandReceipt.model_validate_json(content)
        assert receipt.status == "committed"
        assert receipt.source_admission is not None
        status, content = _recovery_socket_post(endpoint, capture_route, rotated_bearer, unaffected.model_dump_json())
        assert status == 200, content
    assert not checkpoint_key.exists()
    proof = invoke(*receiver_args, "recovery", "verify-ordinary", *authority)
    with StorageAdministrationService(receiver, use_registered_writers=True) as service:
        assert proof["publication_digest"] == service.acquire_verified_snapshot().tuple_digest
        resumed = open_managed_spool(service).find(resume_origin.coordinate)
        assert resumed is not None and resumed.state == "committed"
    assert receipt.operation_origin is not None
    coordinate_path, entry_path = tmp_path / "capture-coordinate.json", tmp_path / "capture-entry.json"
    write_private_file(coordinate_path, receipt.operation_origin.model_dump_json().encode())
    invoke(
        *receiver_args, "runtime-spool", "export-entry", "--coordinate-file", str(coordinate_path),
        "--output-file", str(entry_path),
    )
    issued_source = RuntimeSourceReleaseGrant.model_validate(invoke(
        *receiver_args, "recovery", "issue-source-release", *authority, "--entry-file", str(entry_path),
        "--operation-id", "issue-captured-source",
    ))
    assert issued_source.source.source_id == receipt.source_admission.source_id
    with _running_recovery_sidecar(serve) as (endpoint, _):
        status, content = _recovery_socket_post(endpoint, recall_route, rotated_bearer, requested_recall.model_dump_json())
        assert status == 200, content
        recalled = NativeSourceRecall.model_validate_json(content)
        assert {message.text for message in recalled.messages} == {requested_capture.text, unaffected.text}
        status, content = _recovery_socket_post(endpoint, recall_route, fresh_bearer, requested_recall.model_dump_json())
        assert status == 401 and requested_capture.text.encode() not in content
        other_source = requested_recall.model_copy(update={"source": NativeSourceScope(kind=source_kind, session_id="other")})
        status, content = _recovery_socket_post(endpoint, recall_route, rotated_bearer, other_source.model_dump_json())
        assert status == 403 and unaffected.text.encode() not in content
        writers = receiver / "control" / "writers" / "writers.json"
        displaced_writers = writers.rename(writers.with_suffix(".displaced"))
        try:
            status, content = _recovery_socket_post(endpoint, recall_route, rotated_bearer, requested_recall.model_dump_json())
            assert status == 503 and unaffected.text.encode() not in content
        finally:
            displaced_writers.rename(writers)
        head = custody / "head.json"
        hidden = head.rename(head.with_suffix(".temporarily-unavailable"))
        try:
            status, content = _recovery_socket_post(endpoint, recall_route, rotated_bearer, requested_recall.model_dump_json())
            assert status == 503 and unaffected.text.encode() not in content
        finally:
            hidden.rename(head)
    change_storage_mode("read_only", "maintenance-after-native-proof")
    invoke(
        *receiver_args, "recovery", "revoke-source-release", *authority, "--operation-id", "revoke-captured-source",
        "--grant-id", issued_source.grant_id,
    )
    with StorageAdministrationService(receiver) as service:
        owner = mint_owner_capability(service, "operator")
        forget = GovernanceOperator(StorageAdministrationOperator(service)).plan_forget(
            capability=owner, scope_note="suppress exactly one current-generation native transcript",
            selectors=(ForgetTargetSelector(selector_kind="record", selector_id=receipt.source_admission.source_id),),
        )
    forget_path = tmp_path / "reviewed-forget.json"
    write_private_file(forget_path, forget.model_dump_json().encode())
    invoke(
        *receiver_args, "recovery", "apply-forget", *authority, "--operation-id", "suppress-native-record",
        "--plan-file", str(forget_path),
    )
    suppression, = read_suppression_records(receiver / "control")
    invoke(
        *receiver_args, "recovery", "enforce-suppression", *authority, "--operation-id", "enforce-native-record",
        "--suppression-id", suppression.suppression_id,
    )
    change_storage_mode("active", "reactivate-after-suppression")
    with _running_recovery_sidecar(serve) as (endpoint, retired_listener):
        status, content = _recovery_socket_post(endpoint, recall_route, rotated_bearer, requested_recall.model_dump_json())
        assert status == 200, content
        recalled = NativeSourceRecall.model_validate_json(content)
        assert [message.text for message in recalled.messages] == [unaffected.text]
        invoke(
            *receiver_args, "recovery", "revoke-read-grant", *authority, "--operation-id", "retire-replacement-read",
            "--grant-id", str(rotated["read_grant_id"]),
        )
        assert retired_listener.wait(timeout=5) == 3
        with pytest.raises((OSError, HTTPException)):
            _recovery_socket_post(endpoint, recall_route, rotated_bearer, requested_recall.model_dump_json())
    with _running_recovery_sidecar(serve) as (endpoint, _):
        status, content = _recovery_socket_post(endpoint, recall_route, rotated_bearer, requested_recall.model_dump_json())
        assert status == 403 and unaffected.text.encode() not in content

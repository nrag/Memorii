"""Observe protected response release through real loopback sockets."""

from __future__ import annotations

import http.client
import json
import socket
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread

import pytest
from memorii.core.harness_state import sidecar as transport
from memorii.core.harness_state.consumer import ManagedRuntimeSpool
from memorii.core.harness_state.grant_registry import GrantEpochRegistry
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_memory_authority import NativeMemoryAuthority, NativeMemoryDeploymentRequest
from memorii.core.harness_state.sidecar import RuntimeSidecar, SidecarRequest, build_sidecar_handler
from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.runtime_contracts import RuntimeCommandRequest
from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService


class _SmallSendBufferServer(ThreadingHTTPServer):
    def get_request(self) -> tuple[socket.socket, tuple[str, int]]:
        accepted, address = super().get_request()
        accepted.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024)
        return accepted, address


@dataclass(frozen=True)
class _EnrolledSocket:
    administration: StorageAdministrationService
    sidecar: RuntimeSidecar
    grants: GrantEpochRegistry
    secret: str
    task_id: str
    read_grant_id: str
    command_grant_id: str
    source: NativeSourceScope


class _SocketCustodyProbe(LiveRecoveryAuthority):
    """Observe guard placement independently of the real retained-proof verifier."""

    def __init__(self, administration: StorageAdministrationService) -> None:
        self.administration = administration
        self.available = True
        self.entered = False
        self.seal = "first-seal"

    @contextmanager
    def lease(self, *, blocking: bool = True) -> Iterator[str]:
        assert not self.entered
        if not self.available:
            raise StorageAdministrationError("custody probe is unavailable")
        self.entered = True
        try:
            yield self.seal
        finally:
            self.entered = False

    def validate_in_fence(self, state: InstallationControlState, publication: RuntimePublicationState) -> None:
        assert self.entered and state.mode == "active"
        assert publication.installation_id == state.installation_id
        with pytest.raises(BlockingIOError), self.administration._publication_fence(blocking=False):
            pytest.fail("live custody validation must already hold the publication fence")


def _probe_sidecar(enrolled: _EnrolledSocket, custody: _SocketCustodyProbe) -> RuntimeSidecar:
    administration = enrolled.administration
    enrollment = ManagedHostEnrollment(administration)
    return RuntimeSidecar.for_managed_installation(
        administration, credentials=enrollment.credentials, enrollment=enrollment,
        spool=ManagedRuntimeSpool(administration.installation_root / "spool" / "managed"), live_recovery=custody,
    )


@contextmanager
def _server(sidecar: RuntimeSidecar) -> Iterator[int]:
    with _SmallSendBufferServer(("127.0.0.1", 0), build_sidecar_handler(sidecar)) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield int(server.server_address[1])
        finally:
            server.shutdown()
            worker.join()


@pytest.fixture
def enrolled(tmp_path: Path) -> Iterator[_EnrolledSocket]:
    with StorageAdministrationService(tmp_path / "installation") as administration:
        administration.initialize()
        enrollment = ManagedHostEnrollment(administration)
        credential_file = tmp_path / "credential"
        source = NativeSourceScope(kind="pi", session_id="authorized-session")
        receipt = enrollment.enroll(
            HostEnrollmentRequest(
                operation_id="enroll-for-socket",
                principal="local-owner",
                source=source,
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                goal="Synthetic socket release witness",
            ),
            capability=mint_owner_capability(administration, "local-owner"),
            credential_file=credential_file,
        )
        sidecar = RuntimeSidecar.for_managed_installation(
            administration, credentials=enrollment.credentials, enrollment=enrollment,
            spool=ManagedRuntimeSpool(administration.installation_root / "spool" / "managed"),
        )
        yield _EnrolledSocket(
            administration, sidecar, GrantEpochRegistry(administration.installation_root / "control" / "grants"),
            credential_file.read_text(), receipt.task_id, receipt.read_grant_id, receipt.command_grant_id, source,
        )


def test_already_composed_sidecar_cannot_release_after_custody_registration(
    enrolled: _EnrolledSocket, tmp_path: Path,
) -> None:
    administration, sidecar = enrolled.administration, enrolled.sidecar
    capability = mint_owner_capability(administration, "local-owner")
    operator = StorageAdministrationOperator(administration)
    operator.change_mode(ModeChangeRequest(
        target_mode="read_only", expected_control_revision=administration._control_state().control_revision,
        reason="prepare recovery custody",
    ), capability=capability)
    request = SidecarRequest(task_id=enrolled.task_id)

    def assemble() -> tuple[int, bytes]:
        return sidecar.handle_state_request(
            bearer_token=enrolled.secret, origin=None, body=request.model_dump_json().encode(),
        )

    status, _, permit = sidecar.prepare_socket_response(request, secret=enrolled.secret, assemble=assemble, mutates=False)
    assert status == 200 and permit is not None
    with sidecar.socket_release(permit, enrolled.secret):
        pass

    location = tmp_path / "independent"
    location.mkdir(mode=0o700)
    signer = administration._signer_key_id
    public_key = administration._signing.public_key_bytes(signer)
    custody = IndependentRecoveryCustody(
        location, custody_id="socket-custody", installation_id=administration._control_state().installation_id,
        repository_id=administration._repository_id(), trusted_public_keys={signer: public_key},
    )
    ReadGrantRecoveryOwner(administration, custody=custody, public_key=public_key, recovery_key=b"c" * 32).register(
        capability=capability,
    )
    with (
        pytest.raises(StorageAdministrationError, match="requires independent recovery custody"),
        sidecar.socket_release(permit, enrolled.secret),
    ):
        pytest.fail("retained sidecar cannot release after recovery registration")


def test_live_native_startup_and_capture_require_pinned_custody(
    enrolled: _EnrolledSocket, monkeypatch: pytest.MonkeyPatch,
) -> None:
    custody = _SocketCustodyProbe(enrolled.administration)
    sidecar = _probe_sidecar(enrolled, custody)
    assert not custody.entered
    capture_entered = False
    assert sidecar._native_sources is not None

    def enter_capture(*args: object, **kwargs: object) -> None:
        nonlocal capture_entered
        capture_entered = True
        assert custody.entered
        # The handler must let capture run through its own publication fence.
        with enrolled.administration._publication_fence(blocking=False):
            raise StorageAdministrationError("fault after capture entry")

    monkeypatch.setattr(sidecar._native_sources, "capture", enter_capture)
    request = {
        "bearer_token": enrolled.secret, "origin": None, "host": None,
        "body": json.dumps({
            "task_id": enrolled.task_id, "source": enrolled.source.model_dump(mode="json"),
            "delivery_id": "native-turn", "text": "synthetic native message",
        }).encode(),
    }
    assert sidecar.handle_native_source_request(capture=True, **request)[0] == 503
    assert capture_entered and not custody.entered
    capture_entered = False
    custody.available = False
    assert sidecar.handle_native_source_request(capture=True, **request)[0] == 503
    assert not capture_entered
    with pytest.raises(StorageAdministrationError, match="custody probe is unavailable"):
        transport.serve_loopback(sidecar)
    with pytest.raises(StorageAdministrationError, match="custody probe is unavailable"):
        _probe_sidecar(enrolled, custody)


def test_live_native_resume_prepares_and_admits_without_generic_command_access(enrolled: _EnrolledSocket) -> None:
    custody = _SocketCustodyProbe(enrolled.administration)
    sidecar = _probe_sidecar(enrolled, custody)
    command = RuntimeCommandRequest(
        kind="resume_task", task_id=enrolled.task_id, operation_id="resume-native", expected_revision=1,
    )
    status, proof = sidecar.handle_prepare_request(
        bearer_token=enrolled.secret, origin=None, body=command.model_dump_json().encode(),
    )
    assert status == 200
    status, receipt = sidecar.handle_intake_request(
        bearer_token=enrolled.secret, origin=None, operation_origin=proof.decode(),
        body=json.dumps({"command": command.model_dump(mode="json")}).encode(),
    )
    assert status == 200
    assert json.loads(receipt)["state"] == "pending"

    unsupported = RuntimeCommandRequest(kind="start_task", operation_id="generic-start", goal="unsupported")
    assert sidecar.handle_prepare_request(
        bearer_token=enrolled.secret, origin=None, body=unsupported.model_dump_json().encode(),
    )[0] == 503
    assert sidecar.handle_intake_request(
        bearer_token=enrolled.secret, origin=None, operation_origin=proof.decode(),
        body=json.dumps({"command": unsupported.model_dump(mode="json")}).encode(),
    )[0] == 503


@pytest.mark.parametrize("lost", [True, False])
def test_custody_change_after_assembly_denies_before_socket_release(
    enrolled: _EnrolledSocket, monkeypatch: pytest.MonkeyPatch, lost: bool,
) -> None:
    custody = _SocketCustodyProbe(enrolled.administration)
    sidecar = _probe_sidecar(enrolled, custody)
    sampled = Event()
    proceed = Event()
    prepare = sidecar.prepare_socket_response

    def pause_after_assembly(*args, **kwargs):
        result = prepare(*args, **kwargs)
        assert result[0] == 200 and not custody.entered
        sampled.set()
        assert proceed.wait(timeout=1)
        return result

    monkeypatch.setattr(sidecar, "prepare_socket_response", pause_after_assembly)

    def request(port: int, path: str) -> tuple[int, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            connection.request(
                "POST", path, json.dumps({"task_id": enrolled.task_id}),
                {"Authorization": f"Bearer {enrolled.secret}"},
            )
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    with _server(sidecar) as port, ThreadPoolExecutor() as executor:
        result = executor.submit(request, port, "/v1/runtime/state")
        try:
            assert sampled.wait(timeout=2)
            if lost:
                custody.available = False
            else:
                custody.seal = "different-seal"
        finally:
            proceed.set()
        status, payload = result.result(timeout=3)
    assert status == (503 if lost else 403)
    assert json.loads(payload)["code"] == ("unavailable" if lost else "denied")
    assert enrolled.task_id.encode() not in payload


@pytest.mark.parametrize("phase", ["assembly", "first_write"])
def test_native_memory_reply_cannot_release_across_ordinary_publication(
    enrolled: _EnrolledSocket, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str,
) -> None:
    administration, sidecar = enrolled.administration, enrolled.sidecar
    capability = mint_owner_capability(administration, "local-owner")
    profile = NativeCaptureProfile(agent_id="agent:local", language="en")
    source = NativeSourceScope(kind="pi", session_id="native-derived")
    expiry = datetime.now(UTC) + timedelta(hours=1)
    credential = tmp_path / "native-derived-credential"
    fresh = ManagedHostEnrollment(administration).enroll(
        HostEnrollmentRequest(
            operation_id="native-derived", principal="local-owner", source=source,
            expires_at=expiry, task_id=enrolled.task_id, native_capture_profile=profile,
        ),
        capability=capability, credential_file=credential,
    )
    authority = NativeMemoryAuthority(administration)
    authority.configure(
        NativeMemoryDeploymentRequest(
            task_id=fresh.task_id, principal="local-owner", agent_id=profile.agent_id, expires_at=expiry,
        ),
        capability=capability,
    )
    grant = authority.issue(fresh.command_grant_id, ("recall",), capability=capability)
    secret = credential.read_text()
    scope = {"task_id": fresh.task_id, "source": source.model_dump(mode="json")}
    def advance() -> None:
        status, _ = sidecar.handle_native_source_request(
            capture=True, bearer_token=secret, origin=None, host=None,
            body=json.dumps({**scope, "delivery_id": "new-turn", "text": "Another native turn."}).encode(),
        )
        assert status == 200

    def request(port: int) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            connection.request(
                "POST", "/v1/runtime/memory/recall",
                json.dumps({**scope, "query": "Who is the owner of the MarsVenus 001 project?"}),
                {"Authorization": f"Bearer {secret}"},
            )
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    with _server(sidecar) as port, monkeypatch.context() as patch:
        method = "handle_native_memory_request" if phase == "assembly" else "prepare_socket_response"
        original = getattr(sidecar, method)

        def advance_after(*args, **kwargs):
            result = original(*args, **kwargs)
            assert result[0] == 200
            advance()
            return result

        patch.setattr(sidecar, method, advance_after)
        status, payload = request(port)
        assert status == 503 and payload["code"] == "unavailable" and "facts" not in payload

    with _server(sidecar) as port:
        status, payload = request(port)
        assert status == 200 and payload["facts"] == []
        authority.revoke(grant.grant_id, capability=capability)
        status, payload = request(port)
        assert status == 403 and payload["code"] == "denied" and "facts" not in payload


def test_native_capture_receipt_can_retry_after_ordinary_publication(
    enrolled: _EnrolledSocket, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sidecar, secret = enrolled.sidecar, enrolled.secret
    scope = {"task_id": enrolled.task_id, "source": enrolled.source.model_dump(mode="json")}
    capture = json.dumps({**scope, "delivery_id": "native-turn", "text": "Synthetic native message."}).encode()

    def send(port: int) -> tuple[int, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            connection.request("POST", "/v1/runtime/source/capture", capture, {"Authorization": f"Bearer {secret}"})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    prepare = sidecar.prepare_socket_response

    def advance_before_first_byte(*args, **kwargs):
        result = prepare(*args, **kwargs)
        assert result[0] == 200 and result[2] is not None
        status, _ = sidecar.handle_native_source_request(
            capture=True, bearer_token=secret, origin=None, host=None,
            body=json.dumps({**scope, "delivery_id": "another-turn", "text": "Intervening native message."}).encode(),
        )
        assert status == 200
        return result

    with _server(sidecar) as port:
        status, receipt = send(port)
        assert status == 200
        with monkeypatch.context() as patch:
            patch.setattr(sidecar, "prepare_socket_response", advance_before_first_byte)
            status, payload = send(port)
            assert status == 503 and json.loads(payload)["code"] == "unavailable"
            assert enrolled.task_id.encode() not in payload
        assert send(port) == (200, receipt)


def test_rotation_after_assembly_denies_before_first_response_byte(
    enrolled: _EnrolledSocket, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sidecar, task_id = enrolled.sidecar, enrolled.task_id
    sampled = Event()
    proceed = Event()
    prepare = sidecar.prepare_socket_response

    def pause_after_assembly(*args, **kwargs):
        result = prepare(*args, **kwargs)
        assert result[0] == 200
        sampled.set()
        assert proceed.wait(timeout=1)
        return result

    monkeypatch.setattr(sidecar, "prepare_socket_response", pause_after_assembly)

    def request(port: int, secret: str) -> tuple[int, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            connection.request(
                "POST", "/v1/runtime/state", json.dumps({"task_id": task_id}),
                {"Authorization": f"Bearer {secret}"},
            )
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    with _server(sidecar) as port, ThreadPoolExecutor() as executor:
        result = executor.submit(request, port, enrolled.secret)
        try:
            assert sampled.wait(timeout=2)
            replacement = tmp_path / "replacement"
            administration = enrolled.administration
            ManagedHostEnrollment(administration).enroll(
                HostEnrollmentRequest(
                    operation_id="rotate-before-first-write", principal="local-owner", source=enrolled.source,
                    expires_at=datetime.now(UTC) + timedelta(hours=1), task_id=task_id,
                    replaces_grant_id=enrolled.command_grant_id,
                ),
                capability=mint_owner_capability(administration, "local-owner"),
                credential_file=replacement,
            )
        finally:
            proceed.set()
        status, body = result.result(timeout=3)
        assert request(port, replacement.read_text())[0] == 200
    assert status == 403
    assert json.loads(body)["code"] == "denied"
    assert task_id.encode() not in body


@pytest.mark.parametrize("change", ["read-revocation", "custody-loss"])
def test_authority_change_while_socket_waits_aborts_partial_protected_response(
    enrolled: _EnrolledSocket, monkeypatch: pytest.MonkeyPatch, change: str,
) -> None:
    custody = _SocketCustodyProbe(enrolled.administration) if change == "custody-loss" else None
    sidecar = enrolled.sidecar if custody is None else _probe_sidecar(enrolled, custody)
    waiting = Event()
    proceed = Event()
    handle_state = sidecar.handle_state_request
    real_select = transport.select
    real_send = socket.socket.send
    accepted = bytearray()
    payload = b'{"state":"' + b"x" * (768 * 1024) + b'never-release-after-revocation"}'

    def large_protected_response(**kwargs):
        status, body = handle_state(**kwargs)
        return (status, payload) if status == 200 else (status, body)

    def pause_if_socket_is_full(*args):
        waiting.set()
        assert proceed.wait(timeout=1)
        return real_select(*args)

    def record_accepted_bytes(connection: socket.socket, data: memoryview) -> int:
        count = real_send(connection, data)
        accepted.extend(data[:count])
        return count

    monkeypatch.setattr(sidecar, "handle_state_request", large_protected_response)
    monkeypatch.setattr(transport, "select", pause_if_socket_is_full)
    monkeypatch.setattr(socket.socket, "send", record_accepted_bytes)
    body = json.dumps({"task_id": enrolled.task_id}).encode()
    with _server(sidecar) as port, socket.socket() as connection:
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
        connection.settimeout(3)
        connection.connect(("127.0.0.1", port))
        connection.sendall(
            f"POST /v1/runtime/state HTTP/1.0\r\nAuthorization: Bearer {enrolled.secret}\r\n"
            f"Content-Length: {len(body)}\r\n\r\n".encode() + body
        )
        try:
            assert waiting.wait(timeout=2)
            before_revocation = bytes(accepted)
            if custody is None:
                enrolled.grants.revoke(enrolled.read_grant_id, reason="owner revoked during socket backpressure")
            else:
                assert not custody.entered
                custody.available = False
        finally:
            proceed.set()
        chunks = []
        while chunk := connection.recv(65536):
            chunks.append(chunk)
    received = b"".join(chunks)
    assert received == before_revocation
    header, _, sent = received.partition(b"\r\n\r\n")
    assert b" 200 " in header
    assert sent and len(sent) < len(payload)
    assert payload.startswith(sent)
    assert b"never-release-after-revocation" not in sent

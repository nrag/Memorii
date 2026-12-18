"""Run private searches through actual owner enrollment, admission and handoff."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic

import pytest
from memorii.core.harness_state import native_search, native_search_socket, sidecar
from memorii.core.harness_state.consumer import ConsumerDeliveryError, ManagedRuntimeSpool
from memorii.core.harness_state.managed_enrollment import HostEnrollmentError, ManagedHostEnrollment
from memorii.core.harness_state.native_search_socket import SearchFailure, SearchPacket, receive_search_frame
from memorii.core.harness_state.sidecar import RuntimeSidecar
from memorii.core.memory_plane.file_lock import acquisition_deadline, locked_file
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.operator_governance import ForgetTargetSelector, GovernanceOperator
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.stores.sqlite.private_storage import write_private_file
from memorii.tools import runtime_operator
from memorii.tools.runtime_operator import main


@dataclass(frozen=True)
class InstalledSearch:
    owner: list[str]
    profile: Path
    request: Path
    credential: Path
    installation: Path

    def arguments(self, response_fd: int) -> list[str]:
        return [
            *self.owner, "runtime-source", "search", "--credential-file", str(self.credential),
            "--profile-file", str(self.profile), "--request-file", str(self.request), "--response-fd", str(response_fd),
        ]

    def invoke(self, expected: int = 0) -> SearchPacket | SearchFailure:
        sender, receiver = socket.socketpair()
        with sender, receiver:
            assert main(self.arguments(sender.fileno())) == expected
            sender.shutdown(socket.SHUT_WR)
            result = receive_search_frame(receiver, deadline=monotonic() + 1)
            assert not receiver.recv(1)
            return result

    def configure(self, **changes: object) -> None:
        updated = json.loads(self.profile.read_bytes()) | changes
        write_private_file(self.profile, json.dumps(updated).encode())


@pytest.fixture
def installed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> InstalledSearch:
    root = tmp_path / "installation"
    capability = tmp_path / "capability"
    principal = "owner:search"
    owner = ["--installation-root", str(root), "--owner-principal", principal]
    assert main([*owner, "init", "--capability-output", str(capability)]) == 0
    capsys.readouterr()
    owner.extend(["--capability-file", str(capability)])
    source = {"kind": "pi", "session_id": "local-search"}
    credential = tmp_path / "credential"
    assert main([
        *owner, "runtime-grant", "enroll-native", "--operation-id", "enroll-search",
        "--principal", principal, "--native-source", json.dumps(source),
        "--expires-at", (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "--credential-output", str(credential), "--goal", "Check delivery",
    ]) == 0
    enrolled = json.loads(capsys.readouterr().out)
    request = {"protocol_version": 1, "task_id": enrolled["task_id"], "source": source}
    with StorageAdministrationService(root) as administration:
        enrollment = ManagedHostEnrollment(administration)
        sidecar = RuntimeSidecar.for_managed_installation(
            administration, credentials=enrollment.credentials, enrollment=enrollment,
            spool=open_managed_spool(administration),
        )
        secret = credential.read_text()
        for position, text in enumerate(("Caf\u00e9 Mistral ZX-340", "Tomato", "Peach", "Apple", "Grape")):
            body = json.dumps(dict(request, delivery_id=f"delivery-{position}", text=text)).encode()
            status, _ = sidecar.handle_native_source_request(
                capture=True, bearer_token=secret, origin=None, host=None, body=body,
            )
            assert status == 200
        status, data = sidecar.handle_native_source_request(
            capture=False, bearer_token=secret, origin=None, host=None, body=json.dumps(request).encode(),
        )
        assert status == 200
        assert [m["text"] for m in json.loads(data)["messages"]] == ["Tomato", "Peach", "Apple", "Grape"]
        with administration.verified_operation_context() as (_, publication):
            profile = dict(
                request, installation_id=publication.installation_id, repository_id=publication.repository_id,
                generation_id=publication.data_generation_id, principal=principal, agent_id=None,
                client_namespace=enrolled["client_namespace"], credential_id=enrolled["credential_id"],
                processing="native_deterministic", backend="local_lexical", policy="message_search_v1",
                scan=16, query_bytes=1024, candidates=16, messages=1, text_bytes=8192,
                hops=0, rewrites=0, follow_ups=0, timeout_ms=2000, population_bytes=65536, response_bytes=65536,
            )
    setup = InstalledSearch(owner, tmp_path / "profile", tmp_path / "request", credential, root)
    write_private_file(setup.profile, json.dumps(profile).encode())
    write_private_file(setup.request, json.dumps(dict(request, query="Mistral")).encode())
    return setup


def test_local_search_uses_all_receipts_without_widening_recall(
    installed: InstalledSearch, capsys: pytest.CaptureFixture[str],
) -> None:
    packet = installed.invoke()
    assert isinstance(packet, SearchPacket)
    assert packet.status == "evidence" and packet.limitations == ("lexical_only",)
    assert [message.text for message in packet.messages] == ["Caf\u00e9 Mistral ZX-340"]
    assert packet.messages[0].language is None
    assert not packet.links
    assert not capsys.readouterr().out
    request = json.loads(installed.request.read_bytes())
    write_private_file(installed.request, json.dumps(dict(request, query="Nonexistent")).encode())
    empty = installed.invoke()
    assert isinstance(empty, SearchPacket)
    assert empty.status == "no_match" and not empty.messages and empty.snapshot != packet.snapshot
    installed.configure(scan=4)
    assert installed.invoke(3) == SearchFailure(protocol_version=1, status="unavailable")
    installed.configure(scan=16, text_bytes=1)
    assert installed.invoke().status == "no_match"
    write_private_file(installed.request, json.dumps(request).encode())
    assert installed.invoke(3).status == "insufficient_budget"


def test_authority_and_profile_fail_before_retrieval(
    installed: InstalledSearch, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(native_search, "native_recall_candidates", lambda *a, **kw: pytest.fail("unauthorized scan"))
    installed.configure(agent_id="unattested")
    assert installed.invoke(3).status == "denied"
    installed.configure(agent_id=None, credential_id="different")
    assert installed.invoke(3).status == "denied"
    installed.configure(principal="other")
    sender, receiver = socket.socketpair()
    with sender, receiver:
        assert main(installed.arguments(sender.fileno())) == 3
        installed.configure(principal="owner:search", processing="model")
        assert main(installed.arguments(sender.fileno())) == 2
        with installed.request.open("rb") as regular:
            assert main(installed.arguments(regular.fileno())) == 3
        sender.shutdown(socket.SHUT_WR)
        assert not receiver.recv(1)


def test_broken_nonwinner_and_profile_replacement_abort_search(
    installed: InstalledSearch, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []
    classify = native_search.classify_runtime_source

    def unavailable(*args, **kwargs):
        calls.append(kwargs["now"])
        if len(calls) == 2:
            return native_search.IndeterminateRuntimeSource()
        return classify(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(native_search, "classify_runtime_source", unavailable)
        assert installed.invoke(3).status == "unavailable"
        assert len(calls) == 2 and len(set(calls)) == 1

    rank = native_search.search_native

    def replace_profile(*args, **kwargs):
        result = rank(*args, **kwargs)
        installed.configure()
        return result

    monkeypatch.setattr(native_search, "search_native", replace_profile)
    assert installed.invoke(3).status == "denied"


def test_installed_operator_inherits_private_peer_and_applies_suppression(installed: InstalledSearch) -> None:
    sender, receiver = socket.socketpair()
    with sender, receiver:
        result = subprocess.run(
            [str(Path(sys.executable).with_name("memorii-operator")), *installed.arguments(sender.fileno())],
            pass_fds=(sender.fileno(),), capture_output=True, check=True, timeout=15,
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])},
        )
        assert result.stdout == b"" and result.stderr == b""
        packet = receive_search_frame(receiver, deadline=monotonic() + 1)
        assert isinstance(packet, SearchPacket) and len(packet.messages) == 1
    with StorageAdministrationService(installed.installation) as administration:
        capability = mint_owner_capability(administration, "owner:search")
        operator = StorageAdministrationOperator(administration)
        governance = GovernanceOperator(operator)
        plan = governance.plan_forget(
            capability=capability, scope_note="exclude this delivery",
            selectors=(ForgetTargetSelector(selector_kind="record", selector_id=packet.messages[0].source_id),),
        )
        for mode in ("read_only", "active"):
            revision = operator.status().control_revision
            assert revision is not None
            operator.change_mode(
                ModeChangeRequest(target_mode=mode, expected_control_revision=revision, reason="suppress delivery"),
                capability=capability,
            )
            if mode == "read_only":
                governance.apply_forget(capability=capability, plan=plan)
    assert installed.invoke().status == "no_match"
    request = json.loads(installed.request.read_bytes())
    write_private_file(installed.request, json.dumps(dict(request, query="Peach")).encode())
    assert installed.invoke().status == "evidence"


def test_operator_rejects_malformed_input_before_scan(installed: InstalledSearch, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(native_search, "native_recall_candidates", lambda *a, **kw: pytest.fail("invalid scan"))
    body = installed.request.read_bytes()
    for change in (
        body.replace(b'"protocol_version": 1', b'"protocol_version": true'),
        body.replace(b'"session_id":', b'"session_id": "other", "session_id":'),
        body.replace(b'"Mistral"', b'"  "'),
        body.replace(b'"Mistral"', b'"Mistral", "model": "other"'),
        body.replace(b'"Mistral"', b'"\xff"'),
    ):
        write_private_file(installed.request, change)
        assert installed.invoke(2) == SearchFailure(protocol_version=1, status="invalid_request")


def test_bound_search_has_no_second_invocation_or_host_route(
    installed: InstalledSearch, monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispatch = RuntimeSidecar.handle_operator_search

    def check(service: RuntimeSidecar, secret: str) -> bool:
        with pytest.raises(HostEnrollmentError):
            sidecar.build_sidecar_handler(service)
        assert service.handle_native_source_request(
            capture=False, bearer_token=secret, origin=None, host=None, body=installed.request.read_bytes(),
        )[0] == 403
        assert service.handle_state_request(bearer_token=secret, origin=None, body=b"{}")[0] == 401
        assert dispatch(service, secret)
        with pytest.raises(HostEnrollmentError, match="consumed"):
            dispatch(service, secret)
        return True

    monkeypatch.setattr(RuntimeSidecar, "handle_operator_search", check)
    assert installed.invoke().status == "evidence"


def test_profile_withdrawal_mid_frame_aborts_delivery(installed: InstalledSearch, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sidecar, "_SOCKET_RELEASE_CHUNK_BYTES", 16)
    send = socket.socket.send
    writes = []

    def withdraw(peer: socket.socket, data: memoryview) -> int:
        size = send(peer, data)
        writes.append(size)
        installed.configure(messages=2)
        return size

    monkeypatch.setattr(socket.socket, "send", withdraw)
    sender, receiver = socket.socketpair()
    with sender, receiver:
        assert main(installed.arguments(sender.fileno())) == 3
        sender.shutdown(socket.SHUT_WR)
        assert writes == [16]
        with pytest.raises(ConnectionError):
            receive_search_frame(receiver, deadline=monotonic() + 1)


def test_no_partial_or_late_frames() -> None:
    sender, receiver = socket.socketpair()
    with sender, receiver:
        sender.sendall(b"\x00\x00\x00\x10partial")
        sender.shutdown(socket.SHUT_WR)
        with pytest.raises(ConnectionError):
            receive_search_frame(receiver, deadline=monotonic() + 1)
        with pytest.raises(RuntimeError, match="expired"):
            receive_search_frame(receiver, deadline=monotonic() - 1)


def test_committed_receipt_survives_interrupted_acknowledgement(
    installed: InstalledSearch, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def interrupt(*args: object, **kwargs: object) -> None:
        raise ConsumerDeliveryError("unavailable: interruption before spool acknowledgement")

    request = json.loads(installed.request.read_bytes())
    request.pop("query")
    with StorageAdministrationService(installed.installation) as administration:
        enrollment = ManagedHostEnrollment(administration)
        service = RuntimeSidecar.for_managed_installation(
            administration, credentials=enrollment.credentials, enrollment=enrollment,
            spool=open_managed_spool(administration),
        )
        monkeypatch.setattr(ManagedRuntimeSpool, "mark_committed", interrupt)
        status, _ = service.handle_native_source_request(
            capture=True, bearer_token=installed.credential.read_text(), origin=None, host=None,
            body=json.dumps(dict(request, delivery_id="interrupted", text="Tulip")).encode(),
        )
        assert status == 503
    write_private_file(installed.request, json.dumps(dict(request, query="Tulip")).encode())
    packet = installed.invoke()
    assert isinstance(packet, SearchPacket) and [m.text for m in packet.messages] == ["Tulip"]


def test_expired_assembly_never_sends_a_packet(installed: InstalledSearch, monkeypatch: pytest.MonkeyPatch) -> None:
    rank = native_search.search_native

    def expired(*args, **kwargs):
        result = rank(*args, **kwargs)
        monkeypatch.setattr(native_search_socket, "monotonic", lambda: monotonic() + 3)
        return result

    monkeypatch.setattr(native_search, "search_native", expired)
    sender, receiver = socket.socketpair()
    with sender, receiver:
        assert main(installed.arguments(sender.fileno())) == 3
        sender.shutdown(socket.SHUT_WR)
        assert not receiver.recv(1)


def test_grant_expiry_during_final_authority_check_blocks_release(
    installed: InstalledSearch, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Advance only the final coverage check. The preceding grant read is still valid.
    send = sidecar.send_frame
    checks = []

    class Expired(datetime):
        @classmethod
        def now(cls, tz=None):
            checks.append(tz)
            return datetime.now(tz) + timedelta(hours=2)

    def expire(*args, **kwargs):
        monkeypatch.setattr(native_search, "datetime", Expired)
        send(*args, **kwargs)

    monkeypatch.setattr(sidecar, "send_frame", expire)
    sender, receiver = socket.socketpair()
    with sender, receiver:
        assert main(installed.arguments(sender.fileno())) == 3
        sender.shutdown(socket.SHUT_WR)
        assert checks == [UTC] and not receiver.recv(1)


def test_operator_search_budget_starts_before_installation_open(
    installed: InstalledSearch, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runtime_operator, "monotonic", lambda: monotonic() - 3)
    monkeypatch.setattr(StorageAdministrationService, "__init__", lambda *a, **kw: pytest.fail("expired open"))
    sender, receiver = socket.socketpair()
    with sender, receiver:
        assert main(installed.arguments(sender.fileno())) == 3
        sender.shutdown(socket.SHUT_WR)
        assert not receiver.recv(1)


def test_search_does_not_wait_for_a_held_installation_lock(installed: InstalledSearch) -> None:
    with StorageAdministrationService(installed.installation) as administration:
        partition = administration.partition_path()
        control = administration.control_path()
    installed.configure(timeout_ms=250)

    def require_bounded_refusal(pool: ThreadPoolExecutor) -> None:
        sender, receiver = socket.socketpair()
        with sender, receiver:
            attempt = pool.submit(main, installed.arguments(sender.fileno()))
            assert attempt.result(timeout=0.75) == 3
            assert pool.submit(acquisition_deadline).result(timeout=0.75) is None
            sender.shutdown(socket.SHUT_WR)
            assert not receiver.recv(1)

    # Hold each lock until the attempt returns. On a regression the lock is
    # released before joining the worker, so the test itself cannot hang.
    with ThreadPoolExecutor(max_workers=1) as pool:
        for lock in (
            installed.installation / ".publication.lock",
            control.with_name(control.name + ".lock"),
            partition.with_name(partition.name + ".lock"),
        ):
            with locked_file(lock, exclusive=True, private=True):
                require_bounded_refusal(pool)
        [spool] = (installed.installation / "spool" / "managed").glob("store-*.sqlite3")
        for database in (control, partition, spool):
            with closing(sqlite3.connect(database, isolation_level=None)) as connection:
                connection.execute("PRAGMA locking_mode=EXCLUSIVE")
                connection.execute("BEGIN EXCLUSIVE")
                require_bounded_refusal(pool)
        installed.configure(timeout_ms=2000)
        assert pool.submit(installed.invoke).result(timeout=3).status == "evidence"
        assert pool.submit(acquisition_deadline).result(timeout=0.75) is None


def test_response_envelope_sizes_complete_escaped_messages(installed: InstalledSearch) -> None:
    request = json.loads(installed.request.read_bytes())
    request.pop("query")
    originals = ['Larch "A"\\bin\nCaf\u00e9', 'Larch "B"\\bin\tCaf\u00e9']
    with StorageAdministrationService(installed.installation) as administration:
        enrollment = ManagedHostEnrollment(administration)
        service = RuntimeSidecar.for_managed_installation(
            administration, credentials=enrollment.credentials, enrollment=enrollment,
            spool=open_managed_spool(administration),
        )
        for index, text in enumerate(originals):
            status, _ = service.handle_native_source_request(
                capture=True, bearer_token=installed.credential.read_text(), origin=None, host=None,
                body=json.dumps(dict(request, delivery_id=f"escaped-{index}", text=text)).encode(),
            )
            assert status == 200
    write_private_file(installed.request, json.dumps(dict(request, query="Larch")).encode())
    installed.configure(messages=2, response_bytes=1024)
    both = installed.invoke()
    assert isinstance(both, SearchPacket) and [m.text for m in both.messages] == originals
    assert 550 < len(both.model_dump_json().encode()) + 4 <= 1024
    installed.configure(response_bytes=550)
    one = installed.invoke()
    assert isinstance(one, SearchPacket) and len(one.messages) == 1
    assert one.messages[0].text in originals and "context_limited" in one.limitations
    assert len(one.model_dump_json().encode()) + 4 <= 550
    installed.configure(response_bytes=300)
    assert installed.invoke(3).status == "insufficient_budget"

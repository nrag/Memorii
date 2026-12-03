"""Prove authority-preserving history through the installed recovery operator."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import RetainedRecoveryTrust
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.stores.sqlite.private_storage import write_private_file


@pytest.mark.parametrize("history", ["ordinary", "unclassified", "changed-trust"])
def test_installed_operator_proves_only_ordinary_history(tmp_path: Path, history: str) -> None:
    root, custody_root = tmp_path / "installation", tmp_path / "custody"
    trust_file, key_file, cap_file = (tmp_path / name for name in ("trust.json", "recovery-key", "capability"))
    custody_root.mkdir(mode=0o700)
    recovery_key = b"K" * 32
    write_private_file(key_file, recovery_key)
    operator_command = [
        sys.executable, "-m", "memorii.tools.runtime_operator", "--installation-root", str(root),
        "--owner-principal", "operator", "--capability-file", str(cap_file), "recovery",
    ]
    media = [
        "--custody-root", str(custody_root), "--trust-file", str(trust_file), "--control-recovery-key-file", str(key_file),
    ]
    command = [*operator_command, "verify-ordinary", *media]
    with StorageAdministrationService(root) as service:
        service.initialize()
        capability = mint_owner_capability(service, "operator")
        write_private_file(cap_file, capability.capability_digest.encode("ascii"))
        operator = StorageAdministrationOperator(service)
        operator.change_mode(ModeChangeRequest(
            target_mode="read_only", expected_control_revision=service._control_state().control_revision,
            reason="register independent authority",
        ), capability=capability)
        signer = service._signer_key_id
        trust = RetainedRecoveryTrust(
            custody_id="operator-custody", installation_id=service._control_state().installation_id,
            repository_id=service._repository_id(), signer_key_id=signer,
            public_key_hex=service._signing.public_key_bytes(signer).hex(),
        )
        write_private_file(trust_file, trust.model_dump_json().encode())
        custody = trust.open_custody(custody_root)
        owner = ReadGrantRecoveryOwner(service, custody=custody, public_key=trust.public_key, recovery_key=recovery_key)
        owner.register(capability=capability)
        head = change_mode_with_recovery(owner, ModeChangeRequest(
            target_mode="active", expected_control_revision=service._control_state().control_revision,
            reason="exercise ordinary publisher under custody",
        ), operation_id="verify-ordinary", capability=capability)
        initial = subprocess.run(command, check=True, capture_output=True, timeout=30)
        initial_proof = json.loads(initial.stdout)
        publication = service.publish_memory_plane_batch((CanonicalMemoryRecord(
            memory_id="memory:authority-preserving", text="ordinary content",
            domain=MemoryDomain.TRANSCRIPT, status=CommitStatus.COMMITTED,
        ),))
        advanced = subprocess.run(command, check=True, capture_output=True, timeout=30)
        proof = json.loads(advanced.stdout)
        assert proof["publication_digest"] == publication.tuple_digest
        assert proof["journal_ordinal"] > initial_proof["journal_ordinal"]
        assert proof["anchor_digest"] == initial_proof["anchor_digest"]
        assert custody.current_sealed() == head
        assert b"ordinary content" not in advanced.stdout

        mode_arguments = [
            *operator_command[3:], "change-mode", *media, "--target-mode", "read_only", "--operation-id", "maintenance",
            "--expected-control-revision", str(service._control_state().control_revision), "--reason", "begin maintenance",
        ]
        if history == "ordinary":
            cut_after_effect = """
import os
import signal
import sys
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.tools.runtime_operator import main
def cut(*args, **kwargs):
    os.kill(os.getpid(), signal.SIGKILL)
ReadGrantRecoveryOwner._retain_bundle = cut
raise SystemExit(main(sys.argv[1:]))
"""
            cut = subprocess.run([sys.executable, "-c", cut_after_effect, *mode_arguments], check=False, capture_output=True, timeout=30)
            assert cut.returncode == -9, cut.stderr
            assert custody.current().payload.state == "pending"
            completed = subprocess.run([*operator_command[:3], *mode_arguments], check=False, capture_output=True, timeout=30)
            assert completed.returncode == 0, completed.stderr
            sealed = json.loads(completed.stdout)["payload"]["anchor"]
            assert sealed["publication_digest"] == publication.tuple_digest
            assert service._control_state().mode == "read_only"
            assert custody.current_sealed() != head
            return

        if history == "changed-trust":
            entry, = service._control.list_trust_entries()
            service._control.install_trust_entry(entry.model_copy(update={"lifecycle": "retired"}))
        else:
            # A valid signed control entry is still insufficient to prove an ordinary write.
            with service.verified_operation_context() as (_, current):
                service._control.write_publication_state(
                    current.repository_id, current, service._journal_entry(operation="mode_changed"),
                )
        refused = subprocess.run(command, check=False, capture_output=True, timeout=30)
        assert refused.returncode == 3
        assert not refused.stdout
        assert b"needs_reconciliation" in refused.stderr
        assert custody.current_sealed() == head
        rejected_mode = subprocess.run([*operator_command[:3], *mode_arguments], check=False, capture_output=True, timeout=30)
        assert rejected_mode.returncode == 3
        assert not rejected_mode.stdout
        assert custody.current_sealed() == head

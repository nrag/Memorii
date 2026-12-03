"""Derived authority stays separate from an owner's native enrollment."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_memory_authority import (
    NativeMemoryAuthority,
    NativeMemoryAuthorityError,
    NativeMemoryDeploymentRequest,
)
from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
from memorii.core.storage_administration.operator import mint_owner_capability
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.stores.sqlite.private_storage import read_private_file, write_private_file


def test_native_memory_requires_its_own_current_recipient_grant(tmp_path: Path) -> None:
    with StorageAdministrationService(tmp_path / "installation") as administration:
        administration.initialize()
        owner = mint_owner_capability(administration, "owner:test")
        enroll = ManagedHostEnrollment(administration)
        earlier = NativeSourceScope(kind="pi", session_id="earlier")
        fresh = NativeSourceScope(kind="pi", session_id="fresh")
        expires_at = datetime.now(UTC) + timedelta(hours=1)
        profile = NativeCaptureProfile(agent_id="agent:task", language="en")
        earlier_receipt = enroll.enroll(
            HostEnrollmentRequest(
                operation_id="prepare-earlier", principal="project-owner", source=earlier,
                expires_at=expires_at, goal="Track current project ownership", native_capture_profile=profile,
            ), capability=owner, credential_file=tmp_path / "earlier",
        )
        task_id = earlier_receipt.task_id
        fresh_receipt = enroll.enroll(
            HostEnrollmentRequest(
                operation_id="prepare-fresh", principal="project-owner", source=fresh,
                expires_at=expires_at, task_id=task_id, native_capture_profile=profile,
            ), capability=owner, credential_file=tmp_path / "fresh",
        )
        other = NativeSourceScope(kind="pi", session_id="unrelated")
        other_file = tmp_path / "unrelated"
        enroll.enroll(
            HostEnrollmentRequest(
                operation_id="prepare-other", principal="other-owner", source=other,
                expires_at=expires_at, goal="Track a different project", native_capture_profile=profile,
            ), capability=owner, credential_file=other_file,
        )
        credential = enroll.credentials.credential_for((tmp_path / "fresh").read_text())
        other_credential = enroll.credentials.credential_for(other_file.read_text())
        assert credential is not None and other_credential is not None
        authority = NativeMemoryAuthority(administration)
        request = NativeMemoryDeploymentRequest(
            principal="project-owner", agent_id=profile.agent_id, task_id=task_id, expires_at=expires_at,
        )
        deployment = authority.configure(request, capability=owner)
        assert authority.configure(request, capability=owner) == deployment
        earlier_grant = authority.issue(earlier_receipt.command_grant_id, ("process", "recall"), capability=owner)
        with (
            administration.verified_operation_context() as verified,
            pytest.raises(NativeMemoryAuthorityError, match="current native memory grant"),
        ):
            authority.resolve_in_fence(credential, task_id, fresh, *verified)
        fresh_grant = authority.issue(fresh_receipt.command_grant_id, ("recall",), capability=owner)
        assert fresh_grant.grant_id != earlier_grant.grant_id
        with administration.verified_operation_context() as verified:
            assert authority.resolve_in_fence(credential, task_id, fresh, *verified) == fresh_grant
            with pytest.raises(NativeMemoryAuthorityError, match="current native memory grant"):
                authority.resolve_in_fence(credential, task_id, earlier, *verified)
            with pytest.raises(NativeMemoryAuthorityError, match="current native memory grant"):
                authority.resolve_in_fence(credential, task_id, fresh, *verified, permission="process")
            with pytest.raises(NativeMemoryAuthorityError, match="outside the enrolled task"):
                authority.resolve_in_fence(other_credential, task_id, other, *verified)

        signed_file = (
            administration.installation_root / "control" / "native-memory-authority"
            / f"grant-{fresh_grant.grant_id.split(':')[1]}.json"
        )
        signed = read_private_file(signed_file, limit=16 << 10)
        unsafe = json.loads(signed)
        unsafe["payload"]["permissions"] = ["process", "recall"]
        write_private_file(signed_file, json.dumps(unsafe).encode())
        with (
            administration.verified_operation_context() as verified,
            pytest.raises(NativeMemoryAuthorityError, match="signature"),
        ):
            authority.resolve_in_fence(credential, task_id, fresh, *verified)
        duplicate_signature = b'{"signature":' + json.dumps(unsafe["signature"]).encode() + b"," + signed[1:]
        write_private_file(signed_file, duplicate_signature)
        with (
            administration.verified_operation_context() as verified,
            pytest.raises(NativeMemoryAuthorityError, match="native memory authority is invalid"),
        ):
            authority.resolve_in_fence(credential, task_id, fresh, *verified)
        write_private_file(signed_file, signed)
        assert authority.revoke(fresh_grant.grant_id, capability=owner).revoked
        # Replaying the original signed positive grant cannot roll back its epoch.
        write_private_file(signed_file, signed)
        with (
            administration.verified_operation_context() as verified,
            pytest.raises(NativeMemoryAuthorityError, match="current native memory grant"),
        ):
            authority.resolve_in_fence(credential, task_id, fresh, *verified)
        with pytest.raises(NativeMemoryAuthorityError, match="already issued or revoked"):
            authority.issue(fresh_receipt.command_grant_id, ("recall",), capability=owner)

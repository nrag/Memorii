from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.grant_registry import GrantRegistryError
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_preference_authority import (
    NativePreferenceAuthority,
    NativePreferenceAuthorityError,
    NativePreferenceGrantRequest,
)
from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
from memorii.core.storage_administration.operator import mint_owner_capability
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.core.user_context.preferences import PreferenceHolderAuthority


def test_native_preference_grants_bind_holder_chat_and_revocation(tmp_path: Path) -> None:
    with StorageAdministrationService(tmp_path / "installation") as administration:
        administration.initialize()
        owner = mint_owner_capability(administration, "owner")
        enrollment = ManagedHostEnrollment(administration)
        expiry = datetime.now(UTC) + timedelta(hours=1)
        earlier = NativeSourceScope(kind="pi", session_id="earlier")
        fresh = NativeSourceScope(kind="pi", session_id="fresh")
        holder = PreferenceHolderAuthority(holder_user_id="user:a", primary_agent_id="agent:a")
        profile = NativeCaptureProfile(agent_id=holder.primary_agent_id, language="en")
        a = enrollment.enroll(
            HostEnrollmentRequest(
                operation_id="earlier", principal=holder.holder_user_id, goal="Remember a confirmed preference",
                source=earlier, expires_at=expiry, native_capture_profile=profile,
            ),
            capability=owner, credential_file=tmp_path / "earlier-secret",
        )
        b = enrollment.enroll(
            HostEnrollmentRequest(
                operation_id="fresh", principal=holder.holder_user_id, task_id=a.task_id,
                source=fresh, expires_at=expiry, native_capture_profile=profile,
            ),
            capability=owner, credential_file=tmp_path / "fresh-secret",
        )
        preference = NativePreferenceAuthority(administration)
        read = NativePreferenceGrantRequest(command_grant_id=b.command_grant_id, holder=holder, permissions=("preference_read",))
        fresh_credential = IssuedCredential(principal=holder.holder_user_id, credential_id=b.credential_id)
        with (
            administration.verified_operation_context() as verified,
            pytest.raises(NativePreferenceAuthorityError, match="preference grant is unavailable"),
        ):
            preference.resolve_in_fence(fresh_credential, a.task_id, fresh, "preference_read", *verified)

        with pytest.raises(NativePreferenceAuthorityError, match="holder's exact enrolled chat"):
            preference.issue(read.model_copy(update={
                "holder": holder.model_copy(update={"holder_user_id": "user:b"}),
            }), capability=owner)
        with administration.verified_operation_context() as (state, publication):
            planned = preference._plan_grant(read, state=state, publication=publication)
            planned_path = preference._file(planned.grant_id)
            assert preference._load(planned_path) is None
            planned_bytes = preference._signed_payload(planned)
        grant = preference.issue(read, capability=owner)
        assert grant == planned
        assert planned_path.read_bytes() == planned_bytes
        assert preference.issue(read, capability=owner) == grant
        with administration.verified_operation_context() as verified:
            resolved = preference.resolve_in_fence(fresh_credential, a.task_id, fresh, "preference_read", *verified)
            assert resolved.grant_id == grant.grant_id and resolved.holder_authority == holder
            with pytest.raises(NativePreferenceAuthorityError):
                preference.resolve_in_fence(fresh_credential, a.task_id, earlier, "preference_read", *verified)
            with pytest.raises(NativePreferenceAuthorityError):
                preference.resolve_in_fence(fresh_credential, a.task_id, fresh, "preference_confirm", *verified)

        assert preference.revoke(grant.grant_id, capability=owner) == 2
        assert preference.revoke(grant.grant_id, capability=owner) == 2
        with administration.verified_operation_context() as verified, pytest.raises(GrantRegistryError, match="stale_grant"):
            preference.resolve_in_fence(fresh_credential, a.task_id, fresh, "preference_read", *verified)

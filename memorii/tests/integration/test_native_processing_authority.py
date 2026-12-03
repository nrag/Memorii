"""Exercise purpose separation against real enrolled commands and canonical grant rows."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.grant_registry import GrantEpochRegistry
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_memory_authority import (
    NativeMemoryAuthority,
    NativeMemoryAuthorityError,
    NativeMemoryDeploymentRequest,
)
from memorii.core.harness_state.native_memory_submission import activate_native_memory_processing
from memorii.core.harness_state.native_processing_authority import NativeProcessingAuthority
from memorii.core.harness_state.write_authority import (
    NativeCaptureProfile,
    NativeLocalProjectProducerProfile,
    NativeSourceScope,
)
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.semantic_ingestion.catalog_authority import ThreePredicateSeedCatalogAuthorityRepository
from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
from memorii.core.storage_administration.operator import mint_owner_capability
from memorii.core.storage_administration.revoked_identity_view import RevokedIdentities, RevokedIdentityView
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.stores.sqlite.private_storage import write_private_file


def test_processing_epoch_is_distinct_and_requires_exact_canonical_grants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject_history_replay(*_args: object) -> None:
        pytest.fail("a signed provider-grant lookup must only read its exact current records")

    expiry = datetime.now(UTC) + timedelta(hours=1)
    source = NativeSourceScope(kind="pi", session_id="producer")
    profile = NativeCaptureProfile(
        agent_id="agent:local", language="en",
        local_producer=NativeLocalProjectProducerProfile(
            mode="local_project_assertions_v1",
            catalog_digest=ThreePredicateSeedCatalogAuthorityRepository().resolve_base().catalog_digest,
        ),
    )
    with StorageAdministrationService(tmp_path / "installation") as administration:
        administration.initialize()
        capability = mint_owner_capability(administration, "owner:test")
        enrolled = ManagedHostEnrollment(administration).enroll(
            HostEnrollmentRequest(
                operation_id="processing-authority", principal="holder", source=source, goal="Track owners",
                expires_at=expiry, native_capture_profile=profile,
            ),
            capability=capability, credential_file=tmp_path / "bearer",
        )
        native = NativeMemoryAuthority(administration)
        native.configure(
            NativeMemoryDeploymentRequest(
                task_id=enrolled.task_id, principal="holder", agent_id=profile.agent_id, expires_at=expiry,
            ),
            capability=capability,
        )
        legacy_grant = native.issue(enrolled.command_grant_id, ("process", "recall"), capability=capability)
        revoked = RevokedIdentityView(RevokedIdentities())
        # This focused test exercises scope and epoch checks. The replacement
        # rehearsal independently authenticates the actual seal and lease.
        witness = SimpleNamespace(
            administration=administration, has_native_processing_writer=True, has_recovered_semantics=True,
            _holds_current_lease=lambda: True,
            require_active_native_writer_in_fence=lambda *_: revoked,
        )
        processing = NativeProcessingAuthority(administration, live_recovery=cast(LiveRecoveryAuthority, witness))
        credential = IssuedCredential(principal="holder", credential_id=legacy_grant.credential_id)
        with administration.verified_operation_context() as (state, publication):
            command = native._resolve_command(credential, enrolled.task_id, state, publication)
            with pytest.raises(NativeMemoryAuthorityError, match="canonical|provider grants"):
                processing._plan_grant(enrolled.command_grant_id, state=state, publication=publication)
            with pytest.raises(NativeMemoryAuthorityError, match="current native processing grant"):
                processing.resolve_in_fence(command, enrolled.task_id, state, publication)
        activate_native_memory_processing(administration, capability=capability, grant=legacy_grant)
        with administration.verified_operation_context() as (state, publication), monkeypatch.context() as lookup:
            lookup.setattr(SqliteMemoryPlaneStore, "_ensure_validated_chain", reject_history_replay)
            issued = processing._plan_grant(enrolled.command_grant_id, state=state, publication=publication)
            assert issued.grant_id != legacy_grant.grant_id
            write_private_file(processing._root / processing._grant_file(issued.grant_id), processing._signed_payload(issued), exclusive=True)
            assert processing.resolve_in_fence(command, enrolled.task_id, state, publication) == issued
            wrong_scope = command.model_copy(update={"native_source": NativeSourceScope(kind="pi", session_id="other")})
            with pytest.raises(NativeMemoryAuthorityError, match="current native processing grant"):
                processing.resolve_in_fence(wrong_scope, enrolled.task_id, state, publication)
            registry = GrantEpochRegistry(administration.installation_root / "control" / "grants")
            registry.revoke(issued.grant_id, reason="revoke processing only")
            with pytest.raises(NativeMemoryAuthorityError, match="current native processing grant"):
                processing.resolve_in_fence(command, enrolled.task_id, state, publication)
            assert native.resolve_in_fence(credential, enrolled.task_id, source, state, publication) == legacy_grant

"""Signed native observation join for the canonical preference owner."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import pytest
from memorii.core.harness_state.consumer import ManagedSpoolEntry
from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_memory_preferences import (
    NativePreferenceCandidateRequest,
    NativePreferenceConfirmationRequest,
    NativePreferencePermission,
    NativePreferenceReadRequest,
    NativePreferenceService,
    ResolvedNativePreferenceGrant,
)
from memorii.core.harness_state.native_sources import NativeSourceCaptureRequest, NativeSourceService
from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
from memorii.core.memory_evolution.models import EntityType
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.persistence.runtime_api import RuntimeCommandError
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool, register_managed_spool
from memorii.core.storage_administration.operator import mint_owner_capability
from memorii.core.storage_administration.revoked_identity_view import RevokedIdentities, RevokedIdentityView
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.core.user_context import (
    ConfirmedPreferenceUnavailable,
    PreferenceDelegationRepository,
    PreferenceHolderAuthority,
    new_preference_delegation,
    preference_candidate_sentence,
    preference_confirmation_sentence,
    preference_delegation_sentence,
)


@pytest.mark.parametrize("host", ("pi", "openclaw"))
def test_native_preference_uses_separate_signed_evidence_and_recipient_authority(
    tmp_path: Path,
    host: Literal["pi", "openclaw"],
) -> None:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as administration:
        administration.initialize()
        capability = mint_owner_capability(administration, "owner:test")
        register_managed_spool(administration, capability=capability, initializing=True)
        enrollments = ManagedHostEnrollment(administration)
        expiry = datetime.now(UTC) + timedelta(minutes=30)
        holder = PreferenceHolderAuthority(holder_user_id="user:local", primary_agent_id="agent:primary")
        original = NativeSourceScope(kind=host, session_id="first-chat")
        recipient = NativeSourceScope(kind=host, session_id="fresh-chat")

        def enroll(
            scope: NativeSourceScope, *, agent: str, task_id: str | None = None
        ) -> tuple[str, IssuedCredential, str]:
            credential_path = tmp_path / scope.session_id
            receipt = enrollments.enroll(
                HostEnrollmentRequest(
                    operation_id=scope.session_id,
                    principal=holder.holder_user_id,
                    source=scope,
                    goal="Remember tutoring priorities" if task_id is None else None,
                    task_id=task_id,
                    expires_at=expiry,
                    native_capture_profile=NativeCaptureProfile(agent_id=agent, language="en"),
                ),
                capability=capability,
                credential_file=credential_path,
            )
            secret = credential_path.read_text()
            credential = enrollments.credentials.credential_for(secret)
            assert credential is not None
            return secret, credential, receipt.task_id

        secret, writer, task_id = enroll(original, agent=holder.primary_agent_id)
        _, reader, _ = enroll(recipient, agent="agent:delegate", task_id=task_id)
        scopes = {
            writer.credential_id: (
                original,
                holder.primary_agent_id,
                {"preference_candidate", "preference_confirm", "preference_read"},
            ),
            reader.credential_id: (recipient, "agent:delegate", {"preference_read"}),
        }
        sampled_permissions: list[str] = []
        change_before_publication = False

        def resolve(
            credential: IssuedCredential,
            requested_task: str,
            source: NativeSourceScope,
            permission: NativePreferencePermission,
            state: InstallationControlState,
            publication: RuntimePublicationState,
        ) -> ResolvedNativePreferenceGrant:
            del state
            scope = scopes.get(credential.credential_id)
            if scope is None or requested_task != task_id or scope[0] != source or permission not in scope[2]:
                raise RuntimeCommandError("denied: current test permission unavailable")
            sampled_permissions.append(permission)
            return ResolvedNativePreferenceGrant(
                grant_id=credential.credential_id,
                grant_epoch=2 if change_before_publication and len(sampled_permissions) > 1 else 1,
                installation_id=publication.installation_id,
                repository_id=publication.repository_id,
                generation_id=publication.data_generation_id,
                task_id=requested_task,
                source=scope[0],
                principal=credential.principal,
                credential_id=credential.credential_id,
                agent_id=scope[1],
                holder_authority=holder,
                permission=permission,
                expires_at=expiry,
            )

        def resolve_topic(
            *,
            canonical_entity_id: str,
            asserted_type: str,
            normalized_alias_key: str,
            expected_fact_scope: str,
        ) -> bool:
            return (canonical_entity_id, asserted_type, normalized_alias_key, expected_fact_scope) == (
                "topic:tutoring",
                EntityType.PRODUCT_SERVICE.value,
                "weekend tutoring",
                "user:user:local",
            )

        service = NativePreferenceService(administration, resolve_permission=resolve, resolve_topic=resolve_topic)
        spool = open_managed_spool(administration)
        capture_owner = NativeSourceService(
            administration, enrollments.credentials, spool, None, enrollment=enrollments
        )

        def capture(delivery_id: str, text: str) -> ManagedSpoolEntry:
            receipt = capture_owner.capture(
                secret,
                NativeSourceCaptureRequest(
                    task_id=task_id,
                    source=original,
                    delivery_id=delivery_id,
                    text=text,
                ),
            )
            assert receipt.operation_origin is not None
            entry = spool.find(receipt.operation_origin)
            assert entry is not None and entry.state == "committed"
            return entry

        def read(
            credential: IssuedCredential, source: NativeSourceScope, *, denied_sources: frozenset[str] = frozenset()
        ):
            with administration.verified_operation_context() as context:
                return service.read_in_fence(
                    credential,
                    NativePreferenceReadRequest(
                        task_id=task_id,
                        source=source,
                        canonical_topic_id="topic:tutoring",
                        preference_key="priority",
                    ),
                    *context,
                    revoked=RevokedIdentityView(RevokedIdentities(sources=denied_sources)),
                )

        assert read(writer, original) is None
        request = NativePreferenceCandidateRequest(
            task_id=task_id,
            source=original,
            canonical_topic_id="topic:tutoring",
            topic_type="ProductService",
            topic_quote="Weekend Tutoring",
            preference_key="priority",
            value="Saturday morning",
            evidence_start=4,
        )
        assertion = preference_candidate_sentence(
            topic_quote=request.topic_quote,
            preference_key=request.preference_key,
            value=request.value,
        )
        original_entry = capture("assertion", "OK. " + assertion)
        with pytest.raises(RuntimeCommandError, match="statement is absent"):
            service.create_candidate(writer, original_entry, request.model_copy(update={"value": "Sunday"}))
        with pytest.raises(RuntimeCommandError, match="authority or evidence"):
            service.create_candidate(
                writer, original_entry, request.model_copy(update={"canonical_topic_id": "topic:other"})
            )
        with pytest.raises(RuntimeCommandError, match="authority or evidence"):
            service.create_candidate(writer, original_entry.model_copy(update={"state": "pending"}), request)
        sampled_permissions.clear()
        change_before_publication = True
        with pytest.raises(RuntimeCommandError, match="authority or evidence"):
            service.create_candidate(writer, original_entry, request)
        change_before_publication = False
        assert sampled_permissions == ["preference_candidate", "preference_candidate"]
        assert read(writer, original) is None

        candidate = service.create_candidate(writer, original_entry, request)
        assert candidate is not None and candidate.state == "candidate"
        assert service.create_candidate(writer, original_entry, request) == candidate
        # Earlier heads do not have a bounded confirmation pointer. The
        # transport must treat an unresolved head as unavailable, not empty.
        with pytest.raises(ConfirmedPreferenceUnavailable, match="no verified confirmation pointer"):
            read(writer, original)

        confirmation = NativePreferenceConfirmationRequest(
            task_id=task_id,
            source=original,
            preference_id=candidate.preference_id,
            value=candidate.value,
            preference_key=candidate.preference_key,
            assertion_source_digest=candidate.source_digest,
            evidence_start=0,
        )
        approval = preference_confirmation_sentence(
            topic_id=candidate.canonical_topic_id,
            preference_key=candidate.preference_key,
            value=candidate.value,
            source_digest=candidate.source_digest,
        )
        with pytest.raises(RuntimeCommandError, match="authority or evidence"):
            service.confirm(writer, original_entry, confirmation)
        approval_entry = capture("separate-approval", approval)
        with pytest.raises(RuntimeCommandError, match="authority or evidence"):
            service.confirm(
                writer, approval_entry, confirmation.model_copy(update={"assertion_source_digest": "a" * 64})
            )
        completed = service.confirm(writer, approval_entry, confirmation)
        assert completed is not None and completed.state == "confirmed"
        assert service.confirm(writer, approval_entry, confirmation) == completed
        selected = read(writer, original)
        assert selected is not None and selected.present().value == "Saturday morning"
        assert assertion not in selected.present().model_dump_json()
        assert approval not in selected.present().model_dump_json()
        assert selected.present().assertion_source_id != selected.present().confirmation_source_id
        for source_id in (selected.present().assertion_source_id, selected.present().confirmation_source_id):
            assert read(writer, original, denied_sources=frozenset({source_id})) is None
        with pytest.raises(RuntimeCommandError, match="authority or evidence"):
            read(reader, recipient)
        with pytest.raises(RuntimeCommandError, match="current test permission"):
            read(reader, original)

        delegate_statement = preference_delegation_sentence(delegated_agent_id="agent:delegate", state="active")
        delegation_entry = capture("delegate", delegate_statement)
        with administration.verified_operation_context() as context:
            from memorii.core.harness_state.native_source_release import native_source_release_coordinates

            _, delegate_fence, _ = native_source_release_coordinates(administration, delegation_entry, *context)
        delegations = PreferenceDelegationRepository(
            MemoryPlaneService(
                record_store=PublishedMemoryPlaneStore(
                    administration,
                    administration.memory_plane_store(),
                )
            )
        )
        delegation = new_preference_delegation(
            holder_user_id=holder.holder_user_id,
            primary_agent_id=holder.primary_agent_id,
            delegated_agent_id="agent:delegate",
            state="active",
            occurred_at=datetime.now(UTC),
            evidence=(delegate_fence.source_id, delegate_fence.source_digest, 0, len(delegate_statement)),
        )
        delegations.write(delegation, previous=None)
        fresh = read(reader, recipient)
        assert fresh is not None and fresh.present() == selected.present()
        assert fresh.delegation == delegation
        with pytest.raises(RuntimeCommandError, match="authority or evidence"):
            read(reader, recipient, denied_sources=frozenset({delegate_fence.source_id}))

"""Confirm a preference under exact registered native write custody."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from memorii.core.harness_state.consumer import ManagedSpoolEntry
from memorii.core.harness_state.grant_registry import GrantRegistryError
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_memory_preferences import (
    NativePreferenceCandidateRequest,
    NativePreferenceConfirmationRequest,
    NativePreferencePermissionResolver,
    NativePreferenceReadRequest,
    NativePreferenceService,
)
from memorii.core.harness_state.native_preference_authority import (
    NativePreferenceAuthority,
    NativePreferenceAuthorityError,
    NativePreferenceGrantRequest,
)
from memorii.core.harness_state.native_sources import NativeSourceCaptureRequest, NativeSourceService
from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
from memorii.core.persistence.runtime_api import RuntimeCommandError
from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool, register_managed_spool
from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
from memorii.core.storage_administration.native_memory_recovery import (
    issue_native_preference_recall_with_recovery,
    issue_native_preference_writer_with_recovery,
)
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody, PendingRecoveryHead
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService
from memorii.core.user_context.preferences import (
    PreferenceHolderAuthority,
    preference_candidate_sentence,
    preference_confirmation_sentence,
)


def _topic(
    *, canonical_entity_id: str, asserted_type: str, normalized_alias_key: str, expected_fact_scope: str,
) -> bool:
    return (canonical_entity_id, asserted_type, normalized_alias_key, expected_fact_scope) == (
        "topic:tutoring", "product_service", "weekend tutoring", "user:user:local",
    )


def test_registered_candidate_and_confirmation_hold_custody_through_compare_and_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    with StorageAdministrationService(tmp_path / "installation", use_registered_writers=True) as administration:
        administration.initialize()
        capability = mint_owner_capability(administration, "owner:test")
        register_managed_spool(administration, capability=capability, initializing=True)
        spool = open_managed_spool(administration)
        enrollment = ManagedHostEnrollment(administration)
        original = NativeSourceScope(kind="pi", session_id="original")
        fresh = NativeSourceScope(kind="openclaw", session_id="fresh")
        expiry = datetime.now(UTC) + timedelta(hours=1)
        holder = PreferenceHolderAuthority(holder_user_id="user:local", primary_agent_id="agent:local")
        profile = NativeCaptureProfile(agent_id=holder.primary_agent_id, language="en")
        original_file, fresh_file = tmp_path / "original", tmp_path / "fresh"
        writer = enrollment.enroll(HostEnrollmentRequest(
            operation_id="enroll-writer", principal=holder.holder_user_id, source=original,
            expires_at=expiry, goal="Remember a confirmed preference", native_capture_profile=profile,
        ), capability=capability, credential_file=original_file)
        reader = enrollment.enroll(HostEnrollmentRequest(
            operation_id="enroll-reader", principal=holder.holder_user_id, source=fresh,
            expires_at=expiry, task_id=writer.task_id, native_capture_profile=profile,
        ), capability=capability, credential_file=fresh_file)
        writer_secret = original_file.read_text()
        writer_credential = enrollment.credentials.credential_for(writer_secret)
        reader_credential = enrollment.credentials.credential_for(fresh_file.read_text())
        assert writer_credential is not None and reader_credential is not None
        StorageAdministrationOperator(administration).change_mode(ModeChangeRequest(
            target_mode="read_only", expected_control_revision=administration._control_state().control_revision,
            reason="Register independent authority",
        ), capability=capability)
        retained = tmp_path / "custody"
        retained.mkdir(mode=0o700)
        public_key = administration._signing.public_key_bytes(administration._signer_key_id)
        custody = IndependentRecoveryCustody(
            retained, custody_id="retained", installation_id=administration._control_state().installation_id,
            repository_id=administration._repository_id(), trusted_public_keys={administration._signer_key_id: public_key},
        )
        owner = ReadGrantRecoveryOwner(administration, custody=custody, public_key=public_key, recovery_key=b"t" * 32)
        owner.register(capability=capability)
        change_mode_with_recovery(owner, ModeChangeRequest(
            target_mode="active", expected_control_revision=administration._control_state().control_revision,
            reason="Activate current enrolled native source",
        ), operation_id="enter-active", capability=capability)

        writer_request = NativePreferenceGrantRequest(
            command_grant_id=writer.command_grant_id, holder=holder,
            permissions=("preference_candidate", "preference_confirm"),
        )
        original_custody = LiveRecoveryAuthority.acquire(owner, capability=capability)

        def interrupt_before_seal(*_args: object, **_kwargs: object) -> None:
            raise OSError("preference grant effect interrupted before custody seal")

        with monkeypatch.context() as interrupted:
            interrupted.setattr(IndependentRecoveryCustody, "_seal_locked", interrupt_before_seal)
            with pytest.raises(OSError, match="before custody seal"):
                issue_native_preference_writer_with_recovery(
                    owner, writer_request, operation_id="seal-writer", capability=capability,
                )
        assert isinstance(custody.current().payload, PendingRecoveryHead)
        with pytest.raises(StorageAdministrationError, match="retired"), original_custody.lease():
            pytest.fail("a pending writer effect must not authorize serving")
        writer_grant = issue_native_preference_writer_with_recovery(
            owner, writer_request, operation_id="seal-writer", capability=capability,
        )
        issue_native_preference_recall_with_recovery(owner, NativePreferenceGrantRequest(
            command_grant_id=reader.command_grant_id, holder=holder, permissions=("preference_read",),
        ), operation_id="seal-reader", capability=capability)
        live = LiveRecoveryAuthority.acquire(owner, capability=capability)
        writes = NativePreferenceAuthority(administration, live_recovery=live, write_capability=capability)
        reads = NativePreferenceAuthority(administration, live_recovery=live)
        capture = NativeSourceService(administration, enrollment.credentials, spool, None, enrollment=enrollment, live_recovery=live)

        def capture_evidence(delivery_id: str, text: str) -> ManagedSpoolEntry:
            with live.lease():
                receipt = capture.capture(writer_secret, NativeSourceCaptureRequest(
                    task_id=writer.task_id, source=original, delivery_id=delivery_id, text=text,
                ))
            assert receipt.operation_origin is not None
            entry = spool.find(receipt.operation_origin)
            assert entry is not None and entry.state == "committed"
            return entry

        def service(resolve_permission: NativePreferencePermissionResolver) -> NativePreferenceService:
            return NativePreferenceService(administration, resolve_permission=resolve_permission, resolve_topic=_topic, live_recovery=live)

        request = NativePreferenceCandidateRequest(
            task_id=writer.task_id, source=original, canonical_topic_id="topic:tutoring",
            topic_type="ProductService", topic_quote="Weekend Tutoring", preference_key="priority",
            value="Saturday morning", evidence_start=0,
        )
        asserted = capture_evidence("assertion", preference_candidate_sentence(
            topic_quote=request.topic_quote, preference_key=request.preference_key, value=request.value,
        ))
        expired_at = datetime.now(UTC) - timedelta(minutes=1)
        expired = capture_evidence("expired", preference_candidate_sentence(
            topic_quote=request.topic_quote, preference_key=request.preference_key, value=request.value,
            valid_until=expired_at,
        ))
        with pytest.raises(RuntimeCommandError, match="authority or evidence"):
            service(writes.resolve_in_fence).create_candidate(
                writer_credential, expired, request.model_copy(update={"valid_until": expired_at}),
            )
        with pytest.raises(NativePreferenceAuthorityError, match="write requires its owner"):
            service(reads.resolve_in_fence).create_candidate(writer_credential, asserted, request)
        with pytest.raises(NativePreferenceAuthorityError, match="grant is unavailable"):
            service(writes.resolve_in_fence).create_candidate(
                reader_credential, asserted, request.model_copy(update={"source": fresh}),
            )

        evidence_checks = 0

        def fail_at_publication(*args, **kwargs):
            nonlocal evidence_checks
            result = writes.resolve_in_fence(*args, **kwargs)
            evidence_checks += 1
            return result if evidence_checks == 1 else result.model_copy(update={"grant_epoch": 2})

        before = administration.acquire_verified_snapshot()
        with pytest.raises(RuntimeCommandError, match="authority or evidence"):
            service(fail_at_publication).create_candidate(writer_credential, asserted, request)
        assert evidence_checks == 2
        assert administration.acquire_verified_snapshot().tuple_digest == before.tuple_digest

        preference_service = service(writes.resolve_in_fence)
        candidate = preference_service.create_candidate(writer_credential, asserted, request)
        assert candidate is not None and candidate.state == "candidate"
        confirmation = NativePreferenceConfirmationRequest(
            task_id=writer.task_id, source=original, preference_id=candidate.preference_id, value=candidate.value,
            preference_key=candidate.preference_key, assertion_source_digest=candidate.source_digest, evidence_start=0,
        )
        with pytest.raises(RuntimeCommandError, match="authority or evidence"):
            preference_service.confirm(writer_credential, asserted, confirmation)
        approved = capture_evidence("approval", preference_confirmation_sentence(
            topic_id=candidate.canonical_topic_id, preference_key=candidate.preference_key,
            value=candidate.value, source_digest=candidate.source_digest,
        ))
        confirmed = preference_service.confirm(writer_credential, approved, confirmation)
        assert confirmed is not None and confirmed.state == "confirmed"
        assert preference_service.confirm(writer_credential, approved, confirmation) == confirmed

        read_request = NativePreferenceReadRequest(
            task_id=writer.task_id, source=fresh, canonical_topic_id=candidate.canonical_topic_id,
            preference_key=candidate.preference_key,
        )
        with live.lease(), administration.verified_operation_context() as context:
            selected = service(reads.resolve_in_fence).read_in_fence(reader_credential, read_request, *context)
            assert selected is not None and selected.present().value == "Saturday morning"
            assert selected.present().assertion_source_id != selected.present().confirmation_source_id

        owner.revoke(writer_grant.grant_id, operation_id="revoke-writer", capability=capability, allow_active=True)
        with pytest.raises(StorageAdministrationError, match="retired"):
            preference_service.confirm(writer_credential, approved, confirmation)
        renewed = LiveRecoveryAuthority.acquire(owner, capability=capability)
        current = NativePreferenceAuthority(administration, live_recovery=renewed, write_capability=capability)
        renewed_service = NativePreferenceService(
            administration, resolve_permission=current.resolve_in_fence, resolve_topic=_topic, live_recovery=renewed,
        )
        with pytest.raises(GrantRegistryError, match="stale_grant"):
            renewed_service.confirm(writer_credential, approved, confirmation)
        with renewed.lease(), administration.verified_operation_context() as context:
            unaffected = renewed_service.read_in_fence(reader_credential, read_request, *context)
            assert unaffected == selected

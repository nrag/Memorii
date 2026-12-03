"""Prove recall-only issuance is exposed only by its exact active custody seal."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_memory_authority import (
    NativeMemoryAuthority,
    NativeMemoryDeploymentRequest,
    NativeMemoryGrant,
)
from memorii.core.harness_state.native_memory_recall import NativeMemoryRecall, NativeMemoryRecallRequest
from memorii.core.harness_state.native_memory_submission import (
    activate_native_memory_processing,
    submit_native_observation_fact,
)
from memorii.core.harness_state.native_sources import NativeSourceCaptureRequest, NativeSourceService
from memorii.core.harness_state.sidecar import RuntimeSidecar, serve_loopback
from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool, register_managed_spool
from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
from memorii.core.storage_administration.native_memory_recovery import issue_native_memory_recall_with_recovery
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    SealedRecoveryHead,
)
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.domain.enums import CommitStatus, MemoryDomain
from tests.support.recovered_native_capture import _post

_ROUTE = "/v1/runtime/memory/recall"


def test_pending_recall_grant_recovers_and_retires_the_old_listener(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with StorageAdministrationService(tmp_path / "installation", use_registered_writers=True) as service:
        service.initialize()
        capability = mint_owner_capability(service, "operator:test")
        register_managed_spool(service, capability=capability, initializing=True)
        spool = open_managed_spool(service)
        enrollment = ManagedHostEnrollment(service)
        earlier = NativeSourceScope(kind="pi", session_id="producer")
        recipient = NativeSourceScope(kind="openclaw", session_id="recipient")
        profile = NativeCaptureProfile(agent_id="agent:local", language="en")
        expires = datetime.now(UTC) + timedelta(hours=1)
        earlier_file, recipient_file = tmp_path / "producer", tmp_path / "recipient"
        producer = enrollment.enroll(HostEnrollmentRequest(
            operation_id="enroll-producer", principal="project-owner", source=earlier,
            expires_at=expires, goal="Track current project ownership", native_capture_profile=profile,
        ), capability=capability, credential_file=earlier_file)
        reader = enrollment.enroll(HostEnrollmentRequest(
            operation_id="enroll-recipient", principal="project-owner", source=recipient,
            expires_at=expires, task_id=producer.task_id, native_capture_profile=profile,
        ), capability=capability, credential_file=recipient_file)

        authority = NativeMemoryAuthority(service)
        authority.configure(NativeMemoryDeploymentRequest(
            principal="project-owner", agent_id=profile.agent_id, task_id=producer.task_id, expires_at=expires,
        ), capability=capability)
        producer_grant = authority.issue(producer.command_grant_id, ("process",), capability=capability)
        activate_native_memory_processing(service, capability=capability, grant=producer_grant)
        sentence = "Mars Venus 001 project owner is Ada."
        captured = NativeSourceService(service, enrollment.credentials, spool, None, enrollment=enrollment).capture(
            earlier_file.read_text(), NativeSourceCaptureRequest(
                task_id=producer.task_id, source=earlier, delivery_id="fact-source", text=sentence,
            ),
        )
        assert captured.operation_origin is not None
        entry = spool.find(captured.operation_origin)
        assert entry is not None
        material = ProviderSemanticProposal(
            mentions=(
                ProviderMention(local_id="project", mention_quote="Mars Venus 001", mention_context_quote=sentence),
                ProviderMention(local_id="owner", mention_quote="Ada", mention_context_quote=sentence),
            ),
            facts=(ProviderFact(
                local_id="claim", predicate_id="project_owner", subject_entity_ref="project",
                object=ProviderEntityObject(entity_ref="owner"), assertion_quote=sentence,
                predicate_anchor_quote="owner", polarity="positive", commitment="asserted",
            ),),
            abstained=False,
        )
        committed = submit_native_observation_fact(
            service, capability=capability, entry=entry, proposal=material, evidence_quote=sentence,
        )
        assert committed.response.status == "committed"

        StorageAdministrationOperator(service).change_mode(ModeChangeRequest(
            target_mode="read_only", expected_control_revision=service._control_state().control_revision,
            reason="Register independent authority",
        ), capability=capability)
        retained = tmp_path / "custody"
        retained.mkdir(mode=0o700)
        public_key = service._signing.public_key_bytes(service._signer_key_id)
        custody = IndependentRecoveryCustody(
            retained, custody_id="retained", installation_id=service._control_state().installation_id,
            repository_id=service._repository_id(), trusted_public_keys={service._signer_key_id: public_key},
        )
        owner = ReadGrantRecoveryOwner(service, custody=custody, public_key=public_key, recovery_key=b"t" * 32)
        owner.register(capability=capability)
        change_mode_with_recovery(owner, ModeChangeRequest(
            target_mode="active", expected_control_revision=service._control_state().control_revision,
            reason="Open active original",
        ), operation_id="enter-active", capability=capability)
        drift = service.publish_memory_plane_batch((CanonicalMemoryRecord(
            memory_id="message:ordinary", domain=MemoryDomain.TRANSCRIPT, status=CommitStatus.COMMITTED,
            text="Unrelated ordinary publication after seal",
        ),))

        @contextmanager
        def listener() -> Iterator[str]:
            live = LiveRecoveryAuthority.acquire(owner, capability=capability)
            sidecar = RuntimeSidecar.for_managed_installation(
                service, credentials=enrollment.credentials, spool=spool, enrollment=enrollment, live_recovery=live,
            )
            url, server = serve_loopback(sidecar)
            try:
                yield url
            finally:
                server.shutdown()
                server.server_close()

        request = NativeMemoryRecallRequest(
            task_id=producer.task_id, source=recipient, query="Who is the Mars Venus 001 project owner?",
        ).model_dump_json()
        bearer = recipient_file.read_text()
        original_seal = IndependentRecoveryCustody._seal_locked

        def cut_before_seal(*args: object, **kwargs: object) -> None:
            raise OSError("cut after recall authority effect")

        def cut_after_seal(receipt_custody, head, *, effects):
            original_seal(receipt_custody, head, effects=effects)
            raise OSError("lost recall grant seal response")

        def issue(grant_id: str = reader.command_grant_id) -> NativeMemoryGrant:
            return issue_native_memory_recall_with_recovery(owner, grant_id, operation_id="grant-reader", capability=capability)

        with listener() as original:
            assert _post(original, _ROUTE, bearer, request)[0] == 403
            with monkeypatch.context() as patch:
                patch.setattr(IndependentRecoveryCustody, "_seal_locked", cut_before_seal)
                with pytest.raises(OSError, match="after recall authority effect"):
                    issue()
            assert isinstance(custody.current().payload, PendingRecoveryHead)
            assert _post(original, _ROUTE, bearer, request)[0] == 503
            assert IndependentRecoveryCustody._seal_locked is original_seal
            with monkeypatch.context() as patch:
                patch.setattr(IndependentRecoveryCustody, "_seal_locked", cut_after_seal)
                with pytest.raises(OSError, match="lost recall grant seal response"):
                    issue()
            assert isinstance(custody.current_sealed().payload, SealedRecoveryHead)
            owner.revoke("grant:unrelated", operation_id="revoke-other", capability=capability, allow_active=True)
            grant = issue()
            assert grant.permissions == ("recall",)
            assert _post(original, _ROUTE, bearer, request)[0] == 503

        current_seal = custody.current_sealed().payload
        assert isinstance(current_seal, SealedRecoveryHead)
        assert current_seal.anchor.publication_digest == drift.tuple_digest
        assert issue() == grant
        with pytest.raises(RecoveryAuthorityError, match="operation id identifies another"):
            issue(producer.command_grant_id)
        with listener() as current:
            status, payload = _post(current, _ROUTE, bearer, request)
            assert status == 200, payload
            facts = NativeMemoryRecall.model_validate_json(payload).facts
            assert len(facts) == 1 and facts[0].object == "Ada"
            assert _post(current, _ROUTE, earlier_file.read_text(), request)[0] == 403
            owner.revoke(grant.grant_id, operation_id="revoke-reader", capability=capability, allow_active=True)
            assert _post(current, _ROUTE, bearer, request)[0] == 503

        with listener() as revoked:
            assert _post(revoked, _ROUTE, bearer, request)[0] == 403
            assert _post(
                revoked, "/v1/runtime/source/recall", bearer,
                NativeMemoryRecallRequest.model_validate_json(request).model_dump_json(exclude={"query"}),
            )[0] == 200

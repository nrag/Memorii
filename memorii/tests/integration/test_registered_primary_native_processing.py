"""Verify the installed original writer after independent custody registration."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import sleep
from unittest.mock import patch

import pytest
from memorii.core.harness_state.credentials import IssuedCredential
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_memory_authority import (
    NativeMemoryAuthority,
    NativeMemoryAuthorityError,
    NativeMemoryDeploymentRequest,
)
from memorii.core.harness_state.native_memory_recall import NativeMemoryRecall, NativeMemoryRecallRequest
from memorii.core.harness_state.native_memory_submission import activate_native_memory_processing
from memorii.core.harness_state.native_processing import NativeProcessingWorker
from memorii.core.harness_state.native_sources import NativeSourceCaptureRequest, native_source_ingress
from memorii.core.harness_state.sidecar import RuntimeSidecar
from memorii.core.harness_state.write_authority import (
    NativeCaptureProfile,
    NativeLocalProjectProducerProfile,
    NativeSourceScope,
)
from memorii.core.memory_evolution.atomic_store import PreplanningOperationControl, SemanticIngestionAtomicStore
from memorii.core.provider.ingestion import ProviderIngestionCoordinator
from memorii.core.semantic_ingestion.catalog_authority import ThreePredicateSeedCatalogAuthorityRepository
from memorii.core.semantic_ingestion.contracts import BootstrapRecoveryClaimedV3, BootstrapRecoveryClaimV3
from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool, register_managed_spool
from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
from memorii.core.storage_administration.native_memory_recovery import (
    issue_native_memory_recall_with_recovery,
    issue_native_processing_with_recovery,
)
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.provider_authority_recovery import pin_provider_authority_inventory
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService
from memorii.core.storage_administration.structured_grant_recovery import revoke_structured_grant_with_recovery


@pytest.mark.parametrize("interruption", ["prepared", "claimed", "normalized"])
def test_registered_primary_processes_only_new_eligible_deliveries(tmp_path: Path, interruption: str) -> None:
    installation = tmp_path / "installation"
    custody_root = tmp_path / "custody"
    custody_root.mkdir(mode=0o700)
    primary = NativeSourceScope(kind="pi", session_id="producer")
    viewer = NativeSourceScope(kind="openclaw", session_id="reader")
    profile = NativeCaptureProfile(
        agent_id="agent:local", language="en",
        local_producer=NativeLocalProjectProducerProfile(
            mode="local_project_assertions_v1",
            catalog_digest=ThreePredicateSeedCatalogAuthorityRepository().resolve_base().catalog_digest,
        ),
    )
    expiry = datetime.now(UTC) + timedelta(hours=1)
    with StorageAdministrationService(installation, use_registered_writers=True) as service:
        service.initialize()
        capability = mint_owner_capability(service, "operator:primary")
        register_managed_spool(service, capability=capability, initializing=True)
        spool = open_managed_spool(service)
        enrollment = ManagedHostEnrollment(service)
        producer_file, reader_file = tmp_path / "producer", tmp_path / "reader"
        producer = enrollment.enroll(HostEnrollmentRequest(
            operation_id="enroll-producer", principal="holder", source=primary, goal="Track project owners",
            native_capture_profile=profile, expires_at=expiry,
        ), capability=capability, credential_file=producer_file)
        reader = enrollment.enroll(HostEnrollmentRequest(
            operation_id="enroll-reader", principal="holder", source=viewer, task_id=producer.task_id,
            native_capture_profile=profile, expires_at=expiry,
        ), capability=capability, credential_file=reader_file)
        native = NativeMemoryAuthority(service)
        native.configure(NativeMemoryDeploymentRequest(
            principal="holder", agent_id=profile.agent_id, task_id=producer.task_id, expires_at=expiry,
        ), capability=capability)
        legacy = native.issue(producer.command_grant_id, ("process",), capability=capability)
        activate_native_memory_processing(service, capability=capability, grant=legacy)

        def mode(target: str) -> ModeChangeRequest:
            return ModeChangeRequest.model_validate({
                "target_mode": target, "expected_control_revision": service._control_state().control_revision,
                "reason": "Rehearse primary custody",
            })

        StorageAdministrationOperator(service).change_mode(mode("read_only"), capability=capability)
        key = service._signing.public_key_bytes(service._signer_key_id)
        custody = IndependentRecoveryCustody(
            custody_root, custody_id="primary-native", installation_id=service._control_state().installation_id,
            repository_id=service._repository_id(), trusted_public_keys={service._signer_key_id: key},
        )
        owner = ReadGrantRecoveryOwner(service, custody=custody, public_key=key, recovery_key=b"p" * 32)
        owner.register(capability=capability)
        change_mode_with_recovery(owner, mode("active"), operation_id="open-primary", capability=capability)
        issue_native_memory_recall_with_recovery(
            owner, reader.command_grant_id, operation_id="issue-reader", capability=capability,
        )

        def open_listener():
            authority = LiveRecoveryAuthority.acquire(owner, capability=capability)
            assert authority.has_native_processing_writer and not authority.has_recovered_semantics
            listener = RuntimeSidecar.for_managed_installation(
                service, credentials=enrollment.credentials, spool=spool, enrollment=enrollment, live_recovery=authority,
            )
            return authority, listener

        def capture(listener: RuntimeSidecar, delivery: str, statement: str) -> bytes:
            request = NativeSourceCaptureRequest(task_id=producer.task_id, source=primary, delivery_id=delivery, text=statement)
            status, body = listener.handle_native_source_request(
                bearer_token=producer_file.read_text(), origin=None, body=request.model_dump_json().encode(),
                capture=True, host=None,
            )
            assert status == 200, body
            return body

        def recall(listener: RuntimeSidecar) -> tuple[object, ...]:
            request = NativeMemoryRecallRequest(task_id=producer.task_id, source=viewer, query="Hedgehog 31 project owner")
            status, body = listener.handle_native_memory_request(
                bearer_token=reader_file.read_text(), origin=None, body=request.model_dump_json().encode(), host=None,
            )
            assert status == 200, body
            return tuple(fact.object for fact in NativeMemoryRecall.model_validate_json(body).facts)

        _, listener = open_listener()
        early_line = "Hedgehog 31 project owner is Mara."
        with patch(
            "memorii.core.storage_administration.live_recovery.pin_provider_authority_inventory",
            side_effect=AssertionError("primary evidence-only capture and recall must not scan provider inventory"),
        ):
            capture(listener, "before-purpose", early_line)
            assert recall(listener) == ()
        with service.verified_operation_context() as (_, publication):
            inventory_before = pin_provider_authority_inventory(service, publication)
            generation = (publication.installation_id, publication.repository_id, publication.data_generation_id)

        def pending():
            return spool.pending_native_processing(after_sequence=0, limit=16, generation=generation)

        assert pending() == () and recall(listener) == ()
        with pytest.raises(NativeMemoryAuthorityError, match="provider grants are unavailable"):
            issue_native_processing_with_recovery(
                owner, reader.command_grant_id, operation_id="reader-cannot-process", capability=capability,
            )
        process = issue_native_processing_with_recovery(
            owner, producer.command_grant_id, operation_id="issue-processor", capability=capability,
        )
        assert process.grant_id != legacy.grant_id
        live, listener = open_listener()
        with (
            live.lease(),
            pytest.raises(StorageAdministrationError, match="active semantic custody is not configured"),
            live.semantic_write_lease(),
        ):
            pytest.fail("primary semantic custody opened without a scoped native operation")
        capture(listener, "before-purpose", early_line)
        assert pending() == ()
        line = "Hedgehog 31 project owner is Maeve."
        capture(listener, "assertion", line)
        assert len(pending()) == 1
        with service.verified_operation_context() as (_, publication):
            worker = NativeProcessingWorker(service, capability=capability, spool=spool, publication=publication, live_recovery=live)
        lease_expires_at = None
        prior_claim = None
        if interruption == "prepared":
            with patch.object(
                SemanticIngestionAtomicStore, "bootstrap_writer_handoff", side_effect=OSError("interrupted after prepared-source commit"),
            ):
                worker.process_page()
        else:
            original_probe = SemanticIngestionAtomicStore.probe_bootstrap_v3_recovery

            def probe(store, **kwargs):
                nonlocal prior_claim, lease_expires_at
                if interruption == "claimed":
                    store._bootstrap_recovery_operation_lease_duration = timedelta(seconds=60)
                    kwargs["server_time"] -= timedelta(seconds=35)
                    kwargs["monotonic_tick"] -= 35
                    result = original_probe(store, **kwargs)
                    assert isinstance(result, BootstrapRecoveryClaimedV3)
                    prior_claim = result.claim
                    lease_expires_at = prior_claim.control_snapshot.control_record.operation_lease_binding.lease_expires_at
                    raise OSError("interrupted after acquiring the recovery claim")
                store._bootstrap_recovery_operation_lease_duration = timedelta(seconds=15)
                return original_probe(store, **kwargs)

            def stop_after_normalization(*, initial_control: PreplanningOperationControl, **_):
                nonlocal lease_expires_at
                assert initial_control.lease is not None
                assert initial_control.lease.owner_id == "bootstrap-v3-recovery"
                lease_expires_at = initial_control.lease.expires_at
                raise OSError("interrupted after the normalization commit")

            with (
                patch.object(SemanticIngestionAtomicStore, "probe_bootstrap_v3_recovery", probe),
                patch.object(ProviderIngestionCoordinator, "_execute_bootstrap_graph_with_expired_lease_retry", side_effect=stop_after_normalization),
            ):
                worker.process_page()
            assert lease_expires_at is not None
            before = tuple(service.memory_plane_store().list_records())
            live, listener = open_listener()
            with service.verified_operation_context() as (_, publication):
                worker = NativeProcessingWorker(service, capability=capability, spool=spool, publication=publication, live_recovery=live)
            assert datetime.now(UTC) < lease_expires_at
            worker.process_page()
            assert datetime.now(UTC) < lease_expires_at and len(pending()) == 1
            assert tuple(service.memory_plane_store().list_records()) == before
            sleep(max(0, (lease_expires_at - datetime.now(UTC)).total_seconds()) + 0.01)
        assert len(pending()) == 1 and recall(listener) == ()
        prepared = tuple(service.memory_plane_store().list_records(source_kind="semantic_ingestion_prepared_source"))
        assert prepared
        normalization = tuple(service.memory_plane_store().list_records(
            source_kind="semantic_ingestion_bootstrap_v3_recovery_index",
        ))
        if interruption == "prepared":
            assert normalization == ()
        else:
            index, = normalization
            assert index.content["state"] == ("claimed" if interruption == "claimed" else "found")
        live, listener = open_listener()
        with service.verified_operation_context() as (_, publication):
            worker = NativeProcessingWorker(service, capability=capability, spool=spool, publication=publication, live_recovery=live)
        reclaimed_claims: list[BootstrapRecoveryClaimV3] = []

        def record_reclaim(store, **kwargs):
            from memorii.core.semantic_ingestion.contracts import BootstrapRecoveryAbortedV3

            result = original_probe(store, **kwargs)
            assert isinstance(result, BootstrapRecoveryClaimedV3) and prior_claim is not None
            old_ready = prior_claim.control_snapshot.control_record
            new_ready = result.claim.control_snapshot.control_record
            assert result.claim.claim_nonce != prior_claim.claim_nonce
            assert new_ready.operation_generation == old_ready.operation_generation
            assert new_ready.operation_lease_binding.ownership_epoch == old_ready.operation_lease_binding.ownership_epoch + 1
            assert new_ready.operation_lease_binding.execution_token != old_ready.operation_lease_binding.execution_token
            aborted = store.renew_or_abort_bootstrap_v3_recovery(
                claim=prior_claim, server_time=kwargs["server_time"], monotonic_tick=kwargs["monotonic_tick"],
            )
            assert isinstance(aborted, BootstrapRecoveryAbortedV3) and aborted.reason == "foreign"
            reclaimed_claims.append(result.claim)
            return result

        if interruption == "claimed":
            with patch.object(SemanticIngestionAtomicStore, "probe_bootstrap_v3_recovery", record_reclaim):
                worker.process_page()
            assert len(reclaimed_claims) == 1 and prior_claim is not None
            found = service.memory_plane_store().get_record(
                f"semantic_ingestion:bootstrap-v3-recovery:{prior_claim.recovery_key_digest}",
            )
            assert found is not None and found.content["state"] == "found"
            assert found.content["consumed_claim_digest"] != prior_claim.claim_digest
        else:
            worker.process_page()
        assert pending() == () and recall(listener) == ("Maeve",)
        assert all(service.memory_plane_store().get_record(row.memory_id) == row for row in prepared)
        if interruption == "normalized":
            assert all(service.memory_plane_store().get_record(row.memory_id) == row for row in normalization)

        live, listener = open_listener()
        capture(listener, "correction", line + " Correction: Hedgehog 31 project owner is Camille.")
        with service.verified_operation_context() as (_, publication):
            worker = NativeProcessingWorker(service, capability=capability, spool=spool, publication=publication, live_recovery=live)
        worker.process_page()
        assert pending() == () and recall(listener) == ("Camille",)
        with service.verified_operation_context() as (state, publication):
            assert pin_provider_authority_inventory(service, publication) == inventory_before
            command = native._resolve_command(
                IssuedCredential(principal="holder", credential_id=process.credential_id),
                producer.task_id, state, publication,
            )
            canonical_source = process.deployment.structured_submission_authority(
                native_source_ingress(command, producer.task_id),
            ).source_grant

        change_mode_with_recovery(owner, mode("read_only"), operation_id="stop-before-source-revoke", capability=capability)
        revoke_structured_grant_with_recovery(
            owner, grant_kind="source", grant_id=canonical_source.grant_id, operation_id="deny-current-source", capability=capability,
        )
        change_mode_with_recovery(owner, mode("active"), operation_id="resume-after-source-revoke", capability=capability)
        live, listener = open_listener()
        capture(listener, "after-source-revoke", early_line)
        assert pending() == () and recall(listener) == ("Camille",)
        with service.verified_operation_context() as (_, publication):
            inventory_denied = pin_provider_authority_inventory(service, publication)
        before = {row.record_id_digest: row for row in inventory_before.records}
        denied = {row.record_id_digest: row for row in inventory_denied.records}
        assert before.keys() == denied.keys()
        ((prior, terminal),) = tuple((prior, denied[key]) for key, prior in before.items() if denied[key] != prior)
        assert prior.terminally_revoked is False and terminal.terminally_revoked is True
        assert prior.grant_scope_digest == terminal.grant_scope_digest

        owner.revoke(process.grant_id, operation_id="revoke-primary-process", capability=capability, allow_active=True)
        with pytest.raises(StorageAdministrationError, match="retired"), live.lease():
            pytest.fail("old primary writer regained custody")
        _, listener = open_listener()
        capture(listener, "after-revoke", early_line)
        assert pending() == () and recall(listener) == ("Camille",)
        with service.verified_operation_context() as (_, publication):
            assert pin_provider_authority_inventory(service, publication) == inventory_denied

"""Autonomous native promotion through the signed capture and replay owners."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic, sleep

import pytest
from memorii.core.harness_state.consumer import (
    ManagedRuntimeSpool,
    ManagedSpoolItem,
    NativeProcessingAuthorization,
    NativeProcessingOutcome,
)
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_memory_authority import NativeMemoryAuthority, NativeMemoryDeploymentRequest
from memorii.core.harness_state.native_memory_recall import NativeMemoryRecallRequest, read_native_memory_in_fence
from memorii.core.harness_state.native_memory_submission import activate_native_memory_processing
from memorii.core.harness_state.native_processing import (
    NativeProcessingWorker,
    native_processing_binding,
    run_native_processing,
)
from memorii.core.harness_state.native_sources import NativeSourceCaptureRequest
from memorii.core.harness_state.sidecar import RuntimeSidecar
from memorii.core.harness_state.write_authority import (
    NativeCaptureProfile,
    NativeLocalProjectProducerProfile,
    NativeSourceScope,
)
from memorii.core.semantic_ingestion.catalog_authority import ThreePredicateSeedCatalogAuthorityRepository
from memorii.core.semantic_ingestion.native_project_assertions import propose_native_project_assertion
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool, register_managed_spool
from memorii.core.storage_administration.operator import mint_owner_capability
from memorii.core.storage_administration.service import StorageAdministrationService


class _Interrupted(RuntimeError):
    pass


def _interrupt(*_args: object, **_kwargs: object) -> None:
    raise _Interrupted


@pytest.mark.parametrize("text", (
    "Suppose Hedgehog 31 project owner is Maeve.",
    '"Hedgehog 31 project owner is Maeve."',
    "Hedgehog 31 project owner is Maeve?",
    "Record that Hedgehog 31 project owner is Maeve.",
    "Hedgehog 31 project owner is Maeve. Correction: Starling 24 project owner is Nell.",
))
def test_local_project_producer_abstains_on_non_assertions(text: str) -> None:
    assert propose_native_project_assertion(text) is None


def test_native_processing_recovers_both_acknowledgements(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "installation"
    principal = "project-user"
    source = NativeSourceScope(kind="openclaw", session_id="chat:earlier")
    expiry = datetime.now(UTC) + timedelta(hours=1)
    profile = NativeCaptureProfile(
        agent_id="agent:local", language="en",
        local_producer=NativeLocalProjectProducerProfile(
            mode="local_project_assertions_v1",
            catalog_digest=ThreePredicateSeedCatalogAuthorityRepository().resolve_base().catalog_digest,
        ),
    )
    credential = tmp_path / "credential"
    prior = "Hedgehog 31 project owner is Maeve."
    correction = prior + " Correction: Hedgehog 31 project owner is Camille."

    def capture(administration: StorageAdministrationService, delivery: str, statement: str) -> int:
        enrolled = ManagedHostEnrollment(administration)
        sidecar = RuntimeSidecar.for_managed_installation(
            administration, credentials=enrolled.credentials, enrollment=enrolled, spool=open_managed_spool(administration),
        )
        request = NativeSourceCaptureRequest(task_id=enrollment.task_id, source=source, delivery_id=delivery, text=statement)
        status, _ = sidecar.handle_native_source_request(
            bearer_token=credential.read_text(), origin=None, body=request.model_dump_json().encode(),
            capture=True, host=None,
        )
        return status

    def restart_worker(administration: StorageAdministrationService) -> NativeProcessingWorker:
        with administration.verified_operation_context() as (_, publication):
            return NativeProcessingWorker(
                administration, capability=owner, spool=open_managed_spool(administration), publication=publication,
            )

    def recalled_owners(administration: StorageAdministrationService) -> tuple[str, ...]:
        with administration.verified_operation_context():
            response = read_native_memory_in_fence(
                administration,
                NativeMemoryRecallRequest(task_id=enrollment.task_id, source=source, query="Hedgehog 31 project owner"),
                deployment=grant.deployment,
            )
        return tuple(fact.object for fact in response.facts if isinstance(fact.object, str))

    with StorageAdministrationService(root) as administration:
        administration.initialize()
        owner = mint_owner_capability(administration, "owner:test")
        register_managed_spool(administration, capability=owner, initializing=True)
        enrollment = ManagedHostEnrollment(administration).enroll(
            HostEnrollmentRequest(
                operation_id="enroll-chat", principal=principal, source=source, goal="Track project ownership",
                expires_at=expiry, native_capture_profile=profile,
            ),
            capability=owner, credential_file=credential,
        )
        authority = NativeMemoryAuthority(administration)
        authority.configure(
            NativeMemoryDeploymentRequest(
                task_id=enrollment.task_id, principal=principal, agent_id=profile.agent_id, expires_at=expiry,
            ),
            capability=owner,
        )
        assert capture(administration, "before-processing-grant", "Hedgehog 31 project owner is Mara.") == 200
        interrupted_source = "Hedgehog 31 project owner is Naomi."
        with monkeypatch.context() as stopped:
            stopped.setattr(ManagedRuntimeSpool, "admit", _interrupt)
            with pytest.raises(_Interrupted):
                capture(administration, "interrupted-before-processing-grant", interrupted_source)
        retained, = tuple(
            record for record in administration.memory_plane_store().list_records(source_kind="semantic_ingestion_source")
            if record.text == interrupted_source
        )
        grant = authority.issue(enrollment.command_grant_id, ("process", "recall"), capability=owner)
        activate_native_memory_processing(administration, capability=owner, grant=grant)

        # A purpose that ends just before publication cannot block the separate raw capture.
        binding_at_retention = None

        def expire_after_sample(*args, **kwargs):
            nonlocal binding_at_retention
            if binding_at_retention is None:
                binding_at_retention = native_processing_binding(*args, **kwargs)
                assert binding_at_retention is not None
                return binding_at_retention
            return None

        with monkeypatch.context() as expired:
            expired.setattr(
                "memorii.core.harness_state.native_processing.native_processing_binding", expire_after_sample,
            )
            assert capture(administration, "expired-at-retention", "Hedgehog 31 project owner is Nell.") == 200
        assert capture(administration, "expired-at-retention", "Hedgehog 31 project owner is Nell.") == 200
        assert capture(administration, "before-processing-grant", "Hedgehog 31 project owner is Mara.") == 200
        assert capture(administration, "interrupted-before-processing-grant", interrupted_source) == 200
        assert administration.memory_plane_store().get_record(retained.memory_id) == retained
        restart_worker(administration).process_page()
        assert recalled_owners(administration) == ()

        with monkeypatch.context() as stopped:
            stopped.setattr(ManagedRuntimeSpool, "admit", _interrupt)
            with pytest.raises(_Interrupted):
                capture(administration, "ownership", prior)

    with StorageAdministrationService(root) as administration, monkeypatch.context() as stopped:
        stopped.setattr(ManagedRuntimeSpool, "mark_committed", _interrupt)
        with pytest.raises(_Interrupted):
            capture(administration, "ownership", prior)

    with StorageAdministrationService(root) as administration:
        spool = open_managed_spool(administration)
        with administration.verified_operation_context() as (_, publication):
            generation = (publication.installation_id, publication.repository_id, publication.data_generation_id)
        assert len(spool.pending_native_processing(after_sequence=0, limit=1, generation=generation)) == 1
        with run_native_processing(administration, capability=owner, spool=spool, publication=publication):
            deadline = monotonic() + 90
            while spool.pending_native_processing(after_sequence=0, limit=1, generation=generation):
                assert monotonic() < deadline, "the supervised worker did not drain the recoverable observation"
                sleep(0.1)
        assert recalled_owners(administration) == ("Maeve",)
        with administration.verified_operation_context() as (_, settled):
            pass
        assert capture(administration, "ownership", prior) == 200
        assert restart_worker(administration).process_page() == 0
        with administration.verified_operation_context() as (_, after_retry):
            assert after_retry == settled
        assert capture(administration, "question", "Hedgehog 31 project owner is Maia?") == 200
        assert capture(administration, "correction", correction) == 200
        worker = restart_worker(administration)
        finish = ManagedRuntimeSpool.finish_native_processing

        def stop_after_correction(
            self: ManagedRuntimeSpool, item: ManagedSpoolItem, *, authorization: NativeProcessingAuthorization,
            outcome: NativeProcessingOutcome,
        ) -> None:
            if outcome == "committed":
                raise _Interrupted
            finish(self, item, authorization=authorization, outcome=outcome)

        with monkeypatch.context() as stopped:
            stopped.setattr(ManagedRuntimeSpool, "finish_native_processing", stop_after_correction)
            with pytest.raises(_Interrupted):
                worker.process_page()
        assert recalled_owners(administration) == ("Camille",)

    with StorageAdministrationService(root) as administration:
        with administration.verified_operation_context() as (_, before_replay):
            pass
        assert restart_worker(administration).process_page() == 0
        with administration.verified_operation_context() as (_, after_replay):
            assert after_replay == before_replay
        assert recalled_owners(administration) == ("Camille",)
        assert capture(administration, "revoked-before-processing", "Starling 24 project owner is Nell.") == 200
        NativeMemoryAuthority(administration).revoke(grant.grant_id, capability=owner)
        assert restart_worker(administration).process_page() == 0
        with administration.verified_operation_context() as (_, publication):
            assert open_managed_spool(administration).pending_native_processing(
                after_sequence=0, limit=16,
                generation=(publication.installation_id, publication.repository_id, publication.data_generation_id),
            ) == ()

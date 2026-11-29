"""Prove authority-preserving publications and the exact signed retry edges."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from sqlite3 import Connection
from typing import NamedTuple

import pytest
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedIngressContext,
    AuthenticatedSemanticEgressGovernance,
    AuthenticatedSemanticSourceAuthority,
    DeliveryPrincipalBinding,
    RequiredOutcomeScopeSet,
)
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.persistence.runtime_contracts import TaskRecord
from memorii.core.persistence.runtime_repository import (
    RuntimeStateError,
    RuntimeStateRepository,
    publish_runtime_change,
)
from memorii.core.provider.models import ProviderEvent, ProviderOperation
from memorii.core.provider.native_source_admission import retain_native_source
from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import IndependentRecoveryCustody
from memorii.core.storage_administration.service import StorageAdministrationError, StorageAdministrationService
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.stores.sqlite import control
from memorii.stores.sqlite.control import ControlJournalChainError
from memorii.stores.sqlite.partition import PartitionWriteTransaction


class Baseline(NamedTuple):
    service: StorageAdministrationService
    journal: tuple[int, str]
    publication: str
    owner: ReadGrantRecoveryOwner


@pytest.fixture
def active_custody(tmp_path: Path) -> Iterator[Baseline]:
    custody_path = tmp_path / "custody"
    custody_path.mkdir(mode=0o700)
    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        plane = MemoryPlaneService(record_store=PublishedMemoryPlaneStore(service, service.memory_plane_store()))
        SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest()).create_initial_evidence_only(
            admission_id="fixture-native-writer", writer_implementation_fingerprint="evidence-only",
            graph_schema_fingerprint="fixture-graph",
        )
        operator = StorageAdministrationOperator(service)
        capability = mint_owner_capability(service, "test:owner")
        operator.change_mode(ModeChangeRequest(
            target_mode="read_only", expected_control_revision=service._control_state().control_revision,
            reason="register recovery custody",
        ), capability=capability)
        signer = service._signer_key_id
        public_key = service._signing.public_key_bytes(signer)
        custody = IndependentRecoveryCustody(
            custody_path, custody_id="ordinary-publication-proof", installation_id=service._control_state().installation_id,
            repository_id=service._repository_id(), trusted_public_keys={signer: public_key},
        )
        owner = ReadGrantRecoveryOwner(service, custody=custody, public_key=public_key, recovery_key=b"o" * 32)
        owner.register(capability=capability)
        change_mode_with_recovery(owner, ModeChangeRequest(
            target_mode="active", expected_control_revision=service._control_state().control_revision,
            reason="enter active custody",
        ), operation_id="enter-active", capability=capability)
        _, publication = service.current_publication_in_fence()
        yield Baseline(service, service._control.next_journal_position(), publication.payload_digest(), owner)


def _prove(baseline: Baseline) -> tuple[str, ...]:
    service, (next_revision, tip), prior_publication, _ = baseline
    _, current = service.current_publication_in_fence()
    position = service._control.next_journal_position()
    service._control.require_ordinary_publication_suffix(
        prior_ordinal=next_revision - 1, prior_tip=tip, prior_publication_digest=prior_publication,
        current_position=position, current_publication_digest=current.payload_digest(),
    )
    return tuple(entry.operation for entry in service._control.read_authenticated_journal_suffix(
        prior_ordinal=next_revision - 1, prior_tip=tip, current_position=position,
    ))


def _append_note(service: StorageAdministrationService) -> None:
    service.publish_memory_plane_batch((CanonicalMemoryRecord(
        memory_id="memory:ordinary-note", domain=MemoryDomain.TRANSCRIPT, status=CommitStatus.COMMITTED, text="ordinary",
    ),))


def test_real_memory_and_runtime_writes_prove_one_exact_suffix(active_custody: Baseline) -> None:
    service = active_custody.service
    initial_control = service._control_state()
    _append_note(service)
    publish_runtime_change(service, lambda conn, repository: repository.apply_task(conn, TaskRecord(
        task_id="task:ordinary", principal="test:principal", goal="ordinary task", created_at=datetime.now(UTC),
        root_execution_node_id="exec:ordinary",
    )))
    assert _prove(active_custody) == ("ordinary_publication_prepared", "ordinary_publication_committed") * 2
    assert service._control_state() == initial_control

    def write_protected(connection: Connection, _: RuntimeStateRepository) -> None:
        connection.execute("DELETE FROM runtime_source_release_grants WHERE 0")

    with pytest.raises(RuntimeStateError, match="exceeds the ordinary publication write set"):
        publish_runtime_change(service, write_protected)
    assert _prove(active_custody) == ("ordinary_publication_prepared", "ordinary_publication_committed") * 2


@pytest.mark.parametrize(
    ("memory_id", "source_kind"),
    (
        ("learned-catalog-pointer:substituted", "ordinary_note"),
        ("unrecognized", "learned_ontology_catalog_version_v1"),
        ("coverage-observation:v1:substituted", "learned_ontology_coverage_observation_v1"),
    ),
)
def test_ontology_authority_cannot_ride_ordinary_publication(
    active_custody: Baseline, memory_id: str, source_kind: str,
) -> None:
    service = active_custody.service
    with pytest.raises(StorageAdministrationError, match="requires independent recovery custody"):
        service.publish_memory_plane_batch((CanonicalMemoryRecord(
            memory_id=memory_id, domain=MemoryDomain.EXECUTION,
            source_kind=source_kind, status=CommitStatus.COMMITTED, text="denied",
        ),))
    assert service.memory_plane_store().get_record(memory_id) is None
    assert _prove(active_custody) == ()


def test_native_source_retention_is_one_ordinary_compare_and_swap(active_custody: Baseline) -> None:
    service = active_custody.service
    tenant = service._control_state().installation_id
    principal = "test:native"
    scopes = RequiredOutcomeScopeSet.create(tenant_partition_id=tenant, scopes={f"user:{principal}", "session:native"})
    ingress = AuthenticatedIngressContext(
        delivery_principal_binding=DeliveryPrincipalBinding.create(
            principal_subject_id=principal, tenant_partition_id=tenant, provider_identity="memorii.native-source:test",
        ),
        required_outcome_scopes=scopes, current_authorized_scopes=scopes,
        semantic_egress_governance=AuthenticatedSemanticEgressGovernance(
            classification="private", provider="local", model="none", region="local", retention_mode="store_false", training_use=False,
        ),
        semantic_source_authority=AuthenticatedSemanticSourceAuthority(
            authority_class="official", authenticated_provenance_class="authenticated_user",
            policy_revision="memorii-native-source-v1", provenance_digest="b" * 64,
        ),
    )
    event = ProviderEvent(
        event_id="native-turn", operation=ProviderOperation.CHAT_USER_TURN, role="user", content="native evidence",
        session_id="session:native", task_id="task:native", user_id=principal, timestamp=datetime.now(UTC),
    )
    checks = []

    def require_current() -> None:
        checks.append(service.current_publication_in_fence())

    retained = retain_native_source(service, event=event, ingress=ingress, check_current=require_current)
    assert retained.source_kind == "semantic_ingestion_source"
    assert retain_native_source(service, event=event, ingress=ingress, check_current=require_current) == retained
    assert len(checks) >= 3
    assert _prove(active_custody) == ("ordinary_publication_prepared", "ordinary_publication_committed")


def test_exact_endpoints_do_not_make_unclassified_journal_ordinary(active_custody: Baseline) -> None:
    service, (next_revision, prior_tip), prior_digest, _ = active_custody
    _, prior = service.current_publication_in_fence()
    with service._publication_fence():
        service._control.write_publication_state(prior.repository_id, prior, service._journal_entry(
            operation="publication_finalized", before_digest=prior_digest, after_digest=prior_digest,
        ))
    assert service.current_publication_in_fence()[1] == prior
    with pytest.raises(ControlJournalChainError, match="unclassified"):
        _prove(active_custody)
    with pytest.raises(ControlJournalChainError, match="signature"):
        service._control.read_authenticated_journal_suffix(
            prior_ordinal=next_revision - 1, prior_tip=prior_tip, current_position=service._control.next_journal_position(),
            journal_verifier=lambda *_: False,
        )


@pytest.mark.parametrize("committed", [False, True])
def test_ordinary_crash_reconciles_only_its_signed_edge(
    active_custody: Baseline, monkeypatch: pytest.MonkeyPatch, committed: bool,
) -> None:
    service = active_custody.service

    def interrupt(*args: object, **kwargs: object) -> None:
        raise OSError("publication cut")

    with monkeypatch.context() as cut:
        if committed:
            cut.setattr(service, "_commit_publication", interrupt)
        else:
            cut.setattr(PartitionWriteTransaction, "commit", interrupt)
        with pytest.raises(OSError, match="publication cut"):
            _append_note(service)
    with pytest.raises(ControlJournalChainError, match="does not settle"):
        _prove(active_custody)
    assert service.resolve_pending_publication().disposition == ("finalized" if committed else "aborted")
    assert service.resolve_pending_publication().disposition == "clean"
    assert _prove(active_custody) == (
        "ordinary_publication_prepared", "ordinary_publication_committed" if committed else "ordinary_publication_aborted",
    )


def test_full_ordinary_proof_budget_preserves_maintenance(active_custody: Baseline, monkeypatch: pytest.MonkeyPatch) -> None:
    service = active_custody.service
    monkeypatch.setattr(control, "_MAX_ORDINARY_SUFFIX_ENTRIES", 2)
    _append_note(service)
    with pytest.raises(StorageAdministrationError, match="ordinary publication requires a new maintenance seal"):
        service.publish_memory_plane_batch((CanonicalMemoryRecord(
            memory_id="memory:beyond-budget", domain=MemoryDomain.TRANSCRIPT, status=CommitStatus.COMMITTED, text="denied",
        ),))
    assert service.memory_plane_store().get_record("memory:beyond-budget") is None
    assert _prove(active_custody) == ("ordinary_publication_prepared", "ordinary_publication_committed")
    change_mode_with_recovery(active_custody.owner, ModeChangeRequest(
        target_mode="read_only", expected_control_revision=service._control_state().control_revision,
        reason="seal the full ordinary history",
    ), operation_id="maintenance-after-budget", capability=mint_owner_capability(service, "test:owner"))
    assert service._control_state().mode == "read_only"

"""Installation administration contract: init, signed publication, recovery, verification."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.persistence import contracts
from memorii.core.persistence.contracts import (
    BatchPosition,
    GenesisPosition,
    InstallationControlState,
    MaterializationCatalogEntry,
    PartitionRevisionVector,
    RuntimeMaterializationManifest,
    RuntimePublicationIntent,
)
from memorii.core.persistence.key_owner import LocalSigningKeyOwner
from memorii.core.storage_administration.service import (
    InitializationNotPossibleError,
    InstallationIntegrityError,
    InstallationQuarantinedError,
    StorageAdministrationError,
    StorageAdministrationService,
)
from memorii.domain.enums import CommitStatus, MemoryDomain
from memorii.stores.sqlite.control import (
    ControlDatabase,
    ControlJournalChainError,
    ControlStateError,
)


def _record(memory_id: str) -> CanonicalMemoryRecord:
    return CanonicalMemoryRecord(
        memory_id=memory_id,
        domain=MemoryDomain.SEMANTIC,
        text=f"publication:{memory_id}",
        status=CommitStatus.COMMITTED,
        source_kind="administration_contract",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _state(revision: int = 1) -> InstallationControlState:
    return InstallationControlState(
        installation_id="installation",
        format_version=1,
        control_revision=revision,
        eligibility_epoch=1,
    )


# --- contracts ---------------------------------------------------------


def test_batch_position_rejects_zero_sequence_and_unknown_fields() -> None:
    with pytest.raises(ValueError):
        BatchPosition(sequence=0, digest="0" * 64)
    with pytest.raises(ValueError):
        BatchPosition.model_validate(
            {"kind": "batch", "sequence": 1, "digest": "0" * 64, "extra": True}
        )


def test_genesis_position_has_no_numeric_event_position() -> None:
    genesis = GenesisPosition()
    assert "sequence" not in genesis.model_dump()


def test_manifest_rejects_duplicate_and_unordered_catalogs() -> None:
    entry = MaterializationCatalogEntry(
        catalog="memory_batches", row_count=0, digest="1" * 64
    )
    with pytest.raises(ValueError):
        RuntimeMaterializationManifest(catalogs=(entry, entry))
    other = MaterializationCatalogEntry(catalog="alpha", row_count=0, digest="2" * 64)
    with pytest.raises(ValueError):
        RuntimeMaterializationManifest(catalogs=(entry, other))


def test_canonical_digest_is_deterministic_and_order_independent() -> None:
    first = contracts.canonical_json_digest({"a": "1", "b": "2"})
    second = contracts.canonical_json_digest({"b": "2", "a": "1"})
    assert first == second
    assert contracts.canonical_json_digest({"a": "1"}) != first


# --- key owner ---------------------------------------------------------


def test_key_owner_signs_and_verifies_with_domain_separation(tmp_path: Path) -> None:
    owner = LocalSigningKeyOwner(tmp_path / "keys")
    owner.create_key("installation-control")
    signature = owner.sign(
        "installation-control",
        contracts.RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
        "message",
    )
    assert owner.verify(
        "installation-control",
        contracts.RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
        "message",
        signature,
    )
    assert not owner.verify(
        "installation-control",
        contracts.RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
        "tampered",
        signature,
    )
    with pytest.raises(ValueError):
        owner.sign("installation-control", "memorii.unknown-purpose.v9", "message")


def test_key_owner_rejects_world_readable_keys(tmp_path: Path) -> None:
    owner = LocalSigningKeyOwner(tmp_path / "keys")
    owner.create_key("installation-control")
    (tmp_path / "keys" / "installation-control.key").chmod(0o644)
    fresh_handle = LocalSigningKeyOwner(tmp_path / "keys")
    with pytest.raises(PermissionError):
        fresh_handle.sign(
            "installation-control",
            contracts.RUNTIME_PUBLICATION_SIGNATURE_PURPOSE,
            "message",
        )


# --- control database --------------------------------------------------


def _journal(control: ControlDatabase, operation: str) -> object:
    from memorii.core.persistence.contracts import InstallationControlJournalEntry

    revision, prior = control.next_journal_position()
    unsigned = InstallationControlJournalEntry(
        revision=revision,
        prior_digest=prior,
        operation=operation,  # type: ignore[arg-type]
        entry_digest="0" * 64,
        signer_key_id="installation-control",
        signature="0",
    )
    digest = contracts.canonical_json_digest(unsigned.unsigned_payload())
    return unsigned.model_copy(
        update={"entry_digest": digest, "signature": "sig:" + digest}
    )


def test_control_journal_rejects_chain_breaks(tmp_path: Path) -> None:
    control = ControlDatabase(tmp_path / "control.sqlite3")
    try:
        valid = _journal(control, "initialize")
        control.write_control_state(_state(), valid)
        next_valid = _journal(control, "publication_prepared")
        forged = next_valid.model_copy(update={"prior_digest": "f" * 64})
        with pytest.raises(ControlJournalChainError):
            control.write_control_state(_state(2), forged)
        with pytest.raises(ControlJournalChainError):
            control.write_control_state(
                _state(2), next_valid.model_copy(update={"prior_digest": "0" * 64})
            )
        control.write_control_state(_state(2), next_valid)
    finally:
        control.close()


def test_control_state_rejects_revision_skips(tmp_path: Path) -> None:
    control = ControlDatabase(tmp_path / "control.sqlite3")
    try:
        control.write_control_state(_state(1), _journal(control, "initialize"))
        with pytest.raises(ControlStateError):
            control.write_control_state(_state(3), _journal(control, "mode_changed"))
    finally:
        control.close()


# --- installation service ----------------------------------------------


def test_initialize_publishes_genesis_and_returns_stable_receipt(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as service:
        receipt = service.initialize()
        assert receipt.data_generation_id
        snapshot = service.acquire_verified_snapshot()
        assert snapshot.ordinal == 0
        assert snapshot.vector == PartitionRevisionVector.genesis()
    with StorageAdministrationService(root) as reopened:
        duplicate = reopened.initialize()
        assert duplicate.receipt_digest == receipt.receipt_digest


def test_initialize_rejects_foreign_root_content(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    root.mkdir(mode=0o700)
    (root / "stranger-file").write_text("foreign", encoding="utf-8")
    with StorageAdministrationService(root) as service, pytest.raises(
        InitializationNotPossibleError
    ):
        service.initialize()


def test_publish_batches_advance_signed_publication(tmp_path: Path) -> None:
    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        store = service.memory_plane_store()
        outcome = service.publish_memory_plane_batch((_record("mem:one"),), store=store)
        assert (outcome.ordinal, outcome.data_revision, outcome.write_revision) == (1, 1, 1)
        second = service.publish_memory_plane_batch((_record("mem:two"),), store=store)
        assert second.ordinal == 2
        snapshot = service.acquire_verified_snapshot()
        assert snapshot.ordinal == 2
        assert snapshot.vector.memory_data_revision == 2
        assert [r.memory_id for r in store.list_records()] == ["mem:one", "mem:two"]


@pytest.mark.parametrize(
    ("memory_id", "source_kind", "reason"),
    (
        ("arbitrary", "semantic_ingestion_writer_admission", "protected authority"),
        ("semantic_ingestion:structured-grant:substituted", "semantic_ingestion_source", "protected authority"),
        ("semantic_ingestion:observation-ledger:governance-entry:original", "semantic_ingestion_preplanning_artifact", "protected authority"),
        ("semantic_projection:trust:current", "semantic_projection_trust_active_pointer", "protected authority"),
        ("mem:bootstrap-v3:runtime-claim:substituted", "memory_evolution", "outside the source or group closure"),
    ),
)
def test_recovered_semantic_batch_rejects_unbound_members(
    tmp_path: Path, memory_id: str, source_kind: str, reason: str,
) -> None:
    from memorii.core.storage_administration.semantic_publication import require_semantic_data_members

    source = _record("semantic_ingestion:source:example").model_copy(update={"source_kind": "semantic_ingestion_source"})
    substituted = _record(memory_id).model_copy(update={"source_kind": source_kind})
    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        partition = service.partition()
        with partition.transaction(write=False) as connection, pytest.raises(StorageAdministrationError, match=reason):
            require_semantic_data_members(connection, partition, (source, substituted))
        assert service.acquire_verified_snapshot().ordinal == 0


def test_recovered_semantic_batch_rejects_retained_source_from_suppressed_task(tmp_path: Path) -> None:
    from memorii.core.storage_administration.revoked_identity_view import RevokedIdentities, RevokedIdentityView
    from memorii.core.storage_administration.semantic_publication import require_semantic_data_members

    source = _record("semantic_ingestion:source:retained").model_copy(update={
        "source_kind": "semantic_ingestion_source", "task_id": "task:retained",
    })
    pending = _record("semantic_ingestion:operation:retained").model_copy(update={
        "source_kind": "semantic_ingestion_preplanning_control",
        "content": {"control": {"operation_fence": {"source_id": source.memory_id}}},
    })
    revoked = RevokedIdentityView(RevokedIdentities(tasks=frozenset({"task:retained"})))
    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        service.publish_memory_plane_batch((source,))
        partition = service.partition()
        with partition.transaction(write=False) as connection, pytest.raises(StorageAdministrationError, match="suppressed task"):
            require_semantic_data_members(connection, partition, (pending,), revoked=revoked)
        assert service.acquire_verified_snapshot().ordinal == 1


def test_recovered_native_ledger_entry_cannot_replace_an_occupied_identity(tmp_path: Path) -> None:
    from memorii.core.memory_evolution.observation_recovery import RECOVERY_NATIVE_ENTRY_SOURCE_KIND
    from memorii.core.storage_administration.semantic_publication import require_semantic_data_members

    memory_id = "semantic_ingestion:observation-ledger:entry:" + "1" * 64
    occupied = _record(memory_id).model_copy(update={"source_kind": "semantic_ingestion_source"})
    proposed = _record(memory_id).model_copy(update={"source_kind": RECOVERY_NATIVE_ENTRY_SOURCE_KIND})
    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        service.publish_memory_plane_batch((occupied,))
        partition = service.partition()
        with partition.transaction(write=False) as connection, pytest.raises(StorageAdministrationError, match="protected authority"):
            require_semantic_data_members(connection, partition, (proposed,))
        assert service.memory_plane_store().get_record(memory_id) == occupied
        assert service.acquire_verified_snapshot().ordinal == 1


def test_recovered_semantic_coverage_binds_authenticated_principal(tmp_path: Path) -> None:
    from memorii.core.memory_evolution.admission import GovernedSourceAdmissionService
    from memorii.core.memory_evolution.ingestion_contracts import (
        AuthenticatedIngressContext,
        DeliveryIdentity,
        DeliveryPrincipalBinding,
        RequiredOutcomeScopeSet,
    )
    from memorii.core.memory_plane.service import MemoryPlaneService
    from memorii.core.semantic_ingestion.catalog_authority import CatalogAuthorityScope
    from memorii.core.semantic_ingestion.coverage_observation import (
        coverage_observation_record,
        new_coverage_observation,
    )
    from memorii.core.storage_administration.semantic_publication import require_semantic_data_members
    from memorii.domain.enums import MemoryRecordVisibility

    principal = DeliveryPrincipalBinding.create(
        principal_subject_id="principal:one", tenant_partition_id="tenant:one", provider_identity="provider:test",
    )
    scopes = RequiredOutcomeScopeSet.create(tenant_partition_id=principal.tenant_partition_id, scopes={"user:user:one"})
    ingress = AuthenticatedIngressContext(
        delivery_principal_binding=principal, required_outcome_scopes=scopes,
        current_authorized_scopes=scopes, authenticated_agent_id="agent:one",
    )
    identity = DeliveryIdentity.create(principal, "delivery")
    source = _record("semantic_ingestion:source:" + identity.delivery_key_digest).model_copy(update={
        "source_kind": "semantic_ingestion_source", "domain": MemoryDomain.TRANSCRIPT,
        "visibility": MemoryRecordVisibility.INTERNAL_CONTROL, "is_raw_event": True,
        "user_id": "user:one", "agent_id": "agent:one", "session_id": "session:one",
        "content": {"source_admission": {"retained_authenticated_ingress": ingress.model_dump(mode="json")}},
    })
    admission = GovernedSourceAdmissionService(MemoryPlaneService()).prepare_atomic(
        source=source, delivery_identity=identity, ingress=ingress, operation_id="operation:one", evidence_only=True,
    )

    def observation_for(principal_id: str) -> CanonicalMemoryRecord:
        return coverage_observation_record(new_coverage_observation(
            source_id=source.memory_id, source_digest=admission.accepted.source_digest, source_span=None,
            source_scope_digest=scopes.required_scope_set_digest, origin_lineage_digest="1" * 64,
            session_id=source.session_id, principal_id=principal_id, agent_id=source.agent_id,
            observed_at=source.timestamp, catalog_scope=CatalogAuthorityScope(schema_version=1, kind="base"),
            catalog_digest="2" * 64, observer_binding=None,
        ))

    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        partition = service.partition()
        with partition.transaction(write=False) as connection:
            require_semantic_data_members(connection, partition, (*admission.records, observation_for("principal:one")))
            with pytest.raises(StorageAdministrationError, match="outside the source or group closure"):
                require_semantic_data_members(connection, partition, (*admission.records, observation_for("user:one")))


def test_recovery_after_intent_without_commit_aborts_to_old_state(tmp_path: Path) -> None:
    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        store = service.memory_plane_store()
        service.publish_memory_plane_batch((_record("mem:one"),), store=store)
        finalized_digest = service.acquire_verified_snapshot().tuple_digest
        _stage_publication(service, store, (_record("mem:lost"),), commit=False)
        resolution = service.resolve_pending_publication()
        assert resolution.disposition == "aborted"
        assert resolution.tuple_digest == finalized_digest
        assert store.get_record("mem:lost") is None
        assert service.publish_memory_plane_batch(
            (_record("mem:two"),), store=store
        ).ordinal == 2


def test_recovery_after_commit_without_finalize_finalizes_new_state(tmp_path: Path) -> None:
    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        store = service.memory_plane_store()
        service.publish_memory_plane_batch((_record("mem:one"),), store=store)
        staged_digest = _stage_publication(
            service, store, (_record("mem:kept"),), commit=True
        )
        resolution = service.resolve_pending_publication()
        assert resolution.disposition == "finalized"
        assert resolution.tuple_digest == staged_digest
        snapshot = service.acquire_verified_snapshot()
        assert snapshot.ordinal == 2
        assert store.get_record("mem:kept") is not None


def test_row_tampering_with_preserved_head_quarantines(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as service:
        service.initialize()
        service.publish_memory_plane_batch(
            (_record("mem:one"),), store=service.memory_plane_store()
        )
    connection = sqlite3.connect(root / "partition" / "partition.sqlite3")
    try:
        connection.execute(
            "UPDATE memory_current_records SET payload_digest = zeroblob(32)"
            " WHERE memory_id = 'mem:one'"
        )
        connection.commit()
    finally:
        connection.close()
    with StorageAdministrationService(root) as fresh_service:
        with pytest.raises(InstallationIntegrityError):
            fresh_service.acquire_verified_snapshot()
        with pytest.raises(InstallationQuarantinedError):
            fresh_service.publish_memory_plane_batch(
                (_record("mem:two"),), store=fresh_service.memory_plane_store()
            )


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE memory_batches SET member_count = member_count + 1 WHERE revision = 1",
        "UPDATE memory_record_versions SET payload_digest = zeroblob(32)"
        " WHERE memory_id = 'mem:one'",
    ],
)
def test_tampering_any_authoritative_catalog_quarantines(
    tmp_path: Path, statement: str
) -> None:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as service:
        service.initialize()
        service.publish_memory_plane_batch(
            (_record("mem:one"),), store=service.memory_plane_store()
        )
    connection = sqlite3.connect(root / "partition" / "partition.sqlite3")
    try:
        connection.execute(statement)
        connection.commit()
    finally:
        connection.close()
    with StorageAdministrationService(root) as fresh_service, pytest.raises(InstallationIntegrityError):
        fresh_service.acquire_verified_snapshot()


def test_publish_refuses_after_out_of_band_row_tampering(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as service:
        service.initialize()
        service.publish_memory_plane_batch(
            (_record("mem:one"),), store=service.memory_plane_store()
        )
    connection = sqlite3.connect(root / "partition" / "partition.sqlite3")
    try:
        connection.execute(
            "UPDATE memory_current_records SET payload_digest = zeroblob(32)"
            " WHERE memory_id = 'mem:one'"
        )
        connection.commit()
    finally:
        connection.close()
    with (
        StorageAdministrationService(root) as fresh_service,
        pytest.raises((InstallationIntegrityError, InstallationQuarantinedError)),
    ):
        fresh_service.publish_memory_plane_batch(
            (_record("mem:two"),), store=fresh_service.memory_plane_store()
        )


def test_publish_refuses_on_rolled_back_partition(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as service:
        service.initialize()
        service.publish_memory_plane_batch(
            (_record("mem:one"),), store=service.memory_plane_store()
        )
    connection = sqlite3.connect(root / "partition" / "partition.sqlite3")
    try:
        connection.execute(
            "UPDATE partition_publication SET ordinal = 0, position_kind = 'genesis',"
            " tuple_digest = '0000000000000000000000000000000000000000000000000000000000000000'"
            " WHERE id = 1"
        )
        connection.commit()
    finally:
        connection.close()
    with StorageAdministrationService(root) as fresh_service, pytest.raises(InstallationIntegrityError):
        fresh_service.publish_memory_plane_batch(
            (_record("mem:two"),), store=fresh_service.memory_plane_store()
        )


def test_interrupted_initialization_retry_completes_after_intent_only(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    root.mkdir()
    with StorageAdministrationService(root) as service:
        service._stage_initial_intent(
            installation_id="installation-retry",
            repository_id="installation-retry:default-partition",
            generation_id="generation-retry",
        )
    with StorageAdministrationService(root) as resumer:
        receipt = resumer.initialize()
        assert receipt.installation_id == "installation-retry"
        assert resumer.acquire_verified_snapshot().ordinal == 0
    with StorageAdministrationService(root) as again:
        assert again.initialize().receipt_digest == receipt.receipt_digest


def test_interrupted_initialization_retry_completes_after_data_commit(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    root.mkdir()
    with StorageAdministrationService(root) as service:
        service._stage_initial_intent(
            installation_id="installation-retry",
            repository_id="installation-retry:default-partition",
            generation_id="generation-retry",
        )
        service._stage_initial_data()
    with StorageAdministrationService(root) as resumer:
        receipt = resumer.initialize()
        assert receipt.installation_id == "installation-retry"
        assert resumer.acquire_verified_snapshot().ordinal == 0
    with StorageAdministrationService(root) as again:
        assert again.initialize().receipt_digest == receipt.receipt_digest


def test_empty_partition_file_without_control_initializes_cleanly(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as service:
        service.partition()
    with StorageAdministrationService(root) as resumer:
        receipt = resumer.initialize()
        assert resumer.acquire_verified_snapshot().ordinal == 0
    with StorageAdministrationService(root) as again:
        assert again.initialize().receipt_digest == receipt.receipt_digest


@pytest.mark.parametrize(
    ("statement", "reported_digest"),
    [
        ("UPDATE partition_publication SET tuple_digest = '" + "3" * 64 + "' WHERE id = 1", "3" * 64),
        ("UPDATE partition_publication SET generation_id = 'foreign' WHERE id = 1", "candidate"),
        ("DELETE FROM partition_publication WHERE id = 1", None),
        ("UPDATE memory_payloads SET body = zeroblob(length(body))", "old"),
    ],
    ids=["third-tuple", "foreign-generation", "missing-publication", "corrupt-old-materialization"],
)
def test_third_state_intent_quarantines_and_blocks_publication(
    tmp_path: Path, statement: str, reported_digest: str | None,
) -> None:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as service:
        service.initialize()
        store = service.memory_plane_store()
        old = service.publish_memory_plane_batch((_record("mem:one"),), store=store)
        candidate_digest = _stage_publication(
            service, store, (_record("mem:kept"),), commit=reported_digest != "old",
        )
        # Corrupt the data publication row to a value that is neither the
        # exact-old nor the exact-new tuple digest: the third-state rule.
        connection = sqlite3.connect(service.partition_path())
        try:
            connection.execute(statement)
            connection.commit()
        finally:
            connection.close()
        if reported_digest != "old":
            with pytest.raises(InstallationIntegrityError), service.partition().transaction(write=False):
                pytest.fail("an ordinary transaction reached unresolved partition data")
        assert service._control_state().quarantined_reason is None
        resolution = service.resolve_pending_publication()
        assert resolution.disposition == "quarantined"
        expected_digest = reported_digest
        if reported_digest == "candidate":
            expected_digest = candidate_digest
        elif reported_digest == "old":
            expected_digest = old.tuple_digest
        assert resolution.tuple_digest == expected_digest

    with StorageAdministrationService(root) as reopened:
        assert reopened.resolve_pending_publication().disposition == "clean"
        finalized = reopened._control.read_publication_state(reopened._repository_id())
        assert finalized is not None and finalized.payload_digest() == old.tuple_digest
        with pytest.raises(InstallationQuarantinedError):
            reopened.acquire_verified_snapshot()
        with pytest.raises(InstallationQuarantinedError):
            reopened.publish_memory_plane_batch((_record("mem:two"),))


def test_tampered_control_journal_rejects_service_use(tmp_path: Path) -> None:
    root = tmp_path / "installation"
    with StorageAdministrationService(root) as service:
        service.initialize()
    connection = sqlite3.connect(root / "control" / "control.sqlite3")
    try:
        row = connection.execute(
            "SELECT entry_json FROM control_journal ORDER BY revision DESC LIMIT 1"
        ).fetchone()
        payload = json.loads(row[0])
        payload["after_digest"] = "f" * 64
        connection.execute(
            "UPDATE control_journal SET entry_json = ?"
            " WHERE revision = (SELECT MAX(revision) FROM control_journal)",
            (json.dumps(payload),),
        )
        connection.commit()
    finally:
        connection.close()
    with pytest.raises(StorageAdministrationError), StorageAdministrationService(root):
        pass


def _stage_publication(
    service: StorageAdministrationService,
    store: SqliteMemoryPlaneStore,
    records: tuple[CanonicalMemoryRecord, ...],
    *,
    commit: bool,
) -> str:
    """Drive the protocol to a crash boundary: intent durable, commit optional."""
    from memorii.core.storage_administration.service import (
        _position_digest,
        _position_sequence,
    )

    state = service._require_operational()
    finalized = service._control.read_publication_state(service._repository_id())
    assert finalized is not None
    partition = service.partition()
    with partition.manual_write_transaction() as handle:
        connection = handle.connection
        store.apply_batch_in_transaction(connection, records, expected_revision=None)
        candidate = service._candidate_from_transaction(
            connection,
            generation_id=finalized.data_generation_id,
            epoch=state.eligibility_epoch,
        )
        partition.write_publication_row(
            connection,
            ordinal=candidate.vector.partition_ordinal,
            position_kind="batch",
            position_sequence=_position_sequence(candidate),
            position_digest=_position_digest(candidate),
            tuple_digest=candidate.payload_digest(),
            generation_id=finalized.data_generation_id,
            vector_json=candidate.vector.model_dump_json(),
            manifest_digest=candidate.manifest_digest,
        )
        intent = RuntimePublicationIntent(
            intent_id=uuid.uuid4().hex,
            repository_id=service._repository_id(),
            expected_old_discriminator=finalized.payload_digest(),
            candidate_state=candidate,
            operation_binding="memory_plane_batch",
            authority_epoch=state.eligibility_epoch,
            fence_token=finalized.vector.partition_ordinal + 1,
        )
        service._control.write_intent(
            intent,
            service._journal_entry(
                operation="publication_prepared",
                before_digest=finalized.payload_digest(),
                after_digest=candidate.payload_digest(),
            ),
        )
        if commit:
            handle.commit()
    return candidate.payload_digest()

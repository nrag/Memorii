"""Source retention seal minting proofs (M2: ingestion-time persistence).

The admission anchor is one CAS: the retained source record and its
``SourceRetentionTimeAttestation`` seal member appear and disappear together.
CAS losers mint nothing, exact redeliveries reuse the winner's seal bytes
verbatim even after the live graph revision advanced, and a tampered or
partial member fails closed. Unsealed stores keep their legacy admission
bytes with no member at all.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.admission import (
    GovernedSourceAdmissionService,
    RetainedSourceOperationRequest,
)
from memorii.core.memory_evolution.atomic_store import (
    PreplanningStoreError,
    SemanticIngestionAtomicStore,
    source_retention_seal_member_id,
)
from memorii.core.memory_evolution.delivery_coordinate_migration import (
    DeliveryCoordinateMigrationCheckpoint,
    activate_migration,
    build_migration_plan,
    certify_migration,
)
from memorii.core.memory_evolution.directory_report import classify_ownership_report, pack_ownership_report
from memorii.core.memory_evolution.directory_source import (
    DIRECTORY_INVOCATION_RECORD_KIND,
    OWNERSHIP_REPORT_FIELD,
    OWNERSHIP_SOURCE_FIELD,
    DirectoryToolCompletionV1,
    HostObservedSourceV1,
    OwnershipAliasEvidenceV1,
    OwnershipSubjectMentionV1,
    OwnershipSubjectV1,
    VerifiedOwnershipSource,
    pack_ownership_source,
)
from memorii.core.memory_evolution.graph_ingestion_time_contracts import (
    SourceRetentionTimeAttestation,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedIngressContext,
    DeliveryIdentity,
    DeliveryPrincipalBinding,
    RequiredOutcomeScopeSet,
    encode_typed_value,
)
from memorii.core.memory_evolution.ingestion_time_clock import IngestionTimeClock
from memorii.core.memory_evolution.observation_activation_runtime import (
    validate_registered_artifact,
)
from memorii.core.memory_evolution.source_governance import semantic_required_outcome_scopes_for_retained_source
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore, RecordDigestPrecondition, record_digest
from memorii.core.semantic_ingestion.contracts import RetainedSourceTextArtifact
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility
from tests.unit.core.memory_evolution.test_typed_value_artifact_integrity import (
    _publication,
)

CLOCK_NOW = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
SEAL_SCHEMAS = (
    "SourceRetentionTimeAttestation",
    "TransactionGroupCommitTimeAttestation",
)


def _governed_source(timestamp: datetime) -> CanonicalMemoryRecord:
    return CanonicalMemoryRecord(
        memory_id="semantic_ingestion:source:seal-fixture",
        domain=MemoryDomain.TRANSCRIPT,
        text="Atlas owner is Bob.",
        content={"text": "Atlas owner is Bob."},
        status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_source",
        timestamp=timestamp,
        is_raw_event=True,
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )


def _prepared(
    plane: MemoryPlaneService, *, timestamp: datetime = CLOCK_NOW,
    directory_delivery: str | None = None,
    report_alias: OwnershipAliasEvidenceV1 | None = None,
):
    principal = DeliveryPrincipalBinding.create(
        principal_subject_id="principal:a",
        tenant_partition_id="tenant:a",
        provider_identity="provider:test",
    )
    identity = DeliveryIdentity.create(principal, directory_delivery or "seal-delivery")
    scopes = {"task:sealed-directory"} if directory_delivery is not None else set()
    ingress = AuthenticatedIngressContext(
        delivery_principal_binding=principal,
        required_outcome_scopes=RequiredOutcomeScopeSet.create(
            tenant_partition_id="tenant:a", scopes=scopes
        ),
        current_authorized_scopes=RequiredOutcomeScopeSet.create(
            tenant_partition_id="tenant:a", scopes=scopes
        ),
    )
    source = _governed_source(timestamp)
    outcome_kind = "selected_pipeline_pending"
    outcome_reason = None
    if directory_delivery is not None or report_alias is not None:
        text = source.text if report_alias is None else (
            "In standup, someone said Iris owns the Atlas, but the report was not verified."
        )
        subject = OwnershipSubjectV1(
            connector_namespace="org_directory", tenant_partition_id="tenant:a",
            fact_scope="fact:directory", kind="project", external_id="project-a",
        ) if report_alias is None else report_alias.subject
        start = text.index("Atlas")
        proof_values = dict(
            enrollment_id="directory-enrollment",
            delivery_identity=identity,
            retained_message_reference="original-directory-message",
            source_time=CLOCK_NOW,
            content_digest=sha256(text.encode("utf-8")).hexdigest(),
            required_scope_set_digest=ingress.required_outcome_scopes.required_scope_set_digest,
            subject=OwnershipSubjectMentionV1(subject=subject, start=start, end=start + 5, quote="Atlas"),
            signature="0" * 128,
        )
        if report_alias is None:
            proof = DirectoryToolCompletionV1(invocation_reference="directory-invocation", **proof_values)
            source_admission = {OWNERSHIP_SOURCE_FIELD: pack_ownership_source(proof)}
        else:
            proof = HostObservedSourceV1(kind="anonymous_report", **proof_values)
            retained = RetainedSourceTextArtifact.create(
                artifact_id="retained-report", content_digest=proof.content_digest, unicode_scalar_length=len(text),
            )
            report = classify_ownership_report(
                VerifiedOwnershipSource(proof, text), retained=retained, alias=report_alias, policy_digest="1" * 64,
            )
            assert report is not None
            source_admission = {
                OWNERSHIP_SOURCE_FIELD: pack_ownership_source(proof),
                OWNERSHIP_REPORT_FIELD: pack_ownership_report(report),
            }
            outcome_kind, outcome_reason = "unsupported_input", "unsupported_grammar"
        source = source.model_copy(update={
            "memory_id": f"semantic_ingestion:source:{identity.delivery_key_digest}",
            "text": text,
            "content": {"text": text, "source_admission": source_admission},
        })
    return GovernedSourceAdmissionService(plane).prepare_atomic(
        source=source,
        delivery_identity=identity,
        ingress=ingress,
        operation_id="op:seal",
        evidence_only=True,
        outcome_kind=outcome_kind,
        outcome_reason=outcome_reason,
    )


def _sealed_store(tmp_path, *, seal_schemas=SEAL_SCHEMAS, persistent=False):
    plane = MemoryPlaneService(
        record_store=JsonlMemoryPlaneStore(tmp_path / "store") if persistent else None
    )
    clock = [CLOCK_NOW]
    history = None if seal_schemas is None else _publication(tmp_path, schemas=seal_schemas)
    writers = SemanticWriterAdmissionStore(
        plane,
        bounded_preplanning_ownership_manifest(),
        now_provider=lambda: clock[0],
        typed_value_registry_history=history,
    )
    binding = writers.commit_binding(
        writers.create_initial_evidence_only(
            admission_id="seal-writer",
            writer_implementation_fingerprint="seal-writer",
            graph_schema_fingerprint="graph",
        )
    )
    store = SemanticIngestionAtomicStore(
        plane,
        writers,
        now_provider=lambda: clock[0],
        ingestion_time_clock=IngestionTimeClock(
            identity="test-seal-clock", now_provider=lambda: clock[0]
        ),
        typed_value_registry_history=history,
    )
    return plane, store, binding, clock


def _seal_member(plane: MemoryPlaneService, prepared):
    return plane.get_record(
        source_retention_seal_member_id(
            prepared.accepted.delivery_identity.delivery_key_digest
        )
    )


def _decoded_seal(plane: MemoryPlaneService, store, prepared) -> SourceRetentionTimeAttestation:
    member = _seal_member(plane, prepared)
    assert member is not None
    value = validate_registered_artifact(
        member.content["artifact"].encode("utf-8"),
        schema_id="SourceRetentionTimeAttestation",
        history=store._typed_value_registry_history,
        limits=store._observation_artifact_limits,
    )
    assert isinstance(value, SourceRetentionTimeAttestation)
    return value


def test_publish_admitted_source_mints_the_seal_in_the_same_cas(tmp_path) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path)
    prepared = _prepared(plane)
    member_id = source_retention_seal_member_id(
        prepared.accepted.delivery_identity.delivery_key_digest
    )
    assert plane.get_record(member_id) is None
    accepted = store.publish_admitted_source(
        prepared=prepared, writer_binding=binding
    )
    assert accepted == prepared.accepted
    member = plane.get_record(member_id)
    retained = plane.get_record(prepared.accepted.source_id)
    assert member is not None and retained is not None
    # Member present exactly because the source record is present.
    assert member.source_kind == "semantic_ingestion_source_retention_attestation"
    assert member.content["semantic_ingestion_kind"] == "source_retention_attestation"
    assert set(member.content) == {"semantic_ingestion_kind", "artifact"}
    attestation = _decoded_seal(plane, store, prepared)
    fence = prepared.accepted.operation_fence_binding
    retained_record = next(
        record for record in prepared.records
        if record.memory_id == prepared.accepted.source_id
    )
    assert attestation.attestation_id == member_id
    assert attestation.source_id == fence.source_id
    assert attestation.operation_fence_id == fence.operation_fence_id
    # retained_at is the single M0 protected sample (the retained record
    # timestamp), never a fresh sample at mint time.
    assert attestation.retained_at == retained_record.timestamp
    assert attestation.clock_identity == "test-seal-clock"
    assert attestation.graph_revision == store.semantic_replay_state().graph_revision
    # source_record_digest covers the exact committed record and is never the
    # logical retry digest that excludes the retention timestamp.
    assert attestation.source_record_digest == record_digest(retained_record)
    from memorii.core.memory_evolution.admission import source_admission_source_digest

    assert (
        attestation.source_record_digest
        != source_admission_source_digest(retained_record)
    )
    assert attestation.attestation_digest != "0" * 64


def test_checked_admission_denial_and_authorized_replay(tmp_path) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path, persistent=True)
    prepared = _prepared(plane)
    before = plane.read_snapshot()

    def deny() -> None:
        raise PermissionError("authority revoked")

    with pytest.raises(PermissionError, match="authority revoked"):
        store.publish_admitted_source(
            prepared=prepared, writer_binding=binding, transaction_precondition=deny,
        )
    assert plane.read_snapshot() == before
    checks = []
    assert store.publish_admitted_source(
        prepared=prepared, writer_binding=binding, transaction_precondition=lambda: checks.append(True),
    ) == prepared.accepted
    winner = plane.read_snapshot()
    assert store.publish_admitted_source(
        prepared=prepared, writer_binding=binding, transaction_precondition=lambda: checks.append(True),
    ) == prepared.accepted
    assert len(checks) == 2
    with pytest.raises(PermissionError, match="authority revoked"):
        store.publish_admitted_source(
            prepared=prepared, writer_binding=binding, transaction_precondition=deny,
        )
    assert plane.read_snapshot() == winner


def test_checked_directory_invocation_is_atomic_and_exclusive(tmp_path) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path, persistent=True)
    prepared = _prepared(plane, directory_delivery="directory-first-delivery")
    invocation = prepared.records[-1]
    assert invocation.source_kind == DIRECTORY_INVOCATION_RECORD_KIND
    before = plane.read_snapshot()
    before_write_revision, _records = plane.read_write_snapshot()

    with pytest.raises(PreplanningStoreError, match="requires current authority"):
        store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    missing = prepared.model_copy(update={"records": prepared.records[:-1]})
    with pytest.raises(PreplanningStoreError, match="invocation member is mismatched"):
        store.publish_admitted_source(
            prepared=missing, writer_binding=binding, transaction_precondition=lambda: None,
        )
    assert plane.read_snapshot() == before

    assert store.publish_admitted_source(
        prepared=prepared, writer_binding=binding, transaction_precondition=lambda: None,
    ) == prepared.accepted
    assert plane.get_record(invocation.memory_id) == invocation
    projected_scopes = semantic_required_outcome_scopes_for_retained_source(prepared.accepted.required_outcome_scopes)
    assert projected_scopes is not None
    assert projected_scopes.required_scope_set_digest != prepared.accepted.required_outcome_scopes.required_scope_set_digest
    proof = store.reload_ownership_source_for_graph(
        operation_fence=prepared.accepted.operation_fence_binding,
        required_scope_set_digest=projected_scopes.required_scope_set_digest,
    )
    assert isinstance(proof, DirectoryToolCompletionV1)
    assert proof.invocation_reference == "directory-invocation"
    with pytest.raises(PreplanningStoreError, match="ownership source evidence is unavailable"):
        store.reload_ownership_source_for_graph(
            operation_fence=prepared.accepted.operation_fence_binding,
            required_scope_set_digest=prepared.accepted.required_outcome_scopes.required_scope_set_digest,
        )
    seal = _seal_member(plane, prepared)
    assert seal is not None
    winner = plane.read_snapshot()
    assert plane.read_write_snapshot()[0] == before_write_revision + 1
    assert {record.memory_id for record in winner[1]} - {record.memory_id for record in before[1]} == {
        *(record.memory_id for record in prepared.records), seal.memory_id,
    }

    replay = _prepared(plane, directory_delivery="directory-first-delivery")
    assert store.publish_admitted_source(
        prepared=replay, writer_binding=binding, transaction_precondition=lambda: None,
    ) == prepared.accepted
    conflicting = _prepared(plane, directory_delivery="directory-second-delivery")
    assert conflicting.records[-1].memory_id == invocation.memory_id
    with pytest.raises(PreplanningStoreError, match="partial or mismatched"):
        store.publish_admitted_source(
            prepared=conflicting, writer_binding=binding, transaction_precondition=lambda: None,
        )
    assert plane.read_snapshot() == winner

    plan = build_migration_plan(
        migration_plan_id="directory-retry-writer-transition", source_writer_epoch=binding.expected_writer_epoch,
        legacy_snapshot_token=sha256(encode_typed_value(())).hexdigest(), entries=(),
    )
    checkpoint_body = {
        "migration_plan_id": plan.migration_plan_id, "plan_digest": plan.plan_digest,
        "completed_entry_digests": (), "target_generation": 1,
    }
    checkpoint = DeliveryCoordinateMigrationCheckpoint(
        **checkpoint_body, checkpoint_digest=sha256(encode_typed_value(checkpoint_body)).hexdigest(),
    )
    certificate = certify_migration(plan, checkpoint, independent_verifier_fingerprint="verifier")
    new_writer = store._writers.transition(
        expected=binding, admission_id="directory-retry-writer-2", runtime_mode="evidence_only",
        writer_implementation_fingerprint="directory-retry-writer-2", graph_schema_fingerprint="graph",
        migration_activation=activate_migration(plan, certificate), migration_plan=plan,
        migration_checkpoint=checkpoint, migration_certificate=certificate, target_records=(),
    )
    successor = store._writers.commit_binding(new_writer)
    retry = _prepared(plane, directory_delivery="directory-first-delivery")
    assert retry.records == prepared.records
    after_transition = plane.read_write_snapshot()
    assert store.publish_admitted_source(
        prepared=retry, writer_binding=successor, transaction_precondition=lambda: None,
    ) == prepared.accepted
    assert plane.read_write_snapshot() == after_transition


def test_checked_directory_requires_a_retention_seal(tmp_path) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path, seal_schemas=None, persistent=True)
    prepared = _prepared(plane, directory_delivery="directory-first-delivery")
    before = plane.read_snapshot()
    with pytest.raises(PreplanningStoreError, match="requires a retention seal"):
        store.publish_admitted_source(
            prepared=prepared, writer_binding=binding, transaction_precondition=lambda: None,
        )
    assert plane.read_snapshot() == before


def test_checked_ownership_report_rechecks_bound_alias_records(tmp_path) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path, persistent=True)

    def alias_record(coordinate: str) -> CanonicalMemoryRecord:
        return _governed_source(CLOCK_NOW).model_copy(update={
            "memory_id": f"report-alias-fixture:{coordinate}",
            "source_kind": "report_alias_fixture",
        })

    def pin(record: CanonicalMemoryRecord) -> RecordDigestPrecondition:
        return RecordDigestPrecondition(memory_id=record.memory_id, expected_digest=record_digest(record))

    alias, target, lineage = (alias_record(coordinate) for coordinate in ("alias", "target", "lineage"))
    expected = OwnershipAliasEvidenceV1(
        subject=OwnershipSubjectV1(
            connector_namespace="org_directory", tenant_partition_id="tenant:a",
            fact_scope="fact:directory", kind="project", external_id="project-a",
        ),
        logical_entity_id="entity:project-a",
        alias_revision=pin(alias), target_revision=pin(target), lineage_head=pin(lineage),
    )
    prepared = _prepared(plane, report_alias=expected)
    assert len(prepared.records) == 5
    before = plane.read_snapshot()
    with pytest.raises(PreplanningStoreError, match="conflict is not an exact committed retry"):
        store.publish_admitted_source(
            prepared=prepared, writer_binding=binding, transaction_precondition=lambda: None,
        )
    assert plane.read_snapshot() == before
    for record in (alias, target, lineage):
        plane.upsert_record(record)

    assert store.publish_admitted_source(
        prepared=prepared, writer_binding=binding, transaction_precondition=lambda: None,
    ) == prepared.accepted
    assert _seal_member(plane, prepared) is not None

    plane.upsert_record(lineage.model_copy(update={"text": "advanced lineage"}))
    evolved = plane.read_snapshot()
    with pytest.raises(PreplanningStoreError, match="partial or mismatched"):
        store.publish_admitted_source(
            prepared=prepared, writer_binding=binding, transaction_precondition=lambda: None,
        )
    assert plane.read_snapshot() == evolved


def test_checked_cas_loser_rechecks_authority(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path, persistent=True)
    prepared = _prepared(plane)
    store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    winner = plane.read_snapshot()
    real_get = plane.get_record
    hidden = {record.memory_id for record in prepared.records}
    hidden.add(_seal_member(plane, prepared).memory_id)
    monkeypatch.setattr(plane, "get_record", lambda key: None if key in hidden else real_get(key))
    calls = []

    def check() -> None:
        calls.append(True)
        if len(calls) > 1:
            raise PermissionError("authority revoked")

    with pytest.raises(PermissionError, match="authority revoked"):
        store.publish_admitted_source(
            prepared=prepared, writer_binding=binding, transaction_precondition=check,
        )
    assert len(calls) == 2
    assert plane.read_snapshot() == winner


@pytest.mark.parametrize("tampered", [False, True])
def test_checked_replay_rejects_incomplete_or_tampered_closure(
    tmp_path, monkeypatch: pytest.MonkeyPatch, tampered: bool,
) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path, persistent=True)
    prepared = _prepared(plane)
    store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    winner = plane.read_snapshot()
    original = plane.read_snapshot_linearized
    member = _seal_member(plane, prepared)
    assert member is not None

    def altered(callback):
        def transform(revision, records):
            changed = tuple(
                (record.model_copy(update={"content": {**record.content, "artifact": "{}"}})
                 if tampered else None) if record.memory_id == member.memory_id else record
                for record in records
            )
            return callback(revision, tuple(record for record in changed if record is not None))
        return original(transform)

    monkeypatch.setattr(plane, "read_snapshot_linearized", altered)
    def deny() -> None:
        raise PermissionError("authority revoked")

    with pytest.raises(PermissionError, match="authority revoked"):
        store.publish_admitted_source(
            prepared=prepared, writer_binding=binding, transaction_precondition=deny,
        )
    with pytest.raises(PreplanningStoreError, match="partial or mismatched"):
        store.publish_admitted_source(
            prepared=prepared, writer_binding=binding, transaction_precondition=lambda: None,
        )
    assert plane.read_snapshot() == winner


def test_admit_source_mints_the_identical_seal_member(tmp_path) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path)
    prepared = _prepared(plane)
    publication = store.admit_source(prepared=prepared, writer_binding=binding)
    assert (
        publication.operation.operation_fence
        == prepared.accepted.operation_fence_binding
    )
    attestation = _decoded_seal(plane, store, prepared)
    member = _seal_member(plane, prepared)
    assert member is not None
    assert attestation.attestation_id == member.memory_id
    assert attestation.source_record_digest == record_digest(
        plane.get_record(prepared.accepted.source_id)
    )


def test_unsealed_store_admits_without_any_member(tmp_path) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path, seal_schemas=None)
    prepared = _prepared(plane)
    store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    assert _seal_member(plane, prepared) is None
    assert plane.get_record(prepared.accepted.source_id) is not None


def test_publish_cas_loser_mints_no_seal(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path)
    prepared = _prepared(plane)
    member_id = source_retention_seal_member_id(
        prepared.accepted.delivery_identity.delivery_key_digest
    )
    store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    winner_member = plane.get_record(member_id)
    records_after_winner = plane.list_records()

    # Force the loser through the CAS-conflict branch: its pre-check reads no
    # existing records, so it re-attempts the full CAS and loses it. Only the
    # pre-check is blinded; the post-conflict exactness reads see the winner.
    real_get = plane.get_record
    hidden = {record.memory_id for record in prepared.records} | {winner_member.memory_id}
    hidden_reads = [0]

    def hiding_get(memory_id):
        if memory_id in hidden:
            hidden_reads[0] += 1
            if hidden_reads[0] <= len(hidden):
                return None
        return real_get(memory_id)

    monkeypatch.setattr(plane, "get_record", hiding_get)
    loser_result = store.publish_admitted_source(
        prepared=prepared, writer_binding=binding
    )
    monkeypatch.undo()
    assert loser_result == prepared.accepted
    # The loser minted nothing: the winner's bytes are the complete set.
    assert plane.get_record(member_id) == winner_member
    assert plane.list_records() == records_after_winner


def test_exact_redelivery_reuses_winner_seal_bytes_after_graph_revision(
    tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    plane, store, binding, clock = _sealed_store(tmp_path)
    prepared = _prepared(plane)
    member_id = source_retention_seal_member_id(
        prepared.accepted.delivery_identity.delivery_key_digest
    )
    store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    winner_member = plane.get_record(member_id)
    records_after_winner = plane.list_records()

    # Redelivery arrives after the live graph revision advanced and the
    # protected clock moved: neither may break the exact committed retry or
    # relabel the winner's seal. The graph revision is descriptive only.
    clock[0] = CLOCK_NOW + timedelta(days=30)
    advanced = SimpleNamespace(graph_revision="revision:advanced")
    monkeypatch.setattr(
        SemanticIngestionAtomicStore, "semantic_replay_state", lambda self: advanced
    )
    store._ingestion_time_seal_authority_cache = None
    recovered = store.publish_admitted_source(
        prepared=prepared, writer_binding=binding
    )
    monkeypatch.undo()
    assert recovered == prepared.accepted
    assert plane.get_record(member_id) == winner_member
    assert plane.list_records() == records_after_winner


def test_tampered_seal_member_fails_the_redelivery_closed(
    tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path)
    prepared = _prepared(plane)
    member_id = source_retention_seal_member_id(
        prepared.accepted.delivery_identity.delivery_key_digest
    )
    store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    winner = plane.get_record(member_id)
    assert winner is not None
    substituted = winner.model_copy(
        update={"content": {**winner.content, "artifact": "{}"}}
    )
    real_get = plane.get_record
    monkeypatch.setattr(
        plane,
        "get_record",
        lambda memory_id: substituted if memory_id == member_id else real_get(memory_id),
    )
    with pytest.raises(
        PreplanningStoreError, match="partial or mismatched"
    ):
        store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    # Guard-deletion control: with the exactness validator deleted, the same
    # tampered redelivery would silently pass, proving the guard is the
    # load-bearing check.
    monkeypatch.setattr(
        SemanticIngestionAtomicStore,
        "_validate_retention_seal_member",
        lambda self, existing, proposed: True,
    )
    assert (
        store.publish_admitted_source(prepared=prepared, writer_binding=binding)
        == prepared.accepted
    )


def test_partial_publication_without_a_member_fails_closed(
    tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path)
    prepared = _prepared(plane)
    member_id = source_retention_seal_member_id(
        prepared.accepted.delivery_identity.delivery_key_digest
    )
    store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    real_get = plane.get_record
    monkeypatch.setattr(
        plane,
        "get_record",
        lambda memory_id: None if memory_id == member_id else real_get(memory_id),
    )
    with pytest.raises(PreplanningStoreError, match="partial or mismatched"):
        store.publish_admitted_source(prepared=prepared, writer_binding=binding)


def test_terminal_digest_accessor_joins_the_sealed_member(tmp_path) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path)
    prepared = _prepared(plane)
    store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    fence = prepared.accepted.operation_fence_binding
    digest = store.source_retention_attestation_digest(
        delivery_key_digest=prepared.accepted.delivery_identity.delivery_key_digest,
        operation_fence=fence,
    )
    assert digest == _decoded_seal(plane, store, prepared).attestation_digest
    # An unrelated fence cannot join the sealed member.
    with pytest.raises(PreplanningStoreError, match="substituted"):
        store.source_retention_attestation_digest(
            delivery_key_digest=prepared.accepted.delivery_identity.delivery_key_digest,
            operation_fence=fence.model_copy(update={"operation_fence_id": "other:fence"}),
        )


def test_terminal_digest_accessor_joins_a_retained_operation_to_its_original_seal(
    tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    plane, store, binding, _clock = _sealed_store(tmp_path)
    prepared = _prepared(plane)
    store.publish_admitted_source(prepared=prepared, writer_binding=binding)
    principal = DeliveryPrincipalBinding.create(
        principal_subject_id="principal:a", tenant_partition_id="tenant:a", provider_identity="provider:test",
    )
    ingress = AuthenticatedIngressContext(
        delivery_principal_binding=principal,
        required_outcome_scopes=prepared.accepted.required_outcome_scopes,
        current_authorized_scopes=prepared.accepted.required_outcome_scopes,
    )
    retained = GovernedSourceAdmissionService(plane).allocate_retained_source_operation(
        request=RetainedSourceOperationRequest(
            source_id=prepared.accepted.source_id,
            source_digest=prepared.accepted.source_digest,
            canonical_envelope=b"retained-seal-fixture",
        ),
        authenticated_ingress=ingress,
    )
    store.publish_retained_source_operation(accepted=retained, writer_binding=binding)
    digest = store.source_retention_attestation_digest(
        delivery_key_digest=retained.delivery_identity.delivery_key_digest,
        operation_fence=retained.operation_fence_binding,
    )
    assert digest == _decoded_seal(plane, store, prepared).attestation_digest

    link_id = "semantic_ingestion:retained-source-operation:" + retained.operation_fence_binding.operation_fence_id
    link = plane.get_record(link_id)
    assert link is not None
    substituted_link = link.model_copy(update={"content": {
        **link.content, "source_admission_index_digest": "0" * 64,
    }})
    real_get = plane.get_record
    monkeypatch.setattr(
        plane, "get_record",
        lambda memory_id: substituted_link if memory_id == link_id else real_get(memory_id),
    )
    with pytest.raises(PreplanningStoreError, match="substituted"):
        store.source_retention_attestation_digest(
            delivery_key_digest=retained.delivery_identity.delivery_key_digest,
            operation_fence=retained.operation_fence_binding,
        )


def test_noncommitting_schema3_outcome_is_explicit_null_without_a_member(
    tmp_path,
) -> None:
    """Schema-3 noncommitting closure (contract + reload failpoint).

    The composed-provider fixtures abort an all-unavailable plan before the
    group CAS, so the noncommitting-with-seal closure is proven at the two
    boundaries that enforce it: the schema-3 core contract accepts exactly
    null (and serializes it explicitly), and the reload verification branch
    accepts only null-plus-no-member.
    """

    from tests.unit.core.semantic_ingestion.test_group_result_attestation_schemas import (
        _clause_core,
        _construct_core,
    )

    core = _clause_core("noncommitting", None)
    assert core.validate_core() is not None
    # The null binding serializes explicitly (never an omitted field).
    assert (
        _construct_core(3, "noncommitting", None).model_dump()[
            "transaction_group_commit_attestation_digest"
        ]
        is None
    )

    plane, store, _binding, _clock = _sealed_store(tmp_path)
    primary = CanonicalMemoryRecord(
        memory_id="semantic_ingestion:bootstrap-graph-v3:group-commit:" + "a" * 64,
        domain=MemoryDomain.EXECUTION,
        text="",
        content={},
        status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_bootstrap_graph_v3_group_commit_primary",
        timestamp=CLOCK_NOW,
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )
    member_id = primary.memory_id + ":group_commit_attestation"
    orphan = primary.model_copy(
        update={
            "memory_id": member_id,
            "source_kind": "semantic_ingestion_transaction_group_commit_attestation",
            "content": {
                "semantic_ingestion_kind": "transaction_group_commit_attestation",
                "artifact": "{}",
            },
        }
    )

    def reload_with(digest):
        return SimpleNamespace(
            group_result_schema_version=3,
            ledger_entry_id="entry",
            ledger_entry_digest="b" * 64,
            persisted_result=SimpleNamespace(
                core=SimpleNamespace(
                    disposition="noncommitting",
                    transaction_group_commit_attestation_digest=digest,
                ),
            ),
        )

    request = SimpleNamespace()
    snapshot = {primary.memory_id: primary}
    # Explicit null with no member is the one accepted noncommitting closure.
    store._verify_group_commit_seal_snapshot(
        primary, reload_with(None), request, snapshot_records=snapshot
    )
    # An orphan member on a noncommitting result is a partial publication.
    with pytest.raises(PreplanningStoreError, match="noncommitting result"):
        store._verify_group_commit_seal_snapshot(
            primary,
            reload_with(None),
            request,
            snapshot_records={**snapshot, member_id: orphan},
        )
    # A non-null digest on a noncommitting result is equally rejected.
    with pytest.raises(PreplanningStoreError, match="noncommitting result"):
        store._verify_group_commit_seal_snapshot(
            primary, reload_with("c" * 64), request, snapshot_records=snapshot
        )

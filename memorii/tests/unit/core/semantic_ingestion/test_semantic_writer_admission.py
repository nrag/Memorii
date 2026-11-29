from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.memory_evolution.conflict_attention import (
    ConflictClarificationProcessingReceipt,
)
from memorii.core.memory_evolution.ingestion_contracts import SemanticWriterAdmission, encode_typed_value
from memorii.core.memory_evolution.writer_admission import (
    RecoveryWriterPublicationIntent,
    SemanticWriterAdmissionError,
    SemanticWriterAdmissionStore,
    _admission_digest,
    _is_atomic_clarification_projection_write,
    _is_bootstrap_graph_v3_epoch_transition_write,
    _is_bootstrap_graph_v3_terminal_write,
    _record,
    _RecoverySuccessionWriteAuthorization,
    bounded_preplanning_ownership_manifest,
    observation_ledger_ownership_manifest,
    writer_admission_from_record,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.semantic_control import (
    SEMANTIC_CONTROL_ID_PREFIXES,
    SEMANTIC_CONTROL_SOURCE_KINDS,
    semantic_control_class,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import (
    InMemoryMemoryPlaneStore,
    JsonlMemoryPlaneStore,
    MemoryPlaneGovernedWritePolicyRequiredError,
    MemoryPlaneStore,
    RecordAbsentPrecondition,
    record_digest,
)
from memorii.domain.enums import (
    CommitStatus,
    MemoryDomain,
    MemoryRecordVisibility,
)


def test_recovery_writer_succession_fences_archive_and_retained_epochs_without_publishing() -> None:
    plane = MemoryPlaneService()
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
    activation = "a" * 64
    retained_fingerprint = "b" * 64
    successor_fingerprint = "c" * 64
    archived_at = datetime(2026, 1, 1, tzinfo=UTC)
    recovered_at = datetime(2026, 2, 1, tzinfo=UTC)
    archived = SemanticWriterAdmission(
        admission_id="semantic",
        writer_namespace="semantic_ingestion",
        active_runtime_mode="verified_semantic",
        active_writer_implementation_fingerprint=retained_fingerprint,
        accepted_graph_schema_fingerprint="graph",
        writer_epoch=2,
        activated_at=archived_at,
        previous_admission_digest="d" * 64,
        activation_digest=activation,
        admission_digest=_admission_digest(
            "semantic", "verified_semantic", retained_fingerprint, "graph", 2,
            archived_at, "d" * 64, activation,
        ),
    )
    retained = archived.model_copy(
        update={
            "active_runtime_mode": "evidence_only",
            "writer_epoch": 3,
            "previous_admission_digest": archived.admission_digest,
            "admission_digest": _admission_digest(
                "semantic", "evidence_only", retained_fingerprint, "graph", 3,
                archived_at, archived.admission_digest, activation,
            ),
        },
    )
    manifest = observation_ledger_ownership_manifest()
    archived_record = _record(archived, manifest, archived_at)
    retained_record = _record(retained, manifest, archived_at)
    successor_arguments = {
        "successor_activation_digest": "e" * 64,
        "successor_writer_implementation_fingerprint": successor_fingerprint,
        "activated_at": recovered_at,
    }
    before = plane.read_write_snapshot()
    prepared = writers.prepare_recovery_succession(
        snapshot=(archived_record,),
        retained_writer_record=retained_record,
        archived_writer_admission_digest=archived.admission_digest,
        archived_activation_digest=activation,
        **successor_arguments,
    )
    successor, ownership = writer_admission_from_record(prepared.successor_record)
    assert prepared.archived_binding == writers.commit_binding(archived)
    assert prepared.retained_binding == writers.commit_binding(retained)
    assert prepared.archived_precondition.expected_digest == record_digest(archived_record)
    assert successor.previous_admission_digest == retained.admission_digest
    assert successor.writer_epoch == 4
    assert successor.active_runtime_mode == "evidence_only"
    assert successor.active_writer_implementation_fingerprint == successor_fingerprint
    assert ownership == manifest
    assert prepared.successor_binding == writers.commit_binding(successor)
    assert plane.read_write_snapshot() == before

    with pytest.raises(SemanticWriterAdmissionError, match="divergent"):
        writers.prepare_recovery_succession(
            snapshot=(retained_record,),
            retained_writer_record=archived_record,
            archived_writer_admission_digest=retained.admission_digest,
            archived_activation_digest=activation,
            **successor_arguments,
        )
    with pytest.raises(SemanticWriterAdmissionError, match="verified activated authority"):
        writers.prepare_recovery_succession(
            snapshot=(archived_record,),
            retained_writer_record=retained_record,
            archived_writer_admission_digest=retained.admission_digest,
            archived_activation_digest=activation,
            **successor_arguments,
        )
    unresolved = CanonicalMemoryRecord(
        memory_id="semantic_ingestion:preplanning:example",
        domain=MemoryDomain.EXECUTION,
        text="",
        source_kind="semantic_ingestion_preplanning_control",
        status=CommitStatus.COMMITTED,
        content={"control": {"writer_binding": prepared.archived_binding.model_dump(), "state": "preplanning", "lease": None}},
    )
    with pytest.raises(SemanticWriterAdmissionError, match="archived writer to be drained"):
        writers.prepare_recovery_succession(
            snapshot=(archived_record, unresolved),
            retained_writer_record=retained_record,
            archived_writer_admission_digest=archived.admission_digest,
            archived_activation_digest=activation,
            **successor_arguments,
        )


@pytest.mark.parametrize("custom_limits", (False, True))
def test_atomic_owners_cannot_change_configured_observation_limits(custom_limits):
    from memorii.core.memory_evolution.observation_activation_runtime import DEFAULT_OBSERVATION_ARTIFACT_LIMITS

    plane = MemoryPlaneService()
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
    limits = DEFAULT_OBSERVATION_ARTIFACT_LIMITS
    if custom_limits:
        limits = replace(limits, maximum_envelope_bytes=limits.maximum_envelope_bytes // 2)
    SemanticIngestionAtomicStore(plane, writers, observation_artifact_limits=limits)
    SemanticIngestionAtomicStore(plane, writers, observation_artifact_limits=limits)
    before = plane.read_write_snapshot()
    with pytest.raises(SemanticWriterAdmissionError, match="already configured"):
        SemanticIngestionAtomicStore(
            plane, writers,
            observation_artifact_limits=replace(limits, maximum_envelope_bytes=limits.maximum_envelope_bytes - 1),
        )
    assert plane.read_write_snapshot() == before


def _bootstrap_graph_v3_epoch_transition_records() -> tuple[CanonicalMemoryRecord, ...]:
    """The exact content join emitted by the dedicated graph epoch store."""
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    request_core_digest = sha256(b"graph-request-core").hexdigest()
    epoch_digest = sha256(b"graph-epoch").hexdigest()
    transition_digest = sha256(b"graph-transition").hexdigest()
    epoch = {
        "request_core_digest": request_core_digest,
        "epoch_digest": epoch_digest,
        "epoch": 0,
    }

    def record(*, kind: str, content: dict[str, object]) -> CanonicalMemoryRecord:
        return CanonicalMemoryRecord(
            memory_id=f"semantic_ingestion:bootstrap_graph_v3:{kind}",
            domain=MemoryDomain.EXECUTION,
            text="",
            content=content,
            status=CommitStatus.COMMITTED,
            source_kind=f"semantic_ingestion_bootstrap_graph_v3_{kind}",
            timestamp=timestamp,
            visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        )

    return (
        record(
            kind="epoch",
            content={"semantic_ingestion_kind": "bootstrap_graph_v3_epoch", "epoch": epoch},
        ),
        record(
            kind="epoch_head",
            content={
                "semantic_ingestion_kind": "bootstrap_graph_v3_epoch_head",
                "request_core_digest": request_core_digest,
                "epoch": 0,
                "epoch_digest": epoch_digest,
            },
        ),
        record(
            kind="epoch_transition",
            content={
                "semantic_ingestion_kind": "bootstrap_graph_v3_epoch_transition",
                "transition_digest": transition_digest,
                "transition": {"transition_digest": transition_digest},
                "epoch": epoch,
            },
        ),
    )


def test_recovery_writer_intent_cannot_bypass_the_custody_checked_cas() -> None:
    plane = MemoryPlaneService()
    SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
    record = CanonicalMemoryRecord(
        memory_id="unrelated-transcript",
        domain=MemoryDomain.TRANSCRIPT,
        text="ordinary memory",
        source_kind="transcript",
        status=CommitStatus.COMMITTED,
    )
    authorization = _RecoverySuccessionWriteAuthorization(RecoveryWriterPublicationIntent(
        predecessor_digest="a" * 64,
        plan_digest="b" * 64,
        activation_digest="c" * 64,
        write_revision=0,
        partition_identity=(0, 0),
        current_records_digest="d" * 64,
        effect_records_digest="e" * 64,
        signer_key_id="custody-owner",
        signature="0" * 128,
    ))
    before = plane.read_write_snapshot()
    with pytest.raises(SemanticWriterAdmissionError, match="does not match the exact staged batch"):
        plane.conditionally_write_records(
            (record,), preconditions=(RecordAbsentPrecondition(memory_id=record.memory_id),), authorization=authorization,
        )
    assert plane.read_write_snapshot() == before


def test_bootstrap_graph_v3_epoch_transition_admits_exact_atomic_record_tuple() -> None:
    records = _bootstrap_graph_v3_epoch_transition_records()

    assert _is_bootstrap_graph_v3_epoch_transition_write(list(records), [])

    bad_head = records[1].model_copy(
        update={"content": records[1].content | {"epoch_digest": sha256(b"other").hexdigest()}}
    )
    assert not _is_bootstrap_graph_v3_epoch_transition_write(
        [records[0], bad_head, records[2]], []
    )


def _clarification_terminal_pair(
    outcome: str = "rejected",
) -> tuple[CanonicalMemoryRecord, CanonicalMemoryRecord]:
    operation_id = sha256(b"clarification-operation").hexdigest()
    conflict_revision = sha256(b"conflict-revision").hexdigest()
    resulting_revision = sha256(b"resulting-revision").hexdigest()
    proposal_digest = sha256(b"proposal").hexdigest()
    policy_fingerprint = sha256(b"policy").hexdigest()
    semantic_result_digest = sha256(b"semantic-result").hexdigest()
    body: dict[str, object] = {
        "processing_operation_id": operation_id,
        "conflict_id": "conflict",
        "conflict_revision": conflict_revision,
        "resulting_conflict_revision": resulting_revision,
        "proposal_digest": proposal_digest,
        "source_user_event_id": "user-event",
        "source_user_event_digest": sha256(b"user-event").hexdigest(),
        "policy_fingerprint": policy_fingerprint,
        "committed_outcome": outcome,
        "semantic_result_digest": semantic_result_digest,
        "semantic_terminal_hex": None,
        "graph_delta_hex": None,
        "graph_delta_digest": None,
        "semantic_event_batch_id": None,
        "semantic_event_batch_digest": None,
        "graph_revision_before": None,
        "graph_revision_after": None,
        "semantic_recovery_authority_generation": None,
        "semantic_recovery_authority_id": None,
    }
    transaction_id = f"clarification-{operation_id}"
    transaction_digest = sha256(encode_typed_value(body)).hexdigest()
    receipt = ConflictClarificationProcessingReceipt.create(
        processing_operation_id=operation_id,
        conflict_id="conflict",
        conflict_revision=resulting_revision,
        proposal_digest=proposal_digest,
        policy_fingerprint=policy_fingerprint,
        semantic_transaction_id=transaction_id,
        semantic_transaction_digest=transaction_digest,
        semantic_result_digest=semantic_result_digest,
        committed_outcome=outcome,
        committed_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    transaction_record = CanonicalMemoryRecord(
        memory_id=f"semantic_ingestion:clarification:transaction:{operation_id}",
        domain=MemoryDomain.EXECUTION,
        text="",
        content={
            "semantic_ingestion_kind": "conflict_clarification_transaction",
            "semantic_transaction_id": transaction_id,
            "semantic_transaction_digest": transaction_digest,
            "transaction": body,
        },
        status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_conflict_clarification_transaction",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )
    receipt_record = CanonicalMemoryRecord(
        memory_id=f"semantic_ingestion:clarification:receipt:{operation_id}",
        domain=MemoryDomain.EXECUTION,
        text="",
        content={
            "semantic_ingestion_kind": "conflict_clarification_processing_receipt",
            "receipt": receipt.model_dump(mode="json"),
        },
        status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_conflict_clarification_receipt",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )
    return transaction_record, receipt_record


@pytest.mark.parametrize("outcome", ["rejected", "insufficient"])
def test_detached_clarification_terminal_pair_is_not_admitted(
    outcome: str,
) -> None:
    """A receipt pair cannot stand in for its same-plane conflict closure."""
    records = _clarification_terminal_pair(outcome)
    assert not _is_atomic_clarification_projection_write(records, [])


def test_direct_governed_write_rejects_detached_clarification_receipt_pair() -> None:
    """The MemoryPlane policy, not just its helper, rejects the loose pair."""

    backend = InMemoryMemoryPlaneStore()
    plane = MemoryPlaneService(record_store=backend)
    admissions = SemanticWriterAdmissionStore(
        plane, bounded_preplanning_ownership_manifest()
    )
    admission = admissions.create_initial_evidence_only(
        admission_id="writer-admission",
        writer_implementation_fingerprint="writer-fingerprint",
        graph_schema_fingerprint="schema-fingerprint",
    )
    atomic = SemanticIngestionAtomicStore(plane, admissions)
    authorization = admissions._authorize_atomic(
        admissions.commit_binding(admission), capability=atomic._write_capability
    )
    records = _clarification_terminal_pair()
    before = backend.read_snapshot()

    with pytest.raises(SemanticWriterAdmissionError):
        plane.conditionally_write_records(
            records,
            preconditions=tuple(
                RecordAbsentPrecondition(memory_id=record.memory_id)
                for record in records
            ),
            authorization=authorization,
        )

    assert backend.read_snapshot() == before


@pytest.mark.parametrize(
    "mutation",
    [
        "missing",
        "duplicate",
        "foreign_kind",
        "mismatched_operation_ids",
        "wrong_prefix",
        "divergent_binding",
    ],
)
def test_no_projection_clarification_terminal_pair_rejects_every_mutated_family(
    mutation: str,
) -> None:
    transaction, receipt = _clarification_terminal_pair()
    if mutation == "missing":
        records = (transaction,)
    elif mutation == "duplicate":
        records = (transaction, receipt, receipt)
    elif mutation == "foreign_kind":
        records = (transaction, receipt.model_copy(update={"source_kind": "semantic_ingestion_event_batch"}))
    elif mutation == "mismatched_operation_ids":
        body = dict(transaction.content["transaction"])
        body["processing_operation_id"] = sha256(b"other-operation").hexdigest()
        records = (
            transaction.model_copy(
                update={
                    "content": transaction.content
                    | {
                        "semantic_transaction_digest": sha256(encode_typed_value(body)).hexdigest(),
                        "transaction": body,
                    }
                }
            ),
            receipt,
        )
    elif mutation == "wrong_prefix":
        records = (transaction, receipt.model_copy(update={"memory_id": "clarification:receipt:wrong"}))
    else:
        body = dict(transaction.content["transaction"])
        body["proposal_digest"] = sha256(b"other-proposal").hexdigest()
        records = (
            transaction.model_copy(
                update={
                    "content": transaction.content
                    | {
                        "semantic_transaction_digest": sha256(encode_typed_value(body)).hexdigest(),
                        "transaction": body,
                    }
                }
            ),
            receipt,
        )
    assert not _is_atomic_clarification_projection_write(records, [])


def test_certified_current_writer_is_recoverable_and_exact() -> None:
    admission = SemanticWriterAdmissionStore(
        MemoryPlaneService(),
        bounded_preplanning_ownership_manifest(),
        now_provider=lambda: datetime(2026, 1, 1, tzinfo=UTC),
    )
    current = admission.create_initial_evidence_only(
        admission_id="writer-admission",
        writer_implementation_fingerprint="writer-fingerprint",
        graph_schema_fingerprint="schema-fingerprint",
    )
    binding = admission.commit_binding(current)

    assert admission.require_current(binding).content["admission"] == current.model_dump(mode="json")
    assert (
        admission.create_initial_evidence_only(
            admission_id="writer-admission",
            writer_implementation_fingerprint="writer-fingerprint",
            graph_schema_fingerprint="schema-fingerprint",
        )
        == current
    )


def test_stale_unbound_and_mismatched_writers_are_rejected() -> None:
    admission = SemanticWriterAdmissionStore(MemoryPlaneService(), bounded_preplanning_ownership_manifest())
    current = admission.create_initial_evidence_only(
        admission_id="writer-admission",
        writer_implementation_fingerprint="writer-fingerprint",
        graph_schema_fingerprint="schema-fingerprint",
    )
    stale = admission.commit_binding(current).model_copy(update={"expected_writer_epoch": 2})

    with pytest.raises(SemanticWriterAdmissionError):
        admission.require_current(stale)
    with pytest.raises(SemanticWriterAdmissionError):
        admission.create_initial_evidence_only(
            admission_id="other",
            writer_implementation_fingerprint="writer-fingerprint",
            graph_schema_fingerprint="schema-fingerprint",
        )
    assert (
        admission.require_current(admission.commit_binding(current)).memory_id
        == "semantic_ingestion:writer_admission:current"
    )


@pytest.mark.parametrize("backend_kind", ["memory", "jsonl"])
@pytest.mark.parametrize(
    "route",
    [
        "service_stage",
        "service_write",
        "service_upsert",
        "service_conditional",
        "unit_of_work",
        "store_stage",
        "store_write",
        "store_upsert",
        "store_apply",
    ],
)
def test_governed_writer_records_reject_every_unbound_generic_route(
    tmp_path: Path,
    backend_kind: str,
    route: str,
) -> None:
    backend: MemoryPlaneStore = (
        InMemoryMemoryPlaneStore() if backend_kind == "memory" else JsonlMemoryPlaneStore(tmp_path / route)
    )
    plane = MemoryPlaneService(record_store=backend)
    admissions = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
    current = admissions.create_initial_evidence_only(
        admission_id="writer-admission",
        writer_implementation_fingerprint="writer-fingerprint",
        graph_schema_fingerprint="schema-fingerprint",
    )
    forged = admissions.require_current(admissions.commit_binding(current)).model_copy(
        update={"memory_id": "semantic_ingestion:forged-writer-admission"}
    )
    before = backend.read_snapshot()

    with pytest.raises(SemanticWriterAdmissionError):
        if route == "service_stage":
            plane.stage_record(forged)
        elif route == "service_write":
            plane.write_records((forged,))
        elif route == "service_upsert":
            plane.upsert_record(forged)
        elif route == "service_conditional":
            plane.conditionally_write_records(
                (forged,),
                preconditions=(RecordAbsentPrecondition(memory_id=forged.memory_id),),
            )
        elif route == "unit_of_work":
            with plane.unit_of_work() as unit_of_work:
                plane.write_records((forged,))
                unit_of_work.commit()
        elif route == "store_stage":
            backend.stage_record(forged)
        elif route == "store_write":
            backend.write_records((forged,))
        elif route == "store_upsert":
            backend.upsert_record(forged)
        else:
            backend.apply_batch(
                (forged,),
                expected_revision=backend.revision(),
                preconditions=(RecordAbsentPrecondition(memory_id=forged.memory_id),),
            )

    assert backend.read_snapshot() == before


def test_reopened_jsonl_backend_denies_governed_write_before_policy_reinstall(tmp_path: Path) -> None:
    path = tmp_path / "reopened"
    first_backend = JsonlMemoryPlaneStore(path)
    first_plane = MemoryPlaneService(record_store=first_backend)
    admissions = SemanticWriterAdmissionStore(first_plane, bounded_preplanning_ownership_manifest())
    current = admissions.create_initial_evidence_only(
        admission_id="writer-admission",
        writer_implementation_fingerprint="writer-fingerprint",
        graph_schema_fingerprint="schema-fingerprint",
    )
    forged = admissions.require_current(admissions.commit_binding(current)).model_copy(
        update={"memory_id": "semantic_ingestion:forged-after-reopen"}
    )
    reopened = JsonlMemoryPlaneStore(path)
    before = reopened.read_snapshot()

    with pytest.raises(MemoryPlaneGovernedWritePolicyRequiredError):
        reopened.write_records((forged,))

    assert reopened.read_snapshot() == before


@pytest.mark.parametrize("backend_kind", ["memory", "jsonl"])
@pytest.mark.parametrize(
    "source_kind",
    [
        "semantic_ingestion_source",
        "semantic_ingestion_metadata_poor_snapshot",
        "semantic_ingestion_admission_index",
        "semantic_ingestion_profile_selection",
        "semantic_ingestion_profile_verification",
        "semantic_ingestion_profile_outcome",
    ],
)
def test_admission_records_reject_unbound_generic_writes(tmp_path: Path, backend_kind: str, source_kind: str) -> None:
    backend: MemoryPlaneStore = (
        InMemoryMemoryPlaneStore() if backend_kind == "memory" else JsonlMemoryPlaneStore(tmp_path / source_kind)
    )
    plane = MemoryPlaneService(record_store=backend)
    admissions = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
    current = admissions.create_initial_evidence_only(
        admission_id="writer-admission", writer_implementation_fingerprint="writer", graph_schema_fingerprint="schema"
    )
    forged = admissions.require_current(admissions.commit_binding(current)).model_copy(
        update={"memory_id": f"semantic_ingestion:forged:{source_kind}", "source_kind": source_kind}
    )
    before = backend.read_snapshot()
    with pytest.raises(SemanticWriterAdmissionError):
        plane.write_records((forged,))
    assert backend.read_snapshot() == before


@pytest.mark.parametrize(
    ("memory_id", "source_kind"),
    (
        *tuple(
            (f"ordinary:semantic-control-source:{index}", source_kind)
            for index, source_kind in enumerate(sorted(SEMANTIC_CONTROL_SOURCE_KINDS))
        ),
        *tuple((f"{prefix}direct-cas-probe", "ordinary") for prefix in SEMANTIC_CONTROL_ID_PREFIXES),
    ),
)
def test_every_semantic_control_source_and_namespace_rejects_direct_cas(
    memory_id: str,
    source_kind: str,
) -> None:
    backend = InMemoryMemoryPlaneStore()
    plane = MemoryPlaneService(record_store=backend)
    admissions = SemanticWriterAdmissionStore(
        plane,
        bounded_preplanning_ownership_manifest(),
    )
    admissions.create_initial_evidence_only(
        admission_id="writer-admission",
        writer_implementation_fingerprint="writer-fingerprint",
        graph_schema_fingerprint="schema-fingerprint",
    )
    forged = CanonicalMemoryRecord(
        memory_id=memory_id,
        domain=MemoryDomain.SEMANTIC,
        text="forged semantic control",
        content={},
        status=CommitStatus.COMMITTED,
        source_kind=source_kind,
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )
    before = backend.read_snapshot()

    with pytest.raises(SemanticWriterAdmissionError):
        plane.conditionally_write_records(
            (forged,),
            preconditions=(RecordAbsentPrecondition(memory_id=forged.memory_id),),
        )

    assert backend.read_snapshot() == before


@pytest.mark.parametrize(
    ("memory_id", "source_kind"),
    (
        (
            "semantic_ingestion:bootstrap-v3-recovery:" + ("a" * 64),
            "semantic_ingestion_bootstrap_v3_recovery_index",
        ),
        (
            "semantic_ingestion:source-normalization-recovery:" + ("b" * 64),
            "semantic_ingestion_source_normalization_recovery_index",
        ),
    ),
)
def test_recovery_indices_are_classified_as_recovery_namespaces(
    memory_id: str,
    source_kind: str,
) -> None:
    record = CanonicalMemoryRecord(
        memory_id=memory_id,
        domain=MemoryDomain.EXECUTION,
        text="",
        content={},
        status=CommitStatus.COMMITTED,
        source_kind=source_kind,
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )

    assert semantic_control_class(record) == "recovery"


def test_mismatched_bootstrap_recovery_namespace_stays_unknown() -> None:
    record = CanonicalMemoryRecord(
        memory_id="semantic_ingestion:bootstrap-v3-recovery:" + ("c" * 64),
        domain=MemoryDomain.EXECUTION,
        text="",
        content={},
        status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_bootstrap_handoff_marker",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )

    assert semantic_control_class(record) == "unknown"


def test_schema4_terminal_writer_closure_requires_exact_revocation_member() -> None:
    """Schema 4 is source-only only when its member binds to this terminal."""
    operation_id = "operation:revoked"
    control_id = "semantic_ingestion:operation:" + operation_id
    terminal = {
        "state": "terminal_published", "request_digest": "r" * 64,
        "operation_fence_binding_digest": "f" * 64,
        "completed_lease_binding_digest": "l" * 64,
        "writer_commit_binding_digest": "w" * 64,
        "control_epoch_digest": "e" * 64, "locator_digest": "x" * 64,
        "terminal_control_digest": "t" * 64,
        "publication_operation_generation": 2,
        "publication_artifact_generation": 2,
    }
    identity = {
        "member_manifest_digest": "m" * 64,
        "terminal_control_digest": "t" * 64,
        "locator_digest": "x" * 64,
        "normalization_replay_digest": "n" * 64,
    }
    noncommit = {
        "reason": "authorization_revoked_before_commit",
        "request_digest": "r" * 64,
        "operation_fence_binding_digest": "f" * 64,
        "operation_lease_binding_digest": "l" * 64,
        "writer_commit_binding_digest": "w" * 64,
        "control_epoch_digest": "e" * 64,
    }
    member = {"member_id": "pre-group-noncommit", "kind": "bootstrap_graph_pre_group_noncommit"}
    reload = {
        "final_write_identity": identity, "terminal_control": terminal,
        "terminal_member_schema_version": 4,
        "pre_group_noncommit": noncommit,
    }

    def record(memory_id: str, kind: str, **content: object) -> SimpleNamespace:
        return SimpleNamespace(memory_id=memory_id, content={"semantic_ingestion_kind": kind, **content})

    control = record(control_id, "preplanning_operation_control", control={"generation": 2, "state": "terminal", "lease": None})
    governed = [
        control,
        record("manifest", "bootstrap_graph_v3_terminal_manifest", members=(member,), manifest_digest="m" * 64),
        record("terminal", "bootstrap_graph_v3_terminal_control", terminal_control=terminal),
        record("identity", "bootstrap_graph_v3_terminal_identity", identity=identity),
        record("locator", "bootstrap_graph_v3_terminal_locator", handoff_digest="h" * 64, locator_digest="x" * 64, reload=reload),
        record("request", "bootstrap_graph_v3_terminal_locator", coordinator_request_digest="r" * 64, locator_digest="x" * 64, reload=reload),
        record("recovery", "bootstrap_graph_v3_terminal_locator", normalization_recovery_key_digest="k" * 64, normalization_replay_digest="n" * 64, locator_digest="x" * 64, reload=reload),
        record("member", "bootstrap_graph_v3_member", member=member),
    ]
    current = (record(control_id, "preplanning_operation_control", control={"generation": 1}),)

    assert _is_bootstrap_graph_v3_terminal_write(governed, current)
    reload["pre_group_noncommit"] = {**noncommit, "reason": "forged"}
    assert not _is_bootstrap_graph_v3_terminal_write(governed, current)

"""Check the narrow write capability without claiming archive verification."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
from memorii.core.memory_evolution.ingestion_contracts import SemanticWriterAdmission
from memorii.core.memory_evolution.writer_admission import (
    SemanticGovernedWritePolicy,
    SemanticWriterAdmissionError,
    SemanticWriterAdmissionStore,
    _admission_digest,
    _record,
    bounded_preplanning_ownership_manifest,
    observation_ledger_ownership_manifest,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import RecordAbsentPrecondition, RecordDigestPrecondition, record_digest
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.semantic_ingestion.catalog_authority import (
    AuthenticatedPrincipalAgent,
    CatalogAuthorityScope,
    CatalogOwnerVisibilityGrant,
    FactScopeGrant,
    StructuredFactReadAuthority,
    StructuredGrantState,
)
from memorii.core.storage_administration.service import StorageAdministrationService


def test_recovered_native_recall_preparation_arms_only_the_exact_absent_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    at = datetime(2026, 1, 1, tzinfo=UTC)
    deployment = "e" * 64
    authenticated = AuthenticatedPrincipalAgent(principal_id="owner:test", agent_id="agent:local")
    authority = StructuredFactReadAuthority(
        authenticated=authenticated,
        fact_grant=FactScopeGrant(
            grant_id=f"native-fact:{deployment}", grant_version=1, fact_scope="task:fixture",
            authenticated=authenticated,
        ),
        catalog_visibility_grant=CatalogOwnerVisibilityGrant(
            grant_id=f"native-catalog:{deployment}", grant_version=1, purpose="visibility_status",
            catalog_scope=CatalogAuthorityScope(schema_version=1, kind="base"), authenticated=authenticated,
        ),
    )
    admission = SemanticWriterAdmission(
        admission_id="semantic", writer_namespace="semantic_ingestion", active_runtime_mode="verified_semantic",
        active_writer_implementation_fingerprint="b" * 64, accepted_graph_schema_fingerprint="graph",
        writer_epoch=4, activated_at=at, previous_admission_digest="c" * 64, activation_digest="d" * 64,
        admission_digest=_admission_digest("semantic", "verified_semantic", "b" * 64, "graph", 4, at, "c" * 64, "d" * 64),
    )
    row = _record(admission, observation_ledger_ownership_manifest(), at)

    with StorageAdministrationService(tmp_path / "installation") as service:
        service.initialize()
        plane = MemoryPlaneService(record_store=PublishedMemoryPlaneStore(service, service.memory_plane_store()))
        writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
        atomic = SemanticIngestionAtomicStore(plane, writers)
        monkeypatch.setattr(plane, "get_record", lambda memory_id: row if memory_id == row.memory_id else None)
        binding = writers.commit_binding(admission)

        def prepare(*, task_id: str = "fixture"):
            return atomic.prepare_recovered_native_recall_grants(
                authority, task_id=task_id, deployment_digest=deployment, timestamp=at,
            )

        with pytest.raises(PreplanningStoreError, match="verification-only"):
            prepare()
        monkeypatch.setattr(atomic, "_observation_recovery_runtime", SimpleNamespace(
            authority=None, governance=SimpleNamespace(writer=binding),
        ))
        with pytest.raises(SemanticWriterAdmissionError, match="bound recovered writer"):
            prepare()
        writers._bind_recovered_observation_writer(capability=atomic._write_capability, binding=binding)
        with pytest.raises(PreplanningStoreError, match="exact base-catalog deployment"):
            prepare(task_id="other")

        prepared = prepare()
        fact, catalog = prepared.records
        states = tuple(StructuredGrantState.model_validate(record.content["state"]) for record in prepared.records)
        assert tuple(state.grant_kind for state in states) == ("fact", "catalog_visibility")
        assert all(state.active for state in states)
        assert prepared.preconditions == (
            RecordAbsentPrecondition(memory_id=fact.memory_id),
            RecordAbsentPrecondition(memory_id=catalog.memory_id),
            RecordDigestPrecondition(memory_id=row.memory_id, expected_digest=record_digest(row)),
        )
        policy = SemanticGovernedWritePolicy(writers)
        with pytest.raises(SemanticWriterAdmissionError, match="exact absent pair"):
            policy.validate(prepared.records, (row,), prepared.authorization)
        differing = catalog.model_copy(update={"timestamp": at.replace(day=2)})
        with atomic.recovered_native_recall_publication(prepared):
            assert policy.required_current_record_ids(prepared.records, prepared.authorization) == frozenset(
                (row.memory_id, fact.memory_id, catalog.memory_id)
            )
            policy.validate(prepared.records, (row,), prepared.authorization)
            for records, current, authorization in (
                ((fact, differing), (row,), prepared.authorization),
                (prepared.records, (row, catalog), prepared.authorization),
                (prepared.records, (), prepared.authorization),
                (prepared.records, (row,), replace(prepared.authorization)),
                (prepared.records, (row,), prepared.authorization.writer),
            ):
                with pytest.raises(SemanticWriterAdmissionError):
                    policy.validate(records, current, authorization)
        with (
            pytest.raises(SemanticWriterAdmissionError, match="not prepared by this writer"),
            atomic.recovered_native_recall_publication(prepared),
        ):
            pytest.fail("spent authorization was replayed")

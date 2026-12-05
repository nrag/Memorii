"""Partial outcomes use the admission's scoped, source-bound read path."""

from __future__ import annotations

import base64
from contextlib import nullcontext
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.admission import (
    GovernedSourceAdmissionService,
    ProtectedAdmissionIndex,
    SemanticIngestionOutcomeLookupRequest,
    SemanticIngestionPartialOutcomeLookupResponse,
    source_admission_index_record_id,
    source_admission_record_content_digest,
)
from memorii.core.memory_evolution.atomic_store import (
    _primary_prepared_source_record_id,
    source_retention_seal_member_id,
)
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
    GovernedSourceAdmissionFact,
    ProfileSelectedPipelinePending,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedIngressContext,
    DeliveryIdentity,
    DeliveryPrincipalBinding,
    OperationFenceBinding,
    RequiredOutcomeScopeSet,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import LanguageCandidate
from memorii.core.semantic_ingestion.model_graph_authority import ModelAllUnresolvedTerminalV1
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelTextPreparationRequest,
    encode_model_partial_prepared_source_v4,
)
from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDecision
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility
from tests.unit.core.semantic_ingestion.test_model_source_preparation import _producer


def _record(memory_id, kind, content, **values):
    return CanonicalMemoryRecord(
        memory_id=memory_id, domain=MemoryDomain.TRANSCRIPT, text="", content=content,
        status=CommitStatus.COMMITTED, source_kind=kind, visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        **values,
    )


def _fixture(tmp_path, monkeypatch, *, all_unresolved=False):
    text = "NonEnglish text." if all_unresolved else "Lina repaired Orion.  NonEnglish text."
    scores = [0.001] * len(text)
    if not all_unresolved:
        scores[text.index(".")] = 0.99
    _, observation, producer = _producer(tmp_path, monkeypatch, text, scores)
    original = producer._source_language_decision

    def detect(child):
        if "NonEnglish" not in child:
            return original(child)
        return SourceLanguageDecision(
            "unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
            (LanguageCandidate(language="fr", probability_ppm=950000, model_fingerprint="d" * 64),),
        )

    monkeypatch.setattr(producer, "_source_language_decision", detect)
    partial = producer.prepare(ModelTextPreparationRequest.create(
        observation=observation, policy=producer.model_preparation_policy,
    ))
    principal = DeliveryPrincipalBinding.create(
        principal_subject_id="owner", tenant_partition_id="tenant", provider_identity="provider:test",
    )
    identity = DeliveryIdentity.create(principal, "delivery")
    fence = OperationFenceBinding.create(operation_id="operation", source_id=partial.source_id,
                                         source_digest=partial.source_digest, delivery_identity=identity)
    required = RequiredOutcomeScopeSet.create(tenant_partition_id="tenant", scopes={"scope:one"})
    ingress = AuthenticatedIngressContext(delivery_principal_binding=principal, required_outcome_scopes=required,
                                          current_authorized_scopes=required)
    index_id = source_admission_index_record_id(identity.delivery_key_digest)
    index = _record(index_id, "semantic_ingestion_admission_index", ProtectedAdmissionIndex(
        principal_binding_digest=principal.binding_digest, delivery_key_digest=identity.delivery_key_digest,
        tenant_partition_id="tenant", required_scopes=required.scopes,
        required_scope_set_digest=required.required_scope_set_digest, operation_fence_binding=fence,
    ).model_dump(mode="json"))
    verified = BootstrapProfileReleaseVerifier.verify(payloads=BootstrapProfileReleaseBuilder.build(enabled=True).payloads,
                                                       enabled=True)
    fact = GovernedSourceAdmissionFact(
        source_id=fence.source_id, source_digest=fence.source_digest,
        delivery_principal_binding_digest=fence.delivery_principal_binding_digest,
        delivery_key_digest=fence.delivery_key_digest, required_scope_set_digest=required.required_scope_set_digest,
        admission_index_digest=source_admission_record_content_digest(index),
    )
    pending = ProfileSelectedPipelinePending(
        kind="selected_pipeline_pending", coordinate=verified.coordinate, source_admission=fact,
        selection_digest=verified.selection_digest, verification_digest=verified.verification_digest,
    )
    profile = _record(f"{index_id}:outcome", "semantic_ingestion_profile_outcome", pending.model_dump(mode="json"))
    selection = _record(f"{index_id}:selection", "semantic_ingestion_profile_selection", {"status": "selected"})
    verification = _record(f"{index_id}:verification", "semantic_ingestion_profile_verification", {"status": "verified"})
    original_source = _record(partial.source_id, "semantic_ingestion_source", {}, is_raw_event=True)
    prepared = _record(_primary_prepared_source_record_id(partial.source_id), "semantic_ingestion_prepared_source", {
        "prepared_source_codec": "model_partial_prepared_source.v4",
        "prepared_source_wire": base64.b64encode(encode_model_partial_prepared_source_v4(partial)).decode("ascii"),
        "preparation_fingerprint": partial.preparation_fingerprint,
    })
    retention = _record(source_retention_seal_member_id(identity.delivery_key_digest), "semantic_ingestion_source_retention", {})
    graph_manifest = _record("terminal:manifest", "semantic_ingestion_bootstrap_graph_v3_manifest", {})
    graph_member = _record("terminal:member", "semantic_ingestion_bootstrap_graph_v3_member", {})
    records = [index, profile, selection, verification, original_source, prepared, retention, graph_manifest, graph_member]
    if all_unresolved:
        records.append(_record("semantic_ingestion:model-all-unresolved:" + fence.operation_fence_id,
                               "semantic_ingestion_model_all_unresolved_terminal", {}))

    class Plane:
        uses_jsonl_store = True

        def get_record(self, memory_id):
            return next((record for record in records if record.memory_id == memory_id), None)

        def read_snapshot_linearized(self, callback):
            return callback(1, tuple(records))

    class View:
        def __init__(self):
            self.revoked = False
            self.revoked_ids = set()

        def is_revoked_source(self, _source):
            return self.revoked

        def is_revoked_record(self, _record):
            return self.revoked

        def is_revoked_task(self, _task):
            return self.revoked

        def keeps_record(self, record):
            return not self.revoked and record.memory_id not in self.revoked_ids

    view = View()
    graph_terminal = SimpleNamespace(
        canonical_source_result=SimpleNamespace(result_digest="f" * 64,
                                                canonical_source_result=SimpleNamespace(final_status="partially_committed")),
        final_write_identity=SimpleNamespace(preparation_fingerprint=partial.preparation_fingerprint),
    )
    all_terminal = ModelAllUnresolvedTerminalV1.model_construct(
        source=partial, operation_fence_binding=fence, status="unresolved", terminal_digest="e" * 64,
    )
    atomic = SimpleNamespace(
        partial_snapshot_preflight=lambda: nullcontext(None),
        reload_admitted_source_terminal_v3=lambda **_: graph_terminal,
        reload_admitted_model_all_unresolved=lambda **_: all_terminal,
        admitted_source_terminal_evidence_records=lambda **_: (graph_manifest, graph_member),
        admitted_model_unresolved_terminal_evidence_records=lambda **_: (
            records[-1], graph_manifest, graph_member,
        ),
    )
    service = GovernedSourceAdmissionService(Plane())
    return SimpleNamespace(service=service, atomic=atomic, source=partial, fence=fence, identity=identity, ingress=ingress,
                           view=view, verified=verified, graph_terminal=graph_terminal, records=records)


def _lookup(state, *, resolve=None):
    return state.service.lookup_partial(
        SemanticIngestionOutcomeLookupRequest(delivery_identity=state.identity), authenticated_ingress=state.ingress,
        atomic_store=state.atomic, sample_revocations=lambda _: state.view,
        resolve_current_ingress=resolve or (lambda: state.ingress), verified_profile=state.verified,
    )


@pytest.mark.parametrize("all_unresolved", [False, True])
def test_partial_lookup_returns_exact_retained_range(tmp_path, monkeypatch, all_unresolved):
    state = _fixture(tmp_path, monkeypatch, all_unresolved=all_unresolved)
    result = _lookup(state)
    assert result.available and result.outcome is not None
    assert result.outcome.status == ("unresolved" if all_unresolved else "partially_committed")
    assert result.outcome.source_digest == state.source.source_digest
    assert result.outcome.operation_fence_binding_digest == state.fence.binding_digest
    entry, = result.outcome.unresolved
    expected, = state.source.unresolved
    assert entry.reason == "language_unsupported"
    assert (entry.scalar_start, entry.scalar_end) == (expected.source_range.scalar_start, expected.source_range.scalar_end)
    assert entry.quote == state.source.semantic_text[entry.scalar_start:entry.scalar_end]


def test_partial_lookup_rechecks_scope_and_revocation(tmp_path, monkeypatch):
    state = _fixture(tmp_path, monkeypatch)
    unavailable = SemanticIngestionPartialOutcomeLookupResponse()
    state.view.revoked = True
    assert _lookup(state) == unavailable
    state.view.revoked = False
    snapshots = iter((state.ingress, None))
    assert _lookup(state, resolve=lambda: next(snapshots)) == unavailable
    state.graph_terminal.canonical_source_result.canonical_source_result.final_status = "fully_committed"
    assert _lookup(state) == unavailable


def test_partial_lookup_denies_changed_preflight_record(tmp_path, monkeypatch):
    from contextlib import nullcontext

    from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore

    state = _fixture(tmp_path, monkeypatch)
    original = state.records[0]
    prepared = next(row for row in state.records if row.source_kind == "semantic_ingestion_prepared_source")
    state.atomic.partial_snapshot_matches = SemanticIngestionAtomicStore.partial_snapshot_matches
    state.atomic.partial_snapshot_preflight = lambda: nullcontext({original.memory_id: original, prepared.memory_id: prepared})
    assert _lookup(state).available
    state.atomic.partial_snapshot_preflight = lambda: nullcontext({
        original.memory_id: original.model_copy(update={"text": "different retained record"}), prepared.memory_id: prepared,
    })
    assert not _lookup(state).available
    state.atomic.partial_snapshot_preflight = lambda: nullcontext({original.memory_id: original, prepared.memory_id: prepared})
    state.records.append(prepared.model_copy(update={"memory_id": "inserted-prepared"}))
    assert not _lookup(state).available


def test_selected_children_can_all_abstain_without_a_partial_commit(tmp_path, monkeypatch):
    state = _fixture(tmp_path, monkeypatch)
    state.graph_terminal.canonical_source_result.canonical_source_result.final_status = "unresolved"
    result = _lookup(state)
    assert result.available and result.outcome is not None
    assert result.outcome.status == "unresolved" and result.outcome.unresolved


def test_partial_lookup_denies_wrong_principal_and_missing_scope(tmp_path, monkeypatch):
    state = _fixture(tmp_path, monkeypatch)
    unavailable = SemanticIngestionPartialOutcomeLookupResponse()
    foreign = DeliveryPrincipalBinding.create(
        principal_subject_id="other", tenant_partition_id="tenant", provider_identity="provider:test",
    )
    foreign_ingress = state.ingress.model_copy(update={"delivery_principal_binding": foreign})
    assert state.service.lookup_partial(
        SemanticIngestionOutcomeLookupRequest(delivery_identity=state.identity), authenticated_ingress=foreign_ingress,
        atomic_store=state.atomic, sample_revocations=lambda _: state.view,
        resolve_current_ingress=lambda: foreign_ingress, verified_profile=state.verified,
    ) == unavailable
    no_scopes = RequiredOutcomeScopeSet.create(tenant_partition_id="tenant", scopes=set())
    restricted = state.ingress.model_copy(update={"current_authorized_scopes": no_scopes})
    assert state.service.lookup_partial(
        SemanticIngestionOutcomeLookupRequest(delivery_identity=state.identity), authenticated_ingress=restricted,
        atomic_store=state.atomic, sample_revocations=lambda _: state.view,
        resolve_current_ingress=lambda: restricted, verified_profile=state.verified,
    ) == unavailable


def test_partial_lookup_denies_substituted_preparation_and_missing_verifier(tmp_path, monkeypatch):
    state = _fixture(tmp_path, monkeypatch)
    unavailable = SemanticIngestionPartialOutcomeLookupResponse()
    state.graph_terminal.final_write_identity.preparation_fingerprint = "0" * 64
    assert _lookup(state) == unavailable
    all_dir = tmp_path / "all"
    all_dir.mkdir()
    all_state = _fixture(all_dir, monkeypatch, all_unresolved=True)
    del all_state.atomic.reload_admitted_model_all_unresolved
    assert _lookup(all_state) == unavailable


@pytest.mark.parametrize("all_unresolved", [False, True])
def test_partial_lookup_suppresses_exact_terminal_evidence(tmp_path, monkeypatch, all_unresolved):
    state = _fixture(tmp_path, monkeypatch, all_unresolved=all_unresolved)
    unavailable = SemanticIngestionPartialOutcomeLookupResponse()
    suppressed = ("semantic_ingestion:model-all-unresolved:" + state.fence.operation_fence_id
                  if all_unresolved else "terminal:member")
    state.view.revoked_ids.add(suppressed)
    assert _lookup(state) == unavailable
    state.view.revoked_ids.clear()
    assert _lookup(state).available


@pytest.mark.parametrize("all_unresolved", [False, True])
def test_partial_lookup_rechecks_terminal_suppression_at_release(tmp_path, monkeypatch, all_unresolved):
    state = _fixture(tmp_path, monkeypatch, all_unresolved=all_unresolved)
    suppressed = "terminal:member" if all_unresolved else "terminal:manifest"
    reads = 0

    def revoke_at_release():
        nonlocal reads
        reads += 1
        if reads >= (4 if all_unresolved else 3):
            state.view.revoked_ids.add(suppressed)
        return state.ingress

    assert _lookup(state, resolve=revoke_at_release) == SemanticIngestionPartialOutcomeLookupResponse()
    assert reads == (4 if all_unresolved else 3)


def test_partial_lookup_rejects_missing_or_substituted_graph_evidence(tmp_path, monkeypatch):
    state = _fixture(tmp_path, monkeypatch)
    unavailable = SemanticIngestionPartialOutcomeLookupResponse()
    state.atomic.admitted_source_terminal_evidence_records = lambda **_: ()
    assert _lookup(state) == unavailable
    external = _record("not-in-snapshot", "semantic_ingestion_bootstrap_graph_v3_member", {})
    state.atomic.admitted_source_terminal_evidence_records = lambda **_: (external,)
    assert _lookup(state) == unavailable


def test_all_unresolved_lookup_requires_and_checks_complete_ledger_evidence(tmp_path, monkeypatch):
    state = _fixture(tmp_path, monkeypatch, all_unresolved=True)
    unavailable = SemanticIngestionPartialOutcomeLookupResponse()
    assert _lookup(state).available
    state.view.revoked_ids.add("terminal:member")
    assert _lookup(state) == unavailable
    state.view.revoked_ids.clear()
    state.atomic.admitted_model_unresolved_terminal_evidence_records = lambda **_: ()
    assert _lookup(state) == unavailable
    external = _record("not-in-snapshot", "semantic_ingestion_observation_ledger_entry", {})
    state.atomic.admitted_model_unresolved_terminal_evidence_records = lambda **_: (external,)
    assert _lookup(state) == unavailable

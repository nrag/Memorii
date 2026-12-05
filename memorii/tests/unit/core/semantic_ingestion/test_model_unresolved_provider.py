"""All-unresolved source outcomes stop before provider dispatch and graph handoff."""

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace

from memorii.core.provider.ingestion import ProviderIngestionCoordinator
from memorii.core.semantic_ingestion.model_graph_authority import ModelAllUnresolvedTerminalV1
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4


def test_all_unresolved_preparation_uses_its_distinct_terminal_before_handoff():
    source = ModelPartialPreparedSourceV4.model_construct(segments=())
    terminal = ModelAllUnresolvedTerminalV1.model_construct()
    fence, authorization, release, assertion, writer = (object() for _ in range(5))
    calls = []
    store = SimpleNamespace(
        assert_current_bootstrap_release=lambda **_: assertion,
        publish_model_all_unresolved_terminal=lambda **kwargs: calls.append(kwargs) or terminal,
    )
    coordinator = SimpleNamespace(
        _publish_bootstrap_preparation=lambda **_: (source, 1, object(), object(), authorization, release),
        _atomic_store=store, _current_writer_binding=lambda: writer,
    )
    result = ProviderIngestionCoordinator._bootstrap_prepare_and_handoff(
        coordinator, prepared_admission=SimpleNamespace(operation_fence_binding=fence),
        authenticated_ingress=object(), canonical_evidence_arena=object(),
    )
    assert result is terminal
    assert calls == [{"source": source, "operation_fence_binding": fence, "authorization": authorization,
                      "release_evidence": release, "release_assertion": assertion, "writer_binding": writer}]


def test_reconcile_lookup_uses_exact_source_and_does_not_publish(monkeypatch):
    from memorii.core.provider import ingestion

    source = ModelPartialPreparedSourceV4.model_construct(segments=())
    terminal = ModelAllUnresolvedTerminalV1.model_construct()
    fence = SimpleNamespace(source_id="source", source_digest="a" * 64, delivery_identity=object())
    release, ingress, assertion, writer = (object() for _ in range(4))
    calls = []
    store = SimpleNamespace(
        partial_snapshot_preflight=lambda: nullcontext(None),
        select_bootstrap_preparation_release=lambda **_: release,
        assert_current_bootstrap_release=lambda **_: assertion,
        load_model_all_unresolved_terminal=lambda **kwargs: calls.append(kwargs) or terminal,
    )
    coordinator = SimpleNamespace(
        _semantic_runtime=SimpleNamespace(prepared_source_repository=SimpleNamespace(load=lambda **_: source)),
        _bootstrap_release_evidence=release, _retained_authenticated_ingress=lambda **_: ingress,
        _atomic_store=store, _current_writer_binding=lambda: writer,
    )
    coordinator._load_model_all_unresolved_preflighted = lambda value: (
        ProviderIngestionCoordinator._load_model_all_unresolved_preflighted(coordinator, value)
    )
    monkeypatch.setattr(ingestion, "DeliveryAuthorizationRequest", lambda **kwargs: kwargs)
    result = ProviderIngestionCoordinator._load_model_all_unresolved(coordinator, fence)
    assert result is terminal
    assert len(calls) == 1 and calls[0]["source"] is source and calls[0]["operation_fence_binding"] is fence


def test_reconcile_exposes_unresolved_record_without_a_control_or_redispatch(monkeypatch):
    from memorii.core.semantic_ingestion import model_graph_authority

    fence = SimpleNamespace(operation_id="operation:one")
    terminal = SimpleNamespace(operation_fence_binding=fence)
    record = SimpleNamespace(source_kind="semantic_ingestion_model_all_unresolved_terminal",
                             content={"canonical_hex": "00"})
    monkeypatch.setattr(model_graph_authority, "decode_all_unresolved_terminal", lambda _: terminal)
    coordinator = SimpleNamespace(_memory_plane=SimpleNamespace(list_records=lambda: [record]),
                                  _load_model_all_unresolved=lambda candidate: terminal if candidate is fence else None)
    outcome, = ProviderIngestionCoordinator.reconcile(coordinator)
    assert outcome.operation_id == "operation:one"
    assert outcome.status == "evolution_pending" and not outcome.retryable
    assert outcome.failure_code == "source_preparation_unresolved" and outcome.attempt_count == 0


def test_reconcile_reports_one_unresolved_outcome_with_terminal_control(monkeypatch):
    from memorii.core.provider import ingestion
    from memorii.core.semantic_ingestion import model_graph_authority

    fence = SimpleNamespace(operation_id="operation:one")
    terminal = SimpleNamespace(operation_fence_binding=fence)
    terminal_record = SimpleNamespace(source_kind="semantic_ingestion_model_all_unresolved_terminal",
                                      content={"canonical_hex": "00"})
    control_record = SimpleNamespace(source_kind="semantic_ingestion_preplanning_control", content={"control": {}})
    control = SimpleNamespace(operation_fence=fence, state="terminal", attempt_count=0)
    monkeypatch.setattr(model_graph_authority, "decode_all_unresolved_terminal", lambda _: terminal)
    monkeypatch.setattr(ingestion.PreplanningOperationControl, "model_validate", classmethod(lambda cls, _: control))
    coordinator = SimpleNamespace(_memory_plane=SimpleNamespace(list_records=lambda: [terminal_record, control_record]),
                                  _load_model_all_unresolved=lambda candidate: terminal if candidate is fence else None)
    outcomes = ProviderIngestionCoordinator.reconcile(coordinator)
    assert len(outcomes) == 1 and outcomes[0].operation_id == fence.operation_id
    assert outcomes[0].failure_code == "source_preparation_unresolved"


def test_detected_restart_reuses_only_the_same_live_pinned_release_witness():
    from datetime import timedelta

    import pytest
    from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
    from memorii.core.memory_evolution.bootstrap_profile import (
        BootstrapAdmissionPin,
        BootstrapProfileReleaseBuilder,
        BootstrapProfileReleaseVerifier,
    )
    from memorii.core.memory_evolution.ingestion_contracts import (
        DeliveryIdentity,
        DeliveryPrincipalBinding,
        OperationFenceBinding,
    )
    from memorii.core.memory_plane.models import CanonicalMemoryRecord
    from memorii.core.semantic_ingestion.contracts import contract_digest
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
        LocalLevel2BootstrapV3Authorization,
        LocalLevel2CurrentBootstrapReleaseVerifier,
        _release_evidence,
    )
    from memorii.domain.enums import CommitStatus, MemoryDomain

    profile = BootstrapProfileReleaseVerifier.verify(payloads=BootstrapProfileReleaseBuilder.build(enabled=True).payloads,
                                                      enabled=True)
    retained = _release_evidence(profile=profile)
    body = retained.model_dump(mode="python", exclude={"evidence_digest"})
    body["verified_at"] += timedelta(seconds=1)
    current = type(retained)(**body, evidence_digest=contract_digest(
        b"memorii.semantic_ingestion.host_verified_bootstrap_release_evidence.v1", body))
    assert retained.evidence_digest != current.evidence_digest
    assert retained.model_dump(exclude={"verified_at", "evidence_digest"}) == current.model_dump(
        exclude={"verified_at", "evidence_digest"})
    verifier = object.__new__(LocalLevel2CurrentBootstrapReleaseVerifier)
    verifier._authorization = LocalLevel2BootstrapV3Authorization.model_construct(
        issued_at=retained.verified_at - timedelta(minutes=1), expires_at=current.verified_at + timedelta(minutes=1),
        bootstrap_profile_verification_digest=current.signed_release_digest,
    )
    verifier._now = lambda: current.verified_at + timedelta(seconds=1)
    verifier._native_authority_is_current = None
    verifier._source_literal_lanes = object()
    verifier._source_selection_is_current = lambda: True
    identity = DeliveryIdentity.create(DeliveryPrincipalBinding.create(
        principal_subject_id="p", tenant_partition_id="t", provider_identity="provider:test"), "delivery")
    fence = OperationFenceBinding.create(operation_id="op", source_id="source", source_digest="b" * 64,
                                         delivery_identity=identity)
    pin = BootstrapAdmissionPin.create(coordinate=profile.coordinate,
        profile_digest=profile.artifacts.profile_manifest.profile_digest, release_evidence_digest=retained.evidence_digest,
        bootstrap_language_evidence_digest="a" * 64, source_id=fence.source_id, source_digest=fence.source_digest,
        operation_fence_binding_digest=fence.binding_digest)
    record = CanonicalMemoryRecord(memory_id="prepared", domain=MemoryDomain.TRANSCRIPT, text="",
        status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_prepared_source", content={
            "source_id": fence.source_id, "source_digest": fence.source_digest,
            "bootstrap_authority_pin": pin.model_dump(mode="json"),
            "bootstrap_release_evidence": retained.model_dump(mode="json"),
        })
    store = object.__new__(SemanticIngestionAtomicStore)
    store._current_bootstrap_release_verifier = verifier
    store._prepared_source_record_id = lambda *_: "prepared"
    captured = record.model_copy(update={"content": {
        "source_id": fence.source_id, "source_digest": fence.source_digest,
        "prepared_source_codec": "model_captured_partial_source.v4",
        "capture_operation_fence": fence.model_dump(mode="json"),
    }})
    records = {"prepared": captured}
    store._memory_plane = SimpleNamespace(get_record=records.get)

    def verify_captured(**kwargs):
        assert kwargs["source_id"] == fence.source_id
        assert kwargs["source_digest"] == fence.source_digest
        assert kwargs["operation_fence_binding"] == fence

    store.load_bootstrap_graph_prepared_view = verify_captured
    # Initial capture has no pin; source publication pins the current witness.
    assert store.select_bootstrap_preparation_release(operation_fence=fence, current=retained) == retained
    records["prepared"] = record
    # A later process generates a different timestamp but must reuse the pin.
    assert store.select_bootstrap_preparation_release(operation_fence=fence, current=current) == retained
    verifier._source_selection_is_current = lambda: False
    with pytest.raises(PreplanningStoreError):
        store.select_bootstrap_preparation_release(operation_fence=fence, current=current)
    verifier._source_selection_is_current = lambda: True
    foreign_body = current.model_dump(mode="python", exclude={"evidence_digest"})
    foreign_body["external_root_digest"] = "f" * 64
    foreign = type(current)(**foreign_body, evidence_digest=contract_digest(
        b"memorii.semantic_ingestion.host_verified_bootstrap_release_evidence.v1", foreign_body))
    with pytest.raises(PreplanningStoreError):
        store.select_bootstrap_preparation_release(operation_fence=fence, current=foreign)


def test_hermes_partial_lookup_uses_authenticated_ingress_and_denies_other_authors():
    from memorii.core.memory_evolution.admission import (
        SemanticIngestionOutcomeLookupRequest,
        SemanticIngestionPartialOutcomeLookupResponse,
    )
    from memorii.core.semantic_ingestion.hermes_completed_turn_runtime import HermesCompletedTurnRuntime

    request = SemanticIngestionOutcomeLookupRequest.model_construct()
    calls = []
    ingress = object()
    runtime = SimpleNamespace(
        _authenticated_author_id="alice", _require_current_authority=lambda: None,
        _issue_host_ingress=lambda *_: ingress,
        _service=SimpleNamespace(lookup_partial_semantic_ingestion_outcome=lambda *args, **kwargs:
                                 calls.append((args, kwargs)) or SemanticIngestionPartialOutcomeLookupResponse()),
    )
    now = datetime.now(UTC)
    response = HermesCompletedTurnRuntime.lookup_partial_semantic_ingestion_outcome(
        runtime, request=request, session_id="session", authenticated_author_id="alice", now=now,
    )
    assert not response.available and calls == [((request,), {"authenticated_host_ingress": ingress})]
    denied = HermesCompletedTurnRuntime.lookup_partial_semantic_ingestion_outcome(
        runtime, request=request, session_id="session", authenticated_author_id="bob", now=now,
    )
    assert not denied.available and len(calls) == 1

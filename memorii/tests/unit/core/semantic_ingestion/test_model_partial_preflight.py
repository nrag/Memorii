import base64
from hashlib import sha256
from types import SimpleNamespace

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
from memorii.core.semantic_ingestion.contracts import LanguageCandidate
from memorii.core.semantic_ingestion.model_graph_authority import ModelGraphAuthorityWriteRequest
from memorii.core.semantic_ingestion.model_partial_preflight import OperationScopedPartialSourceAuthority
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelTextPreparationRequest,
    encode_model_partial_prepared_source_v4,
)
from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDecision
from memorii.core.semantic_ingestion.source_preparation import AtomicStorePreparedSourceRepository
from memorii.domain.enums import CommitStatus, MemoryDomain
from tests.unit.core.semantic_ingestion.test_model_source_preparation import _producer


def test_atomic_unresolved_publication_preflights_outside_lock_and_fences_source_and_selection(tmp_path, monkeypatch):
    text = "Texte inconnu."
    _, observation, producer = _producer(tmp_path, monkeypatch, text, [0.001] * len(text))
    monkeypatch.setattr(producer, "_source_language_decision", lambda child: SourceLanguageDecision(
        "unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
        (LanguageCandidate(language="fr", probability_ppm=950_000, model_fingerprint="d" * 64),),
    ))
    source = producer.prepare(ModelTextPreparationRequest.create(
        observation=observation, policy=producer.model_preparation_policy,
    ))
    identity = DeliveryIdentity.create(DeliveryPrincipalBinding.create(
        principal_subject_id="p", tenant_partition_id="t", provider_identity="provider:test",
    ), "delivery")
    fence = OperationFenceBinding.create(operation_id="op", source_id=source.source_id,
                                         source_digest=source.source_digest, delivery_identity=identity)
    other_fence = OperationFenceBinding.create(operation_id="other", source_id=source.source_id,
                                               source_digest=source.source_digest, delivery_identity=identity)
    state = {"locked": False, "current": True, "inferences": 0}

    def revalidate(value):
        assert not state["locked"] and value == source
        state["inferences"] += 1
        return True

    authority = OperationScopedPartialSourceAuthority(
        revalidate=revalidate, selection_is_current=lambda: state["current"],
    )
    assert not authority(source)
    store = object.__new__(SemanticIngestionAtomicStore)
    store._current_bootstrap_release_verifier = SimpleNamespace(
        model_partial_preflight=authority.preflight, _partial_source_is_authorized=authority,
        authorizes_model_partial_source=authority,
    )
    store._memory_plane = SimpleNamespace(read_exact_catalog_snapshot=lambda callback: callback(1, ()))

    def publish(**kwargs):
        state["locked"] = True
        try:
            value = kwargs.get("source", kwargs.get("prepared_source"))
            if "request" in kwargs:
                value = kwargs["request"].authority_projection.prepared_source_terminal.prepared_source
            assert authority.authorizes(value, operation_fence=fence)
            assert not authority.authorizes(value, operation_fence=other_fence)
            assert store._partial_source_is_authorized(value, fence_digest=fence.binding_digest)
            assert not store._partial_source_is_authorized(value, fence_digest=other_fence.binding_digest)
            assert not authority(source.model_copy(update={"source_digest": "e" * 64}))
            state["current"] = False
            assert not authority(source)
            return "recorded"
        finally:
            state["locked"] = False

    store._publish_model_all_unresolved_terminal = publish
    assert store.publish_model_all_unresolved_terminal(
        source=source, operation_fence_binding=fence, authorization=None, release_evidence=None,
        release_assertion=None, writer_binding=None,
    ) == "recorded"
    assert state["inferences"] == 1 and not authority(source)
    with pytest.raises(ValueError, match="authority is unavailable"):
        store.publish_model_all_unresolved_terminal(
            source=source, operation_fence_binding=fence, authorization=None, release_evidence=None,
            release_assertion=None, writer_binding=None,
        )
    state["current"] = True
    prepared = SimpleNamespace(accepted=SimpleNamespace(operation_fence_binding=fence))
    store._publish_admitted_source_with_prepared_source = publish
    assert store.publish_admitted_source_with_prepared_source(
        prepared=prepared, prepared_source=source, writer_binding=None,
    ) == "recorded"
    state["current"] = True
    store._publish_bootstrap_prepared_source_if_absent = publish
    assert store.publish_bootstrap_prepared_source_if_absent(
        prepared_source=source, authority_pin=None, release_evidence=None, language_evidence=None,
        segment_proofs=(), operation_fence_binding=fence, authorization=None, release_assertion=None,
    ) == "recorded"
    state["current"] = True
    request = ModelGraphAuthorityWriteRequest.model_construct(
        authority_projection=SimpleNamespace(prepared_source_terminal=SimpleNamespace(prepared_source=source)),
        operation_fence_binding=fence,
    )
    store._publish_or_reload_bootstrap_graph_transaction_authority_v3 = publish
    assert store.publish_or_reload_bootstrap_graph_transaction_authority_v3(request=request) == "recorded"
    state["current"] = True
    store._prepared_source_record_id = lambda *_: "prepared"
    prepared_for_terminal = CanonicalMemoryRecord(
        memory_id="prepared", domain=MemoryDomain.TRANSCRIPT, text="", status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_prepared_source", content={
            "prepared_source_codec": "model_captured_partial_source.v4",
            "prepared_source_wire": base64.b64encode(encode_model_partial_prepared_source_v4(source)).decode(),
            "capture_operation_fence": fence.model_dump(mode="json"),
        },
    )
    terminal_index = CanonicalMemoryRecord(
        memory_id="index", domain=MemoryDomain.TRANSCRIPT, text="", status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_admission_index", content={"operation_fence_binding": fence.model_dump(mode="json")},
    )
    store._memory_plane = SimpleNamespace(
        read_exact_catalog_snapshot=lambda callback: callback(1, (prepared_for_terminal, terminal_index)),
        get_record=lambda _: prepared_for_terminal,
    )
    store._persist_bootstrap_graph_terminal_v3 = lambda **_: publish(source=source)
    assert store.persist_bootstrap_graph_terminal_v3(request=SimpleNamespace(operation_fence_binding=fence)) == "recorded"
    assert state["inferences"] == 5
    state["current"] = True
    foreign_source_fence = OperationFenceBinding.create(operation_id="op", source_id="other-source",
                                                        source_digest=source.source_digest, delivery_identity=identity)
    with pytest.raises(ValueError, match="authority is unavailable"), authority.preflight(
        source=source, operation_fence=foreign_source_fence,
    ):
        pytest.fail("a different retained source was accepted")

    def selection_changes_during_inference(value):
        assert value == source
        state["current"] = False
        return True

    stale = OperationScopedPartialSourceAuthority(
        revalidate=selection_changes_during_inference, selection_is_current=lambda: state["current"],
    )
    with pytest.raises(ValueError, match="model validation failed"), stale.preflight(
        source=source, operation_fence=fence,
    ):
        pytest.fail("a stale selection was accepted")
    assert not stale(source)

    state["current"] = True
    with authority.preflight(source=source, operation_fence=fence):
        state["locked"] = True
        try:
            count = state["inferences"]
            with pytest.raises(ValueError, match="nested partial source preflight"), authority.preflight(
                source=source, operation_fence=other_fence,
            ):
                pytest.fail("a different operation reused the proof")
            with pytest.raises(ValueError, match="nested partial source preflight"), authority.preflight(
                source=source.model_copy(update={"source_digest": "e" * 64}), operation_fence=fence,
            ):
                pytest.fail("a different source reused the proof")
            assert state["inferences"] == count
        finally:
            state["locked"] = False

    prepared_record = CanonicalMemoryRecord(
        memory_id="prepared", domain=MemoryDomain.TRANSCRIPT, text="", status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_prepared_source", content={
            "prepared_source_codec": "model_captured_partial_source.v4",
            "prepared_source_wire": base64.b64encode(encode_model_partial_prepared_source_v4(source)).decode(),
            "capture_operation_fence": fence.model_dump(mode="json"),
        },
    )
    indexes = tuple(CanonicalMemoryRecord(
        memory_id=f"index-{index}", domain=MemoryDomain.TRANSCRIPT, text="", status=CommitStatus.COMMITTED,
        source_kind=("semantic_ingestion_admission_index" if index == 0 else "semantic_ingestion_retained_source_operation"),
        content={"operation_fence_binding": value.model_dump(mode="json")},
    ) for index, value in enumerate((fence, other_fence)))
    profile = BootstrapProfileReleaseVerifier.verify(payloads=BootstrapProfileReleaseBuilder.build(enabled=True).payloads,
                                                      enabled=True)
    pin = BootstrapAdmissionPin.create(coordinate=profile.coordinate,
        profile_digest=profile.artifacts.profile_manifest.profile_digest, release_evidence_digest="f" * 64,
        bootstrap_language_evidence_digest="a" * 64, source_id=source.source_id, source_digest=source.source_digest,
        operation_fence_binding_digest=other_fence.binding_digest)
    other_prepared = prepared_record.model_copy(update={"memory_id": "other-prepared", "content": {
        "prepared_source_codec": "model_partial_prepared_source.v4",
        "prepared_source_wire": prepared_record.content["prepared_source_wire"],
        "bootstrap_authority_pin": pin.model_dump(mode="json"),
    }})
    rows = (prepared_record, other_prepared, *indexes)

    def capture(callback):
        assert not state["locked"], "nested preflight attempted a second snapshot under the lock"
        state["locked"] = True
        try:
            return callback(1, rows)
        finally:
            state["locked"] = False

    store._memory_plane = SimpleNamespace(read_exact_catalog_snapshot=capture)
    with store.partial_snapshot_preflight() as checked:
        state["locked"] = True
        try:
            assert checked == {row.memory_id: row for row in rows}
            assert authority.authorizes(source, operation_fence=fence)
            assert authority.authorizes(source, operation_fence=other_fence)
            with store.partial_snapshot_preflight(extra=((source, fence),)) as nested:
                assert nested == checked
            third_fence = OperationFenceBinding.create(operation_id="third", source_id=source.source_id,
                source_digest=source.source_digest, delivery_identity=identity)
            with pytest.raises(ValueError, match="nested partial source preflight"), store.partial_snapshot_preflight(
                extra=((source, third_fence),),
            ):
                pytest.fail("nested snapshot accepted a new operation")
            state["current"] = False
            assert not authority(source)
        finally:
            state["locked"] = False
    assert not authority(source)
    state["current"] = True
    store.load_prepared_source = lambda **_: source if authority.authorizes(source, operation_fence=fence) else None
    repository = AtomicStorePreparedSourceRepository(atomic_store=store, writer_binding=lambda: None)
    assert repository.load(source_id=source.source_id, source_digest=source.source_digest,
                           operation_fence_binding=fence) == source
    assert not authority(source)

    retained = prepared_record.model_copy(update={"content": {
        **prepared_record.content, "prepared_generation": 1, "source_digest": source.source_digest,
        "bootstrap_authority_pin": {}, "bootstrap_release_evidence": {}, "bootstrap_language_evidence": {},
    }})
    store._load_bootstrap_authority_terminal = lambda **_: None
    store._bootstrap_assertion_is_valid = lambda **_: True
    store._current_bootstrap_access_is_valid = lambda **_: True
    store._prepared_source_record_id = lambda *_: retained.memory_id
    store._memory_plane.get_record = lambda key: retained if key == retained.memory_id else None
    seen = []

    def load_for_handoff(*_args):
        seen.append(authority.authorizes(source, operation_fence=fence))
        if not seen[-1]:
            raise PreplanningStoreError("missing source proof")
        return source

    store._load_prepared_source_record = load_for_handoff
    store._writers = SimpleNamespace(current=lambda: SimpleNamespace(writer_epoch=0, admission_digest="different"))
    empty_evidence = SimpleNamespace(model_dump=lambda **_: {})
    handoff_request = SimpleNamespace(source_id=source.source_id, source_digest=source.source_digest,
        operation_fence_binding=fence, authority_pin=empty_evidence, release_evidence=empty_evidence,
        bootstrap_language_evidence=empty_evidence, current_release_assertion=object(),
        current_delivery_authorization=object(), delivery_identity=identity, request_digest="b" * 64,
        prepared_generation=1, expected_writer_epoch=1, expected_writer_admission_digest="a" * 64)
    store.bootstrap_writer_handoff(handoff_request)
    assert seen == [True], "handoff must reload its V4 source inside a preflight proof scope"
    store._reload_bootstrap_recovery_replay_v3 = lambda **_: authority.authorizes(source, operation_fence=fence)
    assert store.reload_bootstrap_recovery_replay_v3(recovery_key_digest="c" * 64) is True
    from memorii.core.semantic_ingestion import bootstrap_graph_builtin
    from memorii.core.semantic_ingestion.bootstrap_graph_host import BootstrapGraphHostBundle

    store._memory_plane.read_exact_catalog_snapshot = lambda callback: callback(1, (prepared_record, indexes[0]))

    def build_graph(**_kwargs):
        assert store._partial_source_is_authorized(source, fence_digest=fence.binding_digest)
        assert not store._partial_source_is_authorized(source, fence_digest=other_fence.binding_digest)
        return None

    monkeypatch.setattr(bootstrap_graph_builtin, "build_builtin_bootstrap_graph_execution_v3", build_graph)
    bundle = BootstrapGraphHostBundle(atomic_store=store)
    assert bundle.execute(request=object()) is None

    def graph_reload(**_kwargs):
        assert store._partial_source_is_authorized(source, fence_digest=fence.binding_digest)
        assert not store._partial_source_is_authorized(source, fence_digest=other_fence.binding_digest)
        return None

    store.reload_bootstrap_graph_terminal_by_recovery_v3 = graph_reload
    store.reload_bootstrap_graph_retry_by_recovery_v3 = graph_reload
    assert bundle.reload_terminal(normalization_replay=object(), required_outcome_scopes=object(),
                                  operation_fence_binding=fence) is None
    assert bundle.reload_retry(normalization_replay=object(), required_outcome_scopes=object(),
                               operation_fence_binding=fence) is None

    # Startup ledger activation and restored-runtime binding both replay the
    # immutable terminal. Their outer boundary must prepare the source proof.
    def startup_replay(**_kwargs):
        assert authority.authorizes(source, operation_fence=fence)
        assert not authority.authorizes(source, operation_fence=other_fence)
        return "replayed"

    store._activate_observation_ledger = startup_replay
    assert store.activate_observation_ledger(writer_binding=object(), verify_existing_without_drain=True) == "replayed"
    assert not authority(source)
    store._bind_recovered_observation_runtime = startup_replay
    assert store.bind_recovered_observation_runtime(prefix=object(), governance=object(), recovery_id="recovery") == "replayed"
    assert not authority(source)
    state["current"] = False
    with pytest.raises(ValueError, match="authority is unavailable"):
        store.activate_observation_ledger(writer_binding=object(), verify_existing_without_drain=True)
    assert not authority(source)

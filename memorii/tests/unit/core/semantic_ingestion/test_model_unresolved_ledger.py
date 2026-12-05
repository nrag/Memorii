"""No-graph unresolved sources have a source-finalization outcome."""

from hashlib import sha256

import pytest
from memorii.core.memory_evolution.ingestion_contracts import (
    DeliveryIdentity,
    DeliveryPrincipalBinding,
    OperationFenceBinding,
)
from memorii.core.semantic_ingestion.contracts import LanguageCandidate
from memorii.core.semantic_ingestion.model_graph_authority import ModelAllUnresolvedTerminalV1
from memorii.core.semantic_ingestion.model_prepared_source import ModelTextPreparationRequest
from memorii.core.semantic_ingestion.model_unresolved_ledger import (
    ModelAllUnresolvedSourceResultV1,
    decode_model_unresolved_source_result,
    encode_model_unresolved_source_result,
)
from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDecision
from tests.unit.core.semantic_ingestion.test_model_source_preparation import _producer

pytest_plugins = ("tests.integration.test_observation_ledger_replay",)


def test_unresolved_result_binds_zero_group_source_outcome_and_retention(tmp_path, monkeypatch):
    text = "NonEnglish text."
    _, observation, producer = _producer(tmp_path, monkeypatch, text, [0.001] * len(text))
    monkeypatch.setattr(producer, "_source_language_decision", lambda child: SourceLanguageDecision(
        "unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
        (LanguageCandidate(language="fr", probability_ppm=950_000, model_fingerprint="d" * 64),),
    ))
    source = producer.prepare(ModelTextPreparationRequest.create(observation=observation, policy=producer.model_preparation_policy))
    identity = DeliveryIdentity.create(DeliveryPrincipalBinding.create(
        principal_subject_id="p", tenant_partition_id="t", provider_identity="provider:test"), "delivery")
    fence = OperationFenceBinding.create(operation_id="op", source_id=source.source_id,
                                         source_digest=source.source_digest, delivery_identity=identity)
    terminal = ModelAllUnresolvedTerminalV1.create(source=source, operation_fence_binding=fence, status="unresolved")
    result = ModelAllUnresolvedSourceResultV1.from_terminal(terminal=terminal, retention_digest="a" * 64)
    assert result.outcome.final_status == "unresolved"
    assert result.outcome.operation_ids == result.outcome.group_result_digests == ()
    assert result.outcome.source_retention_attestation_digest == "a" * 64
    assert decode_model_unresolved_source_result(encode_model_unresolved_source_result(result)) == result
    with pytest.raises(ValueError):
        decode_model_unresolved_source_result(encode_model_unresolved_source_result(result) + b" ")


def test_prepared_source_record_id_uses_the_supplied_snapshot_without_live_reads():
    from types import SimpleNamespace

    from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore

    identity = DeliveryIdentity.create(DeliveryPrincipalBinding.create(
        principal_subject_id="p", tenant_partition_id="t", provider_identity="provider:test"), "delivery")
    fence = OperationFenceBinding.create(operation_id="op", source_id="source", source_digest="a" * 64,
                                         delivery_identity=identity)
    store = object.__new__(SemanticIngestionAtomicStore)
    store._memory_plane = SimpleNamespace(get_record=lambda *_: pytest.fail("unexpected live store read"))
    original = store._prepared_source_record_id("source", fence, snapshot_records={})
    link = "semantic_ingestion:retained-source-operation:" + fence.operation_fence_id
    assert store._prepared_source_record_id("source", fence, snapshot_records={link: object()}) == original + ":" + fence.operation_fence_id


def test_registered_ledger_replays_unresolved_source_without_fake_graph_groups(ledger, tmp_path, monkeypatch):
    from memorii.core.memory_evolution.observation_ledger_contracts import (
        ObservationLedgerHead,
        ObservationSourceResultLocator,
    )
    from memorii.core.memory_evolution.observation_ledger_replay import replay_observation_ledger
    from memorii.core.memory_evolution.observation_persistence import build_source_finalization_observation_delta
    from memorii.core.semantic_ingestion.model_unresolved_ledger import MODEL_UNRESOLVED_LEDGER_MEMBER

    arguments, _, _, _, append = ledger
    text = "NonEnglish text."
    _, observation, producer = _producer(tmp_path, monkeypatch, text, [0.001] * len(text))
    monkeypatch.setattr(producer, "_source_language_decision", lambda child: SourceLanguageDecision(
        "unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
        (LanguageCandidate(language="fr", probability_ppm=950_000, model_fingerprint="d" * 64),),
    ))
    source = producer.prepare(ModelTextPreparationRequest.create(observation=observation, policy=producer.model_preparation_policy))
    identity = DeliveryIdentity.create(DeliveryPrincipalBinding.create(
        principal_subject_id="p", tenant_partition_id="t", provider_identity="provider:test"), "delivery")
    fence = OperationFenceBinding.create(operation_id="op", source_id=source.source_id,
                                         source_digest=source.source_digest, delivery_identity=identity)
    terminal = ModelAllUnresolvedTerminalV1.create(source=source, operation_fence_binding=fence, status="unresolved")
    result = ModelAllUnresolvedSourceResultV1.from_terminal(terminal=terminal, retention_digest="a" * 64)
    genesis = ObservationLedgerHead(schema_version=1, repository_id="repo", activation_digest=arguments["activation_digest"],
        sequence=0, observation_revision="genesis", last_delta_id=None, last_delta_digest=None,
        last_entry_digest=None, head_digest="0" * 64)
    delta = build_source_finalization_observation_delta(source_outcome=result.outcome,
        observation_delta_id="unresolved-source", observation_revision_before="genesis", observation_revision_after="a" * 64,
        observation_schema_fingerprint="3" * 64)
    locator = ObservationSourceResultLocator(schema_version=1, kind="source_terminal", immutable_record_id="source-result",
        source_id=source.source_id, source_digest=source.source_digest, source_operation_id=fence.operation_id,
        operation_fence_id=fence.operation_fence_id, namespace_id=fence.operation_fence_id, artifact_generation=1,
        member_id=MODEL_UNRESOLVED_LEDGER_MEMBER, publication_request_digest=terminal.terminal_digest)
    entry, head = append(delta, genesis, locator, result.result_digest)
    replay = replay_observation_ledger(**{**arguments, "entry_artifacts": (entry.raw,), "expected_head_artifact": head.raw},
                                       verify_immutable_result=lambda value: None)
    assert replay.value.records == (result.outcome,)
    assert replay.value.entries[0].delta.operation_ids == ()

    # Exercise the activated writer's new no-graph grammar with a controlled
    # registered ledger transition and explicit snapshot-validator stub.
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from memorii.core.memory_evolution import writer_admission
    from memorii.core.memory_evolution.atomic_store import (
        PreplanningOperationControl,
        _control_record,
        _observation_ledger_entry_record,
        _observation_ledger_head_record,
    )
    from memorii.core.memory_evolution.ingestion_contracts import SemanticWriterCommitBinding
    from memorii.core.memory_plane.models import CanonicalMemoryRecord
    from memorii.core.semantic_ingestion.model_graph_authority import encode_all_unresolved_terminal
    from memorii.core.semantic_ingestion.model_unresolved_ledger import unresolved_source_result_record
    from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

    terminal_record = CanonicalMemoryRecord(
        memory_id="semantic_ingestion:model-all-unresolved:" + fence.operation_fence_id,
        domain=MemoryDomain.EXECUTION, text="", status=CommitStatus.COMMITTED,
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL, source_kind="semantic_ingestion_model_all_unresolved_terminal",
        timestamp=datetime.now(UTC), content={"source_id": source.source_id, "source_digest": source.source_digest,
            "terminal_digest": terminal.terminal_digest, "canonical_hex": encode_all_unresolved_terminal(terminal).hex()},
    )
    result_record = unresolved_source_result_record(result, timestamp=datetime.now(UTC))
    # The captured locator in this test must point to the exact output record.
    locator = locator.model_copy(update={"immutable_record_id": result_record.memory_id})
    entry, head = append(delta, genesis, locator, result.result_digest)
    entry_record = _observation_ledger_entry_record(entry.value, entry.raw, datetime.now(UTC))
    head_record = _observation_ledger_head_record(head.value, head.raw, datetime.now(UTC))
    writer = CanonicalMemoryRecord(memory_id=writer_admission.writer_admission_memory_id(), domain=MemoryDomain.EXECUTION,
        text="", status=CommitStatus.COMMITTED, source_kind="fixture_writer", timestamp=datetime.now(UTC), content={})
    admission = SimpleNamespace(admission_id="test", writer_epoch=1, admission_digest="a" * 64,
        writer_namespace="semantic_ingestion", active_runtime_mode="evidence_only",
        active_writer_implementation_fingerprint="writer", accepted_graph_schema_fingerprint="graph",
        activation_digest=arguments["activation_digest"])
    manifest = object()
    monkeypatch.setattr(writer_admission, "writer_admission_from_record", lambda _: (admission, manifest))
    monkeypatch.setattr(writer_admission, "observation_ledger_ownership_manifest", lambda: manifest)
    monkeypatch.setattr(writer_admission, "_new_activated_observation_artifact_proofs", lambda **_: object())
    monkeypatch.setattr(writer_admission, "_verified_profile_three_ledger_transition", lambda *_, **__: entry.value)
    monkeypatch.setattr(writer_admission, "_validate_activated_observation_snapshot_callback", lambda *_: True)
    args = dict(current=(writer,), history=object(), target=object(), limits=object(), snapshot_validator=lambda *_: True)
    assert writer_admission._is_activated_observation_ledger_write(
        [terminal_record, result_record, entry_record, head_record], **args)
    assert not writer_admission._is_activated_observation_ledger_write(
        [terminal_record, entry_record, head_record], **args)
    foreign = result_record.model_copy(update={"content": {**result_record.content, "result_digest": "0" * 64}})
    assert not writer_admission._is_activated_observation_ledger_write(
        [terminal_record, foreign, entry_record, head_record], **args)
    binding = SemanticWriterCommitBinding(admission_id=admission.admission_id, admission_digest=admission.admission_digest,
        writer_namespace=admission.writer_namespace, expected_writer_epoch=admission.writer_epoch,
        runtime_mode=admission.active_runtime_mode, writer_implementation_fingerprint=admission.active_writer_implementation_fingerprint,
        graph_schema_fingerprint=admission.accepted_graph_schema_fingerprint, activation_digest=admission.activation_digest)
    prior = PreplanningOperationControl(operation_fence=fence, persistence_namespace_id=fence.operation_fence_id,
                                       writer_binding=binding)
    successor = prior.model_copy(update={"state": "terminal", "generation": 2,
        "last_request_digest": terminal.terminal_digest, "observation_revision": entry.value.delta.observation_revision_after})
    before_record, after_record = _control_record(prior, datetime.now(UTC)), _control_record(successor, datetime.now(UTC))
    monkeypatch.setattr(writer_admission, "_has_activated_operation_admission", lambda **_: True)
    args["current"] = (writer, before_record)
    assert writer_admission._is_activated_observation_ledger_write(
        [terminal_record, after_record, result_record, entry_record, head_record], **args)
    forged = _control_record(successor.model_copy(update={"generation": 3}), datetime.now(UTC))
    assert not writer_admission._is_activated_observation_ledger_write(
        [terminal_record, forged, result_record, entry_record, head_record], **args)

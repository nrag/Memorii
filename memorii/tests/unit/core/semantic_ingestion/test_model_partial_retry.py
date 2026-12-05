"""Retry intents preserve the original terminal and select exact unresolved ranges."""

import base64
import json
import os
from hashlib import sha256
from pathlib import Path

import pytest
from memorii.core.memory_evolution.ingestion_contracts import (
    DeliveryIdentity,
    DeliveryPrincipalBinding,
    OperationFenceBinding,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapGraphTerminalReloadV3,
    LanguageCandidate,
    rebuild_bootstrap_graph_effect_contracts,
)
from memorii.core.semantic_ingestion.model_graph_authority import ModelAllUnresolvedTerminalV1
from memorii.core.semantic_ingestion.model_partial_retry import (
    ModelPartialRetryIntentV1,
    decode_model_partial_retry_intent,
    encode_model_partial_retry_intent,
)
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelTextPreparationRequest,
    decode_model_partial_prepared_source_v4,
)
from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDecision
from tests.unit.core.semantic_ingestion.test_model_source_preparation import _producer


def test_retry_intent_keeps_terminal_and_exact_unresolved_range(tmp_path, monkeypatch):
    text = "Texte inconnu."
    _, observation, producer = _producer(tmp_path, monkeypatch, text, [0.001] * len(text))
    monkeypatch.setattr(producer, "_source_language_decision", lambda child: SourceLanguageDecision(
        "unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
        (LanguageCandidate(language="fr", probability_ppm=950_000, model_fingerprint="d" * 64),),
    ))
    source = producer.prepare(ModelTextPreparationRequest.create(observation=observation, policy=producer.model_preparation_policy))
    delivery = DeliveryIdentity.create(DeliveryPrincipalBinding.create(principal_subject_id="p", tenant_partition_id="t",
                                        provider_identity="provider:test"), "delivery")
    fence = OperationFenceBinding.create(operation_id="op", source_id=source.source_id,
                                         source_digest=source.source_digest, delivery_identity=delivery)
    terminal = ModelAllUnresolvedTerminalV1.create(source=source, operation_fence_binding=fence, status="unresolved")
    arguments = dict(prior_source=source, prior_fence=fence, prior_terminal=terminal, processed_segment_ids=(),
                     retry_ranges=source.unresolved, current_selection_digest="a" * 64)
    intent = ModelPartialRetryIntentV1.create(**arguments)
    assert intent == ModelPartialRetryIntentV1.model_validate(intent.model_dump(mode="python"))
    assert decode_model_partial_retry_intent(encode_model_partial_retry_intent(intent)) == intent
    with pytest.raises(ValueError):
        decode_model_partial_retry_intent(encode_model_partial_retry_intent(intent) + b" ")
    assert intent == ModelPartialRetryIntentV1.create(**arguments)
    assert intent.successor_fence() == ModelPartialRetryIntentV1.create(**arguments).successor_fence()
    assert intent.successor_fence().operation_fence_id != ModelPartialRetryIntentV1.create(
        **{**arguments, "current_selection_digest": "b" * 64}).successor_fence().operation_fence_id
    with pytest.raises(ValueError):
        ModelPartialRetryIntentV1.create(**{**arguments, "processed_segment_ids": ("already-processed",)})
    with pytest.raises(ValueError):
        ModelPartialRetryIntentV1.create(**{**arguments, "retry_ranges": source.unresolved * 2})
    other_fence = OperationFenceBinding.create(operation_id="other", source_id=source.source_id,
                                               source_digest=source.source_digest, delivery_identity=delivery)
    with pytest.raises(ValueError):
        ModelPartialRetryIntentV1.create(**{**arguments, "prior_fence": other_fence})


def test_retry_intent_preserves_a_real_committed_sibling():
    path = os.environ.get("MEMORII_TEST_MIXED_RECORDS")
    if not path:
        pytest.skip("retained installed mixed-child checkpoint is not supplied")
    with Path(path).open() as stream:
        rows = {row["memory_id"]: row for line in stream for row in json.loads(line)["records"]}
    prepared, = (row for row in rows.values() if row["source_kind"] == "semantic_ingestion_prepared_source")
    source = decode_model_partial_prepared_source_v4(base64.b64decode(prepared["content"]["prepared_source_wire"]))
    control, = (row for row in rows.values() if row["source_kind"] == "semantic_ingestion_preplanning_control")
    fence = OperationFenceBinding.model_validate_json(json.dumps(control["content"]["control"]["operation_fence"]))
    locator, = (row for row in rows.values() if row["source_kind"] == "semantic_ingestion_bootstrap_graph_v3_terminal_locator"
                and "handoff_digest" in row["content"])
    rebuild_bootstrap_graph_effect_contracts()
    terminal = BootstrapGraphTerminalReloadV3.model_validate_json(json.dumps(locator["content"]["reload"]), strict=True)
    assert terminal.canonical_source_result.canonical_source_result.final_status == "partially_committed"
    assert len(source.segments) == len(source.unresolved) == 1
    args = dict(prior_source=source, prior_fence=fence, prior_terminal=terminal,
                processed_segment_ids=tuple(sorted(row.segment_id for row in source.segments)),
                retry_ranges=source.unresolved, current_selection_digest="a" * 64)
    intent = ModelPartialRetryIntentV1.create(**args)
    assert decode_model_partial_retry_intent(encode_model_partial_retry_intent(intent)) == intent
    with pytest.raises(ValueError, match="processed"):
        ModelPartialRetryIntentV1.create(**{**args, "processed_segment_ids": ()})

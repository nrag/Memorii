"""Successor projection evidence is closed and bound to its deployed target."""

import pytest
from memorii.core.memory_evolution.observation_activation_runtime import DEFAULT_OBSERVATION_ARTIFACT_LIMITS
from memorii.core.memory_evolution.observation_recovery import ObservationRecoveryTarget
from memorii.core.memory_evolution.observation_recovery_evidence import (
    _evidence_bytes,
    _evidence_digest,
    _target_digest,
    decode_recovered_native_projection_evidence,
)
from memorii.core.semantic_ingestion.bootstrap_graph_projection_publication import (
    BootstrapGraphNativeReplayAuthorityEvidenceV3,
)
from memorii.core.semantic_ingestion.event_replay import SemanticReplayAuthorityAggregate


def test_native_recovery_evidence_requires_its_target_and_exact_body() -> None:
    target = ObservationRecoveryTarget(
        writer_implementation_fingerprint="new writer", graph_schema_fingerprint="graph",
        registry_publication_digest="1" * 64, observation_schema_fingerprint="2" * 64, ledger_codec_fingerprint="3" * 64,
    )
    body = BootstrapGraphNativeReplayAuthorityEvidenceV3(
        schema_version=1, source_operation_id="source", transaction_group_id="group",
        request_ctv_digest="a" * 64, publication_identity_digest="b" * 64, receipt_id="receipt",
        aggregate=SemanticReplayAuthorityAggregate.genesis("semantic_ingestion"), evidence_digest="0" * 64,
    )
    digest = _target_digest(target)
    body = body.model_copy(update={"evidence_digest": _evidence_digest(body, digest)})
    limits = DEFAULT_OBSERVATION_ARTIFACT_LIMITS
    raw = _evidence_bytes(body, target_digest=digest, limits=limits)
    assert decode_recovered_native_projection_evidence(
        raw, artifact=BootstrapGraphNativeReplayAuthorityEvidenceV3, target=target, limits=limits,
    ) == body
    with pytest.raises(ValueError, match="deployed target differs"):
        decode_recovered_native_projection_evidence(
            raw, artifact=BootstrapGraphNativeReplayAuthorityEvidenceV3,
            target=target.model_copy(update={"ledger_codec_fingerprint": "4" * 64}), limits=limits,
        )
    forged = _evidence_bytes(body.model_copy(update={"source_operation_id": "other"}), target_digest=digest, limits=limits)
    with pytest.raises(ValueError, match="commitment or canonical bytes differ"):
        decode_recovered_native_projection_evidence(
            forged, artifact=BootstrapGraphNativeReplayAuthorityEvidenceV3, target=target, limits=limits,
        )

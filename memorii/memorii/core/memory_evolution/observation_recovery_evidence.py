"""Profile 4 native evidence can carry the recovered governance graph."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, TypeVar

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.memory_evolution.observation_activation_runtime import emit_registered_observation_artifact
from memorii.core.memory_evolution.observation_recovery import (
    RECOVERY_NATIVE_AUTHORITY_SCHEMA_ID,
    RECOVERY_NATIVE_CHECKPOINT_SCHEMA_ID,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.bootstrap_graph_projection_publication import (
    BootstrapGraphNativeProjectionPublicationReceiptV3,
    BootstrapGraphNativeReplayAuthorityEvidenceV3,
    BootstrapGraphNativeReplayCheckpointEvidenceV3,
    native_projection_authority_evidence_id,
    native_projection_checkpoint_evidence_id,
    native_projection_publication_receipt_id,
    publication_identity_digest,
    validate_native_projection_publication_evidence_coordinates,
)
from memorii.core.semantic_ingestion.contracts import (
    canonical_contract_value,
    contract_digest,
    restore_closed_wire_enums,
)
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

if TYPE_CHECKING:
    from datetime import datetime

    from memorii.core.memory_evolution.observation_recovery import ObservationRecoveryTarget
    from memorii.core.memory_evolution.projection_history import PreparedProjectionPublication
    from memorii.core.memory_evolution.typed_value_artifact_reader import ProtectedTypedValueArtifactReaderLimits
    from memorii.core.memory_evolution.typed_value_publication import VerifiedTypedValuePublication
    from memorii.core.memory_evolution.typed_value_registry_history import ProtectedTypedValueRegistryHistory
    from memorii.core.semantic_ingestion.contracts import SemanticGraphDelta
    from memorii.core.semantic_ingestion.event_replay import (
        SemanticMemoryEventBatch,
        SemanticReplayAuthorityAggregate,
        SemanticReplayCheckpointBundle,
    )


_Evidence = TypeVar("_Evidence", BootstrapGraphNativeReplayAuthorityEvidenceV3, BootstrapGraphNativeReplayCheckpointEvidenceV3)
_SCHEMA_IDS = {
    BootstrapGraphNativeReplayAuthorityEvidenceV3: RECOVERY_NATIVE_AUTHORITY_SCHEMA_ID,
    BootstrapGraphNativeReplayCheckpointEvidenceV3: RECOVERY_NATIVE_CHECKPOINT_SCHEMA_ID,
}


def _target_digest(target: ObservationRecoveryTarget) -> str:
    return contract_digest(b"memorii.observation-ledger.recovery-native-evidence-target.v1", target)


def _evidence_digest(value: _Evidence, target_digest: str) -> str:
    return contract_digest(
        b"memorii.observation-ledger.recovery-native-evidence.v1",
        (_SCHEMA_IDS[type(value)], target_digest, value.model_dump(mode="python", exclude={"evidence_digest"})),
    )


def _evidence_bytes(
    value: _Evidence, *, target_digest: str, limits: ProtectedTypedValueArtifactReaderLimits,
) -> bytes:
    body = canonical_contract_value(value)
    body_raw = encode_typed_value(body)
    body_limits = limits.body_limits
    if len(body_raw) > body_limits.maximum_bytes:
        raise ValueError("recovery native evidence body exceeds its byte bound")
    decode_typed_value(body_raw, max_nodes=body_limits.maximum_nodes, max_depth=body_limits.maximum_depth)
    raw = encode_typed_value({
        "profile_version": 4,
        "schema_id": _SCHEMA_IDS[type(value)],
        "target_digest": target_digest,
        "body": body,
    })
    if len(raw) > limits.maximum_envelope_bytes:
        raise ValueError("recovery native evidence envelope exceeds its byte bound")
    return raw


def decode_recovered_native_projection_evidence(
    raw: bytes, *, artifact: type[_Evidence], target: ObservationRecoveryTarget,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> _Evidence:
    """Read one closed Profile 4 record under the seal-selected deployed target."""
    if not raw or len(raw) > limits.maximum_envelope_bytes:
        raise ValueError("recovery native evidence envelope exceeds its byte bound")
    decoded = decode_typed_value(
        raw, max_nodes=limits.maximum_envelope_nodes, max_depth=limits.maximum_envelope_depth,
    )
    digest = _target_digest(target)
    if (
        not isinstance(decoded, Mapping) or set(decoded) != {"profile_version", "schema_id", "target_digest", "body"}
        or type(decoded["profile_version"]) is not int or decoded["profile_version"] != 4
        or decoded["schema_id"] != _SCHEMA_IDS[artifact] or decoded["target_digest"] != digest
    ):
        raise ValueError("recovery native evidence schema or deployed target differs")
    body = artifact.model_validate(restore_closed_wire_enums(decoded["body"]))
    if body.evidence_digest != _evidence_digest(body, digest) or _evidence_bytes(
        body, target_digest=digest, limits=limits,
    ) != raw:
        raise ValueError("recovery native evidence commitment or canonical bytes differ")
    return body


def prepare_recovered_native_projection_evidence(
    *,
    target: ObservationRecoveryTarget,
    source_operation_id: str,
    transaction_group_id: str,
    request_ctv_digest: str,
    graph_revision_before: str,
    graph_revision_after: str,
    canonical_graph_delta: SemanticGraphDelta,
    canonical_event_batch: SemanticMemoryEventBatch,
    prepared_projection: PreparedProjectionPublication,
    aggregate: SemanticReplayAuthorityAggregate,
    checkpoint: SemanticReplayCheckpointBundle,
    history: ProtectedTypedValueRegistryHistory,
    publication: VerifiedTypedValuePublication,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> tuple[BootstrapGraphNativeProjectionPublicationReceiptV3, tuple[CanonicalMemoryRecord, CanonicalMemoryRecord, CanonicalMemoryRecord]]:
    """Commit the new replay artifacts without changing the retained receipt grammar."""
    identity = publication_identity_digest(
        source_operation_id=source_operation_id, transaction_group_id=transaction_group_id,
        request_ctv_digest=request_ctv_digest, canonical_graph_delta=canonical_graph_delta,
        canonical_event_batch=canonical_event_batch,
    )
    projection = prepared_projection.publication
    bindings = projection.replay_bindings
    first = canonical_event_batch.events[0]
    if (
        tuple(binding.projection_kind for binding in bindings) != ("temporal", "trust")
        or aggregate.graph_state.graph_revision != graph_revision_after
        or aggregate.projection_history_bindings != bindings
        or aggregate.latest_checkpoint != checkpoint
        or checkpoint.watermark_batch != canonical_event_batch
        or first.payload.graph_revision_before != graph_revision_before
        or first.payload.graph_revision_after != graph_revision_after
        or projection.temporal.generation.base_graph_revision != graph_revision_after
        or projection.trust.generation.base_graph_revision != graph_revision_after
        or projection.temporal.active_pointer.repository_id != projection.trust.active_pointer.repository_id
    ):
        raise ValueError("recovery native projection closure differs from its graph and checkpoint")
    receipt_id = native_projection_publication_receipt_id(identity)
    authority_id = native_projection_authority_evidence_id(identity)
    checkpoint_id = native_projection_checkpoint_evidence_id(identity)
    digest = _target_digest(target)
    authority = BootstrapGraphNativeReplayAuthorityEvidenceV3(
        schema_version=1, source_operation_id=source_operation_id, transaction_group_id=transaction_group_id,
        request_ctv_digest=request_ctv_digest, publication_identity_digest=identity, receipt_id=receipt_id,
        aggregate=aggregate, evidence_digest="0" * 64,
    )
    authority = authority.model_copy(update={"evidence_digest": _evidence_digest(authority, digest)})
    checkpoint_evidence = BootstrapGraphNativeReplayCheckpointEvidenceV3(
        schema_version=1, source_operation_id=source_operation_id, transaction_group_id=transaction_group_id,
        request_ctv_digest=request_ctv_digest, publication_identity_digest=identity, receipt_id=receipt_id,
        checkpoint_bundle=checkpoint, evidence_digest="0" * 64,
    )
    checkpoint_evidence = checkpoint_evidence.model_copy(update={
        "evidence_digest": _evidence_digest(checkpoint_evidence, digest),
    })
    receipt_artifact = emit_registered_observation_artifact(
        BootstrapGraphNativeProjectionPublicationReceiptV3(
            schema_version=1, source_operation_id=source_operation_id,
            transaction_group_id=transaction_group_id, request_ctv_digest=request_ctv_digest,
            graph_revision_before=graph_revision_before, graph_revision_after=graph_revision_after,
            canonical_graph_delta=canonical_graph_delta, canonical_event_batch=canonical_event_batch,
            temporal_publication=projection.temporal, trust_publication=projection.trust,
            projection_history_replay_bindings=(bindings[0], bindings[1]),
            replay_authority_evidence_id=authority_id, replay_authority_evidence_digest=authority.evidence_digest,
            replay_checkpoint_evidence_id=checkpoint_id, replay_checkpoint_evidence_digest=checkpoint_evidence.evidence_digest,
            publication_identity_digest=identity, receipt_digest="0" * 64,
        ), schema_id="BootstrapGraphNativeProjectionPublicationReceiptV3",
        history=history, publication=publication, limits=limits,
    )
    receipt = receipt_artifact.value
    if type(receipt) is not BootstrapGraphNativeProjectionPublicationReceiptV3:
        raise ValueError("recovery native projection receipt registration returned an unknown type")
    validate_native_projection_publication_evidence_coordinates(
        receipt=receipt, receipt_id=receipt_id, authority_evidence=authority, checkpoint_evidence=checkpoint_evidence,
    )

    def record(record_id: str, kind: str, raw: bytes, timestamp: datetime) -> CanonicalMemoryRecord:
        return CanonicalMemoryRecord(
            memory_id=record_id, domain=MemoryDomain.EXECUTION, text="",
            content={"semantic_ingestion_kind": kind, "artifact": raw.decode("utf-8")},
            status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_" + kind,
            timestamp=timestamp, visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        )

    return receipt, (
        record(receipt_id, "bootstrap_graph_v3_native_projection_receipt", receipt_artifact.raw, first.timestamp),
        record(authority_id, "bootstrap_graph_v3_native_replay_authority_evidence",
               _evidence_bytes(authority, target_digest=digest, limits=limits), first.timestamp),
        record(checkpoint_id, "bootstrap_graph_v3_native_replay_checkpoint_evidence",
               _evidence_bytes(checkpoint_evidence, target_digest=digest, limits=limits), first.timestamp),
    )

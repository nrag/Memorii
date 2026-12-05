"""Graph authority closure for an independently versioned model-prepared source.

The historical graph authority embeds the V1 prepared-source schema. This
separate codec carries the actual model policy and evidence rather than
re-encoding model-selected sentence boundaries as a V1 preparation.
"""

from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import (
    OperationFenceBinding,
    SemanticWriterCommitBinding,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.semantic_ingestion.contracts import (
    CANONICAL_INGESTION_EXECUTION_GRAPH,
    BootstrapGraphAuthorityPublicationReceiptV3,
    BootstrapGraphNormalizationAuthorityReloadV3,
    BootstrapGraphSnapshotAuthorityV3,
    BootstrapGraphTerminalHostAuthorityV3,
    BootstrapGraphTransactionAuthorityReloadV3,
    IngestionExecutionGraph,
    IngestionExecutionManifest,
    OperationLeaseBinding,
    RequiredOutcomeScopeSet,
    _ContentAddressedContract,
    canonical_contract_value,
    decode_semantic_contract,
    encode_semantic_contract,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3


class _ModelGraphContract(_ContentAddressedContract):
    schema_version: Literal[1]

    @classmethod
    def create(cls, **values: object):
        return super().create(schema_version=1, **values)


class ModelGraphPreparedSourceAuthority(_ModelGraphContract):
    prepared_source: ModelPreparedSourceV3 | ModelPartialPreparedSourceV4
    execution_graph: IngestionExecutionGraph
    terminal_authority_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.model-graph-prepared-source-authority.v1"
    _digest_field = "terminal_authority_digest"

    @model_validator(mode="after")
    def validate_execution_graph(self) -> Self:
        if self.execution_graph != CANONICAL_INGESTION_EXECUTION_GRAPH:
            raise ValueError("model graph terminal authority uses a noncanonical execution graph")
        return self


class ModelPartialGraphTerminalHostAuthorityV4(BootstrapGraphTerminalHostAuthorityV3):
    """A terminal host must retain the exact source's unresolved ranges."""

    schema_version: Literal[4]
    partial_source: ModelPartialPreparedSourceV4
    _digest_domain = b"memorii.semantic-ingestion.model-partial-terminal-host-authority.v4"

    @classmethod
    def create(cls, **values: object):
        return _ContentAddressedContract.create.__func__(cls, schema_version=4, **values)

    @model_validator(mode="after")
    def validate_partial_join(self) -> Self:
        source = self.partial_source
        if (
            (source.source_id, source.source_digest, source.preparation_fingerprint)
            != (self.source_id, self.source_digest, self.preparation_fingerprint)
            or source.segment_language_routes != self.segment_language_routes
            or source.segment_governance_carriers != self.segment_governance_carriers
            or source.message_admission_carriers != self.message_admission_carriers
            or source.governance_carrier_artifact != self.governance_carrier_artifact
        ):
            raise ValueError("partial terminal host source authority is substituted")
        return self


class ModelAllUnresolvedTerminalV1(_ModelGraphContract):
    """A durable source outcome when no child can enter graph execution."""

    source: ModelPartialPreparedSourceV4
    operation_fence_binding: OperationFenceBinding
    status: Literal["unresolved"]
    terminal_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.model-all-unresolved-terminal.v1"
    _digest_field = "terminal_digest"

    @model_validator(mode="after")
    def validate_terminal(self) -> Self:
        if (self.source.segments or self.source.segment_language_routes.routes or not self.source.unresolved
                or self.operation_fence_binding.source_id != self.source.source_id
                or self.operation_fence_binding.source_digest != self.source.source_digest):
            raise ValueError("all-unresolved terminal must bind a source without selected children")
        return self


def encode_all_unresolved_terminal(value: ModelAllUnresolvedTerminalV1) -> bytes:
    payload = canonical_contract_value(value.model_dump(mode="python"))
    ModelAllUnresolvedTerminalV1.model_validate(restore_closed_wire_enums(payload))
    return encode_typed_value({"kind": "model_all_unresolved_terminal", "version": 1, "payload": payload})


def decode_all_unresolved_terminal(raw: bytes) -> ModelAllUnresolvedTerminalV1:
    envelope = decode_typed_value(raw)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "model_all_unresolved_terminal" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("all-unresolved terminal envelope is invalid")
    value = ModelAllUnresolvedTerminalV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_all_unresolved_terminal(value) != raw:
        raise ValueError("all-unresolved terminal envelope is not canonical")
    return value


def validate_partial_terminal_coverage(
    *, source: ModelPartialPreparedSourceV4, manifest: IngestionExecutionManifest, final_status: str,
) -> None:
    """Join unresolved source coverage to the exact terminal stage and outcome."""
    if manifest.segment_language_routes != source.segment_language_routes:
        raise ValueError("partial terminal routes do not bind the prepared source")
    summary = tuple(item for item in manifest.source_outcomes
                    if item.instance.scope == "source" and item.instance.stage == "source_summary_persistence")
    if len(summary) != 1:
        raise ValueError("partial terminal source summary is absent")
    committed = any(
        item.instance.stage == "transaction_group_persistence" and item.status == "committed"
        for _, outcomes in manifest.transaction_group_outcomes for item in outcomes
    )
    if final_status == "failed":
        if summary[0].status not in {"not_started", "unresolved"}:
            raise ValueError("failed partial terminal lost unresolved source coverage")
    elif (
        final_status != ("partially_committed" if committed else "unresolved")
        or summary[0].status != "unresolved"
        or summary[0].artifact_digest != source.preparation_fingerprint
        or summary[0].reason_codes != ("partial_source_unresolved",)
    ):
        raise ValueError("partial terminal source coverage is incomplete")


class ModelGraphAuthorityProjection(_ModelGraphContract):
    normalization_authority: BootstrapGraphNormalizationAuthorityReloadV3
    graph_authority: BootstrapGraphSnapshotAuthorityV3
    prepared_source_terminal: ModelGraphPreparedSourceAuthority
    authority_projection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.model-graph-authority-projection.v1"
    _digest_field = "authority_projection_digest"

    @model_validator(mode="after")
    def validate_projection_join(self) -> Self:
        normalization = self.normalization_authority
        graph = self.graph_authority
        prepared = self.prepared_source_terminal.prepared_source
        normalized = normalization.normalization_replay.source_normalization_request
        if (
            graph.normalization_replay_digest != normalization.normalization_replay.replay_digest
            or graph.normalization_result_digest != normalization.authority_member.normalization_result_digest
            or graph.source_alignment_digest != normalized.source_alignment.alignment_digest
            or graph.source_id != prepared.source_id
            or graph.source_digest != prepared.source_digest
            or graph.preparation_fingerprint != prepared.preparation_fingerprint
            or (normalized.source_id, normalized.source_digest, normalized.preparation_fingerprint)
            != (prepared.source_id, prepared.source_digest, prepared.preparation_fingerprint)
            or graph.capability_registry_snapshot != normalization.authority_member.capability_registry
            or graph.execution_policy.policy_digest != normalization.authority_member.execution_policy.policy_digest
        ):
            raise ValueError("model graph authority projection join is invalid")
        return self


class ModelGraphAuthorityWriteRequest(_ModelGraphContract):
    authority_projection: ModelGraphAuthorityProjection
    delivery_principal_binding_digest: str
    required_outcome_scopes: RequiredOutcomeScopeSet
    operation_fence_binding: OperationFenceBinding
    operation_lease_binding: OperationLeaseBinding
    writer_commit_binding: SemanticWriterCommitBinding
    expected_normalization_operation_generation: int = Field(ge=0)
    expected_normalization_artifact_generation: int = Field(ge=0)
    write_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.model-graph-authority-write.v1"
    _digest_field = "write_digest"

    @model_validator(mode="after")
    def validate_write_join(self) -> Self:
        graph = self.authority_projection.graph_authority
        if (
            graph.operation_fence_binding != self.operation_fence_binding
            or graph.operation_lease_binding != self.operation_lease_binding
            or graph.writer_commit_binding != self.writer_commit_binding
            or graph.required_scope_set_digest != self.required_outcome_scopes.required_scope_set_digest
            or graph.delivery_principal_binding_digest != self.delivery_principal_binding_digest
            or self.expected_normalization_operation_generation
            != self.authority_projection.normalization_authority.normalization_operation_generation
            or self.expected_normalization_artifact_generation
            != self.authority_projection.normalization_authority.normalization_artifact_generation
        ):
            raise ValueError("model graph authority write join is invalid")
        return self


class ModelGraphAuthorityPublicationCore(_ModelGraphContract):
    write_request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    authority_projection: ModelGraphAuthorityProjection
    publication_operation_generation: int = Field(ge=0)
    publication_artifact_generation: int = Field(ge=0)
    core_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.model-graph-authority-publication-core.v1"
    _digest_field = "core_digest"


class ModelGraphAuthorityReload(_ModelGraphContract):
    publication_core: ModelGraphAuthorityPublicationCore
    publication_receipt: BootstrapGraphAuthorityPublicationReceiptV3
    reload_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.model-graph-authority-reload.v1"
    _digest_field = "reload_digest"

    @model_validator(mode="after")
    def validate_publication_join(self) -> Self:
        core = self.publication_core
        receipt = self.publication_receipt
        projection = core.authority_projection
        if (
            receipt.write_request_digest != core.write_request_digest
            or receipt.authority_projection_digest != projection.authority_projection_digest
            or receipt.publication_core_digest != core.core_digest
            or receipt.recovery_key_digest != projection.normalization_authority.normalization_replay.recovery_key_digest
            or receipt.successor_generation.authority_projection_digest != projection.authority_projection_digest
        ):
            raise ValueError("model graph authority publication reload is substituted")
        return self


def encode_model_graph_authority(value: ModelGraphAuthorityReload) -> bytes:
    """Revalidate and encode the new graph authority without changing V3 bytes."""
    payload = canonical_contract_value(value)
    checked = ModelGraphAuthorityReload.model_validate(restore_closed_wire_enums(payload))
    return encode_typed_value({"kind": "model_graph_authority", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_model_graph_authority(raw: bytes) -> ModelGraphAuthorityReload:
    """Decode only the exact, canonical model-source graph authority arm."""
    envelope = decode_typed_value(raw)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "model_graph_authority" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("model graph authority envelope is invalid")
    result = ModelGraphAuthorityReload.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_model_graph_authority(result) != raw:
        raise ValueError("model graph authority envelope is not canonical")
    return result


def encode_graph_authority(value: BootstrapGraphTransactionAuthorityReloadV3 | ModelGraphAuthorityReload) -> bytes:
    """Preserve the historical codec while selecting the model-source arm."""
    if isinstance(value, ModelGraphAuthorityReload):
        return encode_model_graph_authority(value)
    return encode_semantic_contract(value)


def decode_graph_authority(raw: bytes) -> BootstrapGraphTransactionAuthorityReloadV3 | ModelGraphAuthorityReload:
    """Decode one explicitly identified authority arm, rejecting unknown arms."""
    envelope = decode_typed_value(raw)
    if isinstance(envelope, dict) and envelope.get("kind") == "model_graph_authority":
        return decode_model_graph_authority(raw)
    return decode_semantic_contract(raw, BootstrapGraphTransactionAuthorityReloadV3)

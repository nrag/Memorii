"""Versioned no-graph source outcome for a wholly unresolved model source."""

from datetime import datetime
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.graph_effect_contracts import (
    CanonicalSourceTerminalOutcomeCore,
    CanonicalSourceTerminalOutcomeRecord,
)
from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.memory_plane.models import CanonicalMemoryRecord, CommitStatus, MemoryDomain, MemoryRecordVisibility
from memorii.core.semantic_ingestion.contracts import (
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.model_graph_authority import ModelAllUnresolvedTerminalV1

MODEL_UNRESOLVED_LEDGER_MEMBER = "model-all-unresolved-source-result-v1"


def unresolved_source_result_id(operation_fence_id: str) -> str:
    return "semantic_ingestion:model-all-unresolved-source-result:" + operation_fence_id


def _outcome_for_terminal(
    terminal: ModelAllUnresolvedTerminalV1, retention_digest: str,
) -> CanonicalSourceTerminalOutcomeRecord:
    source, fence = terminal.source, terminal.operation_fence_binding
    core = CanonicalSourceTerminalOutcomeCore.create(
        ingestion_record_kind="source_terminal_outcome", source_id=source.source_id,
        source_digest=source.source_digest, delivery_principal_binding_digest=fence.delivery_principal_binding_digest,
        delivery_key_digest=fence.delivery_key_digest, segment_governance_carriers=source.segment_governance_carriers,
        message_admission_carriers=source.message_admission_carriers,
        governance_carrier_artifact=source.governance_carrier_artifact,
        required_outcome_scopes=source.governance_carrier_artifact.required_outcome_scopes,
        operation_fence_id=fence.operation_fence_id, operation_ids=(), final_status="unresolved",
        group_result_digests=(), source_result_schema_version=2,
        source_retention_attestation_digest=retention_digest,
    )
    return CanonicalSourceTerminalOutcomeRecord.create(core=core, preparation_fingerprint=source.preparation_fingerprint)


class ModelAllUnresolvedSourceResultV1(_ContentAddressedContract):
    """Bind the existing unresolved source terminal to its ledger outcome."""

    schema_version: Literal[1]
    terminal: ModelAllUnresolvedTerminalV1
    outcome: CanonicalSourceTerminalOutcomeRecord
    result_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.model-all-unresolved-source-result.v1"
    _digest_field = "result_digest"

    @classmethod
    def from_terminal(cls, *, terminal: ModelAllUnresolvedTerminalV1, retention_digest: str) -> Self:
        outcome = _outcome_for_terminal(terminal, retention_digest)
        return super().create(schema_version=1, terminal=terminal, outcome=outcome)

    @model_validator(mode="after")
    def validate_source_result(self) -> Self:
        outcome, terminal = self.outcome, self.terminal
        retention = outcome.source_retention_attestation_digest
        if retention is None or outcome != _outcome_for_terminal(terminal, retention):
            raise ValueError("all-unresolved ledger result differs from its retained source")
        return self


def encode_model_unresolved_source_result(value: ModelAllUnresolvedSourceResultV1) -> bytes:
    checked = ModelAllUnresolvedSourceResultV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "model_all_unresolved_source_result", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_model_unresolved_source_result(raw: bytes) -> ModelAllUnresolvedSourceResultV1:
    envelope = decode_typed_value(raw, max_nodes=600_000, max_depth=192)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "model_all_unresolved_source_result" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid all-unresolved source-result envelope")
    value = ModelAllUnresolvedSourceResultV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_model_unresolved_source_result(value) != raw:
        raise ValueError("noncanonical all-unresolved source-result envelope")
    return value


def unresolved_source_result_record(
    value: ModelAllUnresolvedSourceResultV1, *, timestamp: datetime,
) -> CanonicalMemoryRecord:
    return CanonicalMemoryRecord(
        memory_id=unresolved_source_result_id(value.terminal.operation_fence_binding.operation_fence_id),
        domain=MemoryDomain.EXECUTION, text="", status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_model_all_unresolved_source_result", timestamp=timestamp,
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        content={"canonical_hex": encode_model_unresolved_source_result(value).hex(),
                 "result_digest": value.result_digest},
    )


def decode_unresolved_source_result_record(record: CanonicalMemoryRecord) -> ModelAllUnresolvedSourceResultV1:
    if (record.source_kind != "semantic_ingestion_model_all_unresolved_source_result"
            or record.domain != MemoryDomain.EXECUTION or record.status != CommitStatus.COMMITTED
            or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL or record.text
            or set(record.content) != {"canonical_hex", "result_digest"}
            or not isinstance(record.content["canonical_hex"], str)):
        raise ValueError("all-unresolved source-result record is invalid")
    value = decode_model_unresolved_source_result(bytes.fromhex(record.content["canonical_hex"]))
    if (record.memory_id != unresolved_source_result_id(value.terminal.operation_fence_binding.operation_fence_id)
            or record.content["result_digest"] != value.result_digest):
        raise ValueError("all-unresolved source-result record identity is substituted")
    return value

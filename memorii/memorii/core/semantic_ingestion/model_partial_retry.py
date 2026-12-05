"""Source-bound intent for retrying only unresolved model-preparation ranges.

The intent is not an admission or a writer authority. Its prior terminal must
be reloaded through the store's authenticated source/fence boundary before it
can be used to dispatch or publish a successor.
"""
from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.graph_effect_contracts import CanonicalSourceTerminalOutcomeRecord
from memorii.core.memory_evolution.ingestion_contracts import (
    OperationFenceBinding,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapGraphTerminalReloadV3,
    _ContentAddressedContract,
    canonical_contract_value,
    rebuild_bootstrap_graph_effect_contracts,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.model_graph_authority import ModelAllUnresolvedTerminalV1
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelPartialPreparedSourceV4,
    ModelUnresolvedSourceRange,
)


class ModelPartialRetryIntentV1(_ContentAddressedContract):
    """Exact retry selection, bound to an immutable prior source terminal."""

    schema_version: Literal[1]
    prior_source: ModelPartialPreparedSourceV4
    prior_fence: OperationFenceBinding
    prior_terminal: BootstrapGraphTerminalReloadV3 | ModelAllUnresolvedTerminalV1
    processed_segment_ids: tuple[str, ...]
    retry_ranges: tuple[ModelUnresolvedSourceRange, ...] = Field(min_length=1)
    current_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    retry_intent_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.model-partial-retry-intent.v1"
    _digest_field = "retry_intent_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        rebuild_bootstrap_graph_effect_contracts()
        cls.model_rebuild()
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _join(self) -> Self:
        source, fence, terminal = self.prior_source, self.prior_fence, self.prior_terminal
        if (source.source_id, source.source_digest) != (fence.source_id, fence.source_digest):
            raise ValueError("retry source and operation fence differ")
        if isinstance(terminal, ModelAllUnresolvedTerminalV1):
            if terminal.source != source or terminal.operation_fence_binding != fence:
                raise ValueError("all-unresolved retry terminal does not bind the source")
        else:
            outcome = terminal.canonical_source_result.canonical_source_result
            if (terminal.operation_fence_binding_digest != fence.binding_digest
                    or (outcome.source_id, outcome.source_digest, outcome.operation_fence_id)
                    != (source.source_id, source.source_digest, fence.operation_fence_id)
                    or outcome.final_status not in {"partially_committed", "unresolved"}
                    or CanonicalSourceTerminalOutcomeRecord.create(
                        core=outcome.core, preparation_fingerprint=source.preparation_fingerprint,
                    ) != outcome):
                raise ValueError("retry terminal does not bind the partial source")
        processed = tuple(sorted(segment.segment_id for segment in source.segments))
        if self.processed_segment_ids != processed:
            raise ValueError("retry must preserve the exact previously processed segments")
        def order(item: ModelUnresolvedSourceRange) -> tuple[int, int, str]:
            return (item.source_range.scalar_start, item.source_range.scalar_end, item.parent_segment_id)
        if (self.retry_ranges != tuple(sorted(self.retry_ranges, key=order))
                or len({order(item) for item in self.retry_ranges}) != len(self.retry_ranges)
                or any(item not in source.unresolved for item in self.retry_ranges)):
            raise ValueError("retry ranges must be distinct ordered previously unresolved ranges")
        return self

    def successor_fence(self) -> OperationFenceBinding:
        """Derive the same successor for an identical retained retry intent.

        This identifier is not permission to admit the successor; the owner
        must first authenticate the prior terminal and current selection.
        """
        return OperationFenceBinding.create(
            operation_id="semantic_ingestion:model-partial-retry:" + self.retry_intent_digest,
            source_id=self.prior_fence.source_id,
            source_digest=self.prior_fence.source_digest,
            delivery_identity=self.prior_fence.delivery_identity,
        )


def encode_model_partial_retry_intent(value: ModelPartialRetryIntentV1) -> bytes:
    rebuild_bootstrap_graph_effect_contracts()
    ModelPartialRetryIntentV1.model_rebuild()
    checked = ModelPartialRetryIntentV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "model_partial_retry_intent", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_model_partial_retry_intent(raw: bytes) -> ModelPartialRetryIntentV1:
    envelope = decode_typed_value(raw, max_nodes=600_000, max_depth=192)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "model_partial_retry_intent" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid model partial retry intent envelope")
    rebuild_bootstrap_graph_effect_contracts()
    ModelPartialRetryIntentV1.model_rebuild()
    value = ModelPartialRetryIntentV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_model_partial_retry_intent(value) != raw:
        raise ValueError("noncanonical model partial retry intent")
    return value

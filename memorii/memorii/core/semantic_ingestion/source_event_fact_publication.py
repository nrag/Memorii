"""Selected event-role graph evidence, separate from execution state."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import (
    OperationFenceBinding,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord, CommitStatus, MemoryDomain, MemoryRecordVisibility
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNativeOperationReductionInputV3,
    BootstrapProposalFactV3,
    BootstrapSourceNormalizationAtomicWriteRequestV3,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
from memorii.core.semantic_ingestion.source_event_capability import SourceEventCapabilitySelection
from memorii.core.semantic_ingestion.source_event_normalization_overlay import SourceEventNormalizationOverlayV1


class SourceEventFactOverlayV1(_ContentAddressedContract):
    """Bind selected graph inputs to exact source-only event evidence."""
    schema_version: Literal[1]
    selection: SourceEventCapabilitySelection
    evidence: SourceEventNormalizationOverlayV1
    planning_context: NominalPlanningContextV1
    selected_operation_inputs: tuple[BootstrapNativeOperationReductionInputV3, ...] = Field(min_length=1)
    overlay_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-fact-overlay.v1"
    _digest_field = "overlay_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _bindings(self) -> Self:
        core = self.evidence.core
        key = core.recovery_key
        context = self.planning_context
        if (self.evidence.capability_digest != self.selection.selection_digest
                or (context.source_id, context.source_digest, context.preparation_fingerprint,
                    context.operation_fence_digest) != (key.source_id, key.source_digest,
                    key.preparation_fingerprint, key.operation_fence_digest)):
            raise ValueError("source event overlay selection or planning source differs")
        records = {(r.proposal_digest, r.fact_digest): r for r in self.evidence.records}
        operations = self.selected_operation_inputs
        if (not records or len(records) != len(self.evidence.records)
                or len({item.operation_id for item in operations}) != len(operations)
                or operations != tuple(sorted(operations, key=lambda item: (item.dependency_group.group_id, item.operation_id)))):
            raise ValueError("source event overlay records or operations repeat or are unordered")
        used = set()
        for item in operations:
            fact, proposal = item.operation_member, item.normalized_proposal
            if (not isinstance(fact, BootstrapProposalFactV3) or fact.object.kind != "entity"
                    or proposal not in core.proposal_payload.normalized_proposals or fact not in proposal.operation_members
                    or item.planning_construction_authority is None
                    or item.lane_results != tuple(row for row in core.lane_results if row.segment_id == proposal.segment_id)):
                raise ValueError("source event overlay contains a foreign graph operation")
            pair = (proposal.proposal_digest, fact.fact_digest)
            if pair not in records:
                raise ValueError("source event graph operation lacks its selected evidence")
            used.add(pair)
        if used != set(records):
            raise ValueError("source event evidence does not match selected operations")
        return self


class SourceEventFactPublicationV1(_ContentAddressedContract):
    schema_version: Literal[1]
    recovery_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    atomic_request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_fence_binding: OperationFenceBinding
    publication_generation: int = Field(ge=1)
    request: BootstrapSourceNormalizationAtomicWriteRequestV3
    overlay: SourceEventFactOverlayV1
    publication_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-fact-publication.v1"
    _digest_field = "publication_digest"

    @classmethod
    def for_request(cls, *, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                    overlay: SourceEventFactOverlayV1) -> Self:
        return super().create(schema_version=1, recovery_key_digest=request.bootstrap_recovery_key.recovery_key_digest,
            atomic_request_digest=request.request_digest, operation_fence_binding=request.operation_fence_binding,
            publication_generation=request.expected_operation_generation + 1, request=request, overlay=overlay)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        request = self.request
        if (self.recovery_key_digest != request.bootstrap_recovery_key.recovery_key_digest
                or self.atomic_request_digest != request.request_digest
                or self.operation_fence_binding != request.operation_fence_binding
                or self.publication_generation != request.expected_operation_generation + 1
                or self.overlay.evidence.core != request.normalization_request_core
                or any((record.selection.source_id, record.selection.source_digest)
                       != (self.operation_fence_binding.source_id, self.operation_fence_binding.source_digest)
                       for record in self.overlay.evidence.records)):
            raise ValueError("source event publication request or source differs")
        return self

    def require_request(self, request: BootstrapSourceNormalizationAtomicWriteRequestV3) -> None:
        if self != type(self).for_request(request=request, overlay=self.overlay):
            raise ValueError("source event publication differs from its exact request")


def encode_source_event_fact_publication_v1(value: SourceEventFactPublicationV1) -> bytes:
    checked = SourceEventFactPublicationV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "source_event_fact_publication", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_source_event_fact_publication_v1(raw: bytes) -> SourceEventFactPublicationV1:
    envelope = decode_typed_value(raw, max_nodes=600_000, max_depth=192)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "source_event_fact_publication" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid source event publication envelope")
    value = SourceEventFactPublicationV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_source_event_fact_publication_v1(value) != raw:
        raise ValueError("noncanonical source event publication")
    return value


def verify_source_event_fact_publication_v1(*, publication: SourceEventFactPublicationV1,
    request: BootstrapSourceNormalizationAtomicWriteRequestV3, retained_source: object,
    retained_source_record: CanonicalMemoryRecord, rederive: Callable[..., SourceEventFactOverlayV1],
) -> SourceEventFactOverlayV1:
    checked = SourceEventFactPublicationV1.model_validate(publication.model_dump(mode="python"))
    checked.require_request(request)
    key = request.bootstrap_recovery_key
    if (getattr(retained_source, "source_id", None), getattr(retained_source, "source_digest", None),
        getattr(retained_source, "preparation_fingerprint", None)) != (key.source_id, key.source_digest, key.preparation_fingerprint):
        raise ValueError("source event publication does not bind retained source")
    rebuilt = rederive(source=retained_source, request=request, proposed_overlay=checked.overlay,
                       retained_source=retained_source_record)
    if not isinstance(rebuilt, SourceEventFactOverlayV1) or rebuilt != checked.overlay:
        raise ValueError("source event publication differs from independently reconstructed evidence")
    return rebuilt


def source_event_fact_publication_record_v1(publication: SourceEventFactPublicationV1, *, timestamp: datetime) -> CanonicalMemoryRecord:
    checked = SourceEventFactPublicationV1.model_validate(publication.model_dump(mode="python"))
    return CanonicalMemoryRecord(memory_id="semantic_ingestion:source-event-fact-publication-v1:" + checked.recovery_key_digest,
        domain=MemoryDomain.EXECUTION, text="", content={"canonical_hex": encode_source_event_fact_publication_v1(checked).hex(),
            "publication_digest": checked.publication_digest}, status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_source_event_fact_publication_v1", timestamp=timestamp, visibility=MemoryRecordVisibility.INTERNAL_CONTROL)


def decode_source_event_fact_publication_record_v1(record: CanonicalMemoryRecord) -> SourceEventFactPublicationV1:
    if (record.source_kind != "semantic_ingestion_source_event_fact_publication_v1" or record.domain != MemoryDomain.EXECUTION
            or record.status != CommitStatus.COMMITTED or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
            or record.text or set(record.content) != {"canonical_hex", "publication_digest"}
            or not isinstance(record.content["canonical_hex"], str)):
        raise ValueError("invalid source event publication record")
    value = decode_source_event_fact_publication_v1(bytes.fromhex(record.content["canonical_hex"]))
    if (record.memory_id != "semantic_ingestion:source-event-fact-publication-v1:" + value.recovery_key_digest
            or record.content["publication_digest"] != value.publication_digest):
        raise ValueError("source event publication record identity differs")
    return value

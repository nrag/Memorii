"""Same-generation retention for source-attributed event states.

This is internal publication evidence, not an execution-action mutation.
The atomic owner must rederive it under its authenticated source authority.
"""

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
    BootstrapSourceNormalizationAtomicWriteRequestV3,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.source_event_state_overlay import (
    SourceEventStateOverlayV1,
    encode_source_event_state_overlay,
)


class SourceEventStatePublicationV1(_ContentAddressedContract):
    """Bind event-state evidence to one exact V3 normalization CAS."""

    schema_version: Literal[1]
    recovery_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    atomic_request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_fence_binding: OperationFenceBinding
    publication_generation: int = Field(ge=1)
    request: BootstrapSourceNormalizationAtomicWriteRequestV3
    overlay: SourceEventStateOverlayV1
    publication_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-state-publication.v1"
    _digest_field = "publication_digest"

    @classmethod
    def for_request(
        cls, *, request: BootstrapSourceNormalizationAtomicWriteRequestV3, overlay: SourceEventStateOverlayV1,
    ) -> Self:
        request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(request.model_dump(mode="python"))
        overlay = SourceEventStateOverlayV1.model_validate(overlay.model_dump(mode="python"))
        if overlay.core != request.normalization_request_core:
            raise ValueError("event state overlay is foreign to its normalization request")
        return super().create(schema_version=1, recovery_key_digest=request.bootstrap_recovery_key.recovery_key_digest,
            atomic_request_digest=request.request_digest, operation_fence_binding=request.operation_fence_binding,
            publication_generation=request.expected_operation_generation + 1, request=request, overlay=overlay)

    @model_validator(mode="after")
    def _source_binding(self) -> Self:
        if (self.recovery_key_digest != self.request.bootstrap_recovery_key.recovery_key_digest
                or self.atomic_request_digest != self.request.request_digest
                or self.operation_fence_binding != self.request.operation_fence_binding
                or self.publication_generation != self.request.expected_operation_generation + 1
                or self.overlay.core != self.request.normalization_request_core
                or any((item.selection.source_id, item.selection.source_digest)
                       != (self.operation_fence_binding.source_id, self.operation_fence_binding.source_digest)
                       for item in self.overlay.states)):
            raise ValueError("event state publication request closure is substituted")
        return self

    def require_request(self, request: BootstrapSourceNormalizationAtomicWriteRequestV3) -> None:
        if self != type(self).for_request(request=request, overlay=self.overlay):
            raise ValueError("event state publication is foreign to the exact normalization CAS")


def encode_event_state_publication(value: SourceEventStatePublicationV1) -> bytes:
    checked = SourceEventStatePublicationV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "source_event_state_publication", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_event_state_publication(raw: bytes) -> SourceEventStatePublicationV1:
    envelope = decode_typed_value(raw, max_nodes=600_000, max_depth=192)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "source_event_state_publication" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid event state publication envelope")
    value = SourceEventStatePublicationV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_event_state_publication(value) != raw:
        raise ValueError("noncanonical event state publication envelope")
    return value


def verify_event_state_publication(
    *, publication: SourceEventStatePublicationV1, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
    retained_source: object, retained_source_record: CanonicalMemoryRecord,
    rederive: Callable[..., SourceEventStateOverlayV1],
) -> SourceEventStateOverlayV1:
    """Require host-owned rederivation of the exact proposed source states."""
    checked = SourceEventStatePublicationV1.model_validate(publication.model_dump(mode="python"))
    checked.require_request(request)
    if (getattr(retained_source, "source_id", None), getattr(retained_source, "source_digest", None),
        getattr(retained_source, "preparation_fingerprint", None)) != (
        request.bootstrap_recovery_key.source_id, request.bootstrap_recovery_key.source_digest,
        request.bootstrap_recovery_key.preparation_fingerprint,
    ):
        raise ValueError("event state publication does not bind the retained prepared source")
    rebuilt = rederive(source=retained_source, request=request, proposed_overlay=checked.overlay,
                       retained_source=retained_source_record)
    if (not isinstance(rebuilt, SourceEventStateOverlayV1)
            or encode_source_event_state_overlay(rebuilt) != encode_source_event_state_overlay(checked.overlay)):
        raise ValueError("event state publication differs from independently reconstructed evidence")
    return rebuilt


def event_state_publication_record(
    publication: SourceEventStatePublicationV1, *, timestamp: datetime,
) -> CanonicalMemoryRecord:
    """Build internal normalization metadata for its atomic generation."""
    checked = SourceEventStatePublicationV1.model_validate(publication.model_dump(mode="python"))
    return CanonicalMemoryRecord(
        memory_id="semantic_ingestion:event-state-publication:" + checked.recovery_key_digest,
        domain=MemoryDomain.EXECUTION, text="", content={
            "canonical_hex": encode_event_state_publication(checked).hex(),
            "publication_digest": checked.publication_digest,
        }, status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_event_state_publication",
        timestamp=timestamp, visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )


def decode_event_state_publication_record(record: CanonicalMemoryRecord) -> SourceEventStatePublicationV1:
    if (record.source_kind != "semantic_ingestion_event_state_publication" or record.domain != MemoryDomain.EXECUTION
            or record.status != CommitStatus.COMMITTED or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
            or record.text or set(record.content) != {"canonical_hex", "publication_digest"}
            or not isinstance(record.content["canonical_hex"], str)):
        raise ValueError("invalid event state publication record")
    try:
        value = decode_event_state_publication(bytes.fromhex(record.content["canonical_hex"]))
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid event state publication record bytes") from exc
    if (record.memory_id != "semantic_ingestion:event-state-publication:" + value.recovery_key_digest
            or record.content["publication_digest"] != value.publication_digest):
        raise ValueError("event state publication record identity is substituted")
    return value

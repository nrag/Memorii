"""Versioned same-generation identity for a selected nominal overlay."""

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
from memorii.core.memory_plane.models import (
    CanonicalMemoryRecord,
    CommitStatus,
    MemoryDomain,
    MemoryRecordVisibility,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapSourceNormalizationAtomicWriteRequestV3,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.nominal_normalization_overlay import (
    NominalNormalizationOverlayV1,
    encode_nominal_overlay,
)


class NominalNormalizationPublicationV1(_ContentAddressedContract):
    """An overlay bound to one exact V3 normalization CAS, not an authority grant."""

    schema_version: Literal[1]
    recovery_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    atomic_request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_fence_binding: OperationFenceBinding
    publication_generation: int = Field(ge=1)
    request: BootstrapSourceNormalizationAtomicWriteRequestV3
    overlay: NominalNormalizationOverlayV1
    publication_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.nominal-normalization-publication.v1"
    _digest_field = "publication_digest"

    @classmethod
    def for_request(
        cls, *, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
        overlay: NominalNormalizationOverlayV1,
    ) -> Self:
        request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(request.model_dump(mode="python"))
        overlay = NominalNormalizationOverlayV1.model_validate(overlay.model_dump(mode="python"))
        if overlay.core != request.normalization_request_core:
            raise ValueError("nominal overlay is foreign to its normalization request")
        return super().create(
            schema_version=1, recovery_key_digest=request.bootstrap_recovery_key.recovery_key_digest,
            atomic_request_digest=request.request_digest, operation_fence_binding=request.operation_fence_binding,
            publication_generation=request.expected_operation_generation + 1, request=request, overlay=overlay,
        )

    @model_validator(mode="after")
    def validate_source_binding(self) -> Self:
        if (
            self.recovery_key_digest != self.request.bootstrap_recovery_key.recovery_key_digest
            or self.atomic_request_digest != self.request.request_digest
            or self.operation_fence_binding != self.request.operation_fence_binding
            or self.publication_generation != self.request.expected_operation_generation + 1
            or self.overlay.core != self.request.normalization_request_core
        ):
            raise ValueError("nominal publication request closure is substituted")
        provenances = self.overlay.core.proposal_payload.bootstrap_analysis_provenances
        if not provenances or any(
            (item.source_id, item.source_digest) !=
            (self.operation_fence_binding.source_id, self.operation_fence_binding.source_digest)
            for item in provenances
        ):
            raise ValueError("nominal publication source or fence is substituted")
        return self

    def require_request(self, request: BootstrapSourceNormalizationAtomicWriteRequestV3) -> None:
        if self != type(self).for_request(request=request, overlay=self.overlay):
            raise ValueError("nominal publication is foreign to the exact normalization CAS")


def encode_nominal_publication(value: NominalNormalizationPublicationV1) -> bytes:
    checked = NominalNormalizationPublicationV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "nominal_normalization_publication", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_nominal_publication(raw: bytes) -> NominalNormalizationPublicationV1:
    envelope = decode_typed_value(raw, max_nodes=600_000, max_depth=192)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "nominal_normalization_publication" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid nominal publication envelope")
    value = NominalNormalizationPublicationV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_nominal_publication(value) != raw:
        raise ValueError("noncanonical nominal publication envelope")
    return value


def verify_nominal_publication(
    *,
    publication: NominalNormalizationPublicationV1,
    request: BootstrapSourceNormalizationAtomicWriteRequestV3,
    retained_source: object,
    retained_source_record: CanonicalMemoryRecord,
    rederive: Callable[..., NominalNormalizationOverlayV1],
) -> NominalNormalizationOverlayV1:
    """Recompute a same-generation overlay under the installed host authority.

    The caller owns source retention, fence and selection checks and must
    supply its installed rederiver, never a producer-provided callback.
    """
    checked = NominalNormalizationPublicationV1.model_validate(publication.model_dump(mode="python"))
    checked.require_request(request)
    if (
        getattr(retained_source, "source_id", None),
        getattr(retained_source, "source_digest", None),
        getattr(retained_source, "preparation_fingerprint", None),
    ) != (
        request.bootstrap_recovery_key.source_id,
        request.bootstrap_recovery_key.source_digest,
        request.bootstrap_recovery_key.preparation_fingerprint,
    ):
        raise ValueError("nominal publication does not bind the retained prepared source")
    rebuilt = rederive(source=retained_source, request=request, proposed_overlay=checked.overlay,
                       retained_source=retained_source_record)
    if not isinstance(rebuilt, NominalNormalizationOverlayV1) or (
        encode_nominal_overlay(rebuilt) != encode_nominal_overlay(checked.overlay)
    ):
        raise ValueError("nominal publication differs from independently reconstructed evidence")
    return rebuilt


def nominal_publication_record(
    publication: NominalNormalizationPublicationV1, *, timestamp: datetime,
) -> CanonicalMemoryRecord:
    """Build the separate record sealed with its V3 normalization generation."""
    checked = NominalNormalizationPublicationV1.model_validate(publication.model_dump(mode="python"))
    return CanonicalMemoryRecord(
        memory_id="semantic_ingestion:nominal-publication:" + checked.recovery_key_digest,
        domain=MemoryDomain.EXECUTION,
        text="",
        content={"canonical_hex": encode_nominal_publication(checked).hex(),
                 "publication_digest": checked.publication_digest},
        status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_nominal_normalization_publication",
        timestamp=timestamp,
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )


def decode_nominal_publication_record(record: CanonicalMemoryRecord) -> NominalNormalizationPublicationV1:
    if (
        record.source_kind != "semantic_ingestion_nominal_normalization_publication"
        or record.domain != MemoryDomain.EXECUTION
        or record.status != CommitStatus.COMMITTED
        or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
        or record.text
        or set(record.content) != {"canonical_hex", "publication_digest"}
        or not isinstance(record.content["canonical_hex"], str)
    ):
        raise ValueError("invalid nominal publication record")
    try:
        value = decode_nominal_publication(bytes.fromhex(record.content["canonical_hex"]))
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid nominal publication record bytes") from exc
    if (
        record.memory_id != "semantic_ingestion:nominal-publication:" + value.recovery_key_digest
        or record.content["publication_digest"] != value.publication_digest
    ):
        raise ValueError("nominal publication record identity is substituted")
    return value

"""Selected source mentions, bound to one atomic normalization generation."""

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
    BootstrapNormalizationRequestCoreV3,
    BootstrapSourceNormalizationAtomicWriteRequestV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchBatchV3,
    LunaRecoveryDispatchProgressV3,
    validate_luna_recovery_publication,
)
from memorii.core.semantic_ingestion.source_mention_records import SourceObservedMentionV1


def _same_mention_span(left, right, *, quote: str) -> bool:
    # Quote normalization and analyzer capture intentionally give the same
    # coordinates different source_reference values. Bind the quote-side
    # value here; host rederivation independently binds the analyzer side.
    return (left.source_reference == quote and left.source_id == right.source_id and left.projection_digest == right.projection_digest
            and left.projection_segment_id == right.projection_segment_id
            and left.retained_text_artifact == right.retained_text_artifact and left.projection_span == right.projection_span
            and left.segment_local_span == right.segment_local_span and left.text_mapping_proof == right.text_mapping_proof)


class SourceMentionOverlayV1(_ContentAddressedContract):
    schema_version: Literal[1]
    capability_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    core: BootstrapNormalizationRequestCoreV3
    journal: LunaRecoveryDispatchProgressV3 | LunaRecoveryDispatchBatchV3
    mentions: tuple[SourceObservedMentionV1, ...] = Field(min_length=1)
    overlay_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-mention-overlay.v1"
    _digest_field = "overlay_digest"

    @classmethod
    def create(cls, **values: object) -> SourceMentionOverlayV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _bindings(self) -> Self:
        if len({item.mention_coordinate for item in self.mentions}) != len(self.mentions):
            raise ValueError("source mention overlay repeats a source span")
        payload = self.core.proposal_payload
        journal = validate_luna_recovery_publication(self.journal.model_dump(mode="json"), payload)
        if journal != self.journal:
            raise ValueError("source mentions lack the selected dispatch journal")
        progress = (self.journal.segments if isinstance(self.journal, LunaRecoveryDispatchBatchV3) else (self.journal,))
        if len(progress) != len(payload.normalized_proposals):
            raise ValueError("source mentions lack per-segment selection")
        by_segment = {item.segment_id: (item, selected) for item, selected in
                      zip(payload.normalized_proposals, progress, strict=True)}
        key = self.core.recovery_key
        for record in self.mentions:
            selected = record.selection
            if (selected.capability_digest != self.capability_digest or record.operation_fence_digest != key.operation_fence_digest
                    or (selected.source_id, selected.source_digest, selected.preparation_fingerprint)
                    != (key.source_id, key.source_digest, key.preparation_fingerprint)):
                raise ValueError("source mention differs from its selected source or fence")
            pair = by_segment.get(selected.segment_id)
            if pair is None:
                raise ValueError("source mention segment has no selected proposal")
            proposal, chosen = pair
            if (chosen.proposal is None or chosen.proposal.origin not in {"luna", "stanza"}
                    or not any(item.mention_quote == record.observation.quote
                               and _same_mention_span(item.mention_span, record.observation.source_span,
                                                      quote=record.observation.quote)
                               for item in proposal.mentions)):
                raise ValueError("source mention was not selected by the proposal")
            provenance = proposal.bootstrap_analysis_provenance
            if (selected.language_route_digest != provenance.bootstrap_route_digest
                    or selected.stanza_manifest_digest != provenance.stanza_analyzer_manifest_digest
                    or selected.spacy_manifest_digest != provenance.spacy_analyzer_manifest_digest):
                raise ValueError("source mention differs from retained analyzer selection")
            lanes = {lane.lane: lane for lane in self.core.lane_results if lane.segment_id == selected.segment_id}
            if set(lanes) != {"stanza", "spacy", "predicate_event_detection", "temporal_resolution"}:
                raise ValueError("source mention lacks retained parser lanes")
            for name, raw in (("stanza", record.bundle.stanza), ("spacy", record.bundle.spacy)):
                lane = lanes[name].lane_payload
                if (not isinstance(lane, BootstrapStanzaLanePayloadV3 | BootstrapSpacyLanePayloadV3)
                        or name == "stanza" and not isinstance(lane, BootstrapStanzaLanePayloadV3)
                        or name == "spacy" and not isinstance(lane, BootstrapSpacyLanePayloadV3)):
                    raise ValueError("source mention parser has a foreign lane")
                excluded = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
                if (raw.analysis.analyzer_fingerprint != lane.analyzer_fingerprint
                        or raw.analysis.model_dump(mode="python", exclude=excluded)
                        != lane.analysis.model_dump(mode="python", exclude=excluded)):
                    raise ValueError("source mention differs from retained parser evidence")
        return self


class SourceMentionPublicationV1(_ContentAddressedContract):
    schema_version: Literal[1]
    recovery_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    atomic_request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_fence_binding: OperationFenceBinding
    publication_generation: int = Field(ge=1)
    request: BootstrapSourceNormalizationAtomicWriteRequestV3
    overlay: SourceMentionOverlayV1
    publication_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-mention-publication.v1"
    _digest_field = "publication_digest"

    @classmethod
    def for_request(cls, *, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                    overlay: SourceMentionOverlayV1) -> Self:
        request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(request.model_dump(mode="python"))
        overlay = SourceMentionOverlayV1.model_validate(overlay.model_dump(mode="python"))
        if overlay.core != request.normalization_request_core:
            raise ValueError("source mention overlay is foreign to the normalization request")
        return super().create(schema_version=1, recovery_key_digest=request.bootstrap_recovery_key.recovery_key_digest,
            atomic_request_digest=request.request_digest, operation_fence_binding=request.operation_fence_binding,
            publication_generation=request.expected_operation_generation + 1, request=request, overlay=overlay)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        if (self.recovery_key_digest != self.request.bootstrap_recovery_key.recovery_key_digest
                or self.atomic_request_digest != self.request.request_digest
                or self.operation_fence_binding != self.request.operation_fence_binding
                or self.publication_generation != self.request.expected_operation_generation + 1
                or self.overlay.core != self.request.normalization_request_core
                or any((row.selection.source_id, row.selection.source_digest)
                       != (self.operation_fence_binding.source_id, self.operation_fence_binding.source_digest)
                       for row in self.overlay.mentions)):
            raise ValueError("source mention publication request is substituted")
        return self

    def require_request(self, request: BootstrapSourceNormalizationAtomicWriteRequestV3) -> None:
        if self != type(self).for_request(request=request, overlay=self.overlay):
            raise ValueError("source mention publication differs from the atomic request")


def encode_mention_publication(value: SourceMentionPublicationV1) -> bytes:
    checked = SourceMentionPublicationV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "source_mention_publication", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_mention_publication(raw: bytes) -> SourceMentionPublicationV1:
    envelope = decode_typed_value(raw, max_nodes=600_000, max_depth=192)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "source_mention_publication" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid source mention publication envelope")
    value = SourceMentionPublicationV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_mention_publication(value) != raw:
        raise ValueError("noncanonical source mention publication")
    return value


def verify_mention_publication(*, publication: SourceMentionPublicationV1,
    request: BootstrapSourceNormalizationAtomicWriteRequestV3, retained_source: object,
    retained_source_record: CanonicalMemoryRecord, rederive: Callable[..., SourceMentionOverlayV1],
) -> SourceMentionOverlayV1:
    checked = SourceMentionPublicationV1.model_validate(publication.model_dump(mode="python"))
    checked.require_request(request)
    key = request.bootstrap_recovery_key
    if (getattr(retained_source, "source_id", None), getattr(retained_source, "source_digest", None),
        getattr(retained_source, "preparation_fingerprint", None)) != (key.source_id, key.source_digest, key.preparation_fingerprint):
        raise ValueError("source mention publication does not bind the retained source")
    rebuilt = rederive(source=retained_source, request=request, proposed_overlay=checked.overlay,
                       retained_source=retained_source_record)
    if not isinstance(rebuilt, SourceMentionOverlayV1) or rebuilt != checked.overlay:
        raise ValueError("source mention publication differs from independently reconstructed evidence")
    return rebuilt


def mention_publication_record(publication: SourceMentionPublicationV1, *, timestamp: datetime) -> CanonicalMemoryRecord:
    checked = SourceMentionPublicationV1.model_validate(publication.model_dump(mode="python"))
    return CanonicalMemoryRecord(memory_id="semantic_ingestion:mention-publication:" + checked.recovery_key_digest,
        domain=MemoryDomain.EXECUTION, text="", content={"canonical_hex": encode_mention_publication(checked).hex(),
            "publication_digest": checked.publication_digest}, status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_mention_publication", timestamp=timestamp, visibility=MemoryRecordVisibility.INTERNAL_CONTROL)


def decode_mention_publication_record(record: CanonicalMemoryRecord) -> SourceMentionPublicationV1:
    if (record.source_kind != "semantic_ingestion_mention_publication" or record.domain != MemoryDomain.EXECUTION
            or record.status != CommitStatus.COMMITTED or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
            or record.text or set(record.content) != {"canonical_hex", "publication_digest"}
            or not isinstance(record.content["canonical_hex"], str)):
        raise ValueError("invalid source mention publication record")
    value = decode_mention_publication(bytes.fromhex(record.content["canonical_hex"]))
    if (record.memory_id != "semantic_ingestion:mention-publication:" + value.recovery_key_digest
            or record.content["publication_digest"] != value.publication_digest):
        raise ValueError("source mention publication record identity differs")
    return value

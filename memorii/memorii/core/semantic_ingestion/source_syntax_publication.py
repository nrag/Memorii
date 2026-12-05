"""Versioned same-generation source-syntax observations, without semantic claims."""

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
    contract_digest,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchBatchV3,
    LunaRecoveryDispatchProgressV3,
    validate_luna_recovery_publication,
)
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection
from memorii.core.semantic_ingestion.source_mention_publication import _same_mention_span
from memorii.core.semantic_ingestion.source_syntax_observation import SourceSyntaxObservationV1, SourceSyntaxPackV1


def _syntax_coordinate(selection: MentionAnalyzerSelection, observation: SourceSyntaxObservationV1) -> str:
    return contract_digest(b"memorii.semantic-ingestion.source-syntax-coordinate.v1", {
        "source_id": selection.source_id, "source_digest": selection.source_digest,
        "preparation_fingerprint": selection.preparation_fingerprint, "segment_id": selection.segment_id,
        "span": canonical_contract_value(observation.source_span), "kind": observation.kind,
    })


class SourceObservedSyntaxV1(_ContentAddressedContract):
    schema_version: Literal[1]
    operation_fence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    coordinate: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection: MentionAnalyzerSelection
    bundle: RawAnalysisBundleV1
    pack: SourceSyntaxPackV1
    observation: SourceSyntaxObservationV1
    record_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-observed-syntax.v1"
    _digest_field = "record_digest"

    @classmethod
    def for_observation(cls, *, operation_fence_digest: str, selection: MentionAnalyzerSelection,
                        bundle: RawAnalysisBundleV1, pack: SourceSyntaxPackV1,
                        observation: SourceSyntaxObservationV1) -> Self:
        return super().create(schema_version=1, operation_fence_digest=operation_fence_digest,
                              coordinate=_syntax_coordinate(selection, observation),
                              selection=selection, bundle=bundle, pack=pack, observation=observation)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        if (self.coordinate != _syntax_coordinate(self.selection, self.observation)
                or self.observation.selection_digest != self.selection.selection_digest
                or self.observation.raw_bundle_digest != self.bundle.bundle_digest
                or self.observation.pack_digest != self.pack.pack_digest
                or self.bundle.selection_digest != self.selection.capability_digest
                or self.observation.source_span.source_id != self.selection.source_id
                or self.bundle.stanza.lane != "stanza" or self.bundle.spacy.lane != "spacy"
                or self.bundle.stanza.selection_digest != self.selection.capability_digest
                or self.bundle.spacy.selection_digest != self.selection.capability_digest
                or self.bundle.stanza.analysis.language != self.pack.language
                or self.bundle.spacy.analysis.language != self.pack.language
                or (self.bundle.stanza.analysis.analyzer_manifest_digest, self.bundle.stanza.analysis.analyzer_fingerprint)
                != (self.selection.stanza_manifest_digest, self.selection.stanza_fingerprint)
                or (self.bundle.spacy.analysis.analyzer_manifest_digest, self.bundle.spacy.analysis.analyzer_fingerprint)
                != (self.selection.spacy_manifest_digest, self.selection.spacy_fingerprint)
                or (self.bundle.source_id, self.bundle.source_digest, self.bundle.preparation_fingerprint, self.bundle.segment_id)
                != (self.selection.source_id, self.selection.source_digest,
                    self.selection.preparation_fingerprint, self.selection.segment_id)):
            raise ValueError("source syntax record differs from its evidence")
        return self


class SourceSyntaxOverlayV1(_ContentAddressedContract):
    schema_version: Literal[1]
    capability_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    mention_capability_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    core: BootstrapNormalizationRequestCoreV3
    journal: LunaRecoveryDispatchProgressV3 | LunaRecoveryDispatchBatchV3
    observations: tuple[SourceObservedSyntaxV1, ...] = Field(min_length=1)
    overlay_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-syntax-overlay.v1"
    _digest_field = "overlay_digest"

    @classmethod
    def create(cls, **values: object) -> SourceSyntaxOverlayV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        if len({item.coordinate for item in self.observations}) != len(self.observations):
            raise ValueError("source syntax overlay repeats a coordinate")
        payload = self.core.proposal_payload
        if validate_luna_recovery_publication(self.journal.model_dump(mode="json"), payload) != self.journal:
            raise ValueError("source syntax lacks its selected dispatch journal")
        progress = self.journal.segments if isinstance(self.journal, LunaRecoveryDispatchBatchV3) else (self.journal,)
        if len(progress) != len(payload.normalized_proposals):
            raise ValueError("source syntax lacks per-segment selection")
        by_segment = {p.segment_id: (p, j) for p, j in zip(payload.normalized_proposals, progress, strict=True)}
        key = self.core.recovery_key
        for record in self.observations:
            selection, observed = record.selection, record.observation
            if (selection.capability_digest != self.mention_capability_digest
                    or record.operation_fence_digest != key.operation_fence_digest
                    or (selection.source_id, selection.source_digest, selection.preparation_fingerprint)
                    != (key.source_id, key.source_digest, key.preparation_fingerprint)):
                raise ValueError("source syntax differs from selected source or fence")
            pair = by_segment.get(selection.segment_id)
            if pair is None:
                raise ValueError("source syntax segment has no selected proposal")
            proposal, chosen = pair
            if (chosen.proposal is None or chosen.proposal.origin not in {"luna", "stanza"}
                    or not any(item.mention_quote == observed.quote and _same_mention_span(
                        item.mention_span, observed.source_span, quote=observed.quote) for item in proposal.mentions)):
                raise ValueError("source syntax span was not selected by the proposal")
            provenance = proposal.bootstrap_analysis_provenance
            if (selection.language_route_digest != provenance.bootstrap_route_digest
                    or selection.stanza_manifest_digest != provenance.stanza_analyzer_manifest_digest
                    or selection.spacy_manifest_digest != provenance.spacy_analyzer_manifest_digest):
                raise ValueError("source syntax differs from retained analyzer selection")
            lanes = {item.lane: item for item in self.core.lane_results if item.segment_id == selection.segment_id}
            if set(lanes) != {"stanza", "spacy", "predicate_event_detection", "temporal_resolution"}:
                raise ValueError("source syntax lacks retained parser lanes")
            for name, raw in (("stanza", record.bundle.stanza), ("spacy", record.bundle.spacy)):
                lane = lanes[name].lane_payload
                if (not isinstance(lane, BootstrapStanzaLanePayloadV3 | BootstrapSpacyLanePayloadV3)
                        or name == "stanza" and not isinstance(lane, BootstrapStanzaLanePayloadV3)
                        or name == "spacy" and not isinstance(lane, BootstrapSpacyLanePayloadV3)):
                    raise ValueError("source syntax parser has a foreign lane")
                excluded = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
                if (raw.analysis.analyzer_fingerprint != lane.analyzer_fingerprint
                        or raw.analysis.model_dump(mode="python", exclude=excluded)
                        != lane.analysis.model_dump(mode="python", exclude=excluded)):
                    raise ValueError("source syntax differs from retained parser evidence")
        return self


class SourceSyntaxPublicationV1(_ContentAddressedContract):
    schema_version: Literal[1]
    recovery_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    atomic_request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_fence_binding: OperationFenceBinding
    publication_generation: int = Field(ge=1)
    request: BootstrapSourceNormalizationAtomicWriteRequestV3
    overlay: SourceSyntaxOverlayV1
    publication_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-syntax-publication.v1"
    _digest_field = "publication_digest"

    @classmethod
    def for_request(cls, *, request: BootstrapSourceNormalizationAtomicWriteRequestV3, overlay: SourceSyntaxOverlayV1) -> Self:
        request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(request.model_dump(mode="python"))
        overlay = SourceSyntaxOverlayV1.model_validate(overlay.model_dump(mode="python"))
        if overlay.core != request.normalization_request_core:
            raise ValueError("source syntax overlay is foreign to the request")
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
                       for row in self.overlay.observations)):
            raise ValueError("source syntax publication request is substituted")
        return self

    def require_request(self, request: BootstrapSourceNormalizationAtomicWriteRequestV3) -> None:
        if self != type(self).for_request(request=request, overlay=self.overlay):
            raise ValueError("source syntax publication differs from atomic request")


def encode_syntax_publication(value: SourceSyntaxPublicationV1) -> bytes:
    checked = SourceSyntaxPublicationV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "source_syntax_publication", "version": 1, "payload": canonical_contract_value(checked)})


def decode_syntax_publication(raw: bytes) -> SourceSyntaxPublicationV1:
    envelope = decode_typed_value(raw, max_nodes=600_000, max_depth=192)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "source_syntax_publication" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid source syntax publication envelope")
    value = SourceSyntaxPublicationV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_syntax_publication(value) != raw:
        raise ValueError("noncanonical source syntax publication")
    return value


def verify_syntax_publication(*, publication: SourceSyntaxPublicationV1, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
    retained_source: object, retained_source_record: CanonicalMemoryRecord, rederive: Callable[..., SourceSyntaxOverlayV1],
) -> SourceSyntaxOverlayV1:
    checked = SourceSyntaxPublicationV1.model_validate(publication.model_dump(mode="python"))
    checked.require_request(request)
    key = request.bootstrap_recovery_key
    if (getattr(retained_source, "source_id", None), getattr(retained_source, "source_digest", None),
        getattr(retained_source, "preparation_fingerprint", None)) != (key.source_id, key.source_digest, key.preparation_fingerprint):
        raise ValueError("source syntax publication does not bind retained source")
    rebuilt = rederive(source=retained_source, request=request, proposed_overlay=checked.overlay,
                       retained_source=retained_source_record)
    if not isinstance(rebuilt, SourceSyntaxOverlayV1) or rebuilt != checked.overlay:
        raise ValueError("source syntax publication differs from independently reconstructed evidence")
    return rebuilt


def syntax_publication_record(publication: SourceSyntaxPublicationV1, *, timestamp: datetime) -> CanonicalMemoryRecord:
    checked = SourceSyntaxPublicationV1.model_validate(publication.model_dump(mode="python"))
    return CanonicalMemoryRecord(memory_id="semantic_ingestion:syntax-publication:" + checked.recovery_key_digest,
        domain=MemoryDomain.EXECUTION, text="", content={"canonical_hex": encode_syntax_publication(checked).hex(),
            "publication_digest": checked.publication_digest}, status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_syntax_publication", timestamp=timestamp, visibility=MemoryRecordVisibility.INTERNAL_CONTROL)


def decode_syntax_publication_record(record: CanonicalMemoryRecord) -> SourceSyntaxPublicationV1:
    if (record.source_kind != "semantic_ingestion_syntax_publication" or record.domain != MemoryDomain.EXECUTION
            or record.status != CommitStatus.COMMITTED or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
            or record.text or set(record.content) != {"canonical_hex", "publication_digest"}
            or not isinstance(record.content["canonical_hex"], str)):
        raise ValueError("invalid source syntax publication record")
    value = decode_syntax_publication(bytes.fromhex(record.content["canonical_hex"]))
    if (record.memory_id != "semantic_ingestion:syntax-publication:" + value.recovery_key_digest
            or record.content["publication_digest"] != value.publication_digest):
        raise ValueError("source syntax publication record identity differs")
    return value

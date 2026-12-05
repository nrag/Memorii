"""Separately selected nominal-date publication; existing date wires are unchanged."""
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
    BootstrapNormalizationRequestCoreV3,
    BootstrapProposalFactV3,
    BootstrapSourceNormalizationAtomicWriteRequestV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection
from memorii.core.semantic_ingestion.source_nominal_date_capability import SourceNominalDateSelectionV1
from memorii.core.semantic_ingestion.source_nominal_date_observation import NominalDateEvidenceV1


class SourceNominalDateOverlayV1(_ContentAddressedContract):
    schema_version: Literal[1]
    selection: SourceNominalDateSelectionV1
    core: BootstrapNormalizationRequestCoreV3
    planning_context: NominalPlanningContextV1
    selected_operation_inputs: tuple[BootstrapNativeOperationReductionInputV3, ...] = Field(min_length=1)
    raw_bundles: tuple[RawAnalysisBundleV1, ...] = Field(min_length=1)
    role_selections: tuple[MentionAnalyzerSelection, ...] = Field(min_length=1)
    records: tuple[NominalDateEvidenceV1, ...] = Field(min_length=1)
    overlay_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-nominal-date-overlay.v1"
    _digest_field = "overlay_digest"

    @classmethod
    def create(cls, **values: object) -> SourceNominalDateOverlayV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _bindings(self) -> Self:
        key = self.core.recovery_key
        planning = self.planning_context
        if (planning.source_id, planning.source_digest, planning.preparation_fingerprint, planning.operation_fence_digest) != (
                key.source_id, key.source_digest, key.preparation_fingerprint, key.operation_fence_digest):
            raise ValueError("source date role planning context is foreign")
        bundles = {item.segment_id: item for item in self.raw_bundles}
        selections = {item.segment_id: item for item in self.role_selections}
        if (len(bundles) != len(self.raw_bundles) or len(selections) != len(self.role_selections)
                or tuple(bundles) != tuple(sorted(bundles)) or tuple(selections) != tuple(sorted(selections))
                or set(bundles) != set(selections)):
            raise ValueError("source date raw evidence must have distinct ordered segment bindings")
        for segment_id, bundle in bundles.items():
            selection = selections[segment_id]
            if (selection.capability_digest != self.selection.selection_digest
                    or bundle.selection_digest != self.selection.selection_digest
                    or (bundle.source_id, bundle.source_digest, bundle.preparation_fingerprint, bundle.segment_id)
                    != (selection.source_id, selection.source_digest, selection.preparation_fingerprint, selection.segment_id)
                    or (selection.source_id, selection.source_digest, selection.preparation_fingerprint)
                    != (key.source_id, key.source_digest, key.preparation_fingerprint)):
                raise ValueError("source date raw evidence is foreign")
            lanes = {row.lane: row for row in self.core.lane_results if row.segment_id == segment_id}
            if set(lanes) != {"stanza", "spacy", "predicate_event_detection", "temporal_resolution"}:
                raise ValueError("source date raw evidence lacks retained lanes")
            for name, raw in (("stanza", bundle.stanza), ("spacy", bundle.spacy)):
                payload = lanes[name].lane_payload
                if (name == "stanza" and not isinstance(payload, BootstrapStanzaLanePayloadV3)
                        or name == "spacy" and not isinstance(payload, BootstrapSpacyLanePayloadV3)):
                    raise ValueError("source date retained lane has a foreign type")
                assert isinstance(payload, BootstrapStanzaLanePayloadV3 | BootstrapSpacyLanePayloadV3)
                literal = payload.analysis
                excluded = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
                identity = ((selection.stanza_manifest_digest, selection.stanza_fingerprint) if name == "stanza"
                            else (selection.spacy_manifest_digest, selection.spacy_fingerprint))
                if (raw.analysis.status != "complete"
                        or (raw.analysis.analyzer_manifest_digest, raw.analysis.analyzer_fingerprint) != identity
                        or raw.analysis.segment_language_route_digest != selection.language_route_digest
                        or raw.analysis.analyzer_fingerprint != literal.analyzer_fingerprint
                        or raw.analysis.model_dump(mode="python", exclude=excluded)
                        != literal.model_dump(mode="python", exclude=excluded)):
                    raise ValueError("source date raw analysis differs from its retained lane")
        records = {(item.proposal_digest, item.fact_digest): item for item in self.records}
        if (len(records) != len(self.records)
                or self.records != tuple(sorted(self.records, key=lambda item: (item.proposal_digest, item.fact_digest)))
                or len({item.operation_id for item in self.selected_operation_inputs}) != len(self.selected_operation_inputs)
                or self.selected_operation_inputs != tuple(sorted(self.selected_operation_inputs,
                    key=lambda item: (item.dependency_group.group_id, item.operation_id)))):
            raise ValueError("source date evidence or operations repeat or are not ordered")
        used = set()
        for item in self.selected_operation_inputs:
            fact, proposal = item.operation_member, item.normalized_proposal
            if (not isinstance(fact, BootstrapProposalFactV3) or fact.object.kind != "literal"
                    or proposal not in self.core.proposal_payload.normalized_proposals
                    or fact not in proposal.operation_members or item.planning_construction_authority is None
                    or item.lane_results != tuple(row for row in self.core.lane_results if row.segment_id == proposal.segment_id)):
                raise ValueError("source date role operation is foreign")
            record = records.get((proposal.proposal_digest, fact.fact_digest))
            bundle = bundles.get(proposal.segment_id)
            selected = selections.get(proposal.segment_id)
            if (record is None or bundle is None or selected is None
                    or (record.observation.source_id, record.observation.source_digest, record.observation.preparation_fingerprint, record.observation.segment_id)
                    != (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint, proposal.segment_id)
                    or record.observation.selection_digest != self.selection.selection_digest or record.observation.raw_bundle_digest != bundle.bundle_digest
                    or record.observation.pack_digest not in {pack.pack_digest for pack in self.selection.language_packs
                                                  if pack.language == bundle.stanza.analysis.language
                                                  and pack.language == bundle.spacy.analysis.language}):
                raise ValueError("source date role operation lacks selected evidence")
            used.add((proposal.proposal_digest, fact.fact_digest))
        if used != set(records) or {record.observation.segment_id for record in self.records} != set(bundles):
            raise ValueError("source date role evidence does not match selected operations")
        return self


class SourceNominalDatePublicationV1(_ContentAddressedContract):
    schema_version: Literal[1]
    recovery_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    atomic_request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_fence_binding: OperationFenceBinding
    publication_generation: int = Field(ge=1)
    request: BootstrapSourceNormalizationAtomicWriteRequestV3
    overlay: SourceNominalDateOverlayV1
    publication_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-nominal-date-publication.v1"
    _digest_field = "publication_digest"

    @classmethod
    def for_request(cls, *, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                    overlay: SourceNominalDateOverlayV1) -> Self:
        return super().create(schema_version=1, recovery_key_digest=request.bootstrap_recovery_key.recovery_key_digest,
            atomic_request_digest=request.request_digest, operation_fence_binding=request.operation_fence_binding,
            publication_generation=request.expected_operation_generation + 1, request=request, overlay=overlay)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        request = self.request
        if (self.recovery_key_digest != request.bootstrap_recovery_key.recovery_key_digest
                or self.atomic_request_digest != request.request_digest or self.operation_fence_binding != request.operation_fence_binding
                or self.publication_generation != request.expected_operation_generation + 1
                or self.overlay.core != request.normalization_request_core
                or any((record.observation.source_id, record.observation.source_digest)
                       != (self.operation_fence_binding.source_id, self.operation_fence_binding.source_digest)
                       for record in self.overlay.records)):
            raise ValueError("source date role publication request or source is substituted")
        return self

    def require_request(self, request: BootstrapSourceNormalizationAtomicWriteRequestV3) -> None:
        if self != type(self).for_request(request=request, overlay=self.overlay):
            raise ValueError("source date role publication differs from its exact request")


def encode_source_nominal_date_publication_v1(value: SourceNominalDatePublicationV1) -> bytes:
    checked = SourceNominalDatePublicationV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "source_nominal_date_publication", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_source_nominal_date_publication_v1(raw: bytes) -> SourceNominalDatePublicationV1:
    envelope = decode_typed_value(raw, max_nodes=600_000, max_depth=192)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "source_nominal_date_publication" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid source date role publication envelope")
    value = SourceNominalDatePublicationV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_source_nominal_date_publication_v1(value) != raw:
        raise ValueError("noncanonical source date role publication")
    return value


def verify_source_nominal_date_publication_v1(*, publication: SourceNominalDatePublicationV1,
    request: BootstrapSourceNormalizationAtomicWriteRequestV3, retained_source: object,
    retained_source_record: CanonicalMemoryRecord, rederive: Callable[..., SourceNominalDateOverlayV1],
) -> SourceNominalDateOverlayV1:
    checked = SourceNominalDatePublicationV1.model_validate(publication.model_dump(mode="python"))
    checked.require_request(request)
    key = request.bootstrap_recovery_key
    if (getattr(retained_source, "source_id", None), getattr(retained_source, "source_digest", None),
        getattr(retained_source, "preparation_fingerprint", None)) != (key.source_id, key.source_digest, key.preparation_fingerprint):
        raise ValueError("source date role publication does not bind retained source")
    rebuilt = rederive(source=retained_source, request=request, proposed_overlay=checked.overlay,
                       retained_source=retained_source_record)
    if not isinstance(rebuilt, SourceNominalDateOverlayV1) or rebuilt != checked.overlay:
        raise ValueError("source date role publication differs from independently reconstructed evidence")
    return rebuilt


def source_nominal_date_publication_record_v1(publication: SourceNominalDatePublicationV1, *, timestamp: datetime) -> CanonicalMemoryRecord:
    checked = SourceNominalDatePublicationV1.model_validate(publication.model_dump(mode="python"))
    return CanonicalMemoryRecord(memory_id="semantic_ingestion:nominal-date-publication-v1:" + checked.recovery_key_digest,
        domain=MemoryDomain.EXECUTION, text="", content={"canonical_hex": encode_source_nominal_date_publication_v1(checked).hex(),
            "publication_digest": checked.publication_digest}, status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_nominal_date_publication_v1", timestamp=timestamp, visibility=MemoryRecordVisibility.INTERNAL_CONTROL)


def decode_source_nominal_date_publication_record_v1(record: CanonicalMemoryRecord) -> SourceNominalDatePublicationV1:
    if (record.source_kind != "semantic_ingestion_nominal_date_publication_v1" or record.domain != MemoryDomain.EXECUTION
            or record.status != CommitStatus.COMMITTED or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
            or record.text or set(record.content) != {"canonical_hex", "publication_digest"}
            or not isinstance(record.content["canonical_hex"], str)):
        raise ValueError("invalid source date role publication record")
    value = decode_source_nominal_date_publication_v1(bytes.fromhex(record.content["canonical_hex"]))
    if (record.memory_id != "semantic_ingestion:nominal-date-publication-v1:" + value.recovery_key_digest
            or record.content["publication_digest"] != value.publication_digest):
        raise ValueError("source date role publication record identity differs")
    return value

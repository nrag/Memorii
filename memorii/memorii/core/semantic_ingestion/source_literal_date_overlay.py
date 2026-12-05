"""Opt-in, versioned evidence for source-bound ISO date facts."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from importlib.resources import files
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
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
from memorii.core.semantic_ingestion.source_literal_date_evidence import SourceLiteralDateEvidenceV1


def source_literal_date_component_fingerprint() -> str:
    root = files("memorii.core.semantic_ingestion")
    result = sha256(b"memorii.semantic-ingestion.source-literal-date-components.v1\0")
    for name in ("current_bootstrap_v3_dynamic_authority.py", "current_bootstrap_v3_materializer.py",
                 "detected_stanza_qualification.py", "luna_project_assertion_transport.py", "open_graph_proposals.py",
                 "source_literal_date_evidence.py", "source_literal_date_overlay.py", "source_literal_date_overlay_v2.py",
                 "source_literal_date_rederivation.py", "source_literal_date_role.py", "source_literal_date_role_capability.py",
                 "source_literal_date_role_rederivation.py",
                 "source_literal_analyzer_replay.py",
                 "source_literal_qualification.py", "source_normalization_stage.py",
                 "stanza_source_proposals.py"):
        result.update(len(name).to_bytes(4, "big"))
        result.update(name.encode("utf-8"))
        result.update(sha256(root.joinpath(name).read_bytes()).digest())
    name = "memorii.core.provider/open_graph_read.py"
    result.update(len(name).to_bytes(4, "big"))
    result.update(name.encode("utf-8"))
    result.update(sha256(files("memorii.core.provider").joinpath("open_graph_read.py").read_bytes()).digest())
    return result.hexdigest()


class SourceLiteralDateSelectionV1(_ContentAddressedContract):
    schema_version: Literal[1]
    base_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    component_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-literal-date-selection.v1"
    _digest_field = "selection_digest"

    @classmethod
    def create(cls, **values: object) -> SourceLiteralDateSelectionV1:
        return super().create(schema_version=1, **values)

    def verify_base(self, base_selection_digest: str) -> None:
        checked = type(self).model_validate(self.model_dump(mode="python"))
        if (checked.base_selection_digest != base_selection_digest
                or checked.component_fingerprint != source_literal_date_component_fingerprint()):
            raise ValueError("source date selection differs from its installed base or code")


class SourceLiteralDateOverlayV1(_ContentAddressedContract):
    """Retained inputs and facts; independent rederivation is still required."""
    schema_version: Literal[1]
    selection: SourceLiteralDateSelectionV1
    core: BootstrapNormalizationRequestCoreV3
    planning_context: NominalPlanningContextV1
    selected_operation_inputs: tuple[BootstrapNativeOperationReductionInputV3, ...] = Field(min_length=1)
    records: tuple[SourceLiteralDateEvidenceV1, ...] = Field(min_length=1)
    overlay_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-literal-date-overlay.v1"
    _digest_field = "overlay_digest"

    @classmethod
    def create(cls, **values: object) -> SourceLiteralDateOverlayV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _bindings(self) -> Self:
        key = self.core.recovery_key
        planning = self.planning_context
        if (planning.source_id, planning.source_digest, planning.preparation_fingerprint, planning.operation_fence_digest) != (
                key.source_id, key.source_digest, key.preparation_fingerprint, key.operation_fence_digest):
            raise ValueError("source date planning context is foreign")
        if self.records != tuple(sorted(self.records, key=lambda item: (item.proposal_digest, item.fact_digest))):
            raise ValueError("source date records must be canonical")
        records = {(item.proposal_digest, item.fact_digest): item for item in self.records}
        if len(records) != len(self.records):
            raise ValueError("source date records repeat a fact")
        if (len({item.operation_id for item in self.selected_operation_inputs}) != len(self.selected_operation_inputs)
                or self.selected_operation_inputs != tuple(sorted(self.selected_operation_inputs,
                    key=lambda item: (item.dependency_group.group_id, item.operation_id)))):
            raise ValueError("source date operations must be distinct and canonical")
        used = set()
        for item in self.selected_operation_inputs:
            fact, proposal = item.operation_member, item.normalized_proposal
            if (not isinstance(fact, BootstrapProposalFactV3) or fact.object.kind != "literal"
                    or proposal not in self.core.proposal_payload.normalized_proposals
                    or fact not in proposal.operation_members or item.planning_construction_authority is None
                    or item.lane_results != tuple(lane for lane in self.core.lane_results if lane.segment_id == proposal.segment_id)):
                raise ValueError("source date operation is foreign to the retained core")
            record = records.get((proposal.proposal_digest, fact.fact_digest))
            if (record is None or (record.source_id, record.source_digest, record.preparation_fingerprint, record.segment_id)
                    != (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint, proposal.segment_id)):
                raise ValueError("source date operation lacks matching evidence")
            used.add((proposal.proposal_digest, fact.fact_digest))
        if used != set(records):
            raise ValueError("source date evidence does not match selected operations")
        return self


class SourceLiteralDatePublicationV1(_ContentAddressedContract):
    schema_version: Literal[1]
    recovery_key_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    atomic_request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_fence_binding: OperationFenceBinding
    publication_generation: int = Field(ge=1)
    request: BootstrapSourceNormalizationAtomicWriteRequestV3
    overlay: SourceLiteralDateOverlayV1
    publication_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-literal-date-publication.v1"
    _digest_field = "publication_digest"

    @classmethod
    def for_request(cls, *, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                    overlay: SourceLiteralDateOverlayV1) -> Self:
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
                or self.overlay.core != request.normalization_request_core
                or any((record.source_id, record.source_digest)
                       != (self.operation_fence_binding.source_id, self.operation_fence_binding.source_digest)
                       for record in self.overlay.records)):
            raise ValueError("source date publication request or source is substituted")
        return self

    def require_request(self, request: BootstrapSourceNormalizationAtomicWriteRequestV3) -> None:
        if self != type(self).for_request(request=request, overlay=self.overlay):
            raise ValueError("source date publication differs from its exact request")


def encode_source_literal_date_publication(value: SourceLiteralDatePublicationV1) -> bytes:
    checked = SourceLiteralDatePublicationV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "source_literal_date_publication", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_source_literal_date_publication(raw: bytes) -> SourceLiteralDatePublicationV1:
    envelope = decode_typed_value(raw, max_nodes=600_000, max_depth=192)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "source_literal_date_publication" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid source date publication envelope")
    value = SourceLiteralDatePublicationV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_source_literal_date_publication(value) != raw:
        raise ValueError("noncanonical source date publication")
    return value


def verify_source_literal_date_publication(*, publication: SourceLiteralDatePublicationV1,
    request: BootstrapSourceNormalizationAtomicWriteRequestV3, retained_source: object,
    retained_source_record: CanonicalMemoryRecord, rederive: Callable[..., SourceLiteralDateOverlayV1],
) -> SourceLiteralDateOverlayV1:
    checked = SourceLiteralDatePublicationV1.model_validate(publication.model_dump(mode="python"))
    checked.require_request(request)
    key = request.bootstrap_recovery_key
    if (getattr(retained_source, "source_id", None), getattr(retained_source, "source_digest", None),
        getattr(retained_source, "preparation_fingerprint", None)) != (key.source_id, key.source_digest, key.preparation_fingerprint):
        raise ValueError("source date publication does not bind retained source")
    rebuilt = rederive(source=retained_source, request=request, proposed_overlay=checked.overlay,
                       retained_source=retained_source_record)
    if not isinstance(rebuilt, SourceLiteralDateOverlayV1) or rebuilt != checked.overlay:
        raise ValueError("source date publication differs from independently reconstructed evidence")
    return rebuilt


def source_literal_date_publication_record(publication: SourceLiteralDatePublicationV1, *, timestamp: datetime) -> CanonicalMemoryRecord:
    checked = SourceLiteralDatePublicationV1.model_validate(publication.model_dump(mode="python"))
    return CanonicalMemoryRecord(memory_id="semantic_ingestion:literal-date-publication:" + checked.recovery_key_digest,
        domain=MemoryDomain.EXECUTION, text="", content={"canonical_hex": encode_source_literal_date_publication(checked).hex(),
            "publication_digest": checked.publication_digest}, status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_literal_date_publication", timestamp=timestamp, visibility=MemoryRecordVisibility.INTERNAL_CONTROL)


def decode_source_literal_date_publication_record(record: CanonicalMemoryRecord) -> SourceLiteralDatePublicationV1:
    if (record.source_kind != "semantic_ingestion_literal_date_publication" or record.domain != MemoryDomain.EXECUTION
            or record.status != CommitStatus.COMMITTED or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL
            or record.text or set(record.content) != {"canonical_hex", "publication_digest"}
            or not isinstance(record.content["canonical_hex"], str)):
        raise ValueError("invalid source date publication record")
    value = decode_source_literal_date_publication(bytes.fromhex(record.content["canonical_hex"]))
    if (record.memory_id != "semantic_ingestion:literal-date-publication:" + value.recovery_key_digest
            or record.content["publication_digest"] != value.publication_digest):
        raise ValueError("source date publication record identity differs")
    return value

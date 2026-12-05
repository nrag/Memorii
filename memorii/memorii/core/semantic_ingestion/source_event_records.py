"""Versioned evidence for source-observed semantic event relationships.

Records are candidates until a selected host independently reruns both source
analyzers and requalifies the exact fact. They never authorize execution state.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    PreparedSource,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_event_capability import SourceEventCapabilitySelection
from memorii.core.semantic_ingestion.source_event_observation import (
    SourceEventObservation,
    SourceEventSelection,
    qualifies_source_event,
    qualifies_source_event_relation,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet


class SourceEventFactRecordV1(_ContentAddressedContract):
    """Bind one exact normalized semantic fact to its source-event evidence."""

    schema_version: Literal[1]
    capability_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection: SourceEventSelection
    bundle: RawAnalysisBundleV1
    observation: SourceEventObservation
    proposal_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    fact_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-fact-evidence.v1"
    _digest_field = "evidence_digest"

    @classmethod
    def create(cls, **values: object) -> SourceEventFactRecordV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        if (self.selection.capability_digest != self.capability_digest
                or self.bundle.selection_digest != self.capability_digest
                or self.observation.selection_digest != self.selection.selection_digest
                or self.observation.raw_bundle_digest != self.bundle.bundle_digest
                or (self.observation.source_id, self.observation.source_digest,
                    self.observation.preparation_fingerprint, self.observation.segment_id)
                != (self.selection.source_id, self.selection.source_digest,
                    self.selection.preparation_fingerprint, self.selection.segment_id)
                or (self.bundle.source_id, self.bundle.source_digest, self.bundle.preparation_fingerprint,
                    self.bundle.segment_id) != (self.selection.source_id, self.selection.source_digest,
                                                self.selection.preparation_fingerprint, self.selection.segment_id)):
            raise ValueError("source-event record differs from its selected evidence")
        return self


def verify_source_event_fact_record(
    *, record: SourceEventFactRecordV1, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    capability: SourceEventCapabilitySelection, lanes: SourceLiteralV3LaneSet,
    rederived_bundle: RawAnalysisBundleV1, is_current: Callable[[], bool],
) -> bool:
    """Require current selection and freshly rederived source-only evidence."""
    if not is_current():
        return False
    try:
        record = SourceEventFactRecordV1.model_validate(record.model_dump(mode="python"))
        capability.verify_inputs(lanes=lanes)
        rederived_bundle = RawAnalysisBundleV1.model_validate(rederived_bundle.model_dump(mode="python"))
        if (record.capability_digest != capability.selection_digest or record.bundle != rederived_bundle
                or record.proposal_digest != proposal.proposal_digest or record.fact_digest != fact.fact_digest):
            return False
        proofs = tuple(proof for proof in getattr(source, "detected_proofs", ())
                       if proof.route.segment_id == record.selection.segment_id)
        if len(proofs) != 1:
            return False
        route = proofs[0].route
        lanes.for_route(route)
        packs = tuple(pack for pack in capability.language_packs if pack.language == route.selected_language)
        if (len(packs) != 1 or record.selection.stanza != packs[0].stanza or record.selection.spacy != packs[0].spacy
                or record.selection.language_route_digest != route.route_digest):
            return False
        return (qualifies_source_event(candidate=record.observation, source=source, bundle=rederived_bundle,
                                       selection=record.selection)
                and qualifies_source_event_relation(fact=fact, proposal=proposal, source=source,
                                                     bundle=rederived_bundle, selection=record.selection)
                and is_current())
    except (AttributeError, OSError, TypeError, ValueError):
        return False


def encode_source_event_fact_record(record: SourceEventFactRecordV1) -> bytes:
    checked = SourceEventFactRecordV1.model_validate(record.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.source-event-fact-codec.v1",
                               "payload": canonical_contract_value(checked)})


def decode_source_event_fact_record(payload: bytes) -> SourceEventFactRecordV1:
    value = decode_typed_value(payload)
    if (not isinstance(value, dict) or set(value) != {"schema", "payload"}
            or value["schema"] != "memorii.semantic-ingestion.source-event-fact-codec.v1"):
        raise ValueError("invalid source-event fact envelope")
    record = SourceEventFactRecordV1.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_source_event_fact_record(record) != payload:
        raise ValueError("noncanonical source-event fact envelope")
    return record

"""Retain event evidence separately from the historical V3 normalization core.

This envelope establishes structural bindings only. A selected writer must
independently rerun the analyzers and qualify each fact before admitting it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizationRequestCoreV3,
    BootstrapProposalFactV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    PreparedSource,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_event_capability import SourceEventCapabilitySelection
from memorii.core.semantic_ingestion.source_event_observation import SourceEventSelection
from memorii.core.semantic_ingestion.source_event_records import (
    SourceEventFactRecordV1,
    verify_source_event_fact_record,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet


class SourceEventNormalizationOverlayV1(_ContentAddressedContract):
    """Bind selected event facts to the unchanged normalization preimage."""

    schema_version: Literal[1]
    capability_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    core: BootstrapNormalizationRequestCoreV3
    records: tuple[SourceEventFactRecordV1, ...]
    overlay_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-normalization-overlay.v1"
    _digest_field = "overlay_digest"

    @classmethod
    def create(cls, **values: object) -> SourceEventNormalizationOverlayV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _bindings(self) -> Self:
        if len({record.evidence_digest for record in self.records}) != len(self.records):
            raise ValueError("duplicate source-event evidence")
        if len({record.fact_digest for record in self.records}) != len(self.records):
            raise ValueError("multiple source-event records for one fact")
        proposals = self.core.proposal_payload.normalized_proposals
        provenances = self.core.proposal_payload.bootstrap_analysis_provenances
        for record in self.records:
            if record.capability_digest != self.capability_digest:
                raise ValueError("event evidence belongs to another capability")
            matches = tuple(proposal for proposal in proposals if proposal.proposal_digest == record.proposal_digest)
            if len(matches) != 1:
                raise ValueError("event evidence belongs to another proposal")
            proposal, = matches
            facts = tuple(fact for fact in proposal.operation_members
                          if getattr(fact, "fact_digest", None) == record.fact_digest)
            provenance = tuple(item for item in provenances if item.segment_id == proposal.segment_id)
            if len(facts) != 1 or len(provenance) != 1:
                raise ValueError("event evidence does not bind one retained source fact")
            provenance, = provenance
            bundle = record.bundle
            if ((bundle.source_id, bundle.source_digest, bundle.preparation_fingerprint, bundle.segment_id)
                    != (provenance.source_id, provenance.source_digest, provenance.preparation_fingerprint,
                        provenance.segment_id)
                    or bundle.stanza.analysis.segment_language_route_digest != provenance.bootstrap_route_digest
                    or bundle.spacy.analysis.segment_language_route_digest != provenance.bootstrap_route_digest
                    or bundle.stanza.analysis.analyzer_manifest_digest != provenance.stanza_analyzer_manifest_digest
                    or bundle.spacy.analysis.analyzer_manifest_digest != provenance.spacy_analyzer_manifest_digest):
                raise ValueError("event evidence belongs to another source or parser provenance")
            lanes = {lane.lane: lane for lane in self.core.lane_results if lane.segment_id == bundle.segment_id}
            if set(lanes) != {"stanza", "spacy", "predicate_event_detection", "temporal_resolution"}:
                raise ValueError("event evidence is missing retained parser lanes")
            for name, raw in (("stanza", bundle.stanza), ("spacy", bundle.spacy)):
                lane = lanes[name].lane_payload
                if (not isinstance(lane, BootstrapStanzaLanePayloadV3 | BootstrapSpacyLanePayloadV3)
                        or name == "stanza" and not isinstance(lane, BootstrapStanzaLanePayloadV3)
                        or name == "spacy" and not isinstance(lane, BootstrapSpacyLanePayloadV3)):
                    raise ValueError("event analysis parser lane has a foreign payload")
                literal = lane.analysis
                excluded = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
                if (raw.analysis.analyzer_fingerprint != lane.analyzer_fingerprint
                        or raw.analysis.model_dump(mode="python", exclude=excluded)
                        != literal.model_dump(mode="python", exclude=excluded)):
                    raise ValueError("event analysis does not match the retained parser preimage")
        return self


def verify_source_event_overlay(
    *, overlay: SourceEventNormalizationOverlayV1,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    capability: SourceEventCapabilitySelection, lanes: SourceLiteralV3LaneSet,
    rederive_bundle: Callable[[SourceEventSelection], RawAnalysisBundleV1 | None], is_current: Callable[[], bool],
) -> bool:
    """Requalify every retained fact using the selected host's fresh analyses.

    The host must provide the source-only analyzer rederiver and current-profile
    check; caller-supplied retained analysis alone is never authorization.
    """
    if not is_current():
        return False
    try:
        overlay = SourceEventNormalizationOverlayV1.model_validate(overlay.model_dump(mode="python"))
        capability.verify_inputs(lanes=lanes)
        key = overlay.core.recovery_key
        if (overlay.capability_digest != capability.selection_digest
                or (source.source_id, source.source_digest, source.preparation_fingerprint)
                != (key.source_id, key.source_digest, key.preparation_fingerprint)):
            return False
        for record in overlay.records:
            proposal, = (item for item in overlay.core.proposal_payload.normalized_proposals
                         if item.proposal_digest == record.proposal_digest)
            fact, = (item for item in proposal.operation_members
                     if getattr(item, "fact_digest", None) == record.fact_digest)
            if not isinstance(fact, BootstrapProposalFactV3):
                return False
            bundle = rederive_bundle(record.selection)
            if bundle is None or not verify_source_event_fact_record(
                record=record, fact=fact, proposal=proposal, source=source, capability=capability,
                lanes=lanes, rederived_bundle=bundle, is_current=is_current,
            ):
                return False
        return is_current()
    except (AttributeError, OSError, TypeError, ValueError):
        return False


def encode_source_event_overlay(overlay: SourceEventNormalizationOverlayV1) -> bytes:
    checked = SourceEventNormalizationOverlayV1.model_validate(overlay.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.source-event-overlay-codec.v1",
                               "payload": canonical_contract_value(checked)})


def decode_source_event_overlay(payload: bytes) -> SourceEventNormalizationOverlayV1:
    value = decode_typed_value(payload)
    if (not isinstance(value, dict) or set(value) != {"schema", "payload"}
            or value["schema"] != "memorii.semantic-ingestion.source-event-overlay-codec.v1"):
        raise ValueError("invalid source-event overlay envelope")
    overlay = SourceEventNormalizationOverlayV1.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_source_event_overlay(overlay) != payload:
        raise ValueError("noncanonical source-event normalization overlay")
    return overlay

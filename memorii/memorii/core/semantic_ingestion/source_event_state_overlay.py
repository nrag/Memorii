"""A separately versioned retention envelope for semantic event states.

The retained core and digest bindings are not an atomic publication grant.
The installed owner must authenticate the core/fence and rerun both analyzers.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizationRequestCoreV3,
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
from memorii.core.semantic_ingestion.source_event_state_records import (
    SourceObservedEventStateV1,
    verify_source_observed_event_state,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet


class SourceEventStateOverlayV1(_ContentAddressedContract):
    """Bind source-observed state records to one retained normalization core."""

    schema_version: Literal[1]
    capability_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    core: BootstrapNormalizationRequestCoreV3
    states: tuple[SourceObservedEventStateV1, ...] = Field(min_length=1)
    overlay_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-state-overlay.v1"
    _digest_field = "overlay_digest"

    @classmethod
    def create(cls, **values: object) -> SourceEventStateOverlayV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _bindings(self) -> Self:
        if len({item.event_coordinate for item in self.states}) != len(self.states):
            raise ValueError("source event state overlay repeats an event coordinate")
        key = self.core.recovery_key
        provenances = self.core.proposal_payload.bootstrap_analysis_provenances
        for record in self.states:
            selected = record.selection
            if (selected.capability_digest != self.capability_digest
                    or record.operation_fence_digest != key.operation_fence_digest
                    or (selected.source_id, selected.source_digest, selected.preparation_fingerprint)
                    != (key.source_id, key.source_digest, key.preparation_fingerprint)):
                raise ValueError("event state differs from the retained source, fence or capability")
            provenance = tuple(item for item in provenances if item.segment_id == selected.segment_id)
            if len(provenance) != 1:
                raise ValueError("event state lacks retained source provenance")
            provenance, = provenance
            bundle = record.bundle
            if (selected.language_route_digest != provenance.bootstrap_route_digest
                    or bundle.stanza.analysis.analyzer_manifest_digest != provenance.stanza_analyzer_manifest_digest
                    or bundle.spacy.analysis.analyzer_manifest_digest != provenance.spacy_analyzer_manifest_digest
                    or bundle.stanza.analysis.segment_language_route_digest != provenance.bootstrap_route_digest
                    or bundle.spacy.analysis.segment_language_route_digest != provenance.bootstrap_route_digest):
                raise ValueError("event state differs from the retained parser provenance")
            lanes = {lane.lane: lane for lane in self.core.lane_results if lane.segment_id == selected.segment_id}
            if set(lanes) != {"stanza", "spacy", "predicate_event_detection", "temporal_resolution"}:
                raise ValueError("event state lacks retained parser lanes")
            for name, raw in (("stanza", bundle.stanza), ("spacy", bundle.spacy)):
                lane = lanes[name].lane_payload
                if (not isinstance(lane, BootstrapStanzaLanePayloadV3 | BootstrapSpacyLanePayloadV3)
                        or name == "stanza" and not isinstance(lane, BootstrapStanzaLanePayloadV3)
                        or name == "spacy" and not isinstance(lane, BootstrapSpacyLanePayloadV3)):
                    raise ValueError("event state parser lane has a foreign payload")
                literal = lane.analysis
                excluded = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
                if (raw.analysis.analyzer_fingerprint != lane.analyzer_fingerprint
                        or raw.analysis.model_dump(mode="python", exclude=excluded)
                        != literal.model_dump(mode="python", exclude=excluded)):
                    raise ValueError("event state does not match the retained parser preimage")
        return self


def verify_source_event_state_overlay(
    *, overlay: SourceEventStateOverlayV1, expected_core: BootstrapNormalizationRequestCoreV3,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    capability: SourceEventCapabilitySelection, lanes: SourceLiteralV3LaneSet,
    rederive_bundle: Callable[[SourceEventSelection], RawAnalysisBundleV1 | None], is_current: Callable[[], bool],
) -> bool:
    """Requalify each state against the host-authenticated core and live analyzers."""
    if not is_current():
        return False
    try:
        overlay = SourceEventStateOverlayV1.model_validate(overlay.model_dump(mode="python"))
        expected_core = BootstrapNormalizationRequestCoreV3.model_validate(expected_core.model_dump(mode="python"))
        if overlay.core != expected_core or overlay.capability_digest != capability.selection_digest:
            return False
        for record in overlay.states:
            bundle = rederive_bundle(record.selection)
            if bundle is None or not verify_source_observed_event_state(
                record=record, source=source, expected_operation_fence_digest=expected_core.recovery_key.operation_fence_digest,
                capability=capability, lanes=lanes, rederived_bundle=bundle, is_current=is_current,
            ):
                return False
        return is_current()
    except (AttributeError, OSError, TypeError, ValueError):
        return False


def encode_source_event_state_overlay(overlay: SourceEventStateOverlayV1) -> bytes:
    checked = SourceEventStateOverlayV1.model_validate(overlay.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.source-event-state-overlay-codec.v1",
                               "payload": canonical_contract_value(checked)})


def decode_source_event_state_overlay(payload: bytes) -> SourceEventStateOverlayV1:
    value = decode_typed_value(payload)
    if (not isinstance(value, dict) or set(value) != {"schema", "payload"}
            or value["schema"] != "memorii.semantic-ingestion.source-event-state-overlay-codec.v1"):
        raise ValueError("invalid source event state overlay envelope")
    overlay = SourceEventStateOverlayV1.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_source_event_state_overlay(overlay) != payload:
        raise ValueError("noncanonical source event state overlay")
    return overlay

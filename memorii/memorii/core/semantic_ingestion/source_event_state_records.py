"""Source-observed event-state assertions, separate from execution actions.

These are versioned storage values and evidence, not current state or write
authority. A trusted writer must verify the selected source analyzers and the
operation fence again before retaining or releasing them.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.semantic_ingestion.contracts import (
    PreparedSource,
    _ContentAddressedContract,
    canonical_contract_value,
    contract_digest,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_event_capability import SourceEventCapabilitySelection
from memorii.core.semantic_ingestion.source_event_observation import (
    SourceEventObservation,
    SourceEventSelection,
    SourceEventState,
    observe_source_event,
    qualifies_source_event,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet


def _event_coordinate(observation: SourceEventObservation) -> str:
    """Identify this event mention within this source, not a cross-source entity."""
    return contract_digest(b"memorii.semantic-ingestion.source-event-coordinate.v1", {
        "source_id": observation.source_id, "source_digest": observation.source_digest,
        "preparation_fingerprint": observation.preparation_fingerprint, "segment_id": observation.segment_id,
        "event": canonical_contract_value(observation.event),
    })


class SourceObservedEventStateV1(_ContentAddressedContract):
    """One source-attributed state assertion with its complete source evidence.

    State is a pack-defined semantic label and exact source marker. It is not a
    current execution status and does not imply cross-source event identity.
    """

    schema_version: Literal[1]
    operation_fence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    event_coordinate: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection: SourceEventSelection
    bundle: RawAnalysisBundleV1
    observation: SourceEventObservation
    state: SourceEventState
    record_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-observed-event-state.v1"
    _digest_field = "record_digest"

    @classmethod
    def create(cls, **values: object) -> SourceObservedEventStateV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        selected = self.selection
        observed = self.observation
        if (self.event_coordinate != _event_coordinate(observed) or observed.state != self.state
                or observed.selection_digest != selected.selection_digest
                or observed.raw_bundle_digest != self.bundle.bundle_digest
                or self.bundle.selection_digest != selected.capability_digest
                or (self.bundle.source_id, self.bundle.source_digest, self.bundle.preparation_fingerprint,
                    self.bundle.segment_id) != (selected.source_id, selected.source_digest,
                                               selected.preparation_fingerprint, selected.segment_id)
                or (observed.source_id, observed.source_digest, observed.preparation_fingerprint,
                    observed.segment_id) != (selected.source_id, selected.source_digest,
                                            selected.preparation_fingerprint, selected.segment_id)):
            raise ValueError("source event state differs from its source evidence")
        return self


def build_source_observed_event_state(
    *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, selection: SourceEventSelection, operation_fence_digest: str,
) -> SourceObservedEventStateV1 | None:
    """Construct a candidate only when both analyzers agree on an explicit marker."""
    observation = observe_source_event(source=source, bundle=bundle, selection=selection)
    if observation is None or observation.state is None:
        return None
    return SourceObservedEventStateV1.create(
        operation_fence_digest=operation_fence_digest, event_coordinate=_event_coordinate(observation),
        selection=selection, bundle=bundle, observation=observation, state=observation.state,
    )


def verify_source_observed_event_state(
    *, record: SourceObservedEventStateV1,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    expected_operation_fence_digest: str, capability: SourceEventCapabilitySelection,
    lanes: SourceLiteralV3LaneSet, rederived_bundle: RawAnalysisBundleV1, is_current: Callable[[], bool],
) -> bool:
    """Recheck the fence, enrolled route and freshly rederived analyzer evidence.

    The installed host must resolve the expected fence and rederive the bundle
    independently; accepting them from an untrusted caller is not authorization.
    """
    if not is_current():
        return False
    try:
        record = SourceObservedEventStateV1.model_validate(record.model_dump(mode="python"))
        rederived_bundle = RawAnalysisBundleV1.model_validate(rederived_bundle.model_dump(mode="python"))
        capability.verify_inputs(lanes=lanes)
        if (record.operation_fence_digest != expected_operation_fence_digest
                or record.selection.capability_digest != capability.selection_digest
                or record.bundle != rederived_bundle):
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
                                       selection=record.selection) and is_current())
    except (AttributeError, OSError, TypeError, ValueError):
        return False


def encode_source_observed_event_state(record: SourceObservedEventStateV1) -> bytes:
    checked = SourceObservedEventStateV1.model_validate(record.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.source-event-state-codec.v1",
                               "payload": canonical_contract_value(checked)})


def decode_source_observed_event_state(payload: bytes) -> SourceObservedEventStateV1:
    value = decode_typed_value(payload)
    if (not isinstance(value, dict) or set(value) != {"schema", "payload"}
            or value["schema"] != "memorii.semantic-ingestion.source-event-state-codec.v1"):
        raise ValueError("invalid source event state envelope")
    record = SourceObservedEventStateV1.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_source_observed_event_state(record) != payload:
        raise ValueError("noncanonical source event state record")
    return record

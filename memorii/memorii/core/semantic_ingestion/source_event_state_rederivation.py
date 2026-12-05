"""Trusted host reconstruction of source-observed event-state evidence."""

from __future__ import annotations

from collections.abc import Callable

from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    BootstrapSourceNormalizationAtomicWriteRequestV3,
    PreparedSource,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.source_event_capability import (
    EnrolledSourceEventCapability,
    SelectedSourceEventProposal,
)
from memorii.core.semantic_ingestion.source_event_state_overlay import SourceEventStateOverlayV1
from memorii.core.semantic_ingestion.source_event_state_records import build_source_observed_event_state
from memorii.core.semantic_ingestion.source_preparation import roundtrip_prepared_source

EventPreparedSource = PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4


def selected_proposal_supports_event_state(
    *, proposals: tuple[BootstrapNormalizedProposalV3, ...], candidate: SelectedSourceEventProposal,
) -> bool:
    """Require a selected primary/fallback fact for this exact asserted event."""
    observation = candidate.candidate.observation
    for proposal in proposals:
        if proposal.segment_id != observation.segment_id or proposal.status != "complete":
            continue
        for fact in proposal.operation_members:
            if (not isinstance(fact, BootstrapProposalFactV3) or fact.polarity != "positive"
                    or fact.commitment != "asserted" or fact.attributed_to_mention_digest is not None
                    or fact.temporal_qualifiers):
                continue
            anchor = fact.predicate_anchor.span.projection_span
            assertion = fact.assertion.span.projection_span
            if ((anchor.start, anchor.end, fact.predicate_anchor.quote)
                    == (observation.event.start, observation.event.end, observation.event.quote)
                    and assertion.start <= observation.assertion.start < observation.assertion.end <= assertion.end):
                return True
    return False


def build_selected_event_state_overlay(
    *, request: BootstrapSourceNormalizationAtomicWriteRequestV3, source: EventPreparedSource,
    capability: EnrolledSourceEventCapability, candidates: tuple[SelectedSourceEventProposal, ...],
) -> SourceEventStateOverlayV1 | None:
    """Bind candidates from selected source analyzers to one V3 generation."""
    if not isinstance(capability, EnrolledSourceEventCapability):
        raise ValueError("event state publication lacks an enrolled capability")
    states = []
    for candidate in candidates:
        if candidate.selection.capability_digest != capability.selection.selection_digest:
            raise ValueError("event state candidate belongs to another capability")
        state = build_source_observed_event_state(source=source, bundle=candidate.bundle, selection=candidate.selection,
                                                   operation_fence_digest=request.bootstrap_recovery_key.operation_fence_digest)
        if state is None or state.observation != candidate.candidate.observation:
            raise ValueError("event state candidate is not supported by its source")
        if selected_proposal_supports_event_state(
                proposals=request.normalization_request_core.proposal_payload.normalized_proposals, candidate=candidate):
            states.append(state)
    if not states:
        return None
    return SourceEventStateOverlayV1.create(capability_digest=capability.selection.selection_digest,
                                            core=request.normalization_request_core, states=tuple(states))


def rederive_selected_event_state_overlay(
    *, request: BootstrapSourceNormalizationAtomicWriteRequestV3, materialization: CurrentBootstrapV3Materialization,
    capability: EnrolledSourceEventCapability, segment_ids: tuple[str, ...], is_current: Callable[[], bool],
) -> SourceEventStateOverlayV1:
    """Recapture both selected analyzers for the retained event-state segments.

    The caller must authenticate the retained source and normalization request
    before invoking this helper. The result describes the selected segments; it
    does not certify that all possible events in the source have been found.
    """
    if (not isinstance(capability, EnrolledSourceEventCapability) or not is_current()
            or not segment_ids or len(set(segment_ids)) != len(segment_ids)):
        raise ValueError("event state rederivation lacks a current selection")
    checked = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(request.model_dump(mode="python"))
    source = materialization.source
    key = checked.bootstrap_recovery_key
    if (checked != request or (source.source_id, source.source_digest, source.preparation_fingerprint)
            != (key.source_id, key.source_digest, key.preparation_fingerprint)):
        raise ValueError("event state source differs from the retained normalization request")
    requests = materialization.runtime_authority.proposal_requests
    by_segment = {item.segment.segment_id: item for item in requests}
    if len(by_segment) != len(requests) or any(segment_id not in by_segment for segment_id in segment_ids):
        raise ValueError("event state rederivation segment is unavailable")
    candidates = []
    for segment_id in segment_ids:
        selected = capability.propose(request=by_segment[segment_id], material=materialization)
        if selected is None:
            raise ValueError("event state source analyzers are unavailable")
        candidates.append(selected)
    if not is_current():
        raise ValueError("event state selection changed during rederivation")
    overlay = build_selected_event_state_overlay(request=checked, source=source, capability=capability,
                                                  candidates=tuple(candidates))
    if overlay is None or len(overlay.states) != len(segment_ids):
        raise ValueError("event state is not supported by selected proposal evidence")
    return overlay


class InstalledEventStateRederiver:
    """Host-owned callback; untrusted sidecars cannot authorize themselves."""

    def __init__(
        self, *, capability: EnrolledSourceEventCapability,
        authenticate: Callable[[object, BootstrapSourceNormalizationAtomicWriteRequestV3, object], bool],
        materialize: Callable[[EventPreparedSource], CurrentBootstrapV3Materialization], is_current: Callable[[], bool],
    ) -> None:
        self._capability = capability
        self._authenticate = authenticate
        self._materialize = materialize
        self._is_current = is_current

    def is_current(self) -> bool:
        return self._is_current()

    def __call__(
        self, *, source: EventPreparedSource, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
        proposed_overlay: SourceEventStateOverlayV1, retained_source,
    ) -> SourceEventStateOverlayV1:
        if not self._is_current():
            raise ValueError("event state capability is no longer current")
        checked_source = roundtrip_prepared_source(source)
        checked_request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(request.model_dump(mode="python"))
        checked_overlay = SourceEventStateOverlayV1.model_validate(proposed_overlay.model_dump(mode="python"))
        if (checked_source != source or checked_request != request or checked_overlay != proposed_overlay
                or checked_overlay.core != checked_request.normalization_request_core
                or not self._authenticate(source, checked_request, retained_source)):
            raise ValueError("event state retained source or request is not authenticated")
        material = self._materialize(source)
        if material.source != source:
            raise ValueError("event state materialization differs from retained source")
        return rederive_selected_event_state_overlay(
            request=checked_request, materialization=material, capability=self._capability,
            segment_ids=tuple(item.selection.segment_id for item in checked_overlay.states), is_current=self._is_current,
        )

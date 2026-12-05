"""Host-owned rederivation of journal-bound source event states."""

from __future__ import annotations

from collections.abc import Callable

from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationAtomicWriteRequestV3
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchBatchV3,
    LunaRecoveryDispatchProgressV3,
    validate_luna_recovery_publication,
)
from memorii.core.semantic_ingestion.source_event_capability import (
    EnrolledSourceEventCapability,
    SelectedSourceEventProposal,
)
from memorii.core.semantic_ingestion.source_event_state_overlay import SourceEventStateOverlayV1
from memorii.core.semantic_ingestion.source_event_state_publication_v2 import (
    SourceEventStateOverlayV2,
    selected_event_fact,
    selected_event_mention,
)
from memorii.core.semantic_ingestion.source_event_state_records import build_source_observed_event_state
from memorii.core.semantic_ingestion.source_event_state_rederivation import EventPreparedSource
from memorii.core.semantic_ingestion.source_preparation import roundtrip_prepared_source


def build_selected_event_state_overlay_v2(*, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
    source: EventPreparedSource, capability: EnrolledSourceEventCapability, candidates: tuple[SelectedSourceEventProposal, ...],
    journal: LunaRecoveryDispatchProgressV3 | LunaRecoveryDispatchBatchV3,
    expected_profile_digest: str,
) -> SourceEventStateOverlayV2 | None:
    """Retain only exact event mentions selected by a sealed V3 outcome."""
    payload = request.normalization_request_core.proposal_payload
    if validate_luna_recovery_publication(journal.model_dump(mode="json"), payload) != journal:
        raise ValueError("event state V2 requires its selected dispatch journal")
    progress = journal.segments if isinstance(journal, LunaRecoveryDispatchBatchV3) else (journal,)
    if any(item.profile_digest != expected_profile_digest for item in progress):
        raise ValueError("event state V2 dispatch journal uses a foreign profile")
    if len(progress) != len(payload.normalized_proposals):
        raise ValueError("event state V2 lacks selected source segments")
    by_segment = {proposal.segment_id: (proposal, item) for proposal, item in
                  zip(payload.normalized_proposals, progress, strict=True)}
    if len(by_segment) != len(payload.normalized_proposals):
        raise ValueError("event state V2 has duplicate proposal segments")
    states = []
    for candidate in candidates:
        state = build_source_observed_event_state(source=source, bundle=candidate.bundle, selection=candidate.selection,
            operation_fence_digest=request.bootstrap_recovery_key.operation_fence_digest)
        if state is None or state.observation != candidate.candidate.observation:
            raise ValueError("event state V2 candidate is not independently supported")
        selected = by_segment.get(state.observation.segment_id)
        if selected is not None and (selected_event_mention(record=state, proposal=selected[0], progress=selected[1])
                                     or selected_event_fact(record=state, proposal=selected[0], progress=selected[1])):
            states.append(state)
    if not states:
        return None
    evidence = SourceEventStateOverlayV1.create(capability_digest=capability.selection.selection_digest,
        core=request.normalization_request_core, states=tuple(sorted(states, key=lambda item: item.event_coordinate)))
    return SourceEventStateOverlayV2.create(evidence=evidence, journal=journal)


class InstalledEventStateRederiverV2:
    """Authenticate the retained source and independently recapture selected analyzers."""

    def __init__(self, *, capability: EnrolledSourceEventCapability,
        authenticate: Callable[[object, BootstrapSourceNormalizationAtomicWriteRequestV3, object], bool],
        materialize: Callable[[EventPreparedSource], CurrentBootstrapV3Materialization], is_current: Callable[[], bool],
        expected_profile_digest: str,
    ) -> None:
        self._capability, self._authenticate, self._materialize, self._is_current = (
            capability, authenticate, materialize, is_current)
        self._expected_profile_digest = expected_profile_digest

    def is_current(self) -> bool:
        return self._is_current()

    def __call__(self, *, source: EventPreparedSource, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                 proposed_overlay: SourceEventStateOverlayV2, retained_source) -> SourceEventStateOverlayV2:
        if not self.is_current():
            raise ValueError("event state V2 capability is unavailable")
        checked_source = roundtrip_prepared_source(source)
        checked_request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(request.model_dump(mode="python"))
        checked_overlay = SourceEventStateOverlayV2.model_validate(proposed_overlay.model_dump(mode="python"))
        if (checked_source != source or checked_request != request or checked_overlay != proposed_overlay
                or checked_overlay.evidence.core != request.normalization_request_core
                or not self._authenticate(source, request, retained_source)):
            raise ValueError("event state V2 retained source is not authenticated")
        material = self._materialize(source)
        if material.source != source:
            raise ValueError("event state V2 source material is substituted")
        by_segment = {item.segment.segment_id: item for item in material.runtime_authority.proposal_requests}
        if len(by_segment) != len(material.runtime_authority.proposal_requests):
            raise ValueError("event state V2 source segments repeat")
        candidates = []
        for state in checked_overlay.evidence.states:
            selected_request = by_segment.get(state.observation.segment_id)
            if selected_request is None:
                raise ValueError("event state V2 segment is unavailable")
            candidate = self._capability.propose(request=selected_request, material=material)
            if candidate is None:
                raise ValueError("event state V2 analyzer evidence is unavailable")
            candidates.append(candidate)
        rebuilt = build_selected_event_state_overlay_v2(request=request, source=source, capability=self._capability,
            candidates=tuple(candidates), journal=checked_overlay.journal,
            expected_profile_digest=self._expected_profile_digest)
        if rebuilt is None or not self.is_current():
            raise ValueError("event state V2 cannot be independently rederived")
        return rebuilt

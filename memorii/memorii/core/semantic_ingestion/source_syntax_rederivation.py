"""Host-owned replay of selected source-syntax observations."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationAtomicWriteRequestV3, contract_digest
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchBatchV3,
    LunaRecoveryDispatchProgressV3,
)
from memorii.core.semantic_ingestion.source_mention_publication import _same_mention_span
from memorii.core.semantic_ingestion.source_preparation import roundtrip_prepared_source
from memorii.core.semantic_ingestion.source_syntax_capability import EnrolledSourceSyntaxCapability
from memorii.core.semantic_ingestion.source_syntax_publication import SourceObservedSyntaxV1, SourceSyntaxOverlayV1

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.source_selected_capture import SelectedSourceCapture


def build_selected_syntax_overlay(*, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
    materialization: CurrentBootstrapV3Materialization, capability: EnrolledSourceSyntaxCapability,
    journal: LunaRecoveryDispatchProgressV3 | LunaRecoveryDispatchBatchV3,
    expected_profile_digest: str | None = None,
    phase_captures: Mapping[str, SelectedSourceCapture] | None = None,
) -> SourceSyntaxOverlayV1 | None:
    if not capability.is_current():
        raise ValueError("selected source syntax capability is unavailable")
    mentions = capability.mentions
    expected_profile = expected_profile_digest or contract_digest(b"memorii.semantic-ingestion.detected-mention-recovery-profile.v1",
        (mentions.base_lanes.selection.selection_digest, mentions.selection.selection_digest))
    progress = journal.segments if isinstance(journal, LunaRecoveryDispatchBatchV3) else (journal,)
    if any(item.profile_digest != expected_profile for item in progress):
        raise ValueError("source syntax dispatch journal uses a foreign profile")
    payload = request.normalization_request_core.proposal_payload
    proposals = {item.segment_id: item for item in payload.normalized_proposals}
    if len(proposals) != len(payload.normalized_proposals):
        raise ValueError("source syntax proposal segments repeat")
    records = []
    for current in materialization.runtime_authority.proposal_requests:
        proposal = proposals.get(current.segment.segment_id)
        if proposal is None:
            raise ValueError("source syntax rederivation lacks a selected segment")
        if not proposal.mentions:
            continue
        route = current.segment.bootstrap_projection.bootstrap_route
        if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
            raise ValueError("source syntax requires a detected route")
        if not any(pack.language == route.selected_language for pack in capability.selection.language_packs):
            continue
        if phase_captures is None:
            captured = capability.capture(request=current, material=materialization)
            if captured is None:
                raise ValueError("selected source syntax analyzers are unavailable")
            selection, bundle, pack, result = captured
        else:
            from memorii.core.semantic_ingestion.source_selected_capture import validate_selected_source_capture
            from memorii.core.semantic_ingestion.source_syntax_observation import observe_source_syntax

            capture = phase_captures.get(current.segment.segment_id)
            if (capture is None or capture.syntax_pack is None
                    or not validate_selected_source_capture(capture=capture, request=current,
                        material=materialization, mentions=mentions, syntax=capability)):
                raise ValueError("selected syntax phase capture is unavailable or substituted")
            selection, bundle, pack = capture.selection, capture.bundle, capture.syntax_pack
            result = observe_source_syntax(source=materialization.source, bundle=bundle, selection=selection, pack=pack)
        for observed in result.observations:
            if any(row.mention_quote == observed.quote and _same_mention_span(row.mention_span, observed.source_span,
                                                                              quote=observed.quote)
                   for row in proposal.mentions):
                records.append(SourceObservedSyntaxV1.for_observation(
                    operation_fence_digest=request.bootstrap_recovery_key.operation_fence_digest,
                    selection=selection, bundle=bundle, pack=pack, observation=observed))
    if not capability.is_current():
        raise ValueError("source syntax selection changed during analysis")
    if not records:
        return None
    return SourceSyntaxOverlayV1.create(capability_digest=capability.selection.selection_digest,
        mention_capability_digest=mentions.selection.selection_digest, core=request.normalization_request_core,
        journal=journal, observations=tuple(sorted(records, key=lambda row: row.coordinate)))


class InstalledSourceSyntaxRederiver:
    """Authenticate and recapture source-bound syntax outside the storage lock."""

    def __init__(self, *, capability: EnrolledSourceSyntaxCapability, authenticate: Callable[..., bool],
                 materialize: Callable[..., CurrentBootstrapV3Materialization], is_current: Callable[[], bool],
                 expected_profile_digest: str | None = None):
        self._capability, self._authenticate, self._materialize, self._is_current = (
            capability, authenticate, materialize, is_current)
        self._expected_profile_digest = expected_profile_digest

    def is_current(self) -> bool:
        return self._is_current() and self._capability.is_current()

    def __call__(self, *, source, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                 proposed_overlay: SourceSyntaxOverlayV1, retained_source) -> SourceSyntaxOverlayV1:
        if not self.is_current():
            raise ValueError("source syntax authority is unavailable")
        checked_source = roundtrip_prepared_source(source)
        checked_request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(request.model_dump(mode="python"))
        checked_overlay = SourceSyntaxOverlayV1.model_validate(proposed_overlay.model_dump(mode="python"))
        if (checked_source != source or checked_request != request or checked_overlay != proposed_overlay
                or checked_overlay.core != checked_request.normalization_request_core
                or not self._authenticate(source, checked_request, retained_source)):
            raise ValueError("source syntax retained source is not authenticated")
        material = self._materialize(source)
        if material.source != source:
            raise ValueError("source syntax materialization is substituted")
        result = build_selected_syntax_overlay(request=request, materialization=material,
                                                capability=self._capability, journal=checked_overlay.journal,
                                                 expected_profile_digest=self._expected_profile_digest)
        if result is None or not self.is_current():
            raise ValueError("source syntax cannot be rederived")
        return result

"""Host-owned reconstruction of selected source mentions."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationAtomicWriteRequestV3, contract_digest
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchBatchV3,
    LunaRecoveryDispatchProgressV3,
)
from memorii.core.semantic_ingestion.source_mention_capability import EnrolledSourceMentionCapability
from memorii.core.semantic_ingestion.source_mention_publication import SourceMentionOverlayV1, _same_mention_span
from memorii.core.semantic_ingestion.source_mention_records import SourceObservedMentionV1
from memorii.core.semantic_ingestion.source_preparation import roundtrip_prepared_source

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.source_selected_capture import SelectedSourceCapture
    from memorii.core.semantic_ingestion.source_syntax_capability import EnrolledSourceSyntaxCapability


def build_selected_mention_overlay(
    *, request: BootstrapSourceNormalizationAtomicWriteRequestV3, materialization: CurrentBootstrapV3Materialization,
    capability: EnrolledSourceMentionCapability, journal: LunaRecoveryDispatchProgressV3 | LunaRecoveryDispatchBatchV3,
    expected_profile_digest: str | None = None,
    phase_captures: Mapping[str, SelectedSourceCapture] | None = None,
    syntax_capability: EnrolledSourceSyntaxCapability | None = None,
) -> SourceMentionOverlayV1 | None:
    """Recapture both source analyzers and retain only selected proposal spans."""
    if not capability.is_current():
        raise ValueError("selected mention capability is unavailable")
    expected_profile = expected_profile_digest or contract_digest(b"memorii.semantic-ingestion.detected-mention-recovery-profile.v1",
        (capability.base_lanes.selection.selection_digest, capability.selection.selection_digest))
    progresses = journal.segments if isinstance(journal, LunaRecoveryDispatchBatchV3) else (journal,)
    if any(row.profile_digest != expected_profile for row in progresses):
        raise ValueError("mention dispatch journal uses a foreign profile")
    payload = request.normalization_request_core.proposal_payload
    proposals = {item.segment_id: item for item in payload.normalized_proposals}
    material_requests = materialization.runtime_authority.proposal_requests
    if len(proposals) != len(payload.normalized_proposals):
        raise ValueError("mention proposal segments repeat")
    records = []
    for current in material_requests:
        proposal = proposals.get(current.segment.segment_id)
        if proposal is None:
            raise ValueError("mention rederivation lacks a selected segment")
        if not proposal.mentions:
            continue
        if phase_captures is None:
            captured = capability.capture(request=current, material=materialization)
            if captured is None:
                raise ValueError("selected mention analyzers are unavailable")
            selection, bundle, result = captured
        else:
            from memorii.core.semantic_ingestion.source_mention_observation import observe_source_mentions
            from memorii.core.semantic_ingestion.source_selected_capture import validate_selected_source_capture

            capture = phase_captures.get(current.segment.segment_id)
            if capture is None or not validate_selected_source_capture(capture=capture, request=current,
                    material=materialization, mentions=capability, syntax=syntax_capability):
                raise ValueError("selected mention phase capture is unavailable or substituted")
            selection, bundle = capture.selection, capture.bundle
            result = observe_source_mentions(source=materialization.source, bundle=bundle, selection=selection)
        for observed in result.observations:
            if any(row.mention_quote == observed.quote and _same_mention_span(row.mention_span, observed.source_span,
                                                                              quote=observed.quote)
                   for row in proposal.mentions):
                records.append(SourceObservedMentionV1.for_observation(
                    operation_fence_digest=request.bootstrap_recovery_key.operation_fence_digest,
                    selection=selection, bundle=bundle, observation=observed))
    if not capability.is_current():
        raise ValueError("mention selection changed during source analysis")
    if not records:
        return None
    return SourceMentionOverlayV1.create(capability_digest=capability.selection.selection_digest,
        core=request.normalization_request_core, journal=journal,
        mentions=tuple(sorted(records, key=lambda row: row.mention_coordinate)))


class InstalledSourceMentionRederiver:
    """Reauthenticate retained source and rerun selected analyzers outside the store lock."""

    def __init__(self, *, capability: EnrolledSourceMentionCapability, authenticate: Callable[..., bool],
                 materialize: Callable[..., CurrentBootstrapV3Materialization], is_current: Callable[[], bool],
                 expected_profile_digest: str | None = None):
        self._capability, self._authenticate, self._materialize, self._is_current = (
            capability, authenticate, materialize, is_current)
        self._expected_profile_digest = expected_profile_digest

    def is_current(self) -> bool:
        return self._is_current() and self._capability.is_current()

    def __call__(self, *, source, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                 proposed_overlay: SourceMentionOverlayV1, retained_source) -> SourceMentionOverlayV1:
        if not self.is_current():
            raise ValueError("source mention authority is unavailable")
        checked_source = roundtrip_prepared_source(source)
        checked_request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(request.model_dump(mode="python"))
        checked_overlay = SourceMentionOverlayV1.model_validate(proposed_overlay.model_dump(mode="python"))
        if (checked_source != source or checked_request != request or checked_overlay != proposed_overlay
                or checked_overlay.core != checked_request.normalization_request_core
                or not self._authenticate(source, checked_request, retained_source)):
            raise ValueError("source mention retained source is not authenticated")
        material = self._materialize(source)
        if material.source != source:
            raise ValueError("source mention materialization is substituted")
        result = build_selected_mention_overlay(request=request, materialization=material,
                                                 capability=self._capability, journal=checked_overlay.journal,
                                                 expected_profile_digest=self._expected_profile_digest)
        if result is None or not self.is_current():
            raise ValueError("source mention cannot be rederived")
        return result

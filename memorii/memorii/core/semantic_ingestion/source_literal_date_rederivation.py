"""Trusted selected host rederivation of ISO date publication evidence."""
from __future__ import annotations

from collections.abc import Callable

from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationAtomicWriteRequestV3
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.nominal_overlay_rederivation import reconstruct_nominal_normalization_inputs
from memorii.core.semantic_ingestion.source_literal_analyzer_replay import retained_literal_analyzer_analyses
from memorii.core.semantic_ingestion.source_literal_date_overlay import (
    SourceLiteralDateOverlayV1,
    SourceLiteralDateSelectionV1,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet


class InstalledSourceLiteralDateRederiver:
    """Reauthenticate source/policy and rerun both selected source analyzers."""

    def __init__(self, *, lanes: SourceLiteralV3LaneSet, selection: SourceLiteralDateSelectionV1,
                 authenticate: Callable[..., bool], materialize: Callable[..., CurrentBootstrapV3Materialization],
                 is_current: Callable[[], bool]):
        if not isinstance(lanes, SourceLiteralV3LaneSet) or not isinstance(selection, SourceLiteralDateSelectionV1):
            raise ValueError("source date rederivation requires the selected analyzer profile")
        selection.verify_base(lanes.selection.selection_digest)
        self._lanes, self._selection, self._authenticate, self._materialize, self._is_current = (
            lanes, selection, authenticate, materialize, is_current)

    def is_current(self) -> bool:
        if not self._is_current():
            return False
        try:
            self._selection.verify_base(self._lanes.selection.selection_digest)
        except (OSError, ValueError):
            return False
        return self._is_current()

    def __call__(self, *, source, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                 proposed_overlay: SourceLiteralDateOverlayV1, retained_source) -> SourceLiteralDateOverlayV1:
        from memorii.core.semantic_ingestion.source_normalization_stage import build_selected_literal_date_overlay

        if not self.is_current() or proposed_overlay.selection != self._selection:
            raise ValueError("source date capability is unavailable")
        inputs = reconstruct_nominal_normalization_inputs(source=source, request=request,
            planning_context=proposed_overlay.planning_context, retained_source=retained_source,
            authenticate=self._authenticate)
        material = self._materialize(source)
        if material.source != source:
            raise ValueError("source date materialization is foreign")
        expected = retained_literal_analyzer_analyses(request.normalization_request_core.lane_results)
        actual = {}
        for segment in material.runtime_authority.proposal_requests:
            for name in ("stanza", "spacy"):
                key = (segment.segment.segment_id, name)
                if key in actual:
                    raise ValueError("source date repeats an analyzer lane")
                actual[key] = getattr(self._lanes, name)(material.linguistic_request(segment, name))
        if actual != expected or not self.is_current():
            raise ValueError("source date selected analyzers differ from retained lanes")
        rebuilt_request, overlay = build_selected_literal_date_overlay(inputs, selected_lanes=self._lanes,
                                                                       selection=self._selection)
        if rebuilt_request != request or overlay is None or not self.is_current():
            raise ValueError("source date overlay cannot be rederived")
        return overlay

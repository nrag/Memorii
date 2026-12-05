"""Reconstruct selected nominal-date evidence from authenticated retained sources."""
from __future__ import annotations

from collections.abc import Callable

from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationAtomicWriteRequestV3
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.nominal_overlay_rederivation import reconstruct_nominal_normalization_inputs
from memorii.core.semantic_ingestion.source_literal_analyzer_replay import retained_literal_analyzer_analyses
from memorii.core.semantic_ingestion.source_nominal_date_capability import EnrolledSourceNominalDateCapability
from memorii.core.semantic_ingestion.source_nominal_date_publication import SourceNominalDateOverlayV1


class InstalledSourceNominalDateRederiverV1:
    """Reauthenticate the original source and rerun both selected analyzers."""

    def __init__(self, *, capability: EnrolledSourceNominalDateCapability,
                 authenticate: Callable[..., bool], materialize: Callable[..., CurrentBootstrapV3Materialization]):
        if not isinstance(capability, EnrolledSourceNominalDateCapability) or not capability.is_current():
            raise ValueError("source nominal date rederivation requires a current selected capability")
        self._capability, self._authenticate, self._materialize = capability, authenticate, materialize

    def is_current(self) -> bool:
        return self._capability.is_current()

    def __call__(self, *, source, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                 proposed_overlay: SourceNominalDateOverlayV1, retained_source) -> SourceNominalDateOverlayV1:
        from memorii.core.semantic_ingestion.source_normalization_stage import (
            build_selected_source_nominal_date_overlay,
        )

        if not self.is_current() or proposed_overlay.selection != self._capability.selection:
            raise ValueError("source nominal date capability is unavailable")
        inputs = reconstruct_nominal_normalization_inputs(source=source, request=request,
            planning_context=proposed_overlay.planning_context, retained_source=retained_source,
            authenticate=self._authenticate)
        material = self._materialize(source)
        if material.source != source:
            raise ValueError("source nominal date materialization is foreign")
        expected = retained_literal_analyzer_analyses(request.normalization_request_core.lane_results)
        actual = {}
        contexts = {}
        needed = {record.observation.segment_id for record in proposed_overlay.records}
        for segment in material.runtime_authority.proposal_requests:
            segment_id = segment.segment.segment_id
            for name in ("stanza", "spacy"):
                key = (segment_id, name)
                if key in actual:
                    raise ValueError("source nominal date repeats an analyzer lane")
                actual[key] = getattr(self._capability.lanes, name)(material.linguistic_request(segment, name))
            if segment_id in needed:
                context = self._capability.capture(request=segment, material=material)
                if context is None or segment_id in contexts:
                    raise ValueError("source nominal date raw analyzers are unavailable")
                contexts[segment_id] = context
        if actual != expected or set(contexts) != needed or not self.is_current():
            raise ValueError("source nominal date selected analyzers differ from retained lanes")
        rebuilt_request, overlay = build_selected_source_nominal_date_overlay(inputs, capability=self._capability,
                                                                            contexts=contexts)
        if rebuilt_request != request or overlay is None or not self.is_current():
            raise ValueError("source nominal date overlay cannot be rederived")
        return overlay

"""Replay event-role graph evidence from authenticated retained sources."""
from __future__ import annotations

from collections.abc import Callable

from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationAtomicWriteRequestV3
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.nominal_overlay_rederivation import reconstruct_nominal_normalization_inputs
from memorii.core.semantic_ingestion.source_event_capability import EnrolledSourceEventCapability
from memorii.core.semantic_ingestion.source_event_fact_context import SourceEventFactContextV1
from memorii.core.semantic_ingestion.source_event_fact_publication import SourceEventFactOverlayV1
from memorii.core.semantic_ingestion.source_literal_analyzer_replay import retained_literal_analyzer_analyses


class InstalledSourceEventFactRederiverV1:
    def __init__(self, *, capability: EnrolledSourceEventCapability,
                 authenticate: Callable[..., bool], materialize: Callable[..., CurrentBootstrapV3Materialization]):
        if not isinstance(capability, EnrolledSourceEventCapability) or not capability.is_current():
            raise ValueError("source event graph replay requires a current selected capability")
        self._capability, self._authenticate, self._materialize = capability, authenticate, materialize

    def is_current(self) -> bool:
        return self._capability.is_current()

    def __call__(self, *, source, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                 proposed_overlay: SourceEventFactOverlayV1, retained_source) -> SourceEventFactOverlayV1:
        from memorii.core.semantic_ingestion.source_normalization_stage import build_selected_source_event_fact_overlay

        if not self.is_current() or proposed_overlay.selection != self._capability.selection:
            raise ValueError("source event graph capability is unavailable")
        inputs = reconstruct_nominal_normalization_inputs(source=source, request=request,
            planning_context=proposed_overlay.planning_context, retained_source=retained_source,
            authenticate=self._authenticate)
        material = self._materialize(source)
        if material.source != source:
            raise ValueError("source event graph materialization is foreign")
        expected = retained_literal_analyzer_analyses(request.normalization_request_core.lane_results)
        actual = {}
        contexts = {}
        needed = {record.selection.segment_id for record in proposed_overlay.evidence.records}
        for segment in material.runtime_authority.proposal_requests:
            segment_id = segment.segment.segment_id
            for name in ("stanza", "spacy"):
                key = (segment_id, name)
                if key in actual:
                    raise ValueError("source event graph repeats an analyzer lane")
                actual[key] = getattr(self._capability.base_lanes, name)(material.linguistic_request(segment, name))
            if segment_id in needed:
                captured = self._capability.capture(request=segment, material=material)
                if captured is None or segment_id in contexts:
                    raise ValueError("source event graph raw analyzers are unavailable")
                selection, bundle = captured
                contexts[segment_id] = SourceEventFactContextV1(capability=self._capability,
                                                                selection=selection, bundle=bundle)
        if actual != expected or set(contexts) != needed or not self.is_current():
            raise ValueError("source event graph selected analyzers differ from retained lanes")
        rebuilt_request, overlay = build_selected_source_event_fact_overlay(inputs, capability=self._capability,
                                                                            contexts=contexts)
        if rebuilt_request != request or overlay is None or not self.is_current():
            raise ValueError("source event graph evidence cannot be rederived")
        return overlay

"""Explicit V2 date-role capability over selected real analyzer lanes."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalEvidenceItemV3,
    BootstrapProposalFactV3,
    BootstrapSemanticProposalRequestV3,
    PreparedSource,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_literal_date_role import (
    SourceDateRolePackV1,
    SourceLiteralDateRoleEvidenceV2,
    SourceLiteralDateSelectionV2,
    qualify_source_literal_date_role,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection


@dataclass(frozen=True)
class SourceDateRoleContextV2:
    selection: MentionAnalyzerSelection
    bundle: RawAnalysisBundleV1
    pack: SourceDateRolePackV1

    def qualify(self, *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
                lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
                source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4) -> SourceLiteralDateRoleEvidenceV2 | None:
        if fact.object.kind != "literal":
            return None
        matches = tuple(item for item in proposal.mentions if item.mention_quote == fact.object.value.canonical_value
                        and fact.assertion.span.projection_span.start <= item.mention_span.projection_span.start
                        and item.mention_span.projection_span.end <= fact.assertion.span.projection_span.end)
        if len(matches) != 1:
            return None
        mention, = matches
        return qualify_source_literal_date_role(fact=fact, proposal=proposal,
            literal_evidence=BootstrapProposalEvidenceItemV3.create(span=mention.mention_span, quote=mention.mention_quote),
            lane_results=lane_results, source=source, selection=self.selection, bundle=self.bundle, pack=self.pack)


class EnrolledSourceLiteralDateRoleCapability:
    """Capture both selected raw lanes under a live versioned date selection."""

    def __init__(self, *, lanes: SourceLiteralV3LaneSet, selection: SourceLiteralDateSelectionV2,
                 is_current: Callable[[], bool]) -> None:
        if not isinstance(lanes, SourceLiteralV3LaneSet) or not isinstance(selection, SourceLiteralDateSelectionV2):
            raise ValueError("date role capability requires selected analyzer lanes")
        selection.verify_base(lanes.selection.selection_digest)
        if not {pack.language for pack in selection.language_packs}.issubset(
                {pair.language for pair in lanes.selection.language_pairs}) or not is_current():
            raise ValueError("date role packs differ from the current source profile")
        self.lanes, self.selection, self._is_current = lanes, selection, is_current

    def is_current(self) -> bool:
        if not self._is_current():
            return False
        try:
            self.selection.verify_base(self.lanes.selection.selection_digest)
        except (OSError, ValueError):
            return False
        return self._is_current()

    def capture(self, *, request: BootstrapSemanticProposalRequestV3,
                material: CurrentBootstrapV3Materialization) -> SourceDateRoleContextV2 | None:
        if not self.is_current() or request not in material.runtime_authority.proposal_requests:
            return None
        route = request.segment.bootstrap_projection.bootstrap_route
        if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
            return None
        self.lanes.for_route(route)
        packs = tuple(pack for pack in self.selection.language_packs if pack.language == route.selected_language)
        if len(packs) != 1:
            return None
        first, stanza = self.lanes.stanza_with_raw(material.linguistic_request(request, "stanza"),
                                                   selection_digest=self.selection.selection_digest)
        second, spacy = self.lanes.spacy_with_raw(material.linguistic_request(request, "spacy"),
                                                  selection_digest=self.selection.selection_digest)
        if first is None or second is None or stanza is None or spacy is None or not self.is_current():
            return None
        chosen = MentionAnalyzerSelection.create(capability_digest=self.selection.selection_digest,
            source_id=request.segment.source_id, source_digest=request.segment.source_digest,
            preparation_fingerprint=request.segment.preparation_fingerprint, segment_id=request.segment.segment_id,
            language_route_digest=route.route_digest, stanza_manifest_digest=stanza.analysis.analyzer_manifest_digest,
            stanza_fingerprint=stanza.analysis.analyzer_fingerprint, spacy_manifest_digest=spacy.analysis.analyzer_manifest_digest,
            spacy_fingerprint=spacy.analysis.analyzer_fingerprint)
        bundle = RawAnalysisBundleV1.create(selection_digest=self.selection.selection_digest,
            source_id=request.segment.source_id, source_digest=request.segment.source_digest,
            preparation_fingerprint=request.segment.preparation_fingerprint, segment_id=request.segment.segment_id,
            stanza=stanza, spacy=spacy)
        return SourceDateRoleContextV2(selection=chosen, bundle=bundle, pack=packs[0])

"""One phase-local capture of selected mention and syntax analyzers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection, observe_source_mentions
from memorii.core.semantic_ingestion.source_syntax_observation import SourceSyntaxPackV1, observe_source_syntax

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3
    from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
    from memorii.core.semantic_ingestion.source_mention_capability import EnrolledSourceMentionCapability
    from memorii.core.semantic_ingestion.source_syntax_capability import EnrolledSourceSyntaxCapability


@dataclass(frozen=True)
class SelectedSourceCapture:
    selection: MentionAnalyzerSelection
    bundle: RawAnalysisBundleV1
    syntax_pack: SourceSyntaxPackV1 | None


def validate_selected_source_capture(*, capture: SelectedSourceCapture, request: BootstrapSemanticProposalRequestV3,
    material: CurrentBootstrapV3Materialization, mentions: EnrolledSourceMentionCapability,
    syntax: EnrolledSourceSyntaxCapability | None,
) -> bool:
    """Recheck an operation-local bundle against the exact source and selected packs."""
    try:
        if request not in material.runtime_authority.proposal_requests or not mentions.is_current():
            return False
        route = request.segment.bootstrap_projection.bootstrap_route
        if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
            return False
        if (capture.selection.segment_id != request.segment.segment_id
                or capture.selection.language_route_digest != route.route_digest
                or capture.selection.capability_digest != mentions.selection.selection_digest):
            return False
        expected_pack = None
        if syntax is not None:
            if syntax.mentions is not mentions or not syntax.is_current():
                return False
            expected_pack = next((pack for pack in syntax.selection.language_packs
                                  if pack.language == route.selected_language), None)
        if capture.syntax_pack != expected_pack:
            return False
        if observe_source_mentions(source=material.source, bundle=capture.bundle,
                                   selection=capture.selection).status != "complete":
            return False
        if expected_pack is not None and observe_source_syntax(source=material.source, bundle=capture.bundle,
                selection=capture.selection, pack=expected_pack).status != "complete":
            return False
        return mentions.is_current() and (syntax is None or syntax.is_current())
    except (AttributeError, OSError, TypeError, ValueError):
        return False


def capture_selected_source(*, request: BootstrapSemanticProposalRequestV3, material: CurrentBootstrapV3Materialization,
    mentions: EnrolledSourceMentionCapability, syntax: EnrolledSourceSyntaxCapability | None,
) -> SelectedSourceCapture | None:
    """Capture once; atomic publication and protected reads rederive independently."""
    route = request.segment.bootstrap_projection.bootstrap_route
    if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
        return None
    pack = (next((item for item in syntax.selection.language_packs if item.language == route.selected_language), None)
            if syntax is not None else None)
    if pack is None:
        result = mentions.capture(request=request, material=material)
        if result is None:
            return None
        selection, bundle, _ = result
    else:
        assert syntax is not None
        result = syntax.capture(request=request, material=material)
        if result is None:
            return None
        selection, bundle, selected_pack, _ = result
        if selected_pack != pack:
            return None
    captured = SelectedSourceCapture(selection=selection, bundle=bundle, syntax_pack=pack)
    return captured if validate_selected_source_capture(capture=captured, request=request, material=material,
                                                        mentions=mentions, syntax=syntax) else None

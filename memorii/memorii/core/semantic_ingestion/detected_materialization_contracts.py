"""Versioned transient analysis requests for source-detected language routes."""

from __future__ import annotations

from pydantic import model_validator

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisRouteProjection,
    BootstrapLinguisticAnalysisRequestV3,
    BootstrapPredicateEventDetectionRequestV3,
    BootstrapSegmentAnalysisInputV3,
    BootstrapSemanticProposalRequestV3,
    BootstrapTemporalResolutionRequestV3,
    contract_digest,
)
from memorii.core.semantic_ingestion.detected_source_contracts import (
    BootstrapDetectedSegmentLanguageRoute,
)
from memorii.core.semantic_ingestion.source_normalization_authority import BootstrapV3RuntimeAuthority
from memorii.core.semantic_ingestion.source_normalization_execution import (
    SourceNormalizationAuthorityBundle,
    SourceNormalizationDerivationAuthority,
)


class DetectedAnalysisRouteProjectionV2(BootstrapAnalysisRouteProjection):
    bootstrap_route: BootstrapDetectedSegmentLanguageRoute
    _digest_domain = b"memorii.semantic-ingestion.detected-analysis-route-projection.v2"

    @model_validator(mode="after")
    def validate_projection(self) -> DetectedAnalysisRouteProjectionV2:
        route, binding, provenance = self.bootstrap_route, self.binding, self.bootstrap_analysis_provenance
        if ((binding.source_id, binding.source_digest, binding.segment_id, binding.parent_projection_segment_id,
             binding.bootstrap_route_digest, binding.selected_language)
                != (route.source_id, route.source_digest, route.segment_id, route.parent_projection_segment_id,
                    route.route_digest, route.selected_language)
                or binding.resource_binding != route.manifest_route.resource_binding
                or (provenance.source_id, provenance.source_digest, provenance.preparation_fingerprint,
                    provenance.segment_id, provenance.bootstrap_route_digest, provenance.binding_digest,
                    provenance.resource_binding_digest, provenance.proposal_capability_fingerprint,
                    provenance.stanza_analyzer_manifest_digest, provenance.spacy_analyzer_manifest_digest,
                    provenance.predicate_event_manifest_digest, provenance.temporal_resolver_manifest_digest)
                != (binding.source_id, binding.source_digest, binding.preparation_fingerprint,
                    binding.segment_id, binding.bootstrap_route_digest, binding.binding_digest,
                    binding.resource_binding_digest, binding.proposal_capability_fingerprint,
                    binding.stanza_analyzer_manifest_digest, binding.spacy_analyzer_manifest_digest,
                    binding.predicate_event_manifest_digest, binding.temporal_resolver_manifest_digest)):
            raise ValueError("detected analysis projection authority is substituted")
        return self


class DetectedSegmentAnalysisInputV2(BootstrapSegmentAnalysisInputV3):
    bootstrap_projection: DetectedAnalysisRouteProjectionV2
    _digest_domain = b"memorii.semantic-ingestion.detected-segment-analysis-input.v2"


class DetectedSemanticProposalRequestV2(BootstrapSemanticProposalRequestV3):
    segment: DetectedSegmentAnalysisInputV2
    _digest_domain = b"memorii.semantic-ingestion.detected-semantic-proposal-request.v2"


class DetectedLinguisticAnalysisRequestV2(BootstrapLinguisticAnalysisRequestV3):
    segment: DetectedSegmentAnalysisInputV2
    _digest_domain = b"memorii.semantic-ingestion.detected-linguistic-analysis-request.v2"

    @model_validator(mode="after")
    def validate_request(self) -> DetectedLinguisticAnalysisRequestV2:
        provenance = self.bootstrap_analysis_provenance
        expected = (provenance.stanza_analyzer_manifest_digest if self.analyzer_manifest.analyzer_kind == "stanza"
                    else provenance.spacy_analyzer_manifest_digest)
        if (self.segment.bootstrap_analysis_provenance != provenance
                or self.analyzer_manifest.manifest_digest != expected
                or self.segment.bootstrap_projection.bootstrap_route.selected_language
                not in self.analyzer_manifest.supported_languages):
            raise ValueError("detected linguistic manifest is substituted")
        return self


class DetectedPredicateEventRequestV2(BootstrapPredicateEventDetectionRequestV3):
    segment: DetectedSegmentAnalysisInputV2
    _digest_domain = b"memorii.semantic-ingestion.detected-predicate-event-request.v2"

    @model_validator(mode="after")
    def validate_request(self) -> DetectedPredicateEventRequestV2:
        if (self.segment.bootstrap_analysis_provenance != self.bootstrap_analysis_provenance
                or self.predicate_event_manifest.manifest_digest
                != self.bootstrap_analysis_provenance.predicate_event_manifest_digest
                or self.predicate_event_manifest.language
                != self.segment.bootstrap_projection.bootstrap_route.selected_language):
            raise ValueError("detected predicate manifest is substituted")
        return self


class DetectedTemporalResolutionRequestV2(BootstrapTemporalResolutionRequestV3):
    segment: DetectedSegmentAnalysisInputV2
    _digest_domain = b"memorii.semantic-ingestion.detected-temporal-resolution-request.v2"


class DetectedRuntimeAuthorityV2(BootstrapV3RuntimeAuthority):
    proposal_requests: tuple[DetectedSemanticProposalRequestV2, ...]

    @model_validator(mode="after")
    def validate_digest(self) -> DetectedRuntimeAuthorityV2:
        requests = self.proposal_requests
        if (not requests or tuple(item.segment.segment_id for item in requests)
                != tuple(sorted({item.segment.segment_id for item in requests}))
                or any((item.segment.source_id, item.segment.source_digest, item.segment.preparation_fingerprint)
                       != (self.payload_limit_authority.source_id, self.payload_limit_authority.source_digest,
                           self.payload_limit_authority.preparation_fingerprint)
                       or item.bootstrap_analysis_provenance.proposal_capability_fingerprint
                       != item.proposal_capability_fingerprint for item in requests)):
            raise ValueError("detected runtime authority request closure is invalid")
        if self.authority_digest != contract_digest(
            b"memorii.semantic-ingestion.detected-runtime-authority.v2",
            self.model_dump(mode="python", exclude={"authority_digest"}),
        ):
            raise ValueError("detected runtime authority digest mismatch")
        return self


class DetectedNormalizationDerivationAuthorityV2(SourceNormalizationDerivationAuthority):
    bootstrap_v3_runtime_authority: DetectedRuntimeAuthorityV2

    @model_validator(mode="after")
    def _validates_complete_authority(self) -> DetectedNormalizationDerivationAuthorityV2:
        bindings = tuple(binding.resource_binding_digest for binding in self.analyzer_resource_bindings)
        if bindings != tuple(sorted(set(bindings))):
            raise ValueError("detected analyzer resource bindings must be canonical and unique")
        coordinate = (self.source_id, self.source_digest, self.preparation_fingerprint)
        if ((self.proposal_run_authority.source_id, self.proposal_run_authority.source_digest,
             self.proposal_run_authority.preparation_fingerprint) != coordinate
                or (self.bootstrap_analysis_routes.source_id, self.bootstrap_analysis_routes.source_digest,
                    self.bootstrap_analysis_routes.preparation_fingerprint) != coordinate
                or (self.bootstrap_v3_runtime_authority.payload_limit_authority.source_id,
                    self.bootstrap_v3_runtime_authority.payload_limit_authority.source_digest,
                    self.bootstrap_v3_runtime_authority.payload_limit_authority.preparation_fingerprint) != coordinate):
            raise ValueError("detected normalization authority is not source-bound")
        if self.authority_digest != contract_digest(
            b"memorii.semantic-ingestion.detected-normalization-derivation-authority.v2",
            self.model_dump(mode="python", exclude={"authority_digest"}, exclude_none=True),
        ):
            raise ValueError("detected normalization authority digest mismatch")
        return self


class DetectedNormalizationAuthorityBundleV2(SourceNormalizationAuthorityBundle):
    derivation: DetectedNormalizationDerivationAuthorityV2

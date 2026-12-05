"""Versioned transient authority for model-selected sentence children.

These request contracts carry the exact retained sentence proof to the local
analyzers.  They do not reinterpret historical detected-route request bytes.
"""

from __future__ import annotations

from pydantic import model_validator

from memorii.core.semantic_ingestion.contracts import contract_digest
from memorii.core.semantic_ingestion.detected_materialization_contracts import (
    DetectedAnalysisRouteProjectionV2,
    DetectedLinguisticAnalysisRequestV2,
    DetectedNormalizationAuthorityBundleV2,
    DetectedNormalizationDerivationAuthorityV2,
    DetectedPredicateEventRequestV2,
    DetectedRuntimeAuthorityV2,
    DetectedSegmentAnalysisInputV2,
    DetectedSemanticProposalRequestV2,
    DetectedTemporalResolutionRequestV2,
)
from memorii.core.semantic_ingestion.model_sentence_segmentation import SentenceSegmentationProof


class ModelAnalysisRouteProjectionV3(DetectedAnalysisRouteProjectionV2):
    """Bind one detected child to its exact model-selected sentence proof."""

    segmentation_proof: SentenceSegmentationProof
    _digest_domain = b"memorii.semantic-ingestion.model-analysis-route-projection.v3"

    @model_validator(mode="after")
    def validate_model_sentence(self) -> ModelAnalysisRouteProjectionV3:
        route = self.bootstrap_route
        proof = self.segmentation_proof
        matching_ranges = tuple(
            item for item in proof.ranges
            if (
                item.scalar_start, item.scalar_end, item.byte_start, item.byte_end, item.text_digest,
            ) == (
                route.unicode_scalar_start, route.unicode_scalar_end,
                route.utf8_byte_start, route.utf8_byte_end, route.raw_segment_digest,
            )
        )
        if (
            proof.outcome != "selected"
            or (proof.source_id, proof.source_digest, proof.projection_digest, proof.parent_segment_id)
            != (route.source_id, route.source_digest, route.semantic_projection_digest,
                route.parent_projection_segment_id)
            or len(matching_ranges) != 1
        ):
            raise ValueError("model sentence proof does not bind the detected child")
        return self


class ModelSegmentAnalysisInputV3(DetectedSegmentAnalysisInputV2):
    bootstrap_projection: ModelAnalysisRouteProjectionV3
    _digest_domain = b"memorii.semantic-ingestion.model-segment-analysis-input.v3"


class ModelSemanticProposalRequestV3(DetectedSemanticProposalRequestV2):
    segment: ModelSegmentAnalysisInputV3
    _digest_domain = b"memorii.semantic-ingestion.model-semantic-proposal-request.v3"


class ModelLinguisticAnalysisRequestV3(DetectedLinguisticAnalysisRequestV2):
    segment: ModelSegmentAnalysisInputV3
    _digest_domain = b"memorii.semantic-ingestion.model-linguistic-analysis-request.v3"


class ModelPredicateEventRequestV3(DetectedPredicateEventRequestV2):
    segment: ModelSegmentAnalysisInputV3
    _digest_domain = b"memorii.semantic-ingestion.model-predicate-event-request.v3"


class ModelTemporalResolutionRequestV3(DetectedTemporalResolutionRequestV2):
    segment: ModelSegmentAnalysisInputV3
    _digest_domain = b"memorii.semantic-ingestion.model-temporal-resolution-request.v3"


class ModelRuntimeAuthorityV3(DetectedRuntimeAuthorityV2):
    proposal_requests: tuple[ModelSemanticProposalRequestV3, ...]

    @model_validator(mode="after")
    def validate_digest(self) -> ModelRuntimeAuthorityV3:
        requests = self.proposal_requests
        if (
            not requests
            or tuple(item.segment.segment_id for item in requests)
            != tuple(sorted({item.segment.segment_id for item in requests}))
            or any(
                (item.segment.source_id, item.segment.source_digest, item.segment.preparation_fingerprint)
                != (self.payload_limit_authority.source_id, self.payload_limit_authority.source_digest,
                    self.payload_limit_authority.preparation_fingerprint)
                or item.bootstrap_analysis_provenance.proposal_capability_fingerprint
                != item.proposal_capability_fingerprint
                for item in requests
            )
        ):
            raise ValueError("model runtime authority request closure is invalid")
        if self.authority_digest != contract_digest(
            b"memorii.semantic-ingestion.model-runtime-authority.v3",
            self.model_dump(mode="python", exclude={"authority_digest"}),
        ):
            raise ValueError("model runtime authority digest mismatch")
        return self


class ModelNormalizationDerivationAuthorityV3(DetectedNormalizationDerivationAuthorityV2):
    bootstrap_v3_runtime_authority: ModelRuntimeAuthorityV3

    @model_validator(mode="after")
    def _validates_complete_authority(self) -> ModelNormalizationDerivationAuthorityV3:
        bindings = tuple(binding.resource_binding_digest for binding in self.analyzer_resource_bindings)
        if bindings != tuple(sorted(set(bindings))):
            raise ValueError("model analyzer resource bindings must be canonical and unique")
        coordinate = (self.source_id, self.source_digest, self.preparation_fingerprint)
        if (
            (self.proposal_run_authority.source_id, self.proposal_run_authority.source_digest,
             self.proposal_run_authority.preparation_fingerprint) != coordinate
            or (self.bootstrap_analysis_routes.source_id, self.bootstrap_analysis_routes.source_digest,
                self.bootstrap_analysis_routes.preparation_fingerprint) != coordinate
            or (self.bootstrap_v3_runtime_authority.payload_limit_authority.source_id,
                self.bootstrap_v3_runtime_authority.payload_limit_authority.source_digest,
                self.bootstrap_v3_runtime_authority.payload_limit_authority.preparation_fingerprint) != coordinate
        ):
            raise ValueError("model normalization authority is not source-bound")
        if self.authority_digest != contract_digest(
            b"memorii.semantic-ingestion.model-normalization-derivation-authority.v3",
            self.model_dump(mode="python", exclude={"authority_digest"}, exclude_none=True),
        ):
            raise ValueError("model normalization authority digest mismatch")
        return self


class ModelNormalizationAuthorityBundleV3(DetectedNormalizationAuthorityBundleV2):
    derivation: ModelNormalizationDerivationAuthorityV3

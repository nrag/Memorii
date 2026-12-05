"""Trusted-host reconstruction of a selected nominal normalization overlay."""
from __future__ import annotations

from collections.abc import Callable

from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationAtomicWriteRequestV3
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.nominal_enrollment import EnrolledNominalCapability
from memorii.core.semantic_ingestion.nominal_normalization_overlay import NominalNormalizationOverlayV1
from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext
from memorii.core.semantic_ingestion.source_normalization_stage import (
    BootstrapV3SourceNormalizationInputs,
    build_selected_nominal_overlay,
)


def rederive_selected_nominal_overlay(
    *, inputs: BootstrapV3SourceNormalizationInputs, expected_request: BootstrapSourceNormalizationAtomicWriteRequestV3,
    materialization: CurrentBootstrapV3Materialization, capability: EnrolledNominalCapability,
    is_current: Callable[[], bool],
) -> NominalNormalizationOverlayV1:
    """Rerun source analyzers and rederive the selected sidecar from live host inputs.

    This function is not itself an authority issuer. The atomic owner must
    obtain the full inputs and materialization from its trusted installed
    resolver, never from an untrusted caller, and independently compare the
    resulting encoded overlay to the member in its same-generation write.
    """
    if (not isinstance(capability, EnrolledNominalCapability) or not is_current()
            or materialization.source != inputs.prepared_source):
        raise ValueError("selected nominal rederivation lacks its current source authority")
    checked = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(expected_request.model_dump(mode="python"))
    if checked != expected_request:
        raise ValueError("selected nominal request is not its retained canonical value")
    contexts = {}
    for proposal_request in materialization.runtime_authority.proposal_requests:
        route = proposal_request.segment.bootstrap_projection.bootstrap_route
        if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
            raise ValueError("selected nominal rederivation requires detected language evidence")
        captured = capability.capture_pair(
            stanza_request=materialization.linguistic_request(proposal_request, "stanza"),
            spacy_request=materialization.linguistic_request(proposal_request, "spacy"),
        )
        if captured is None:
            raise ValueError("selected nominal source analyzers are unavailable")
        _, _, bundle = captured
        if proposal_request.segment.segment_id in contexts:
            raise ValueError("selected nominal source repeats a child segment")
        contexts[proposal_request.segment.segment_id] = NominalQualificationContext(
            capability, bundle, route.selected_language, capability.label_language(route.selected_language),
        )
    rebuilt, overlay = build_selected_nominal_overlay(
        inputs, selected_lanes=capability.base_lanes, capability=capability.selection, contexts=contexts,
    )
    if rebuilt != checked or not is_current():
        raise ValueError("selected nominal overlay is not bound to the current retained V3 request")
    return overlay


def reconstruct_nominal_normalization_inputs(
    *, source, request: BootstrapSourceNormalizationAtomicWriteRequestV3, planning_context, retained_source,
    authenticate: Callable[[object, BootstrapSourceNormalizationAtomicWriteRequestV3, object, object], bool],
) -> BootstrapV3SourceNormalizationInputs:
    """Rebuild stage inputs only after a trusted host authenticates retained policy.

    `planning_context` is untrusted sidecar data. `authenticate` is supplied by
    the installed atomic owner and must verify it against the retained source
    admission, original policy coordinate, active installation and profile.
    """
    from memorii.core.semantic_ingestion.contracts import PreparedSource
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelPartialPreparedSourceV4,
        ModelPreparedSourceV3,
    )
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from memorii.core.semantic_ingestion.source_preparation import roundtrip_prepared_source

    if not isinstance(source, PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4):
        raise ValueError("nominal rederivation requires a retained prepared source")
    if not isinstance(planning_context, NominalPlanningContextV1):
        raise ValueError("nominal rederivation requires typed retained planning inputs")
    checked_source = roundtrip_prepared_source(source)
    checked_request = BootstrapSourceNormalizationAtomicWriteRequestV3.model_validate(request.model_dump(mode="python"))
    checked_planning = NominalPlanningContextV1.model_validate(planning_context.model_dump(mode="python"))
    key = checked_request.bootstrap_recovery_key
    if (checked_source != source or checked_request != request or checked_planning != planning_context
            or (source.source_id, source.source_digest, source.preparation_fingerprint)
            != (key.source_id, key.source_digest, key.preparation_fingerprint)
            or (planning_context.source_id, planning_context.source_digest, planning_context.preparation_fingerprint,
                planning_context.operation_fence_digest)
            != (key.source_id, key.source_digest, key.preparation_fingerprint, key.operation_fence_digest)
            or not authenticate(source, checked_request, checked_planning, retained_source)):
        raise ValueError("nominal retained planning inputs are not authenticated for this source and request")
    core = checked_request.normalization_request_core
    reduction = checked_request.semantic_reduction_authority
    return BootstrapV3SourceNormalizationInputs(
        proposal_payload=core.proposal_payload, lane_results=core.lane_results,
        interpretation_bundle=core.interpretation_bundle, source_alignment=core.source_alignment,
        payload_limit_authority=core.payload_limit_authority, capability_registry=reduction.capability_registry,
        graph_dependent_execution_policy=reduction.execution_policy, bootstrap_recovery_key=core.recovery_key,
        bootstrap_recovery_claim=checked_request.bootstrap_recovery_claim, prepared_source=source,
        source_authority_evidence=checked_planning.source_authority_evidence,
        source_interval_evidence=checked_planning.source_interval_evidence,
        policy_bundle=checked_planning.policy_bundle, planning_policy_authority=checked_planning.planning_policy_authority,
        operation_fence_binding=checked_request.operation_fence_binding,
        operation_lease_binding=checked_request.operation_lease_binding,
        writer_commit_binding=checked_request.writer_commit_binding,
        expected_operation_generation=checked_request.expected_operation_generation,
        expected_artifact_generation=checked_request.expected_artifact_generation,
    )


class InstalledNominalOverlayRederiver:
    """Trusted-owner callback that reconstructs source-bound evidence on demand."""

    def __init__(self, *, capability: EnrolledNominalCapability,
                 authenticate: Callable[[object, BootstrapSourceNormalizationAtomicWriteRequestV3, object, object], bool],
                 materialize: Callable[[object], CurrentBootstrapV3Materialization], is_current: Callable[[], bool]):
        self._capability = capability
        self._authenticate = authenticate
        self._materialize = materialize
        self._is_current = is_current

    def is_current(self) -> bool:
        """Recheck the installed selected capability at an atomic barrier."""
        return self._is_current()

    def __call__(self, *, source, request: BootstrapSourceNormalizationAtomicWriteRequestV3,
                 proposed_overlay: NominalNormalizationOverlayV1, retained_source) -> NominalNormalizationOverlayV1:
        if proposed_overlay.planning_context is None:
            raise ValueError("selected nominal overlay is missing retained planning inputs")
        if not self._is_current():
            raise ValueError("selected nominal capability is no longer current")
        inputs = reconstruct_nominal_normalization_inputs(source=source, request=request,
            planning_context=proposed_overlay.planning_context, retained_source=retained_source,
            authenticate=self._authenticate)
        return rederive_selected_nominal_overlay(inputs=inputs, expected_request=request,
            materialization=self._materialize(source), capability=self._capability, is_current=self._is_current)

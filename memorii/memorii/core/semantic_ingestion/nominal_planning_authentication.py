"""Reconstruct selected nominal planning policy from retained host evidence."""
from __future__ import annotations

from memorii.core.memory_evolution.admission import source_admission_source_digest
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedIngressContext
from memorii.core.memory_evolution.source_attributed_open_policy import source_attributed_open_predicate_template
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import (
    AuthenticatedSourceIntervalEvidence,
    BootstrapSourceNormalizationAtomicWriteRequestV3,
    PreparedSource,
    SourceAuthorityEvidence,
    contract_digest,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    VerifiedBootstrapV3ResourcePolicy,
    build_project_assertions_arbitration_policy,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2
from memorii.core.semantic_ingestion.source_attributed_open_arbitration import open_source_arbitration_template
from memorii.core.semantic_ingestion.source_authority_retention import retain_source_authority_evidence
from memorii.core.semantic_ingestion.source_normalization_authority import BootstrapPlanningPolicyAuthority


def authenticate_nominal_planning_context(
    *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    request: BootstrapSourceNormalizationAtomicWriteRequestV3, planning: NominalPlanningContextV1,
    retained_source: CanonicalMemoryRecord, base_selection: OpenGraphProfileSelectionV2,
    resource_policy: VerifiedBootstrapV3ResourcePolicy,
) -> bool:
    """Reconstruct source, installed open policy and planner from retained data.

    The caller must independently verify the source-admission seal, operation
    fence and current installed selection from the same trusted snapshot.
    """
    key = request.bootstrap_recovery_key
    if (retained_source.memory_id != key.source_id or retained_source.source_kind != "semantic_ingestion_source"
            or source_admission_source_digest(retained_source) != key.source_digest
            or (source.source_id, source.source_digest, source.preparation_fingerprint)
            != (key.source_id, key.source_digest, key.preparation_fingerprint)
            or (planning.source_id, planning.source_digest, planning.preparation_fingerprint,
                planning.operation_fence_digest)
            != (key.source_id, key.source_digest, key.preparation_fingerprint, key.operation_fence_digest)):
        return False
    try:
        admission = retained_source.content["source_admission"]
        if not isinstance(admission, dict):
            return False
        ingress = AuthenticatedIngressContext.model_validate(admission["retained_authenticated_ingress"])
        if retain_source_authority_evidence(source=retained_source, source_id=key.source_id,
                source_digest=key.source_digest, ingress=ingress) != retained_source:
            return False
        authority = SourceAuthorityEvidence.model_validate(admission["retained_source_authority_evidence"])
        interval_data = admission["retained_source_interval_evidence"]
        interval = None if interval_data is None else AuthenticatedSourceIntervalEvidence.model_validate(interval_data)
    except (KeyError, TypeError, ValueError):
        return False
    if (planning.source_authority_evidence, planning.source_interval_evidence) != (authority, interval):
        return False
    proofs = getattr(source, "detected_proofs", ())
    expected_segments = tuple(item.segment_id for item in request.normalization_request_core.proposal_payload.bootstrap_analysis_provenances)
    selected_segments = tuple(proof.route.segment_id for proof in proofs
                              if proof.route.profile_selection_digest == base_selection.selection_digest)
    if (len(selected_segments) != len(expected_segments) or len(set(selected_segments)) != len(selected_segments)
            or set(selected_segments) != set(expected_segments)):
        return False
    expected_policy = open_source_arbitration_template(build_project_assertions_arbitration_policy(
        at=planning.policy_bundle.arbitration_as_of,
    ))
    action = contract_digest(b"memorii.semantic-ingestion.current-bootstrap-v3-dynamic-authority.v1", {
        "label": "action-policy", "resource_policy_digest": resource_policy.policy_digest,
    })
    body = {"predicate_registry_fingerprint": base_selection.selection_digest,
            "predicate_state_rules": (source_attributed_open_predicate_template(),),
            "action_policy_fingerprint": action}
    expected_planning = BootstrapPlanningPolicyAuthority(
        **body, authority_digest=contract_digest(b"memorii.semantic-ingestion.bootstrap-planning-policy-authority.v3", body),
    )
    return planning.policy_bundle == expected_policy and planning.planning_policy_authority == expected_planning

"""Authenticate retained source and selected route for event-state replay."""

from __future__ import annotations

from memorii.core.memory_evolution.admission import source_admission_source_digest
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedIngressContext
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationAtomicWriteRequestV3, PreparedSource
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2
from memorii.core.semantic_ingestion.source_authority_retention import retain_source_authority_evidence


def authenticate_event_state_source(
    *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    request: BootstrapSourceNormalizationAtomicWriteRequestV3, retained_source: CanonicalMemoryRecord,
    base_selection: OpenGraphProfileSelectionV2,
) -> bool:
    """Join the prepared route to retained admission and the selected base.

    The atomic owner must additionally verify the admission seal, fence and
    current selection from its own storage snapshot.
    """
    key = request.bootstrap_recovery_key
    if (retained_source.memory_id != key.source_id or retained_source.source_kind != "semantic_ingestion_source"
            or source_admission_source_digest(retained_source) != key.source_digest
            or (source.source_id, source.source_digest, source.preparation_fingerprint)
            != (key.source_id, key.source_digest, key.preparation_fingerprint)):
        return False
    try:
        admission = retained_source.content["source_admission"]
        if not isinstance(admission, dict):
            return False
        ingress = AuthenticatedIngressContext.model_validate(admission["retained_authenticated_ingress"])
        if retain_source_authority_evidence(source=retained_source, source_id=key.source_id,
                source_digest=key.source_digest, ingress=ingress) != retained_source:
            return False
    except (KeyError, TypeError, ValueError):
        return False
    expected = tuple(item.segment_id for item in
                     request.normalization_request_core.proposal_payload.bootstrap_analysis_provenances)
    actual = tuple(proof.route.segment_id for proof in getattr(source, "detected_proofs", ())
                   if proof.route.profile_selection_digest == base_selection.selection_digest)
    return len(actual) == len(expected) and len(set(actual)) == len(actual) and set(actual) == set(expected)

"""Recognize only validated model-selected sentence analysis requests."""

from __future__ import annotations


def is_verified_model_sentence_request(request: object) -> bool:
    """Revalidate the V3 request before disabling Stanza sentence splitting.

    Other request versions must retain Stanza's normal sentence tokenization.
    A malformed V3 proof raises instead of falling back to another mode.
    """
    from memorii.core.semantic_ingestion.model_materialization_contracts import (
        ModelLinguisticAnalysisRequestV3,
        ModelSemanticProposalRequestV3,
    )

    if type(request) is ModelSemanticProposalRequestV3:
        ModelSemanticProposalRequestV3.model_validate(request.model_dump(mode="python"))
        return True
    if type(request) is ModelLinguisticAnalysisRequestV3:
        ModelLinguisticAnalysisRequestV3.model_validate(request.model_dump(mode="python"))
        return True
    return False

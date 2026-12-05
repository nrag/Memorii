"""Shared source-derived semantic qualification of Luna dispatch results."""

from __future__ import annotations

from collections.abc import Callable

from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_proposal_corroboration import corroborates_luna_proposal
from memorii.core.semantic_ingestion.proposal_adapter import SpanResolver
from memorii.core.semantic_ingestion.stanza_project_assertions import StanzaProjectAssertionRecovery


def qualify_luna_dispatch(
    *,
    request: BootstrapSemanticProposalRequestV3,
    result: ProjectAssertionDispatchResult,
    stanza: StanzaProjectAssertionRecovery,
    analyzer_manifest_digest: str,
    is_authorized: Callable[[BootstrapSemanticProposalRequestV3], bool],
    resolve_quote: SpanResolver,
) -> ProjectAssertionDispatchResult:
    """Apply the same independent source check before accepting a Luna fact."""
    if result.outcome != "accepted" or result.proposal is None:
        return result
    independent = stanza.recover(request)
    if (
        independent is None
        or independent.analyzer_manifest_digest != analyzer_manifest_digest
        or not is_authorized(request)
        or not corroborates_luna_proposal(
            request=request, proposal=result.proposal, corroborating=independent.proposal,
            resolve_quote=resolve_quote, syntax=independent.syntax, source_offset=independent.source_offset,
        )
    ):
        return ProjectAssertionDispatchResult("rejected", dispatched=True)
    return result

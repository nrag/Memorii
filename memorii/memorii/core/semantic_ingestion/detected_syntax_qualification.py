"""Select proposed source spans with independent syntax evidence, without semantic types."""

from __future__ import annotations

import json

from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.detected_mention_qualification import MentionOnlyAssessment
from memorii.core.semantic_ingestion.proposal_adapter import ProjectionQuoteVerificationAuthority, SpanResolver
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection
from memorii.core.semantic_ingestion.source_mention_publication import _same_mention_span
from memorii.core.semantic_ingestion.source_syntax_observation import SourceSyntaxPackV1, observe_source_syntax
from memorii.core.semantic_ingestion.stanza_source_proposals import (
    QualifiedStanzaSourceRecoveryCandidate,
    owned_segment_text,
)


def assess_primary_syntax(
    *, request: BootstrapSemanticProposalRequestV3, material: CurrentBootstrapV3Materialization,
    candidate: ProviderSemanticProposal, selection: MentionAnalyzerSelection, bundle: RawAnalysisBundleV1,
    pack: SourceSyntaxPackV1, resolve_quote: SpanResolver, projection_quote_verifier: ProjectionQuoteVerificationAuthority,
) -> MentionOnlyAssessment:
    if candidate.abstained:
        return MentionOnlyAssessment("rejected")
    result = observe_source_syntax(source=material.source, bundle=bundle, selection=selection, pack=pack)
    if result.status != "complete":
        return MentionOnlyAssessment("unavailable")
    selected = []
    for mention in candidate.mentions:
        try:
            normalized = normalize_bootstrap_provider_proposal(
                provider=ProviderSemanticProposal(mentions=(mention,), abstained=True), request=request,
                originating_attempt_digest="0" * 64, resolve_quote=resolve_quote,
                projection_quote_verifier=projection_quote_verifier,
                payload_limit_authority=material.runtime_authority.payload_limit_authority)
        except ValueError:
            continue
        if len(normalized.mentions) == 1 and any(
                normalized.mentions[0].mention_quote == observed.quote
                and _same_mention_span(normalized.mentions[0].mention_span, observed.source_span, quote=observed.quote)
                for observed in result.observations):
            selected.append(mention)
    if not selected:
        return MentionOnlyAssessment("rejected")
    return MentionOnlyAssessment("qualified", ProviderSemanticProposal(mentions=tuple(selected), abstained=False))


def select_stanza_syntax(
    *, request: BootstrapSemanticProposalRequestV3, material: CurrentBootstrapV3Materialization,
    selection: MentionAnalyzerSelection, bundle: RawAnalysisBundleV1, pack: SourceSyntaxPackV1,
    analyzer_manifest_digest: str,
) -> QualifiedStanzaSourceRecoveryCandidate | None:
    result = observe_source_syntax(source=material.source, bundle=bundle, selection=selection, pack=pack)
    if result.status != "complete" or selection.stanza_manifest_digest != analyzer_manifest_digest:
        return None
    text = owned_segment_text(request)
    by_span = {(item.source_span.projection_span.start, item.source_span.projection_span.end): item
               for item in result.observations if text.count(item.quote) == 1}
    mentions = tuple(ProviderMention(local_id=f"syntax:{start}:{end}", mention_quote=item.quote,
                                     mention_context_quote=text) for (start, end), item in sorted(by_span.items()))
    if not mentions:
        return None
    proposal = ProviderSemanticProposal(mentions=mentions, abstained=False)
    artifact = json.dumps({"schema": "memorii.semantic_ingestion.stanza_syntax_spans.v1",
        "request_digest": request.request_digest, "analyzer_manifest_digest": analyzer_manifest_digest,
        "pack_digest": pack.pack_digest,
        "observation_digests": [item.observation_digest for _, item in sorted(by_span.items())],
        "proposal": proposal.model_dump(mode="json")}, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False).encode("utf-8")
    return QualifiedStanzaSourceRecoveryCandidate(proposal=proposal, artifact_bytes=artifact,
                                                   analyzer_manifest_digest=analyzer_manifest_digest)

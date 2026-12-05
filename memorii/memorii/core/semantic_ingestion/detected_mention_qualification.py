"""Source-bound mention-only selection; this module cannot publish records."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from typing import Literal

from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.proposal_adapter import (
    ProjectionQuoteVerificationAuthority,
    SpanResolver,
)
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection, observe_source_mentions
from memorii.core.semantic_ingestion.source_mention_publication import _same_mention_span
from memorii.core.semantic_ingestion.stanza_source_proposals import (
    QualifiedStanzaSourceRecoveryCandidate,
    owned_segment_text,
)


@dataclass(frozen=True)
class MentionOnlyAssessment:
    status: Literal["qualified", "rejected", "unavailable"]
    proposal: ProviderSemanticProposal | None = None


def assess_primary_mentions(
    *, request: BootstrapSemanticProposalRequestV3, material: CurrentBootstrapV3Materialization,
    candidate: ProviderSemanticProposal, selection: MentionAnalyzerSelection, bundle: RawAnalysisBundleV1,
    resolve_quote: SpanResolver, projection_quote_verifier: ProjectionQuoteVerificationAuthority,
) -> MentionOnlyAssessment:
    """Keep only model-proposed mentions confirmed by both selected source analyzers."""
    if candidate.abstained:
        return MentionOnlyAssessment("rejected")
    result = observe_source_mentions(source=material.source, bundle=bundle, selection=selection)
    if result.status != "complete":
        return MentionOnlyAssessment("unavailable")
    accepted = []
    for mention in candidate.mentions:
        try:
            proposal = normalize_bootstrap_provider_proposal(
                provider=ProviderSemanticProposal(mentions=(mention,), abstained=True), request=request,
                originating_attempt_digest="0" * 64, resolve_quote=resolve_quote,
                projection_quote_verifier=projection_quote_verifier,
                payload_limit_authority=material.runtime_authority.payload_limit_authority,
            )
        except ValueError:
            continue
        if len(proposal.mentions) == 1:
            selected, = proposal.mentions
            if any(selected.mention_quote == row.quote
                    and _same_mention_span(selected.mention_span, row.source_span, quote=row.quote)
                    for row in result.observations):
                accepted.append(mention)
    if not accepted:
        return MentionOnlyAssessment("rejected")
    return MentionOnlyAssessment("qualified", ProviderSemanticProposal(mentions=tuple(accepted), abstained=False))


def select_stanza_mentions(
    *, request: BootstrapSemanticProposalRequestV3, material: CurrentBootstrapV3Materialization,
    selection: MentionAnalyzerSelection, bundle: RawAnalysisBundleV1, analyzer_manifest_digest: str,
    type_selection=None,
) -> QualifiedStanzaSourceRecoveryCandidate | None:
    """Select independently corroborated local spans after the retry controller permits fallback."""
    result = observe_source_mentions(source=material.source, bundle=bundle, selection=selection)
    if result.status != "complete" or selection.stanza_manifest_digest != analyzer_manifest_digest:
        return None
    type_labels = {}
    if type_selection is not None:
        from memorii.core.semantic_ingestion.source_mention_capability import SourceMentionCapabilitySelectionV2

        if (not isinstance(type_selection, SourceMentionCapabilitySelectionV2)
                or type_selection.selection_digest != selection.capability_digest):
            raise ValueError("source mention type mapping does not bind the selected capability")
        language = bundle.stanza.analysis.language
        pack = next((item for item in type_selection.language_packs if item.language == language), None)
        if pack is not None:
            if pack.stanza_fingerprint != bundle.stanza.analysis.analyzer_fingerprint:
                raise ValueError("source mention type mapping has a foreign analyzer")
            type_labels = {item.raw_label: item.suggested_type for item in pack.labels}
    stanza_mentions = {item.mention_digest: item for item in bundle.stanza.analysis.mentions}
    context = owned_segment_text(request)
    mentions = tuple(ProviderMention(local_id=f"mention:{row.start}:{row.end}", mention_quote=row.quote,
                                     mention_context_quote=context,
                                     proposed_type=type_labels.get(stanza_mentions[row.stanza_mention_digest].entity_label))
                     for row in result.observations if context.count(row.quote) == 1)
    if not mentions:
        return None
    proposal = ProviderSemanticProposal(mentions=mentions, abstained=False)
    artifact = json.dumps({"schema": "memorii.semantic_ingestion.stanza_mentions.v1",
        "request_digest": request.request_digest, "analyzer_manifest_digest": analyzer_manifest_digest,
        "selection_digest": selection.selection_digest,
        "observation_digests": [row.observation_digest for row in result.observations
                                if context.count(row.quote) == 1],
        "proposal": proposal.model_dump(mode="json")}, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False).encode("utf-8")
    return QualifiedStanzaSourceRecoveryCandidate(proposal=proposal, artifact_bytes=artifact,
                                                   analyzer_manifest_digest=analyzer_manifest_digest)


def attach_stanza_mentions(
    *, request: BootstrapSemanticProposalRequestV3, material: CurrentBootstrapV3Materialization,
    candidate: QualifiedStanzaSourceRecoveryCandidate, additional: QualifiedStanzaSourceRecoveryCandidate,
    resolve_quote: SpanResolver, projection_quote_verifier: ProjectionQuoteVerificationAuthority,
) -> QualifiedStanzaSourceRecoveryCandidate:
    """Keep qualified facts and append distinct independently confirmed source mentions."""
    if candidate.analyzer_manifest_digest != additional.analyzer_manifest_digest:
        raise ValueError("local mention and fact candidates use different analyzers")

    def coordinate(mention: ProviderMention):
        normalized = normalize_bootstrap_provider_proposal(
            provider=ProviderSemanticProposal(mentions=(mention,), abstained=True), request=request,
            originating_attempt_digest="0" * 64, resolve_quote=resolve_quote,
            projection_quote_verifier=projection_quote_verifier,
            payload_limit_authority=material.runtime_authority.payload_limit_authority)
        if len(normalized.mentions) != 1:
            raise ValueError("local mention is not source grounded")
        span = normalized.mentions[0].mention_span.projection_span
        return span.start, span.end

    original = candidate.proposal
    occupied = {coordinate(item) for item in original.mentions}
    ids = {item.local_id for item in original.mentions}
    extras = []
    for mention in additional.proposal.mentions:
        location = coordinate(mention)
        if location in occupied:
            continue
        if mention.local_id in ids:
            raise ValueError("independent mention identifier collides with a qualified fact")
        occupied.add(location)
        ids.add(mention.local_id)
        extras.append(mention)
    if not extras:
        return candidate
    proposal = ProviderSemanticProposal.model_validate({**original.model_dump(mode="python"),
        "mentions": (*original.mentions, *extras)})
    artifact = json.dumps({"schema": "memorii.semantic_ingestion.stanza_fact_and_mentions.v1",
        "fact_candidate_digest": sha256(candidate.artifact_bytes).hexdigest(),
        "mention_candidate_digest": sha256(additional.artifact_bytes).hexdigest(),
        "proposal": proposal.model_dump(mode="json")}, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False).encode("utf-8")
    return QualifiedStanzaSourceRecoveryCandidate(proposal=proposal, artifact_bytes=artifact,
                                                   analyzer_manifest_digest=candidate.analyzer_manifest_digest)

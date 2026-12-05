"""Refine an unverified fallback name using one selected source-bound NER span.

This only changes a proposal. The normal independent role qualifier and the
atomic writer still rederive source, scope and argument direction before commit.
"""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256

from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.luna_project_assertion_transport import owned_segment_text
from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext
from memorii.core.semantic_ingestion.stanza_source_proposals import UnverifiedStanzaSourceProposal


def _unique_expansion(*, original: tuple[int, int], context: tuple[int, int], candidates: tuple[tuple[int, int], ...],
                      forbidden: tuple[tuple[int, int], ...]) -> tuple[int, int] | None:
    start, end = original
    valid = {span for span in candidates if context[0] <= span[0] <= start < end <= span[1] <= context[1]
             and span != original and all(span[1] <= a or b <= span[0] for a, b in forbidden)}
    return next(iter(valid)) if len(valid) == 1 else None


def refine_source_names(*, request: BootstrapSemanticProposalRequestV3, candidate: UnverifiedStanzaSourceProposal,
                        material: CurrentBootstrapV3Materialization,
                        context: NominalQualificationContext) -> UnverifiedStanzaSourceProposal:
    """Extend only uniquely matched names inside the exact owned source child."""
    if not isinstance(context, NominalQualificationContext) or request not in material.runtime_authority.proposal_requests:
        raise ValueError("source name refinement requires selected source-bound evidence")
    context.enrollment.base_lanes.require_named_entity_pipelines(
        stanza_request=material.linguistic_request(request, "stanza"),
        spacy_request=material.linguistic_request(request, "spacy"),
    )
    source = material.source
    route = request.segment.bootstrap_projection.bootstrap_route
    bundle = context.bundle
    if ((bundle.source_id, bundle.source_digest, bundle.preparation_fingerprint, bundle.segment_id)
            != (source.source_id, source.source_digest, source.preparation_fingerprint, request.segment.segment_id)
            or bundle.spacy.analysis.segment_language_route_digest != route.route_digest
            or bundle.spacy.analysis.status != "complete"):
        raise ValueError("source name refinement evidence is foreign or unavailable")
    text = owned_segment_text(request)
    start = route.unicode_scalar_start
    end = route.unicode_scalar_end
    if candidate.source_text != text or source.semantic_text[start:end] != text:
        raise ValueError("source name refinement does not bind the selected child")
    proposals = candidate.proposal
    found = []
    for mention in proposals.mentions:
        quote_context = mention.mention_context_quote
        context_start = text.find(quote_context)
        if context_start < 0 or text.find(quote_context, context_start + 1) >= 0:
            found.append(None)
            continue
        relative = quote_context.find(mention.mention_quote)
        if relative < 0 or quote_context.find(mention.mention_quote, relative + 1) >= 0:
            found.append(None)
            continue
        mention_start = context_start + relative
        found.append((mention_start, mention_start + len(mention.mention_quote)))
    names = []
    for mention in bundle.spacy.analysis.mentions:
        if mention.kind != "named_entity":
            continue
        span = mention.source_span.projection_span
        if (mention.source_span.source_id == source.source_id
                and mention.source_span.projection_digest == source.semantic_text_projection.projection_digest
                and start <= span.start < span.end <= end
                and sha256(source.semantic_text[span.start:span.end].encode("utf-8")).hexdigest() == span.substring_digest):
            names.append((span.start - start, span.end - start))
    new_mentions = []
    for index, mention in enumerate(proposals.mentions):
        old = found[index]
        if old is None:
            new_mentions.append(mention)
            continue
        quote_context = mention.mention_context_quote
        context_start = text.index(quote_context)
        forbidden = tuple(span for other, span in enumerate(found) if other != index and span is not None)
        selected = _unique_expansion(original=old, context=(context_start, context_start + len(quote_context)),
                                     candidates=tuple(names), forbidden=forbidden)
        if selected is None:
            new_mentions.append(mention)
            continue
        quote = text[slice(*selected)]
        relevant = tuple(fact for fact in proposals.facts if fact.subject_entity_ref == mention.local_id
                         or getattr(fact.object, "entity_ref", None) == mention.local_id)
        if (not relevant or any(fact.assertion_quote.count(quote) != 1 or quote in fact.predicate_anchor_quote
                                or fact.predicate_anchor_quote in quote
                                for fact in relevant)):
            new_mentions.append(mention)
            continue
        new_mentions.append(mention.model_copy(update={"mention_quote": quote}))
    refined = proposals.model_copy(update={"mentions": tuple(new_mentions)})
    return replace(candidate, proposal=type(proposals).model_validate(refined.model_dump(mode="python")))

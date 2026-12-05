"""Require independent source analysis before promoting Luna project assertions."""

from __future__ import annotations

from memorii.core.memory_evolution.source_graph_parser import SyntaxSentence
from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    ProviderEntityObject,
    ProviderFact,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.proposal_adapter import SpanResolver


def _quote_coordinates(request: BootstrapSemanticProposalRequestV3, quote: str, resolve_quote: SpanResolver) -> tuple[int, int]:
    span = resolve_quote(quote, request.segment.context_text, True).projection_span
    return span.start, span.end


def _corroborated_subject_span(
    primary: tuple[int, int], local: tuple[int, int],
    syntax: tuple[SyntaxSentence, ...], source_offset: int,
) -> bool:
    """Allow a source-derived name inside one connected noun phrase."""
    if primary == local:
        return True
    if not (primary[0] <= local[0] < local[1] <= primary[1]):
        return False
    for sentence in syntax:
        words = tuple(
            token for token in sentence.tokens
            if primary[0] <= token.start + source_offset
            and token.end + source_offset <= primary[1]
        )
        if not words:
            continue
        covered = tuple(
            token for token in words
            if local[0] <= token.start + source_offset and token.end + source_offset <= local[1]
        )
        if not covered or (
            min(token.start + source_offset for token in covered) != local[0]
            or max(token.end + source_offset for token in covered) != local[1]
        ):
            continue
        extras = tuple(token for token in words if token not in covered)
        if not extras or any(token.upos not in {"NOUN", "DET"} for token in extras):
            continue
        if sum(token.upos == "NOUN" for token in extras) != 1:
            continue
        # UD dependencies must connect every token in the extended phrase.
        linked = {covered[0].id}
        while True:
            expanded = linked | {
                token.id for token in words if token.head in linked
            } | {
                token.head for token in words if token.id in linked
                and any(parent.id == token.head for parent in words)
            }
            if expanded == linked:
                return len(linked) == len(words)
            linked = expanded
    return False


def corroborates_luna_proposal(
    *,
    request: BootstrapSemanticProposalRequestV3,
    proposal: ProviderSemanticProposal,
    corroborating: ProviderSemanticProposal,
    resolve_quote: SpanResolver,
    syntax: tuple[SyntaxSentence, ...] = (),
    source_offset: int = 0,
) -> bool:
    """Match each Luna fact to an independently derived source fact and role binding."""
    if (
        proposal.abstained or corroborating.abstained
        or proposal.corrections or proposal.retractions or proposal.action_states or proposal.identity_operations
        or corroborating.corrections or corroborating.retractions
        or corroborating.action_states or corroborating.identity_operations
        or not proposal.facts or len(proposal.facts) != len(corroborating.facts)
    ):
        return False
    primary_mentions = {mention.local_id: mention for mention in proposal.mentions}
    local_mentions = {mention.local_id: mention for mention in corroborating.mentions}

    def matching_fact(primary: ProviderFact, local: ProviderFact) -> bool:
        if (
            primary.predicate_id != local.predicate_id
            or primary.polarity != local.polarity
            or primary.commitment != local.commitment
            or primary.attributed_to_entity_ref is not None or local.attributed_to_entity_ref is not None
            or primary.temporal_qualifier_quotes or local.temporal_qualifier_quotes
            or primary.object.kind != local.object.kind
            or _quote_coordinates(request, primary.predicate_anchor_quote, resolve_quote)
            != _quote_coordinates(request, local.predicate_anchor_quote, resolve_quote)
        ):
            return False
        primary_subject = primary_mentions[primary.subject_entity_ref]
        local_subject = local_mentions[local.subject_entity_ref]
        if (
            primary_subject.proposed_type != local_subject.proposed_type
            or not _corroborated_subject_span(
                _quote_coordinates(request, primary_subject.mention_quote, resolve_quote),
                _quote_coordinates(request, local_subject.mention_quote, resolve_quote),
                syntax, source_offset,
            )
        ):
            return False
        if isinstance(primary.object, ProviderEntityObject) and isinstance(local.object, ProviderEntityObject):
            primary_value = primary_mentions[primary.object.entity_ref]
            local_value = local_mentions[local.object.entity_ref]
            return (
                primary_value.proposed_type == local_value.proposed_type
                and _quote_coordinates(request, primary_value.mention_quote, resolve_quote)
                == _quote_coordinates(request, local_value.mention_quote, resolve_quote)
            )
        return primary.object == local.object

    try:
        unmatched = list(corroborating.facts)
        for fact in proposal.facts:
            matches = [other for other in unmatched if matching_fact(fact, other)]
            if len(matches) != 1:
                return False
            unmatched.remove(matches[0])
        return not unmatched
    except (KeyError, TypeError, ValueError):
        return False

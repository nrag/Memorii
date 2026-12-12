"""Bounded diagnostic projection of a producer proposal, independent of admission."""

from __future__ import annotations

from collections.abc import Iterator
from itertools import islice

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    NominationAnchor,
    NominationRole,
    SourceDiagnostics,
)
from memorii.core.semantic_ingestion.contracts import ProviderEntityObject, ProviderFact, ProviderSemanticProposal

_Range = tuple[int, int] | None
_MAX_ANCHORS = 512


def _unique(text: str, quote: str, bounds: _Range) -> _Range:
    if bounds is None or not quote:
        return None
    start, end = bounds
    offset = text.find(quote, start, end)
    if offset == -1 or text.find(quote, offset + 1, end) != -1:
        return None
    return offset, offset + len(quote)


def _anchors(proposal: ProviderSemanticProposal, text: str) -> Iterator[NominationAnchor]:
    source = (0, len(text))
    mentions: dict[str, _Range] = {}

    def anchor(member: str, role: NominationRole, span: _Range) -> NominationAnchor:
        if span is None:
            return NominationAnchor(member_id=member, role=role)
        return NominationAnchor(member_id=member, role=role, start=span[0], end=span[1])

    def referenced(member: str, role: NominationRole, ref: str, assertion: _Range) -> NominationAnchor:
        span = mentions.get(ref)
        if assertion is None or span is None or not assertion[0] <= span[0] < span[1] <= assertion[1]:
            span = None
        return anchor(member, role, span)

    def fact_roles(member: str, fact: ProviderFact, context: _Range) -> Iterator[NominationAnchor]:
        assertion = _unique(text, fact.assertion_quote, context)
        yield anchor(member, "assertion", assertion)
        yield anchor(member, "predicate", _unique(text, fact.predicate_anchor_quote, assertion))
        yield referenced(member, "subject", fact.subject_entity_ref, assertion)
        if isinstance(fact.object, ProviderEntityObject):
            yield referenced(member, "object", fact.object.entity_ref, assertion)
        else:
            yield anchor(member, "literal", _unique(text, fact.object.canonical_value, assertion))
        if fact.attributed_to_entity_ref is not None:
            yield referenced(member, "attribution", fact.attributed_to_entity_ref, assertion)
        for temporal in fact.temporal_qualifier_quotes:
            yield anchor(member, "temporal", _unique(text, temporal, assertion))

    for mention in proposal.mentions:
        context = _unique(text, mention.mention_context_quote, source)
        span = _unique(text, mention.mention_quote, context)
        mentions[mention.local_id] = span
        yield anchor(mention.local_id, "mention", span)
    for fact in proposal.facts:
        yield from fact_roles(fact.local_id, fact, source)
    for action in proposal.action_states:
        assertion = _unique(text, action.assertion_quote, source)
        yield anchor(action.local_id, "assertion", assertion)
        yield anchor(action.local_id, "action", _unique(text, action.action_anchor_quote, assertion))
        yield anchor(action.local_id, "state", _unique(text, action.state_anchor_quote, assertion))
        if action.execution_branch_anchor_quote:
            yield anchor(action.local_id, "branch", _unique(text, action.execution_branch_anchor_quote, assertion))
        for binding in action.role_bindings:
            for quote in binding.grounding_quotes:
                yield anchor(action.local_id, binding.endpoint_kind, _unique(text, quote, assertion))
        for temporal in action.temporal_qualifier_quotes:
            yield anchor(action.local_id, "temporal", _unique(text, temporal, assertion))
    for correction in proposal.corrections:
        assertion = _unique(text, correction.assertion_quote, source)
        yield anchor(correction.local_id, "correction", _unique(text, correction.correction_anchor_quote, assertion))
        yield from fact_roles(correction.local_id, correction.corrected_fact, assertion)
        yield from fact_roles(correction.local_id, correction.replacement_fact, assertion)
    for retraction in proposal.retractions:
        assertion = _unique(text, retraction.assertion_quote, source)
        yield anchor(retraction.local_id, "retraction", _unique(text, retraction.retraction_anchor_quote, assertion))
        yield from fact_roles(retraction.local_id, retraction.retracted_fact, assertion)
    for identity in proposal.identity_operations:
        assertion = _unique(text, identity.assertion_quote, source)
        yield anchor(identity.local_id, "identity", _unique(text, identity.identity_anchor_quote, assertion))


def with_nominations(diagnostics: SourceDiagnostics, proposal: ProviderSemanticProposal, text: str) -> SourceDiagnostics:
    """Ambiguity preserves the role with no offsets. A truncated trace cannot prove absence."""
    anchors = tuple(islice(_anchors(proposal, text), _MAX_ANCHORS + 1))
    if len(anchors) > _MAX_ANCHORS:
        return diagnostics.model_copy(update={"prebinding": "coverage_limit"})
    partial = any(item.start is None for item in anchors) or any(item.stage == "transport" for item in diagnostics.members)
    return diagnostics.model_copy(update={"prebinding": "partial" if partial else "available", "nominations": anchors})

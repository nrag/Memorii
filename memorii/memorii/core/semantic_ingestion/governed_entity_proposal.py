"""Produce native V3 candidates from authorized direct entity statements."""

from __future__ import annotations

from memorii.core.memory_evolution.directory_source import VerifiedOwnershipSource
from memorii.core.memory_evolution.governed_entity_statements import governed_entity_statements
from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    ProviderEntityObject,
    ProviderFact,
    ProviderLiteralObject,
    ProviderMention,
    ProviderSemanticProposal,
)


def propose_governed_entities(
    request: BootstrapSemanticProposalRequestV3, source: VerifiedOwnershipSource,
) -> ProviderSemanticProposal | None:
    statements = governed_entity_statements(source)
    if not statements:
        return None
    if request.predicate_catalog.vocabulary_namespace != "memorii.governed_semantic_inputs":
        raise ValueError("governed entity proposal requires its installed catalog")
    segment = request.segment
    route = segment.bootstrap_projection.bootstrap_route
    subject = statements[0].subject
    subject_context = statements[0].subject_context
    mentions = [ProviderMention(
        local_id="subject", mention_quote=subject.quote, mention_context_quote=subject_context,
        proposed_type="ProjectId" if subject.subject.kind == "project" else "ServiceId",
    )]
    facts: list[ProviderFact] = []
    for statement in statements:
        statement_start = source.text.index(statement.assertion)
        anchor_start = statement_start + statement.assertion.index(statement.anchor)
        if not route.unicode_scalar_start <= anchor_start < route.unicode_scalar_end:
            continue
        predicate = statement.predicate_id
        if predicate == "entity_type":
            value: ProviderLiteralObject | ProviderEntityObject = ProviderLiteralObject(
                literal_type="text", canonical_value=statement.object_text,
            )
        else:
            object_ref = f"object:{predicate}"
            mentions.append(ProviderMention(
                local_id=object_ref, mention_quote=statement.object_text, mention_context_quote=statement.assertion,
                proposed_type="ProjectId" if predicate == "split_from" else "PersonName",
            ))
            value = ProviderEntityObject(entity_ref=object_ref)
        facts.append(ProviderFact(
            local_id=predicate, predicate_id=predicate, subject_entity_ref="subject", object=value,
            assertion_quote=statement.assertion, predicate_anchor_quote=statement.anchor,
            polarity="positive", commitment="asserted",
        ))
    if not facts:
        return ProviderSemanticProposal(abstained=True)
    return ProviderSemanticProposal(mentions=tuple(mentions), facts=tuple(facts), abstained=False)

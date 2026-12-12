"""Convert the open-label few-shot graph into typed, unverified proposals."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.semantic_ingestion.contracts import (
    ProviderActionRoleBinding,
    ProviderActionState,
    ProviderCorrection,
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderRetraction,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.open_graph_proposals import OpenGraphRejectedMember

_Quote = Annotated[str, Field(min_length=1, max_length=1024)]
_Identifier = Annotated[str, Field(min_length=1, max_length=128)]


class _StrictActionRole(BaseModel):
    label: _Identifier
    endpoint_kind: Literal["actor", "object"]
    mention_ids: list[_Identifier] = Field(max_length=16)
    grounding_quotes: list[_Quote] = Field(max_length=16)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _StrictAction(BaseModel):
    id: _Identifier
    logical_action_id: _Identifier
    action_anchor_quote: _Quote
    assertion_quote: _Quote
    state_label: _Identifier
    state_anchor_quote: _Quote
    roles: list[_StrictActionRole] = Field(max_length=16)
    temporal_quotes: list[_Quote] = Field(max_length=16)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _StrictRelationship(BaseModel):
    id: _Identifier
    label: _Identifier
    subject_id: _Identifier
    object_id: _Identifier
    assertion_quote: _Quote
    anchor_quote: _Quote
    polarity: Literal["positive", "negative"]
    commitment: Literal["asserted", "believed", "reported", "quoted", "questioned", "instructed", "hypothetical"]
    attributed_to_id: _Identifier | None
    temporal_quotes: list[_Quote] = Field(max_length=16)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _StrictCorrection(BaseModel):
    id: _Identifier
    assertion_quote: _Quote
    anchor_quote: _Quote
    corrected: _StrictRelationship
    replacement: _StrictRelationship
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _StrictRetraction(BaseModel):
    id: _Identifier
    assertion_quote: _Quote
    anchor_quote: _Quote
    retracted: _StrictRelationship
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _Entity(BaseModel):
    id: int = Field(ge=1)
    type: str = Field(min_length=1, max_length=1024)
    quote: str = Field(min_length=1, max_length=1024)
    occurrence: int = Field(ge=1)
    state: str = Field(min_length=1, max_length=1024)
    state_anchor: _Quote | None
    state_evidence: _Quote | None
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _Relation(BaseModel):
    predicate: str = Field(min_length=1, max_length=1024)
    subject_id: int = Field(ge=1)
    object_id: int = Field(ge=1)
    evidence: str = Field(min_length=1, max_length=1024)
    anchor: str = Field(min_length=1, max_length=1024)
    polarity: Literal["positive", "negative"]
    commitment: Literal["asserted", "believed", "reported", "quoted", "questioned", "instructed", "hypothetical"]
    attributed_to_id: Annotated[int, Field(ge=1)] | None
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _Graph(BaseModel):
    entities: list[_Entity] = Field(max_length=64)
    relationships: list[_Relation] = Field(max_length=64)
    action_states: list[_StrictAction] = Field(max_length=64)
    corrections: list[_StrictCorrection] = Field(max_length=64)
    retractions: list[_StrictRetraction] = Field(max_length=64)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


def _occurrence_context(source: str, quote: str, occurrence: int) -> str | None:
    hits = tuple(re.finditer(re.escape(quote), source))
    if occurrence > len(hits):
        return None
    match = hits[occurrence - 1]
    def unique(value: str) -> bool:
        found = source.find(value)
        quoted = value.find(quote)
        return (found >= 0 and source.find(value, found + 1) < 0 and quoted >= 0
                and value.find(quote, quoted + 1) < 0)
    # Expanding on either side permits repeated mentions without inventing a
    # source offset or including the same mention twice in the context.
    for extra in range(len(source) + 1):
        for start, end in ((max(0, match.start() - extra), match.end()),
                           (match.start(), min(len(source), match.end() + extra))):
            context = source[start:end]
            if unique(context):
                return context
    return None


def fewshot_graph_candidate(response_text: str, *, source: str,
                            received: Callable[[BaseModel], None] | None = None):
    """Return typed proposals and per-member source failures, without gold labels."""
    graph = _Graph.model_validate(json.loads(response_text))
    if received is not None:
        received(graph.model_copy(deep=True))
    if len({item.id for item in graph.entities}) != len(graph.entities):
        raise ValueError("Luna graph contains duplicate entity IDs")
    if any(not role.mention_ids or len(role.mention_ids) != len(role.grounding_quotes)
           for action in graph.action_states for role in action.roles):
        raise ValueError("action roles need paired participants and grounding")
    mentions = []
    actions = []
    rejected = []
    for entity in graph.entities:
        local_id = f"entity:{entity.id}"
        context = _occurrence_context(source, entity.quote, entity.occurrence)
        if context is None:
            rejected.append(OpenGraphRejectedMember("mention", local_id, "invalid_source_evidence"))
            continue
        mentions.append(ProviderMention(local_id=local_id, mention_quote=entity.quote, mention_context_quote=context,
                                        proposed_type=entity.type))
        if entity.state != "none":
            if not entity.state_anchor or not entity.state_evidence:
                rejected.append(OpenGraphRejectedMember("action_state", f"event-state:{entity.id}",
                                                        "invalid_source_evidence"))
            else:
                actions.append(ProviderActionState(local_id=f"event-state:{entity.id}",
                    logical_action_local_id=f"event:{entity.id}", action_anchor_quote=entity.quote,
                    assertion_quote=entity.state_evidence, state_id=entity.state,
                    state_anchor_quote=entity.state_anchor, role_bindings=()))
    def entity_id(value: int | str) -> str:
        return f"entity:{value}" if str(value).isdigit() else str(value)
    def fact(item, local_id: str) -> ProviderFact:
        return ProviderFact(local_id=local_id, predicate_id=item.predicate, subject_entity_ref=entity_id(item.subject_id),
            object=ProviderEntityObject(entity_ref=entity_id(item.object_id)), assertion_quote=item.evidence,
            predicate_anchor_quote=item.anchor, polarity=item.polarity, commitment=item.commitment,
            attributed_to_entity_ref=(entity_id(item.attributed_to_id) if item.attributed_to_id is not None else None))
    facts = tuple(fact(item, f"relationship:{index}") for index, item in enumerate(graph.relationships, 1))
    for item in graph.action_states:
        actions.append(ProviderActionState(local_id=item.id, logical_action_local_id=item.logical_action_id,
            action_anchor_quote=item.action_anchor_quote, assertion_quote=item.assertion_quote, state_id=item.state_label,
            state_anchor_quote=item.state_anchor_quote, role_bindings=tuple(ProviderActionRoleBinding(
                role_id=role.label, endpoint_kind=role.endpoint_kind, entity_refs=tuple(entity_id(x) for x in role.mention_ids),
                grounding_quotes=tuple(role.grounding_quotes)) for role in item.roles),
            temporal_qualifier_quotes=tuple(item.temporal_quotes)))
    def legacy_fact(item) -> ProviderFact:
        return ProviderFact(local_id=item.id, predicate_id=item.label, subject_entity_ref=entity_id(item.subject_id),
            object=ProviderEntityObject(entity_ref=entity_id(item.object_id)), assertion_quote=item.assertion_quote,
            predicate_anchor_quote=item.anchor_quote, polarity=item.polarity, commitment=item.commitment,
            attributed_to_entity_ref=(entity_id(item.attributed_to_id) if item.attributed_to_id is not None else None),
            temporal_qualifier_quotes=tuple(item.temporal_quotes))
    corrections = tuple(ProviderCorrection(local_id=item.id, assertion_quote=item.assertion_quote,
        correction_anchor_quote=item.anchor_quote, corrected_fact=legacy_fact(item.corrected),
        replacement_fact=legacy_fact(item.replacement)) for item in graph.corrections)
    retractions = tuple(ProviderRetraction(local_id=item.id, assertion_quote=item.assertion_quote,
        retraction_anchor_quote=item.anchor_quote, retracted_fact=legacy_fact(item.retracted)) for item in graph.retractions)
    proposal = ProviderSemanticProposal(mentions=tuple(mentions), facts=facts, action_states=tuple(actions),
        corrections=corrections, retractions=retractions,
        abstained=not (mentions or facts or actions or corrections or retractions))
    return proposal, tuple(rejected)

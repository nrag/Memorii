"""Registered, source-bound mention and relationship discovery prompts."""

from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.prompts.models import RenderedPrompt
from memorii.core.prompts.registry import PromptRegistry, RegisteredPromptContract
from memorii.core.prompts.render import PromptRenderer, redact_variables
from memorii.core.prompts.runtime_manifest import PromptOwner
from memorii.core.semantic_ingestion.belief_entity_contracts import Modality, Polarity
from memorii.core.semantic_ingestion.context_prompts import _decode


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class CatalogueMention(_Strict):
    quote: str = Field(min_length=1, max_length=1024)
    occurrence: int = Field(ge=1)
    label: str | None = Field(max_length=160)


class CatalogueReply(_Strict):
    mentions: list[CatalogueMention] = Field(max_length=64)


class Link(_Strict):
    subject: int = Field(ge=1, le=64)
    object: int = Field(ge=1, le=64)
    predicate: str = Field(min_length=1, max_length=160)
    evidence: str = Field(min_length=1, max_length=4096)
    occurrence: int = Field(ge=1)
    polarity: Polarity
    modality: Modality
    attribution: int | None = Field(ge=1, le=64)


class LinkReply(_Strict):
    relationships: list[Link] = Field(max_length=48)


def relationship_contract(stage: str) -> RegisteredPromptContract:
    refs = {"catalogue": ("mention_catalogue:v1", CatalogueReply),
            "links": ("catalogue_relationships:v1", LinkReply)}
    if stage not in refs:
        raise ValueError("unsupported relationship stage")
    ref, model = refs[stage]
    return PromptRegistry().load(ref, owner=PromptOwner.STANZA_ONLY_LUNA_TRANSPORT, output_model=model)


def render_relationship(stage: str, observation: dict[str, object]) -> RenderedPrompt:
    contract = relationship_contract(stage)
    variables: dict[str, object] = {"observation": observation}
    policy = contract.runtime_registration.visibility_policy
    if redact_variables(variables=variables, policy=contract.redaction,
                        forbidden_input_fields=set(policy.forbidden_input_fields)) != variables:
        raise ValueError("observation changes under prompt sanitization")
    rendered = PromptRenderer().render(contract=contract, variables=variables)
    if json.loads(rendered.user) != observation:
        raise ValueError("rendered observation changed")
    return rendered


def parse_catalogue(text: str) -> CatalogueReply:
    return CatalogueReply.model_validate(_decode(text))


def parse_links(text: str) -> LinkReply:
    return LinkReply.model_validate(_decode(text))

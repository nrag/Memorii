"""Registered contextual prompts and strict review response codecs."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from memorii.core.prompts.models import RenderedPrompt
from memorii.core.prompts.registry import PromptRegistry, RegisteredPromptContract
from memorii.core.prompts.render import PromptRenderer, redact_variables
from memorii.core.prompts.runtime_manifest import PromptOwner
from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import _Graph
from memorii.core.semantic_ingestion.statement_extraction import MentionSuggestion, _check_catalogue

VERIFICATION_STAGES = ("verify", "verify_typed")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class SchemaHint(_Strict):
    name: str = Field(min_length=1, max_length=160)
    type_label: str | None = Field(max_length=160)
    predicates: tuple[str, ...] = Field(max_length=8)

    @field_validator("name", "type_label")
    @classmethod
    def nonblank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("blank hint")
        return value

    @field_validator("predicates")
    @classmethod
    def valid_predicates(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not item.strip() or len(item) > 160 for item in value):
            raise ValueError("invalid predicate hint")
        return value


class EntityNormalization(_Strict):
    index: int = Field(ge=1, le=64)
    label: str | None = Field(max_length=160)


class RelationshipNormalization(EntityNormalization):
    reverse: bool


class Normalization(_Strict):
    entities: list[EntityNormalization] = Field(max_length=64)
    relationships: list[RelationshipNormalization] = Field(max_length=64)


class VerificationDecision(_Strict):
    index: int = Field(ge=1, le=64)
    verdict: Literal["supported", "unsupported", "contradicted", "insufficient"]
    evidence: str | None = Field(max_length=4096)
    grounding: bool
    direction: bool
    meaning: bool
    force: bool
    attribution: bool
    identity: bool
    temporal: bool
    conflict: bool


class Verification(_Strict):
    decisions: list[VerificationDecision] = Field(max_length=64)


def context_contract(stage: str) -> RegisteredPromptContract:
    refs = {
        "phrases": ("source_phrase_graph:v1", _Graph),
        "normalize": ("contextual_normalization:v1", Normalization),
        "verify": ("contextual_verification:v1", Verification),
        "verify_typed": ("schema_verification:v1", Verification),
    }
    if stage not in refs:
        raise ValueError("unsupported contextual stage")
    ref, model = refs[stage]
    return PromptRegistry().load(ref, owner=PromptOwner.STANZA_ONLY_LUNA_TRANSPORT, output_model=model)


def _render(stage: str, observation: dict[str, object]) -> RenderedPrompt:
    contract = context_contract(stage)
    variables: dict[str, object] = {"observation": observation}
    policy = contract.runtime_registration.visibility_policy
    if redact_variables(variables=variables, policy=contract.redaction,
                        forbidden_input_fields=set(policy.forbidden_input_fields)) != variables:
        raise ValueError("observation changes under prompt sanitization")
    rendered = PromptRenderer().render(contract=contract, variables=variables)
    if json.loads(rendered.user) != observation:
        raise ValueError("rendered observation changed")
    return rendered


def render_phrases(source: str, suggestions: tuple[MentionSuggestion, ...],
                   hints: tuple[SchemaHint, ...]) -> RenderedPrompt:
    _check_catalogue(suggestions, source)
    if len(hints) > 24 or any(not isinstance(hint, SchemaHint) for hint in hints):
        raise ValueError("invalid context hints")
    return _render("phrases", {
        "source_text": source,
        "suggestions": [{"quote": item.quote, "occurrence": item.occurrence} for item in suggestions],
        "context": [hint.model_dump(mode="json") for hint in hints],
    })


def render_review(stage: str, observation: dict[str, object]) -> RenderedPrompt:
    if stage not in ("normalize", *VERIFICATION_STAGES):
        raise ValueError("unsupported review stage")
    rendered = _render(stage, observation)
    if stage == "verify_typed":
        rows = observation["relationships"]
        if not isinstance(rows, list):
            raise ValueError("expected typed relationships")
        ordinals = ("index", "subject_occurrence", "object_occurrence")
        for index, row in enumerate(rows, 1):
            definition = row["definition"]
            if row["index"] != index or any(type(row[key]) is not int for key in ordinals):
                raise ValueError("invalid review index or occurrence")
            if (row["subject_type"] != definition["owner_type"] or row["predicate"] != definition["name"]
                    or row["object_type"] not in definition["targets"]):
                raise ValueError("relationship does not match its directed field")
    return rendered


def _decode(text: str) -> object:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def constant(value: str) -> None:
        raise ValueError("nonfinite JSON number")

    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


def parse_normalization(text: str) -> Normalization:
    return Normalization.model_validate(_decode(text))


def parse_verification(text: str) -> Verification:
    return Verification.model_validate(_decode(text))

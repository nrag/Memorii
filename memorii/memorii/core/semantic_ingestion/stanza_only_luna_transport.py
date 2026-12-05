"""Open-label Luna transport for authenticated Stanza-only source requests.

The result is an unverified proposal. Source-coordinate binding and semantic
promotion belong to the Stanza-only candidate and host publication paths.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from functools import partial
from hashlib import sha256
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from memorii.core.prompts.models import RenderedPrompt
from memorii.core.semantic_ingestion.contracts import (
    ProviderActionRoleBinding,
    ProviderActionState,
    ProviderCorrection,
    ProviderEntityObject,
    ProviderFact,
    ProviderLiteralObject,
    ProviderMention,
    ProviderRetraction,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    ProjectAssertionDispatchResult,
    _completed_output,
    _sdk_failure_outcome,
)
from memorii.core.semantic_ingestion.open_graph_proposals import (
    OpenGraphActionState,
    OpenGraphCorrection,
    OpenGraphLiteral,
    OpenGraphMention,
    OpenGraphRelationship,
    OpenGraphRetraction,
)
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkError,
    OpenAIResponsesSdkFactory,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot import (
    luna_graph_examples,
    render_luna_graph_prompt,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import fewshot_graph_candidate

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1


class _OpenGraphEnvelope(BaseModel):
    """Validate members without requiring every reference to be resolvable."""
    abstained: bool
    mentions: list[OpenGraphMention] = Field(max_length=64)
    relationships: list[OpenGraphRelationship] = Field(max_length=64)
    literals: list[OpenGraphLiteral] = Field(max_length=64)
    action_states: list[OpenGraphActionState] = Field(max_length=64)
    corrections: list[OpenGraphCorrection] = Field(max_length=64)
    retractions: list[OpenGraphRetraction] = Field(max_length=64)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


def _call_responses(create: Callable[..., object], *, model: str, rendered: RenderedPrompt,
                    examples: tuple[dict[str, str], ...]) -> object:
    return create(model=model, input=[
        {"role": "system", "content": rendered.system},
        *examples,
        {"role": "user", "content": [{"type": "input_text", "text": rendered.user}]},
    ], text={"format": {"type": "json_schema", "name": "memorii_open_graph", "strict": True,
                        "schema": rendered.expected_output_schema}}, store=False, background=False,
        service_tier="default", reasoning={"effort": "none"}, max_output_tokens=1000)


def open_graph_candidate(response_text: str) -> ProviderSemanticProposal:
    """Convert a schema-valid model response without making a semantic verdict."""
    parsed = _OpenGraphEnvelope.model_validate(json.loads(response_text))
    members = (*parsed.mentions, *parsed.relationships, *parsed.literals, *parsed.action_states,
               *parsed.corrections, *parsed.retractions)
    nested = (*(item for correction in parsed.corrections for item in (correction.corrected, correction.replacement)),
              *(item.retracted for item in parsed.retractions))
    ids = tuple(item.id for item in (*members, *nested))
    if len(set(ids)) != len(ids) or parsed.abstained != (not members):
        raise ValueError("open graph response has duplicate IDs or inconsistent abstention")
    if parsed.abstained:
        return ProviderSemanticProposal(abstained=True)
    literals = {item.id: item for item in parsed.literals}

    def fact(item: OpenGraphRelationship) -> ProviderFact:
        literal = literals.get(item.object_id)
        return ProviderFact(local_id=item.id, predicate_id=item.label, subject_entity_ref=item.subject_id,
            object=ProviderEntityObject(entity_ref=item.object_id) if literal is None else ProviderLiteralObject(
                literal_type=literal.type_label, canonical_value=literal.canonical_value),
            assertion_quote=item.assertion_quote, predicate_anchor_quote=item.anchor_quote,
            polarity=item.polarity, commitment=item.commitment, attributed_to_entity_ref=item.attributed_to_id,
            temporal_qualifier_quotes=tuple(item.temporal_quotes))

    mentions = tuple(ProviderMention(local_id=item.id, mention_quote=item.quote,
        mention_context_quote=item.context_quote, proposed_type=item.type_label) for item in parsed.mentions)
    mentions += tuple(ProviderMention(local_id=item.id, mention_quote=item.quote,
        mention_context_quote=item.context_quote, proposed_type=None) for item in parsed.literals)
    return ProviderSemanticProposal(mentions=mentions, facts=tuple(fact(item) for item in parsed.relationships),
        action_states=tuple(ProviderActionState(local_id=item.id, logical_action_local_id=item.logical_action_id,
            action_anchor_quote=item.action_anchor_quote, assertion_quote=item.assertion_quote,
            state_id=item.state_label, state_anchor_quote=item.state_anchor_quote,
            role_bindings=tuple(ProviderActionRoleBinding(role_id=role.label, endpoint_kind=role.endpoint_kind,
                entity_refs=tuple(role.mention_ids), grounding_quotes=tuple(role.grounding_quotes)) for role in item.roles),
            temporal_qualifier_quotes=tuple(item.temporal_quotes)) for item in parsed.action_states),
        corrections=tuple(ProviderCorrection(local_id=item.id, assertion_quote=item.assertion_quote,
            correction_anchor_quote=item.anchor_quote, corrected_fact=fact(item.corrected),
            replacement_fact=fact(item.replacement)) for item in parsed.corrections),
        retractions=tuple(ProviderRetraction(local_id=item.id, assertion_quote=item.assertion_quote,
            retraction_anchor_quote=item.anchor_quote, retracted_fact=fact(item.retracted)) for item in parsed.retractions),
        abstained=False)


class StanzaOnlyLunaTransport:
    """One Responses call, with a durable host permit immediately before dispatch."""

    def __init__(self, *, model: str, is_authorized: Callable[[StanzaOnlyRequestV1], bool],
                 credential_resolver: Callable[[], str | None], sdk_factory: OpenAIResponsesSdkFactory | None = None):
        if re.fullmatch(r"[a-zA-Z0-9._:-]{1,80}", model) is None:
            raise ValueError("Luna extraction requires an explicit provider model")
        self._model, self._authorized, self._credentials, self._factory = model, is_authorized, credential_resolver, sdk_factory

    def __call__(self, request: StanzaOnlyRequestV1, *, source_text: str,
                 permit: Callable[[], bool]) -> ProjectAssertionDispatchResult:
        if (request.source_text_digest != sha256(source_text.encode("utf-8")).hexdigest()
                or not self._authorized(request)):
            return ProjectAssertionDispatchResult("denied", dispatched=False)
        api_key = self._credentials()
        if not api_key:
            return ProjectAssertionDispatchResult("unavailable", dispatched=False)
        try:
            examples = luna_graph_examples()
            rendered = render_luna_graph_prompt(source_text)
        except (OSError, TypeError, ValueError, KeyError):
            return ProjectAssertionDispatchResult("unavailable", dispatched=False)
        factory, sdk_error = self._factory, OpenAIResponsesSdkError
        if factory is None:
            try:
                from openai import OpenAI, OpenAIError
            except ImportError:
                return ProjectAssertionDispatchResult("unavailable", dispatched=False)
            factory, sdk_error = partial(OpenAI, base_url="https://api.openai.com/v1"), OpenAIError
        try:
            create: Callable[..., object] = factory(api_key=api_key, timeout=10.0, max_retries=0).responses.create
        except sdk_error:
            return ProjectAssertionDispatchResult("unavailable", dispatched=False)
        if not self._authorized(request) or not permit() or not self._authorized(request):
            return ProjectAssertionDispatchResult("denied", dispatched=False)
        try:
            response = _call_responses(create, model=self._model, rendered=rendered, examples=examples)
        except sdk_error as error:
            if not self._authorized(request):
                return ProjectAssertionDispatchResult("denied", dispatched=True)
            return ProjectAssertionDispatchResult(_sdk_failure_outcome(error), dispatched=True)
        if not self._authorized(request):
            return ProjectAssertionDispatchResult("denied", dispatched=True)
        status = getattr(response, "status", None)
        if not isinstance(status, str):
            return ProjectAssertionDispatchResult("indeterminate", dispatched=True)
        if status in {"failed", "cancelled"}:
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        if status != "completed":
            return ProjectAssertionDispatchResult("indeterminate", dispatched=True)
        output = _completed_output(response)
        if output is None or getattr(response, "model", None) != self._model:
            return ProjectAssertionDispatchResult("rejected", dispatched=True)
        response_text, response_bytes = output
        try:
            proposal, rejected = fewshot_graph_candidate(response_text, source=source_text)
        except (ValueError, TypeError, ValidationError):
            return ProjectAssertionDispatchResult("rejected", dispatched=True)
        return ProjectAssertionDispatchResult("abstained" if proposal.abstained else "accepted", dispatched=True,
                                               proposal=proposal, response_bytes=response_bytes,
                                               rejected_members=rejected)

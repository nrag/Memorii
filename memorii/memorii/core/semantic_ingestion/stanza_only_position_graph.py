"""Strict source-indexed semantic proposal codec."""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.prompts.models import RenderedPrompt
from memorii.core.prompts.registry import PromptRegistry, RegisteredPromptContract
from memorii.core.prompts.render import PromptRenderer, redact_variables
from memorii.core.prompts.runtime_manifest import PromptOwner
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
from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _Range(_Strict):
    start: int
    end: int


_Name = Annotated[str, Field(min_length=1, max_length=128)]


class _Mention(_Strict):
    span: _Range
    type: _Name | None


class _Fact(_Strict):
    subject: int
    object: int
    predicate: _Name
    assertion: _Range
    cue: _Range
    polarity: Literal["positive", "negative"]
    commitment: Literal["asserted", "believed", "reported", "quoted", "questioned", "instructed", "hypothetical"]
    attribution: int | None
    times: list[_Range] = Field(max_length=16)


class _Participant(_Strict):
    mention: int
    grounding: _Range


class _Role(_Strict):
    label: _Name
    endpoint_kind: Literal["actor", "object"]
    participants: list[_Participant] = Field(min_length=1, max_length=16)


class _Action(_Strict):
    logical: int = Field(ge=1, le=64)
    assertion: _Range
    action: _Range
    state: _Name
    state_cue: _Range
    roles: list[_Role] = Field(max_length=16)
    times: list[_Range] = Field(max_length=16)


class _Correction(_Strict):
    assertion: _Range
    cue: _Range
    corrected: _Fact
    replacement: _Fact


class _Retraction(_Strict):
    assertion: _Range
    cue: _Range
    retracted: _Fact


class _Graph(_Strict):
    mentions: list[_Mention] = Field(max_length=64)
    relationships: list[_Fact] = Field(max_length=64)
    action_states: list[_Action] = Field(max_length=64)
    corrections: list[_Correction] = Field(max_length=64)
    retractions: list[_Retraction] = Field(max_length=64)


def position_graph_contract() -> RegisteredPromptContract:
    return PromptRegistry().load(
        "source_position_graph:v1", owner=PromptOwner.STANZA_ONLY_LUNA_TRANSPORT, output_model=_Graph
    )


def render_position_graph_prompt(source: str) -> RenderedPrompt:
    contract = position_graph_contract()
    policy = contract.runtime_registration.visibility_policy

    def checked(value: dict[str, object]) -> None:
        if (
            redact_variables(
                variables=value, policy=contract.redaction, forbidden_input_fields=set(policy.forbidden_input_fields)
            )
            != value
        ):
            raise ValueError("source changes under prompt sanitization")

    checked({"source": source})
    if not source or len(source) > 2048:
        raise ValueError("source length is outside indexed limits")
    starts: list[int] = []
    previous = ""
    for index, char in enumerate(source):
        kind = "word" if unicodedata.category(char)[0] in "LMN" else "space" if char.isspace() else "other"
        if kind != previous or kind == "other":
            starts.append(index)
        previous = kind
    fragments = [[start, source[start:end]] for start, end in zip(starts, [*starts[1:], len(source)], strict=True)]
    if len(fragments) > 512:
        raise ValueError("source has too many fragments")
    variables: dict[str, object] = {"fragments": fragments}
    checked(variables)
    rendered = PromptRenderer().render(contract=contract, variables=variables)
    decoded = json.loads(rendered.user)
    if decoded != fragments or "".join(item[1] for item in decoded) != source:
        raise ValueError("rendered source changed")
    return rendered


@dataclass(frozen=True)
class PositionBindings:
    source_digest: str
    expected: tuple[tuple[str, str, int, int, int, str], ...]
    members: tuple[str, ...]

    def verify(self, candidate: StanzaOnlyCandidateV1) -> bool:
        if candidate.source_text_digest != self.source_digest:
            return False
        rejected = set(candidate.rejected_members)
        if not rejected <= set(self.members):
            return False
        retained = {
            item.local_id
            for group in (
                candidate.proposal.mentions,
                candidate.proposal.facts,
                candidate.proposal.action_states,
                candidate.proposal.corrections,
                candidate.proposal.retractions,
            )
            for item in group
        }
        if retained != set(self.members) - rejected or candidate.proposal.identity_operations:
            return False
        expected = {
            (m, f, o, s + candidate.source_start, e + candidate.source_start, q)
            for m, f, o, s, e, q in self.expected
            if m in retained
        }
        actual = [(q.member_id, q.field, q.ordinal, q.start, q.end, q.quote) for q in candidate.quotes]
        return len(actual) == len(expected) and len(set(actual)) == len(actual) and set(actual) == expected


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


class RejectedPositionGraph(ValueError):
    """An assessed, nonempty graph with no independently usable members."""

    def __init__(self, members: tuple[OpenGraphRejectedMember, ...]) -> None:
        super().__init__("indexed response contains only invalid members")
        self.members = members


def position_graph_candidate(
    response_text: str, *, source: str, received: Callable[[BaseModel], None] | None = None
) -> tuple[ProviderSemanticProposal, tuple[OpenGraphRejectedMember, ...], PositionBindings]:
    if len(response_text.encode("utf-8")) > 65536:
        raise ValueError("indexed response exceeds limit")

    def constant(_: str) -> None:
        raise ValueError("nonfinite JSON number")

    graph = _Graph.model_validate(json.loads(response_text, object_pairs_hook=_pairs, parse_constant=constant))

    def check_names(item: BaseModel) -> None:
        for field, value in item:
            if (
                field in {"type", "predicate", "label", "state"}
                and isinstance(value, str)
                and (not value.strip() or len(value) > 128 or any(unicodedata.category(c) == "Cc" for c in value))
            ):
                raise ValueError("invalid name")
            if isinstance(value, BaseModel):
                check_names(value)
            elif isinstance(value, list):
                for child in value:
                    if isinstance(child, BaseModel):
                        check_names(child)

    check_names(graph)
    if received is not None:
        received(graph.model_copy(deep=True))
    expected: list[tuple[str, str, int, int, int, str]] = []
    rejected: list[OpenGraphRejectedMember] = []
    mentions: list[ProviderMention] = []
    spans: dict[int, _Range] = {}
    facts: list[ProviderFact] = []
    actions: list[ProviderActionState] = []
    corrections: list[ProviderCorrection] = []
    retractions: list[ProviderRetraction] = []

    def bind(member: str, field: str, span: _Range, parent: _Range, ordinal: int = 0) -> str:
        if not (0 <= parent.start <= span.start < span.end <= parent.end <= len(source)):
            raise ValueError("range outside parent")
        value = source[span.start : span.end]
        if (
            not value.strip()
            or source.find(value, parent.start, parent.end) != span.start
            or source.find(value, span.start + 1, parent.end) != -1
        ):
            raise ValueError("ambiguous or blank range")
        expected.append((member, field, ordinal, span.start, span.end, value))
        return value

    whole = _Range(start=0, end=len(source))
    for index, item in enumerate(graph.mentions, 1):
        local = f"entity:{index}"
        checkpoint = len(expected)
        try:
            span = item.span
            if not 0 <= span.start < span.end <= len(source) or not source[span.start : span.end].strip():
                raise ValueError("invalid mention")
            context = None
            for extra in range(len(source) + 1):
                for start, end in (
                    (max(0, span.start - extra), span.end),
                    (span.start, min(len(source), span.end + extra)),
                ):
                    value = source[start:end]
                    quote = source[span.start : span.end]
                    if (
                        source.find(value) == start
                        and source.find(value, start + 1) < 0
                        and value.find(quote) == span.start - start
                        and value.find(quote, span.start - start + 1) < 0
                    ):
                        context = _Range(start=start, end=end)
                        break
                if context is not None:
                    break
            if context is None:
                raise ValueError("ambiguous mention")
            context_quote = bind(local, "mention_context", context, whole)
            quote = bind(local, "mention", span, context)
            mentions.append(
                ProviderMention(
                    local_id=local, mention_quote=quote, mention_context_quote=context_quote, proposed_type=item.type
                )
            )
            spans[index] = span
        except ValueError:
            del expected[checkpoint:]
            rejected.append(OpenGraphRejectedMember("mention", local, "invalid_source_evidence"))

    def fact(item: _Fact, local: str, member: str, parent: _Range) -> ProviderFact:
        assertion = bind(member, f"{local}.assertion", item.assertion, parent)
        cue = bind(member, f"{local}.predicate", item.cue, item.assertion)
        for ref in (item.subject, item.object, item.attribution):
            if ref is not None and (
                ref not in spans or not item.assertion.start <= spans[ref].start < spans[ref].end <= item.assertion.end
            ):
                raise ValueError("unbound participant")
        times = tuple(bind(member, f"{local}.temporal", x, item.assertion, i) for i, x in enumerate(item.times))
        return ProviderFact(
            local_id=local,
            predicate_id=item.predicate,
            subject_entity_ref=f"entity:{item.subject}",
            object=ProviderEntityObject(entity_ref=f"entity:{item.object}"),
            assertion_quote=assertion,
            predicate_anchor_quote=cue,
            polarity=item.polarity,
            commitment=item.commitment,
            attributed_to_entity_ref=f"entity:{item.attribution}" if item.attribution is not None else None,
            temporal_qualifier_quotes=times,
        )

    for items, prefix in (
        (graph.relationships, "relationship"),
        (graph.action_states, "action"),
        (graph.corrections, "correction"),
        (graph.retractions, "retraction"),
    ):
        for index, item in enumerate(items, 1):
            local = f"{prefix}:{index}"
            checkpoint = len(expected)
            try:
                if isinstance(item, _Fact):
                    result = fact(item, local, local, whole)
                elif isinstance(item, _Action):
                    assertion = bind(local, "assertion", item.assertion, whole)
                    action = bind(local, "action", item.action, item.assertion)
                    state = bind(local, "state", item.state_cue, item.assertion)
                    times = tuple(bind(local, "temporal", x, item.assertion, i) for i, x in enumerate(item.times))
                    if len({role.label for role in item.roles}) != len(item.roles):
                        raise ValueError("duplicate role")
                    roles = []
                    for role in item.roles:
                        groundings = []
                        for i, participant in enumerate(role.participants):
                            span = spans.get(participant.mention)
                            if (
                                span is None
                                or not participant.grounding.start <= span.start < span.end <= participant.grounding.end
                            ):
                                raise ValueError("unbound role")
                            groundings.append(
                                bind(local, f"role.{role.label}", participant.grounding, item.assertion, i)
                            )
                        roles.append(
                            ProviderActionRoleBinding(
                                role_id=role.label,
                                endpoint_kind=role.endpoint_kind,
                                entity_refs=tuple(f"entity:{p.mention}" for p in role.participants),
                                grounding_quotes=tuple(groundings),
                            )
                        )
                    result = ProviderActionState(
                        local_id=local,
                        logical_action_local_id=f"event:{item.logical}",
                        assertion_quote=assertion,
                        action_anchor_quote=action,
                        state_id=item.state,
                        state_anchor_quote=state,
                        role_bindings=tuple(roles),
                        temporal_qualifier_quotes=times,
                    )
                else:
                    assertion = bind(local, "assertion", item.assertion, whole)
                    cue = bind(local, prefix, item.cue, item.assertion)
                    if isinstance(item, _Correction):
                        result = ProviderCorrection(
                            local_id=local,
                            assertion_quote=assertion,
                            correction_anchor_quote=cue,
                            corrected_fact=fact(item.corrected, f"{local}:old", local, item.assertion),
                            replacement_fact=fact(item.replacement, f"{local}:new", local, item.assertion),
                        )
                    else:
                        result = ProviderRetraction(
                            local_id=local,
                            assertion_quote=assertion,
                            retraction_anchor_quote=cue,
                            retracted_fact=fact(item.retracted, f"{local}:old", local, item.assertion),
                        )
                if isinstance(result, ProviderFact):
                    facts.append(result)
                elif isinstance(result, ProviderActionState):
                    actions.append(result)
                elif isinstance(result, ProviderCorrection):
                    corrections.append(result)
                else:
                    retractions.append(result)
            except ValueError:
                del expected[checkpoint:]
                rejected.append(
                    OpenGraphRejectedMember(
                        "relationship"
                        if isinstance(item, _Fact)
                        else "action_state"
                        if isinstance(item, _Action)
                        else "correction"
                        if isinstance(item, _Correction)
                        else "retraction",
                        local,
                        "invalid_source_evidence",
                    )
                )

    if rejected and not (mentions or facts or actions or corrections or retractions):
        raise RejectedPositionGraph(tuple(rejected))
    proposal = ProviderSemanticProposal(
        mentions=tuple(mentions),
        facts=tuple(facts),
        action_states=tuple(actions),
        corrections=tuple(corrections),
        retractions=tuple(retractions),
        abstained=not (mentions or facts or actions or corrections or retractions),
    )
    members = tuple(item.local_id for group in (mentions, facts, actions, corrections, retractions) for item in group)
    return (
        proposal,
        tuple(rejected),
        PositionBindings(sha256(source.encode("utf-8")).hexdigest(), tuple(expected), members),
    )

"""Source-bound suggestions and registered prompts for the direct trial."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from hashlib import sha256

from memorii.core.prompts.models import RenderedPrompt
from memorii.core.prompts.registry import PromptRegistry, RegisteredPromptContract
from memorii.core.prompts.render import PromptRenderer, redact_variables
from memorii.core.prompts.runtime_manifest import PromptOwner
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateBatch
from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import _Graph


@dataclass(frozen=True)
class MentionSuggestion:
    id: int
    quote: str
    occurrence: int


def build_suggestions(batch: StanzaCandidateBatch, source: str) -> tuple[MentionSuggestion, ...]:
    if batch.source_digest != sha256(source.encode("utf-8")).hexdigest():
        raise ValueError("candidate batch source mismatch")
    spans: set[tuple[int, int]] = set()
    for mention in batch.proposal.mentions:
        match = re.fullmatch(r"mention:(\d+):(\d+)", mention.local_id)
        if match is None:
            raise ValueError("invalid mention coordinate")
        start, end = map(int, match.groups())
        if (
            not (0 <= start < end <= len(source))
            or source[start:end] != mention.mention_quote
            or not mention.mention_quote.strip()
        ):
            raise ValueError("candidate mention does not match source")
        spans.add((start, end))
    suggestions = []
    for start, end in sorted(spans):
        quote = source[start:end]
        if len(quote) > 1024:
            continue
        hits = tuple(re.finditer(re.escape(quote), source))
        occurrence = next((i for i, hit in enumerate(hits, 1) if hit.start() == start and hit.end() == end), None)
        if occurrence is not None:
            suggestions.append(MentionSuggestion(1001 + len(suggestions), quote, occurrence))
            if len(suggestions) == 64:
                break
    return tuple(suggestions)


def statement_contract(mode: str) -> RegisteredPromptContract:
    refs = {"suggested": "source_mention_graph:v1", "events": "source_event_graph:v1"}
    if mode not in refs:
        raise ValueError("unsupported statement mode")
    return PromptRegistry().load(refs[mode], owner=PromptOwner.STANZA_ONLY_LUNA_TRANSPORT, output_model=_Graph)


def _check_catalogue(suggestions: tuple[MentionSuggestion, ...], source: str | None = None) -> None:
    if len(suggestions) > 64:
        raise ValueError("too many suggestions")
    for index, item in enumerate(suggestions):
        if (
            not isinstance(item, MentionSuggestion)
            or type(item.id) is not int
            or item.id != 1001 + index
            or not isinstance(item.quote, str)
            or not item.quote.strip()
            or len(item.quote) > 1024
            or type(item.occurrence) is not int
            or item.occurrence < 1
        ):
            raise ValueError("invalid suggestion catalogue")
        if source is not None and len(tuple(re.finditer(re.escape(item.quote), source))) < item.occurrence:
            raise ValueError("suggestion does not match source")


def render_statement_prompt(mode: str, source: str, suggestions: tuple[MentionSuggestion, ...]) -> RenderedPrompt:
    contract = statement_contract(mode)
    policy = contract.runtime_registration.visibility_policy

    def check(value: dict[str, object]) -> None:
        if (
            redact_variables(
                variables=value, policy=contract.redaction, forbidden_input_fields=set(policy.forbidden_input_fields)
            )
            != value
        ):
            raise ValueError("source changes under prompt sanitization")

    check({"source_text": source})
    _check_catalogue(suggestions, source)
    observation = {
        "source_text": source,
        "suggestions": [{"id": item.id, "quote": item.quote, "occurrence": item.occurrence} for item in suggestions],
    }
    variables: dict[str, object] = {"observation": observation}
    check(variables)
    rendered = PromptRenderer().render(contract=contract, variables=variables)
    if json.loads(rendered.user) != observation:
        raise ValueError("rendered observation changed")
    return rendered


def validate_literal_graph(response_text: str) -> _Graph:


    def pairs(values: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in values:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def constant(value: str) -> None:
        raise ValueError("nonfinite JSON number")

    return _Graph.model_validate(json.loads(response_text, object_pairs_hook=pairs, parse_constant=constant))


def validate_suggestions(response_text: str, suggestions: tuple[MentionSuggestion, ...]) -> None:
    _check_catalogue(suggestions)
    graph = validate_literal_graph(response_text)
    catalogue = {item.id: item for item in suggestions}
    for entity in graph.entities:
        if 1001 <= entity.id <= 1064:
            item = catalogue.get(entity.id)
            if item is None or (entity.quote, entity.occurrence) != (item.quote, item.occurrence):
                raise ValueError("invalid reserved suggestion binding")
    # Reserved references are never valid without a corresponding catalogue entry.
    refs = [
        ref
        for relation in graph.relationships
        for ref in (relation.subject_id, relation.object_id, relation.attributed_to_id)
        if ref is not None
    ]
    refs += [
        int(ref)
        for action in graph.action_states
        for role in action.roles
        for ref in role.mention_ids
        if ref.isdecimal()
    ]
    facts = [fact for change in graph.corrections for fact in (change.corrected, change.replacement)]
    facts.extend(change.retracted for change in graph.retractions)
    for fact in facts:
        refs.extend(
            int(ref)
            for ref in (fact.subject_id, fact.object_id, fact.attributed_to_id)
            if ref is not None and ref.isdecimal()
        )
    if any(1001 <= ref <= 1064 and ref not in catalogue for ref in refs):
        raise ValueError("unknown reserved suggestion reference")

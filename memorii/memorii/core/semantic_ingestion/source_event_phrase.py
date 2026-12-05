"""Source-bound event phrases from explicitly selected language data.

This class-level evidence does not authorize graph writes. The existing event
observation and both original analyzer trees must be independently replayed.
"""
from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.contracts import PreparedSource, _ContentAddressedContract
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_event_observation import (
    EventSourceSpan,
    SourceEventObservation,
    SourceEventSelection,
    SourceEventState,
    observe_source_event,
)


class EventMorphologyStatePatternV1(BaseModel):
    """A pack's conjunctive event-head features, not an inferred default."""

    state: str = Field(min_length=1, max_length=128)
    required_features: tuple[tuple[str, str], ...] = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def canonical(self) -> Self:
        if (self.required_features != tuple(sorted(set(self.required_features)))
                or any(not key or not value for key, value in self.required_features)):
            raise ValueError("event state features must be nonempty, ordered and unique")
        return self


class EventPhraseLanePolicyV1(BaseModel):
    """Pack-selected subtree dependencies and optional explicit aspect rules."""

    phrase_dependencies: tuple[str, ...] = Field(min_length=1)
    morphology_states: tuple[EventMorphologyStatePatternV1, ...] = ()
    max_phrase_tokens: int = Field(ge=1, le=128)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def canonical(self) -> Self:
        if (self.phrase_dependencies != tuple(sorted(set(self.phrase_dependencies)))
                or any(not item for item in self.phrase_dependencies)):
            raise ValueError("event phrase dependencies must be nonempty, ordered and unique")
        return self


class SourceEventPhrasePolicyV1(_ContentAddressedContract):
    schema_version: Literal[1]
    event_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    stanza: EventPhraseLanePolicyV1
    spacy: EventPhraseLanePolicyV1
    policy_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-phrase-policy.v1"
    _digest_field = "policy_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=1, **values)


class SourceEventPhraseObservationV1(_ContentAddressedContract):
    """Keep the predicate anchor separate from the complete source phrase."""

    schema_version: Literal[1]
    source_observation: SourceEventObservation
    phrase_policy_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    phrase: EventSourceSpan
    state: SourceEventState | None
    observation_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-phrase-observation.v1"
    _digest_field = "observation_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def contains_anchor(self) -> Self:
        anchor = self.source_observation.event
        assertion = self.source_observation.assertion
        if not (assertion.start <= self.phrase.start <= anchor.start < anchor.end <= self.phrase.end <= assertion.end):
            raise ValueError("event phrase must contain its source-bound predicate")
        return self


def _phrase_for_lane(*, analysis, event: EventSourceSpan, text: str, policy: EventPhraseLanePolicyV1):
    tokens = analysis.tokens
    matches = [token for token in tokens if (token.source_span.projection_span.start,
               token.source_span.projection_span.end) == (event.start, event.end)]
    if len(matches) != 1:
        return None
    head, = matches
    arcs = tuple(arc for arc in analysis.dependencies if not arc.enhanced)
    included = {head.token_id}
    pending = [head.token_id]
    while pending:
        parent = pending.pop()
        children = [arc.dependent_token_id for arc in arcs if arc.governor_token_id == parent
                    and arc.relation in policy.phrase_dependencies and arc.dependent_token_id not in included]
        included.update(children)
        if len(included) > policy.max_phrase_tokens:
            return None
        pending.extend(children)
    ordered = [token for token in tokens if token.token_id in included]
    if len(ordered) != len(included) or not ordered or ordered[0].token_id != head.token_id:
        return None
    spans = [item.source_span.projection_span for item in ordered]
    if any(any(not char.isspace() for char in text[left.end:right.start])
           for left, right in zip(spans, spans[1:], strict=False)):
        return None
    start, end = spans[0].start, spans[-1].end
    phrase = EventSourceSpan(start=start, end=end, quote=text[start:end])
    features = {(item.name, item.value) for item in head.morphological_features}
    labels = {item.state for item in policy.morphology_states if set(item.required_features).issubset(features)}
    morphology_state = (SourceEventState(state=next(iter(labels)), marker=event) if len(labels) == 1 else None)
    # Multiple matching interpretations are ambiguous, even if one other lane
    # produced a state. The caller must withhold the state entirely.
    return phrase, morphology_state, len(labels) > 1


def observe_source_event_phrase(
    *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, selection: SourceEventSelection, policy: SourceEventPhrasePolicyV1,
) -> SourceEventPhraseObservationV1 | None:
    """Return only the phrase and state independently agreed by both lanes."""
    policy = SourceEventPhrasePolicyV1.model_validate(policy.model_dump(mode="python"))
    if policy.event_selection_digest != selection.selection_digest:
        raise ValueError("event phrase policy is bound to another source selection")
    event = observe_source_event(source=source, bundle=bundle, selection=selection)
    if event is None:
        return None
    first = _phrase_for_lane(analysis=bundle.stanza.analysis, event=event.event, text=source.semantic_text,
                             policy=policy.stanza)
    second = _phrase_for_lane(analysis=bundle.spacy.analysis, event=event.event, text=source.semantic_text,
                              policy=policy.spacy)
    if first is None or second is None or first[0] != second[0]:
        return None
    morphology_state = first[1] if not first[2] and not second[2] and first[1] == second[1] else None
    state = event.state
    if (first[2] or second[2] or first[1] != second[1]
            or state is not None and morphology_state is not None and state != morphology_state):
        state = None
    elif state is None:
        state = morphology_state
    return SourceEventPhraseObservationV1.create(source_observation=event, phrase_policy_digest=policy.policy_digest,
                                                  phrase=first[0], state=state)

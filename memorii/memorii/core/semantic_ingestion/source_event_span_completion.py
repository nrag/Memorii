"""Opt-in source-event phrases and independently assessed completion candidates.

This capability is not enrolled by the runtime or authorized for persistence.
Its pack data specifies analyzer syntax and morphology; a separately selected
source-only semantic assessor must agree before a completed event is proposed.
"""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
from importlib.resources import files
from typing import Literal, Protocol, Self
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.contracts import PreparedSource, _ContentAddressedContract
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_event_observation import (
    EventSourceSpan,
    SourceEventObservation,
    SourceEventSelection,
    qualifies_source_event,
)

_Source = PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4
_Feature = tuple[str, str]


def event_span_completion_component_fingerprint() -> str:
    root = files("memorii.core.semantic_ingestion")
    digest = sha256(b"memorii.semantic-ingestion.event-span-completion-components.v1\0")
    for name in ("source_event_observation.py", "source_event_span_completion.py"):
        digest.update(name.encode("utf-8"))
        digest.update(sha256(root.joinpath(name).read_bytes()).digest())
    return digest.hexdigest()


class EventPhraseLanePolicy(BaseModel):
    """Language-pack dependency labels for the event's source phrase."""

    head_dependencies: tuple[str, ...] = Field(min_length=1)
    descendant_dependencies: tuple[str, ...] = ()
    require_attachment: bool = True
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _canonical(self) -> Self:
        for labels in (self.head_dependencies, self.descendant_dependencies):
            if labels != tuple(sorted(set(labels))) or any(not value for value in labels):
                raise ValueError("event phrase dependencies must be sorted and unique")
        return self


class EventCompletionExclusion(BaseModel):
    """Pack-defined head/child syntax that defeats a completion inference."""

    head_features: tuple[_Feature, ...] = ()
    child_dependencies: tuple[str, ...] = ()
    child_lemmas: tuple[str, ...] = ()
    child_pos: tuple[str, ...] = ()
    child_features: tuple[_Feature, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _canonical(self) -> Self:
        values = (self.head_features, self.child_dependencies, self.child_lemmas, self.child_pos, self.child_features)
        if not any(values) or any(value != tuple(sorted(set(value))) for value in values):
            raise ValueError("event completion exclusions must be nonempty, sorted and unique")
        if (any(not key or not value for key, value in (*self.head_features, *self.child_features))
                or any(not value for value in (*self.child_dependencies, *self.child_pos))
                or any(not value or normalize("NFC", value).casefold() != value for value in self.child_lemmas)):
            raise ValueError("event completion exclusion contains invalid values")
        return self


class EventCompletionLanePolicy(BaseModel):
    """Required and excluded syntax; these are never proof of completion alone."""

    required_head_features: tuple[_Feature, ...] = Field(min_length=1)
    forbidden_lemmas: tuple[str, ...] = Field(min_length=1)
    exclusions: tuple[EventCompletionExclusion, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _canonical(self) -> Self:
        if (self.required_head_features != tuple(sorted(set(self.required_head_features)))
                or self.forbidden_lemmas != tuple(sorted(set(self.forbidden_lemmas)))
                or any(not key or not value for key, value in self.required_head_features)
                or any(not value or normalize("NFC", value).casefold() != value for value in self.forbidden_lemmas)):
            raise ValueError("event completion policy must be canonical")
        return self


class EventSpanCompletionSelectionV1(_ContentAddressedContract):
    """An explicit grammar and independent source-only semantic model.

    The host-provided semantic fingerprint must cover model assets, runtime,
    language-specific hypothesis templates, thresholds and output mapping.
    """

    schema_version: Literal[1]
    source_event_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    semantic_model_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    component_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    stanza_phrase: EventPhraseLanePolicy
    spacy_phrase: EventPhraseLanePolicy
    stanza_completion: EventCompletionLanePolicy
    spacy_completion: EventCompletionLanePolicy
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-span-completion-selection.v1"
    _digest_field = "selection_digest"

    @classmethod
    def create(cls, **values: object) -> EventSpanCompletionSelectionV1:
        return super().create(schema_version=1, component_fingerprint=event_span_completion_component_fingerprint(), **values)


class EventPhraseObservationV1(_ContentAddressedContract):
    """A phrase span distinct from the exact predicate-head span."""

    schema_version: Literal[1]
    source_event: SourceEventObservation
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    event_head: EventSourceSpan
    event_phrase: EventSourceSpan
    observation_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-phrase-observation.v1"
    _digest_field = "observation_digest"

    @classmethod
    def create(cls, **values: object) -> EventPhraseObservationV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        if (self.event_head != self.source_event.event
                or not self.source_event.assertion.start <= self.event_phrase.start <= self.event_head.start
                or not self.event_head.end <= self.event_phrase.end <= self.source_event.assertion.end):
            raise ValueError("event phrase does not contain its exact source event head")
        return self


class EventRealizationAssessmentV1(_ContentAddressedContract):
    """Typed output of the selected independent source-only semantic assessor."""

    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_id: str = Field(min_length=1)
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    semantic_model_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    event_head: EventSourceSpan
    event_phrase: EventSourceSpan
    assertion: EventSourceSpan
    outcome: Literal["completed", "not_completed", "unknown"]
    assessment_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.event-realization-assessment.v1"
    _digest_field = "assessment_digest"

    @classmethod
    def create(cls, **values: object) -> EventRealizationAssessmentV1:
        return super().create(schema_version=1, **values)


class EventRealizationAssessor(Protocol):
    def __call__(
        self, *, source_text: str, phrase: EventPhraseObservationV1,
        selection: EventSpanCompletionSelectionV1,
    ) -> EventRealizationAssessmentV1 | None: ...


class SourceCompletedEventV1(_ContentAddressedContract):
    """A source-attributed completion candidate, not an execution action."""

    schema_version: Literal[1]
    phrase: EventPhraseObservationV1
    assessment: EventRealizationAssessmentV1
    candidate_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-completed-event.v1"
    _digest_field = "candidate_digest"

    @classmethod
    def create(cls, **values: object) -> SourceCompletedEventV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _binding(self) -> Self:
        source = self.phrase.source_event
        assessment = self.assessment
        if (assessment.outcome != "completed" or assessment.selection_digest != self.phrase.selection_digest
                or (assessment.source_id, assessment.source_digest, assessment.preparation_fingerprint,
                    assessment.segment_id) != (source.source_id, source.source_digest, source.preparation_fingerprint,
                                               source.segment_id)
                or (assessment.event_head, assessment.event_phrase, assessment.assertion)
                != (self.phrase.event_head, self.phrase.event_phrase, source.assertion)):
            raise ValueError("completion assessment is foreign to its source event")
        return self


def _head_and_children(raw, event: EventSourceSpan):
    tokens = {item.token_id: item for item in raw.analysis.tokens}
    heads = tuple(item for item in tokens.values()
                  if (item.source_span.projection_span.start, item.source_span.projection_span.end, item.surface_text)
                  == (event.start, event.end, event.quote))
    if len(heads) != 1:
        return None
    return heads[0], tokens, tuple(arc for arc in raw.analysis.dependencies if not arc.enhanced)


def _phrase_span(raw, *, source_text: str, event: EventSourceSpan, policy: EventPhraseLanePolicy):
    data = _head_and_children(raw, event)
    if data is None:
        return None
    head, tokens, arcs = data
    selected = {head.token_id}
    first = [arc.dependent_token_id for arc in arcs
             if arc.governor_token_id == head.token_id and arc.relation in policy.head_dependencies]
    if policy.require_attachment and not first:
        return None
    selected.update(first)
    pending = list(first)
    while pending:
        parent = pending.pop()
        children = [arc.dependent_token_id for arc in arcs if arc.governor_token_id == parent
                    and arc.relation in policy.descendant_dependencies and arc.dependent_token_id not in selected]
        selected.update(children)
        pending.extend(children)
    ordered = sorted((tokens[item] for item in selected), key=lambda item: item.source_span.projection_span.start)
    start = ordered[0].source_span.projection_span.start
    end = ordered[-1].source_span.projection_span.end
    cursor = start
    for token in ordered:
        span = token.source_span.projection_span
        if span.start < cursor or any(not char.isspace() for char in source_text[cursor:span.start]):
            return None
        cursor = span.end
    return EventSourceSpan(start=start, end=end, quote=source_text[start:end])


def observe_event_phrase(
    *, source: _Source, bundle: RawAnalysisBundleV1, source_selection: SourceEventSelection,
    source_event: SourceEventObservation, selection: EventSpanCompletionSelectionV1,
) -> EventPhraseObservationV1 | None:
    """Require exact source-bound phrase agreement from both local analyzers."""
    try:
        selection = EventSpanCompletionSelectionV1.model_validate(selection.model_dump(mode="python"))
        if (selection.component_fingerprint != event_span_completion_component_fingerprint()
                or selection.source_event_selection_digest != source_selection.selection_digest
                or not qualifies_source_event(candidate=source_event, source=source, bundle=bundle,
                                               selection=source_selection)):
            return None
        first = _phrase_span(bundle.stanza, source_text=source.semantic_text, event=source_event.event,
                             policy=selection.stanza_phrase)
        second = _phrase_span(bundle.spacy, source_text=source.semantic_text, event=source_event.event,
                              policy=selection.spacy_phrase)
        if first is None or first != second:
            return None
        return EventPhraseObservationV1.create(source_event=source_event, selection_digest=selection.selection_digest,
                                                event_head=source_event.event, event_phrase=first)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _features(token) -> set[_Feature]:
    return {(item.name, item.value) for item in token.morphological_features}


def _allows_completion(raw, *, event: EventSourceSpan, policy: EventCompletionLanePolicy) -> bool:
    data = _head_and_children(raw, event)
    if data is None:
        return False
    head, tokens, arcs = data
    if (not set(policy.required_head_features).issubset(_features(head))
            or any(normalize("NFC", token.lemma).casefold() in policy.forbidden_lemmas for token in tokens.values())):
        return False
    children = tuple((tokens[arc.dependent_token_id], arc) for arc in arcs if arc.governor_token_id == head.token_id)
    for exclusion in policy.exclusions:
        if not set(exclusion.head_features).issubset(_features(head)):
            continue
        if not any((exclusion.child_dependencies, exclusion.child_lemmas, exclusion.child_pos, exclusion.child_features)):
            return False
        if any((not exclusion.child_dependencies or arc.relation in exclusion.child_dependencies)
                and (not exclusion.child_lemmas or normalize("NFC", token.lemma).casefold() in exclusion.child_lemmas)
                and (not exclusion.child_pos or token.upos in exclusion.child_pos)
                and set(exclusion.child_features).issubset(_features(token)) for token, arc in children):
            return False
    return True


def qualify_completed_event(
    *, source: _Source, bundle: RawAnalysisBundleV1, source_selection: SourceEventSelection,
    source_event: SourceEventObservation, selection: EventSpanCompletionSelectionV1,
    assess: EventRealizationAssessor, is_current: Callable[[], bool],
) -> SourceCompletedEventV1 | None:
    """Require two morphology/scope lanes and a separate source-only assessment."""
    if not is_current():
        return None
    phrase = observe_event_phrase(source=source, bundle=bundle, source_selection=source_selection,
                                  source_event=source_event, selection=selection)
    if (phrase is None or not _allows_completion(bundle.stanza, event=phrase.event_head, policy=selection.stanza_completion)
            or not _allows_completion(bundle.spacy, event=phrase.event_head, policy=selection.spacy_completion)
            or phrase.source_event.assertion.quote.count(phrase.event_phrase.quote) != 1):
        return None
    try:
        assessed = assess(source_text=phrase.source_event.assertion.quote, phrase=phrase, selection=selection)
        if assessed is None:
            return None
        assessed = EventRealizationAssessmentV1.model_validate(assessed.model_dump(mode="python"))
        if (assessed.semantic_model_fingerprint != selection.semantic_model_fingerprint or not is_current()):
            return None
        return SourceCompletedEventV1.create(phrase=phrase, assessment=assessed)
    except (AttributeError, OSError, TypeError, ValueError):
        return None

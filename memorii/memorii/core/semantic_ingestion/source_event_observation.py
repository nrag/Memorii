"""Source-bound event observations from independently selected parser lanes.

These are semantic candidates, not execution actions or graph writes. A host
must independently enroll and verify the supplied language-pack policies
before using any result for persistence. State labels are accepted only from
explicit, pack-selected source markers; verb tense alone never implies that an
action was completed or planned.
"""

from __future__ import annotations

from hashlib import sha256
from typing import Literal, Self
from unicodedata import category, name, normalize

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    PreparedSource,
    _ContentAddressedContract,
)
from memorii.core.semantic_ingestion.detected_source_contracts import PreparedSourceV2
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1


class EventRolePattern(BaseModel):
    """One pack-defined direct dependency role from the event head."""

    role: str = Field(min_length=1, max_length=128)
    dependencies: tuple[str, ...] = Field(min_length=1)
    name_component_pos: tuple[str, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if (self.dependencies != tuple(sorted(set(self.dependencies)))
                or self.name_component_pos != tuple(sorted(set(self.name_component_pos)))
                or any(not item for item in (*self.dependencies, *self.name_component_pos))):
            raise ValueError("event role patterns must contain sorted, unique nonempty labels")
        return self


class EventStatePattern(BaseModel):
    """Explicit source marker with pack-supplied meaning, never tense alone."""

    state: str = Field(min_length=1, max_length=128)
    marker_lemmas: tuple[str, ...] = Field(min_length=1)
    marker_pos: tuple[str, ...] = Field(min_length=1)
    dependencies: tuple[str, ...] = ()
    on_event_head: bool = False
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if (not self.on_event_head and not self.dependencies
                or self.marker_lemmas != tuple(sorted(set(self.marker_lemmas)))
                or self.marker_pos != tuple(sorted(set(self.marker_pos)))
                or self.dependencies != tuple(sorted(set(self.dependencies)))
                or any(not item or normalize("NFC", item).casefold() != item for item in self.marker_lemmas)
                or any(not item for item in (*self.marker_pos, *self.dependencies))):
            raise ValueError("event state requires canonical explicit marker data")
        return self


class EventLanePolicy(BaseModel):
    """Source-only grammar and scope for one independently selected analyzer."""

    analyzer_manifest_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    analyzer_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    event_pos: tuple[str, ...] = Field(min_length=1)
    allowed_dependencies: tuple[str, ...] = Field(min_length=1)
    forbidden_lemmas: tuple[str, ...] = Field(min_length=1)
    forbidden_features: tuple[tuple[str, str], ...] = Field(min_length=1)
    terminal_punctuation: tuple[str, ...]
    roles: tuple[EventRolePattern, ...] = ()
    states: tuple[EventStatePattern, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _valid(self) -> Self:
        for items in (self.event_pos, self.allowed_dependencies, self.forbidden_lemmas,
                      self.forbidden_features, self.terminal_punctuation):
            if items != tuple(sorted(set(items))):
                raise ValueError("event lane policy values must be sorted and unique")
        if (any(not value for value in (*self.event_pos, *self.allowed_dependencies))
                or any(not value or normalize("NFC", value).casefold() != value for value in self.forbidden_lemmas)
                or any(not key or not value for key, value in self.forbidden_features)
                or len({role.role for role in self.roles}) != len(self.roles)):
            raise ValueError("event lane policy is incomplete")
        if any(not mark or any(char.isalnum() or char in "\"'`" or category(char) in {"Pi", "Pf"}
                               or "QUESTION MARK" in name(char, "") for char in mark)
               for mark in self.terminal_punctuation):
            raise ValueError("event terminal punctuation cannot imply scope")
        return self


class SourceEventSelection(_ContentAddressedContract):
    """Exact source/route and selected independent analyzer identities."""

    schema_version: Literal[1]
    capability_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_id: str = Field(min_length=1)
    language_route_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    stanza: EventLanePolicy
    spacy: EventLanePolicy
    _digest_domain = b"memorii.semantic-ingestion.source-event-selection.v1"
    _digest_field = "selection_digest"

    @classmethod
    def create(cls, **values: object) -> SourceEventSelection:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _independent(self) -> Self:
        if self.stanza.analyzer_fingerprint == self.spacy.analyzer_fingerprint:
            raise ValueError("event selection requires independent analyzers")
        return self


class EventSourceSpan(BaseModel):
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    quote: str = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _nonempty(self) -> Self:
        if self.end <= self.start or self.end - self.start != len(self.quote):
            raise ValueError("event span must cover its exact source quote")
        return self


class SourceEventRole(BaseModel):
    role: str = Field(min_length=1, max_length=128)
    participant: EventSourceSpan
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class SourceEventState(BaseModel):
    state: str = Field(min_length=1, max_length=128)
    marker: EventSourceSpan
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class SourceEventObservation(_ContentAddressedContract):
    """An observation linked to its source, with no execution-state authority."""

    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_id: str = Field(min_length=1)
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    raw_bundle_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    event: EventSourceSpan
    assertion: EventSourceSpan
    roles: tuple[SourceEventRole, ...]
    state: SourceEventState | None
    observation_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-observation.v1"
    _digest_field = "observation_digest"

    @classmethod
    def create(cls, **values: object) -> SourceEventObservation:
        return super().create(schema_version=1, **values)


def _lane_event(*, raw, source, segment, text: str, start: int, end: int,
                selection: SourceEventSelection, lane: str, policy: EventLanePolicy):
    """Recheck a complete source-bound tree and return its pack-derived result."""
    analysis = raw.analysis
    if (raw.lane != lane or raw.selection_digest != selection.capability_digest or analysis.status != "complete"
            or (analysis.source_id, analysis.source_digest, analysis.preparation_fingerprint, analysis.segment_id,
                analysis.segment_language_route_digest, analysis.analyzer_manifest_digest, analysis.analyzer_fingerprint)
            != (selection.source_id, selection.source_digest, selection.preparation_fingerprint, selection.segment_id,
                selection.language_route_digest, policy.analyzer_manifest_digest, policy.analyzer_fingerprint)):
        return None
    tokens = analysis.tokens
    arcs = tuple(arc for arc in analysis.dependencies if not arc.enhanced)
    if (not tokens or len({token.sentence_index for token in tokens}) != 1 or len(arcs) != len(tokens)
            or len({arc.dependent_token_id for arc in arcs}) != len(tokens)
            or sum(arc.governor_token_id is None for arc in arcs) != 1
            or any(arc.relation not in policy.allowed_dependencies for arc in arcs)):
        return None
    by_id = {token.token_id: token for token in tokens}
    arc_by_id = {arc.dependent_token_id: arc for arc in arcs}
    if set(by_id) != set(arc_by_id):
        return None
    text_digest = sha256(text.encode("utf-8")).hexdigest()
    projection = source.semantic_text_projection
    parents = [item for item in projection.segments if item.segment_id == segment.parent_projection_segment_id]
    if len(parents) != 1:
        return None
    parent, = parents
    cursor = start
    for token in tokens:
        span = token.source_span.projection_span
        if (not start <= span.start < span.end <= end or span.start < cursor
                or any(not char.isspace() for char in text[cursor:span.start])
                or text[span.start:span.end] != token.surface_text
                or sha256(token.surface_text.encode("utf-8")).hexdigest() != span.substring_digest
                or token.source_span.source_id != selection.source_id
                or token.source_span.projection_digest != projection.projection_digest
                or token.source_span.projection_segment_id != parent.segment_id
                or token.source_span.retained_text_artifact != projection.retained_text_artifact
                or token.source_span.text_mapping_proof != parent.text_mapping_proof
                or span.artifact != projection.projection_text_artifact
                or span.artifact.content_digest != text_digest or span.artifact.unicode_scalar_length != len(text)
                or normalize("NFC", token.lemma).casefold() in policy.forbidden_lemmas
                or any((feature.name, feature.value) in policy.forbidden_features for feature in token.morphological_features)
                or token.upos == "PUNCT" and token.surface_text not in policy.terminal_punctuation):
            return None
        cursor = span.end
        seen = set()
        token_id = token.token_id
        while token_id is not None:
            if token_id in seen or token_id not in arc_by_id:
                return None
            seen.add(token_id)
            token_id = arc_by_id[token_id].governor_token_id
    if any(not char.isspace() for char in text[cursor:end]):
        return None
    root_arc, = (arc for arc in arcs if arc.governor_token_id is None)
    event = by_id[root_arc.dependent_token_id]
    if event.upos not in policy.event_pos:
        return None

    def event_span(token):
        span = token.source_span.projection_span
        return EventSourceSpan(start=span.start, end=span.end, quote=text[span.start:span.end])

    roles = []
    for pattern in policy.roles:
        heads = [by_id[arc.dependent_token_id] for arc in arcs
                 if arc.governor_token_id == event.token_id and arc.relation in pattern.dependencies]
        if len(heads) != 1:
            continue
        head, = heads
        subtree = {head.token_id}
        pending = [head.token_id]
        while pending:
            parent_token_id = pending.pop()
            children = [arc.dependent_token_id for arc in arcs
                        if arc.governor_token_id == parent_token_id and arc.dependent_token_id not in subtree]
            subtree.update(children)
            pending.extend(children)
        names = {
            (mention.source_span.projection_span.start, mention.source_span.projection_span.end)
            for mention in analysis.mentions if mention.kind == "named_entity"
            and start <= mention.source_span.projection_span.start < mention.source_span.projection_span.end <= end
            and mention.source_span.source_id == selection.source_id
            and mention.source_span.projection_digest == projection.projection_digest
            and mention.source_span.projection_segment_id == parent.segment_id
            and mention.source_span.text_mapping_proof == parent.text_mapping_proof
            and mention.source_span.projection_span.artifact == projection.projection_text_artifact
            and sha256(text[mention.source_span.projection_span.start:
                            mention.source_span.projection_span.end].encode("utf-8")).hexdigest()
            == mention.source_span.projection_span.substring_digest
            and any(token.token_id == head.token_id and mention.source_span.projection_span.start
                    <= token.source_span.projection_span.start and token.source_span.projection_span.end
                    <= mention.source_span.projection_span.end for token in tokens)
            and all(token.token_id in subtree for token in tokens if mention.source_span.projection_span.start
                    <= token.source_span.projection_span.start and token.source_span.projection_span.end
                    <= mention.source_span.projection_span.end)
        }
        if len(names) > 1:
            continue
        if names:
            participant_start, participant_end = names.pop()
        else:
            named = [token for token in tokens if token.token_id in subtree and token.upos in pattern.name_component_pos]
            if named:
                if any(any(not char.isspace() for char in text[left.source_span.projection_span.end:
                                                           right.source_span.projection_span.start])
                       for left, right in zip(named, named[1:], strict=False)):
                    continue
                participant_start = named[0].source_span.projection_span.start
                participant_end = named[-1].source_span.projection_span.end
            else:
                participant_start, participant_end = head.source_span.projection_span.start, head.source_span.projection_span.end
        roles.append(SourceEventRole(role=pattern.role, participant=EventSourceSpan(
            start=participant_start, end=participant_end, quote=text[participant_start:participant_end],
        )))
    states = set()
    for pattern in policy.states:
        for token in tokens:
            arc = arc_by_id[token.token_id]
            if (token.upos in pattern.marker_pos and normalize("NFC", token.lemma).casefold() in pattern.marker_lemmas
                    and ((pattern.on_event_head and token.token_id == event.token_id)
                         or (arc.governor_token_id == event.token_id and arc.relation in pattern.dependencies))):
                marker = event_span(token)
                states.add((pattern.state, marker.start, marker.end, marker.quote))
    state = None
    if len(states) == 1:
        label, marker_start, marker_end, marker_quote = next(iter(states))
        state = SourceEventState(state=label, marker=EventSourceSpan(start=marker_start, end=marker_end, quote=marker_quote))
    lexical = [token for token in tokens if token.upos != "PUNCT"]
    if not lexical:
        return None
    assertion_start = lexical[0].source_span.projection_span.start
    assertion_end = lexical[-1].source_span.projection_span.end
    return event_span(event), EventSourceSpan(start=assertion_start, end=assertion_end,
                                              quote=text[assertion_start:assertion_end]), tuple(roles), state


def observe_source_event(
    *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4, bundle: RawAnalysisBundleV1,
    selection: SourceEventSelection,
) -> SourceEventObservation | None:
    """Require two complete source analyzers to agree, or leave it unresolved."""
    if not isinstance(source, (PreparedSource, ModelPreparedSourceV3, ModelPartialPreparedSourceV4)):
        return None
    try:
        if isinstance(source, PreparedSourceV2):
            source = PreparedSourceV2.model_validate({
                **source.model_dump(mode="python"),
                "detected_proofs": tuple(proof.model_dump(mode="python") for proof in source.detected_proofs),
            })
        else:
            source = type(source).model_validate(source.model_dump(mode="python"))
        bundle = RawAnalysisBundleV1.model_validate(bundle.model_dump(mode="python"))
        selection = SourceEventSelection.model_validate(selection.model_dump(mode="python"))
    except (AttributeError, TypeError, ValueError):
        return None
    segments = tuple(item for item in source.segments if item.segment_id == selection.segment_id)
    if (len(segments) != 1 or (source.source_id, source.source_digest, source.preparation_fingerprint)
            != (selection.source_id, selection.source_digest, selection.preparation_fingerprint)
            or (bundle.selection_digest, bundle.source_id, bundle.source_digest, bundle.preparation_fingerprint,
                bundle.segment_id) != (selection.capability_digest, selection.source_id, selection.source_digest,
                                      selection.preparation_fingerprint, selection.segment_id)):
        return None
    segment, = segments
    detected_proofs = getattr(source, "detected_proofs", ())
    matched_proofs = tuple(proof for proof in detected_proofs if proof.route.segment_id == segment.segment_id)
    if detected_proofs:
        if len(matched_proofs) != 1 or matched_proofs[0].route.route_digest != selection.language_route_digest:
            return None
    elif segment.language_route.route_digest != selection.language_route_digest:
        return None
    text = source.semantic_text
    segment_start, segment_end = segment.owned_projection_span.start, segment.owned_projection_span.end
    if not 0 <= segment_start < segment_end <= len(text):
        return None
    first = _lane_event(raw=bundle.stanza, source=source, segment=segment, text=text, start=segment_start, end=segment_end,
                        selection=selection, lane="stanza", policy=selection.stanza)
    second = _lane_event(raw=bundle.spacy, source=source, segment=segment, text=text, start=segment_start, end=segment_end,
                         selection=selection, lane="spacy", policy=selection.spacy)
    if first is None or second is None or first[:2] != second[:2]:
        return None
    event, assertion, first_roles, first_state = first
    _, _, second_roles, second_state = second
    roles = tuple(sorted(set(first_roles) & set(second_roles), key=lambda item: (item.role, item.participant.start)))
    state = first_state if first_state == second_state else None
    return SourceEventObservation.create(
        source_id=selection.source_id, source_digest=selection.source_digest,
        preparation_fingerprint=selection.preparation_fingerprint, segment_id=selection.segment_id,
        selection_digest=selection.selection_digest, raw_bundle_digest=bundle.bundle_digest,
        event=event, assertion=assertion, roles=roles, state=state,
    )


def qualifies_source_event(
    *, candidate: SourceEventObservation,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, selection: SourceEventSelection,
) -> bool:
    """Recompute the observation from its enrolled source evidence."""
    return candidate == observe_source_event(source=source, bundle=bundle, selection=selection)


def qualifies_source_event_relation(
    *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, selection: SourceEventSelection,
) -> bool:
    """Validate one event-to-participant fact, without authorizing execution."""
    event = observe_source_event(source=source, bundle=bundle, selection=selection)
    if (event is None or fact not in proposal.operation_members
            or (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint, proposal.segment_id)
            != (event.source_id, event.source_digest, event.preparation_fingerprint, event.segment_id)
            or fact.object.kind != "entity" or fact.polarity != "positive" or fact.commitment != "asserted"
            or fact.attributed_to_mention_digest is not None or fact.temporal_qualifiers):
        return False
    mentions = {item.mention_digest: item for item in proposal.mentions}
    subject = mentions.get(fact.subject_mention_digest)
    obj = mentions.get(fact.object.mention_digest)
    if subject is None or obj is None or subject.mention_digest == obj.mention_digest:
        return False
    segment, = (item for item in source.segments if item.segment_id == event.segment_id)
    projection = source.semantic_text_projection

    def bound(span) -> bool:
        return (
            span.source_id == event.source_id and span.projection_digest == projection.projection_digest
            and span.projection_segment_id == segment.parent_projection_segment_id
            and span.retained_text_artifact == projection.retained_text_artifact
            and span.text_mapping_proof == segment.text_mapping_proof
            and span.projection_span.artifact == projection.projection_text_artifact
            and span.segment_local_span.artifact == segment.owned_segment_span.artifact
            and segment.owned_projection_span.start <= span.projection_span.start < span.projection_span.end
            <= segment.owned_projection_span.end
            and span.segment_local_span.start - segment.owned_segment_span.start
            == span.projection_span.start - segment.owned_projection_span.start
            and span.segment_local_span.end - segment.owned_segment_span.start
            == span.projection_span.end - segment.owned_projection_span.start
        )

    def exactly(span, expected: EventSourceSpan) -> bool:
        return (bound(span)
                and (span.projection_span.start, span.projection_span.end) == (expected.start, expected.end)
                and span.projection_span.substring_digest == sha256(expected.quote.encode("utf-8")).hexdigest())

    assertion = fact.assertion.span.projection_span
    source_text = source.semantic_text
    if (not exactly(subject.mention_span, event.event) or subject.mention_quote != event.event.quote
            or not exactly(fact.predicate_anchor.span, event.event) or fact.predicate_anchor.quote != event.event.quote
            or not bound(fact.assertion.span)
            or not segment.owned_projection_span.start <= assertion.start <= event.assertion.start
            or not event.assertion.end <= assertion.end <= segment.owned_projection_span.end
            or source_text[assertion.start:assertion.end] != fact.assertion.quote
            or sha256(fact.assertion.quote.encode("utf-8")).hexdigest() != assertion.substring_digest):
        return False
    return any(role.role == fact.predicate_id and exactly(obj.mention_span, role.participant)
               and obj.mention_quote == role.participant.quote for role in event.roles)

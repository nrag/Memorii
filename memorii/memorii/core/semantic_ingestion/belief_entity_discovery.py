"""Invocation-local observations. Neither source admission nor proof consumes this data."""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
from time import perf_counter
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    DispatchDiagnostic,
    ExtractionResult,
    SourceEntity,
    SourceMessage,
    SourceReference,
    SourceRelationship,
    SourceSpan,
    SourceStage,
)
from memorii.core.semantic_ingestion.belief_entity_nominations import _unique
from memorii.core.semantic_ingestion.contracts import (
    ProviderActionState,
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import _Graph

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.context_dispatch import ContextTrial
    from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1
    from memorii.core.semantic_ingestion.stanza_only_position_graph import PositionBindings

_LOG = logging.getLogger(__name__)
Mode = Literal["observe", "indexed", "expanded", "suggested", "events", "phrases", "incremental", "catalogue",
               "guidance", "experiments", "grounded"]
CATALOGUE_MODES = ("catalogue", "guidance", "experiments", "grounded")
INCREMENTAL_MODES = ("incremental", *CATALOGUE_MODES)
EXPERIMENT_STAGES = ("types", "frames", "project")
CONTEXT_MODES = ("phrases", *INCREMENTAL_MODES)
STATEMENT_MODES = ("expanded", "suggested", "events", *CONTEXT_MODES)
Origin = Literal["luna", "stanza", "proof", "inference"]
Range = tuple[int, int]
Stage = Literal["received", "selected", "converted", "bound", "verified", "proof", "returned"]
_STAGES: tuple[Stage, ...] = ("received", "selected", "converted", "bound", "verified", "proof", "returned")
_MAX_EVENTS = 4096
_MAX_BYTES = 1024 * 1024
_MAX_NATIVE = 128
_CAPTURE_ERRORS = (ValueError, TypeError, LookupError, AttributeError, RuntimeError, OSError, OverflowError)


def statement_ref(mode: str) -> str:
    if mode in ("observe", "expanded"):
        return "luna_graph_extraction:v1"
    if mode == "indexed":
        return "source_position_graph:v1"
    if mode in CONTEXT_MODES:
        return "source_phrase_graph:v1"
    if mode == "suggested":
        return "source_mention_graph:v1"
    if mode == "events":
        return "source_event_graph:v1"
    raise ValueError("Unknown discovery profile")


def statement_budget(mode: str) -> tuple[int, int]:
    if mode in ("observe", "indexed"):
        return 1000, 10
    if mode in STATEMENT_MODES:
        return 3072, 30
    raise ValueError("Unknown discovery profile")


def statement_selection(original: str, mode: str, registration: str, examples: str) -> str:
    if mode == "observe":
        return original
    if mode == "indexed":
        return selection_digest(original, registration)
    if mode in CATALOGUE_MODES:
        from memorii.core.semantic_ingestion.context_prompts import context_contract
        from memorii.core.semantic_ingestion.relationship_prompts import PAIR_LIMIT, relationship_contract

        selection = [
            "relationship_discovery:v1", original, mode, statement_ref(mode), registration, examples,
            *statement_budget(mode), "literal_occurrences:v1", "source_local_catalogue:v1",
            *[relationship_contract(stage).registration_digest for stage in ("catalogue", "links")],
            context_contract("verify").registration_digest, 3072, 30,
        ]
        if mode == "guidance":
            selection.extend([
                "relationship_guidance:v1", PAIR_LIMIT,
                *[relationship_contract(stage).registration_digest for stage in ("guided", "refine")],
            ])
        if mode == "experiments":
            selection.extend([
                "independent_extraction:v1",
                *[relationship_contract(stage).registration_digest for stage in EXPERIMENT_STAGES],
            ])
        if mode == "grounded":
            selection.extend(["grounded_pairs:v1", PAIR_LIMIT, relationship_contract("guided").registration_digest])
        return sha256(json.dumps(selection, separators=(",", ":")).encode()).hexdigest()
    if mode in CONTEXT_MODES:
        from memorii.core.semantic_ingestion.context_prompts import context_contract

        return sha256(json.dumps([
            "contextual_extraction:v1", original, mode, statement_ref(mode), registration, examples,
            *statement_budget(mode), "literal_occurrences:v1",
            *[context_contract(stage).registration_digest for stage in ("normalize", "verify")],
            3072, 30,
        ], separators=(",", ":")).encode()).hexdigest()
    identity = [
        "statement_extraction:v1", original, mode, statement_ref(mode), registration, examples,
        *statement_budget(mode), "quoted_mentions:v1",
    ]
    return sha256(json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def selection_digest(original: str, registration: str) -> str:
    identity = [
        "source_position_graph:v1",
        original,
        registration,
        "unicode_fragments:v1",
        unicodedata.unidata_version,
        sha256(b"[]").hexdigest(),
    ]
    return sha256(json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class DiscoveryProfile:
    mode: Mode
    run_id: str
    selection: str
    registration: str
    model: str
    permitted: Callable[[SourceMessage, str, Mode], bool]
    publish: Callable[[SourceReference, DiscoveryTrace], None]
    original: str
    examples: str
    permits_trial: Callable[[ContextTrial], bool] | None = None

    def __post_init__(self) -> None:
        if (not self.run_id or not self.model
                or self.selection != statement_selection(self.original, self.mode, self.registration, self.examples)):
            raise ValueError("Invalid discovery selection")


@dataclass(frozen=True)
class _Seal:
    source: SourceReference
    selection: str
    ordinal: int
    proposal_digest: str
    bindings: PositionBindings


class IndexedDispatch:
    """Integrity data for the selected response lives outside the optional observer."""

    def __init__(self, message: SourceMessage, profile: DiscoveryProfile):
        self.source = SourceReference.from_message(message)
        self.selection = profile.selection
        self.registration = profile.registration
        self._seal: _Seal | None = None

    def seal(self, ordinal: int, proposal: ProviderSemanticProposal, bindings: PositionBindings) -> None:
        if self._seal is not None or ordinal not in (1, 2, 3) or proposal.abstained:
            raise ValueError("Cannot reuse indexed response")
        self._seal = _Seal(
            self.source, self.selection, ordinal, sha256(proposal.model_dump_json().encode()).hexdigest(), bindings
        )

    def matches(
        self, message: SourceMessage, selection: str, ordinal: int, proposal: ProviderSemanticProposal | None
    ) -> bool:
        seal = self._seal
        return (
            seal is not None
            and proposal is not None
            and seal.source == SourceReference.from_message(message)
            and seal.selection == selection
            and seal.ordinal == ordinal
            and seal.proposal_digest == sha256(proposal.model_dump_json().encode()).hexdigest()
        )

    def verified(self, candidate: StanzaOnlyCandidateV1, ordinal: int) -> bool:
        seal = self._seal
        return (
            seal is not None
            and seal.ordinal == ordinal
            and candidate.origin == "luna"
            and candidate.selection_digest == seal.selection
            and candidate.source_digest == seal.source.digest
            and candidate.source_id == seal.source.source_id
            and seal.bindings.verify(candidate)
        )


class DiscoveryRow(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    key: str
    member: str
    parents: tuple[str, ...]
    origin: Origin
    kind: Literal["mention", "relationship", "group", "rejection", "scalar"]
    span: Range | None
    subject: Range | None = None
    object: Range | None = None
    attribution: Range | None = None
    label: str | None = None
    polarity: str | None = None
    modality: str | None = None
    qualification: str | None = None
    reason: str | None = None
    generator: str | None = None
    cue: Range | None = None
    times: tuple[Range, ...] = ()


@dataclass
class _Observation:
    status: Literal["not_reached", "observed", "partial", "unavailable"] = "not_reached"
    reason: str | None = None
    rows: list[DiscoveryRow] = field(default_factory=list)


def _span(value: SourceSpan | None) -> Range | None:
    return (value.start, value.end) if value else None


def _usage(count: object) -> int | None:
    return count if type(count) is int and count >= 0 else None


@dataclass(frozen=True)
class _NativeRows:
    """A generator can still have competing candidates for the same occurrence."""

    mentions: tuple[ProviderMention, ...]
    facts: tuple[ProviderFact, ...]
    action_states: tuple[ProviderActionState, ...]


@dataclass(frozen=True)
class _PendingMentions:
    ordinal: int
    mentions: tuple[tuple[str, int, str], ...] | None

    @classmethod
    def from_graph(cls, ordinal: int, graph: _Graph) -> _PendingMentions:
        # Match the adapter's top-level ID space before retaining any independent fields.
        identifiers = [
            *(f"entity:{item.id}" for item in graph.entities),
            *(f"event-state:{item.id}" for item in graph.entities if item.state != "none"),
            *(f"relationship:{i}" for i in range(1, len(graph.relationships) + 1)),
            *(item.id for item in (*graph.action_states, *graph.corrections, *graph.retractions)),
        ]
        if len(identifiers) != len(set(identifiers)):
            return cls(ordinal, None)
        return cls(ordinal, tuple((item.quote, item.occurrence, item.type) for item in graph.entities))


class DiscoveryTrace:
    """All captures are source-local, bounded and explicitly unavailable on observation failure."""

    def __init__(self, message: SourceMessage, profile: DiscoveryProfile):
        self._started = perf_counter()
        self._message = message
        self._profile = profile
        self._stages = {stage: _Observation() for stage in _STAGES}
        self._events = self._bytes = 0
        self._native_spans: set[Range] = set()
        self._native_calls = 0
        self._proof_calls = 0
        self._hint_calls = 0
        self._suggestions = 0
        self._incomplete: dict[int, str] = {}
        self._rejections: dict[int, str] = {}
        self._tokens: dict[int, tuple[int | None, int | None]] = {}
        self._attempts: tuple[DispatchDiagnostic, ...] = ()
        self._ordinal = 0
        self._pending: _PendingMentions | None = None
        self._origin: Origin = "luna"
        self._failure: str | None = None
        self._elapsed = 0.0
        self._result_origin: str | None = None
        self._action_mentions: dict[str, str] = {}
        self._indices: dict[tuple[Origin, int, Stage, str], list[str]] = {}

    @property
    def allowed(self) -> bool:
        profile = self._profile
        return profile.permitted(self._message, profile.run_id, profile.mode) is True

    def capture(self, stage: Stage, record: Callable[[], None]) -> None:
        if self._failure:
            return
        try:
            if not self.allowed:
                self._failure = "permission_lost"
                return
            observation = self._stages[stage]
            if observation.status == "not_reached":
                observation.status = "observed"
            record()
        except _CAPTURE_ERRORS:
            self._failure = "observer_unavailable"
            _LOG.warning("Source discovery observation unavailable at %s", stage)

    def _partial(self, stage: Stage, reason: str) -> None:
        current = self._stages[stage]
        current.status, current.reason = "partial", reason

    def _add(
        self,
        stage: Stage,
        member: str,
        kind: Literal["mention", "relationship", "group", "rejection", "scalar"],
        span: Range | None,
        *,
        parent: Stage | None = None,
        origin: Origin | None = None,
        parent_member: str | None = None,
        generator: str | None = None,
        label: str | None = None,
        subject: Range | None = None,
        target: Range | None = None,
        attribution: Range | None = None,
        polarity: str | None = None,
        modality: str | None = None,
        qualification: str | None = None,
        reason: str | None = None,
        cue: Range | None = None,
        times: tuple[Range, ...] = (),
    ) -> None:
        if self._failure:
            return
        source = origin or self._origin
        parents = (
            tuple(self._indices.get((source, self._ordinal, parent, parent_member or member), ())) if parent else ()
        )
        # Native augmentation can introduce genuinely new, explicitly local mentions.
        if parent and not parents and not (stage == "converted" and source == "stanza" and kind == "mention"):
            self._partial(stage, "lineage_unavailable")
        key = f"{source}:{self._ordinal}:{stage}:{len(self._stages[stage].rows) + 1}"
        row = DiscoveryRow(
            key=key,
            member=member,
            kind=kind,
            origin=source,
            span=span,
            parents=parents,
            generator=generator,
            label=label,
            subject=subject,
            object=target,
            attribution=attribution,
            polarity=polarity,
            modality=modality,
            qualification=qualification,
            reason=reason,
            cue=cue,
            times=times,
        )
        self._bytes += len(row.model_dump_json().encode())
        self._events += 1
        if self._events > _MAX_EVENTS or self._bytes > _MAX_BYTES:
            self._failure = "trace_limit"
            return
        if source == "stanza" and kind == "mention" and span is not None:
            self._native_spans.add(span)
            if len(self._native_spans) > _MAX_NATIVE:
                self._partial(stage, "opportunity_limit")
        self._stages[stage].rows.append(row)
        self._indices.setdefault((source, self._ordinal, stage, member), []).append(key)

    def suppress(self, member: str, reason: str) -> None:
        self.capture(
            "selected", lambda: self._add("selected", member, "rejection", None, parent="received", reason=reason)
        )

    def invalid_response(self, ordinal: int, reason: str) -> None:
        self._rejections[ordinal] = reason
        if self._profile.mode in ("experiments", "grounded"):
            self._stages["received"] = _Observation("unavailable", reason)
            self._indices.clear()
            if reason != "adapter":
                self._pending = None

    def take_mentions(self, result: ExtractionResult) -> _PendingMentions | None:
        """Consume candidates only from this source's final rejected adapter dispatch."""
        pending, self._pending = self._pending, None
        diagnostics = result.source_diagnostics
        if (pending is None or self._failure or diagnostics.fallback_attempted or not diagnostics.dispatches
                or result.source != SourceReference.from_message(self._message) or not self.allowed):
            return None
        last = diagnostics.dispatches[-1]
        if (last.dispatched and last.outcome == "rejected" and last.ordinal == self._ordinal == pending.ordinal
                and self._rejections.get(last.ordinal) == "adapter"):
            return pending
        return None

    def usage(self, ordinal: int, response: object) -> None:
        if not self.allowed:
            return
        try:
            self._record_usage(ordinal, response)
        except _CAPTURE_ERRORS:
            self._failure = "usage_unavailable"

    def _record_usage(self, ordinal: int, response: object) -> None:
        if getattr(response, "status", None) == "incomplete":
            details = getattr(response, "incomplete_details", None)
            reason = getattr(details, "reason", None)
            self._incomplete[ordinal] = (
                reason if isinstance(reason, str) and reason in ("max_output_tokens", "content_filter") else "other"
            )
        usage = getattr(response, "usage", None)
        self._tokens[ordinal] = (
            _usage(getattr(usage, "input_tokens", None)),
            _usage(getattr(usage, "output_tokens", None)),
        )

    def _raw_range(self, value: object) -> Range | None:
        if isinstance(value, dict):
            start, end = value["start"], value["end"]
            if type(start) is int and type(end) is int and 0 <= start < end <= len(self._message.text):
                return start, end
        return None

    def received(self, graph: BaseModel) -> None:
        """Inspect a validated model before any quote lookup or adapter rejection."""
        self.capture("received", lambda: self._received(graph))

    def _received(self, graph: BaseModel) -> None:
        if self._profile.mode in ("experiments", "grounded") and isinstance(graph, _Graph):
            self._pending = _PendingMentions.from_graph(self._ordinal, graph)
        data = graph.model_dump(mode="python")
        text = self._message.text
        indexed = self._profile.mode == "indexed"
        spans: dict[int, Range | None] = {}
        for i, item in enumerate(data["mentions" if indexed else "entities"], 1):
            identifier = i if indexed else item["id"]
            if indexed:
                span = self._raw_range(item["span"])
            else:
                matches = re.finditer(re.escape(item["quote"]), text)
                span = next((m.span() for n, m in enumerate(matches, 1) if n == item["occurrence"]), None)
            spans[identifier] = span
            self._add(
                "received",
                f"entity:{identifier}",
                "mention",
                span,
                label=item["type"],
                reason="invalid_occurrence" if span is None else None,
            )
            if not indexed and item["state"] != "none":
                self._add(
                    "received",
                    f"event-state:{identifier}",
                    "group",
                    _unique(text, item["state_evidence"] or "", (0, len(text))),
                    generator="entity_state",
                )
        for i, fact in enumerate(data["relationships"], 1):
            assertion = (
                self._raw_range(fact["assertion"]) if indexed else _unique(text, fact["evidence"], (0, len(text)))
            )
            cue = self._raw_range(fact["cue"]) if indexed else _unique(text, fact["anchor"], assertion)
            self._add(
                "received",
                f"relationship:{i}",
                "relationship",
                assertion,
                label=fact["predicate"],
                subject=spans.get(fact["subject" if indexed else "subject_id"]),
                target=spans.get(fact["object" if indexed else "object_id"]),
                attribution=spans.get(fact["attribution" if indexed else "attributed_to_id"]),
                times=tuple(pos for t in fact.get("times", ()) if (pos := self._raw_range(t)) is not None),
                polarity=fact["polarity"],
                modality=fact["commitment"],
                cue=cue,
                reason="unbound_assertion" if assertion is None else None,
            )
        for family, prefix in (
            ("action_states", "action"),
            ("corrections", "correction"),
            ("retractions", "retraction"),
        ):
            for i, group in enumerate(data[family], 1):
                member = f"{prefix}:{i}" if indexed else group["id"]
                outer = (
                    self._raw_range(group["assertion"])
                    if indexed
                    else _unique(text, group["assertion_quote"], (0, len(text)))
                )
                self._add(
                    "received",
                    member,
                    "group",
                    outer,
                    generator=family,
                    label=group.get("state" if indexed else "state_label"),
                    cue=(
                        self._raw_range(group.get("state_cue", group.get("cue")))
                        if indexed
                        else _unique(text, group.get("state_anchor_quote", group.get("anchor_quote", "")), outer)
                    ),
                    times=(
                        tuple(pos for t in group["times"] if (pos := self._raw_range(t)) is not None)
                        if indexed and "times" in group
                        else tuple(pos for t in group.get("temporal_quotes", ()) if (pos := _unique(text, t, outer)))
                    ),
                )
                for role_index, role in enumerate(group.get("roles", ()), 1):
                    participants = (
                        [(p["mention"], self._raw_range(p["grounding"])) for p in role["participants"]]
                        if indexed
                        else [
                            (ref, _unique(text, quote, outer))
                            for ref, quote in zip(role["mention_ids"], role["grounding_quotes"], strict=False)
                        ]
                    )
                    for occurrence, (ref, grounding) in enumerate(participants, 1):
                        self._add(
                            "received",
                            f"{member}:role:{role_index}:{occurrence}",
                            "group",
                            grounding,
                            generator=role["endpoint_kind"],
                            label=role["label"],
                            target=spans.get(int(ref)) if str(ref).isdigit() else None,
                            parent="received",
                            parent_member=member,
                        )
                for child in ("corrected", "replacement", "retracted"):
                    if child in group:
                        inner = group[child]
                        position = (
                            self._raw_range(inner["assertion"])
                            if indexed
                            else _unique(text, inner["assertion_quote"], outer)
                        )
                        self._add(
                            "received",
                            f"{member}:{child}",
                            "group",
                            position,
                            generator=child,
                            parent="received",
                            parent_member=member,
                            label=inner["predicate" if indexed else "label"],
                            subject=spans.get(inner["subject" if indexed else "subject_id"]),
                            target=spans.get(inner["object" if indexed else "object_id"]),
                            attribution=spans.get(inner["attribution" if indexed else "attributed_to_id"]),
                            polarity=inner["polarity"],
                            modality=inner["commitment"],
                        )

    def begin(self, ordinal: int) -> None:
        self._ordinal = ordinal
        self._pending = None

    def hint_analysis(self) -> DiscoveryTrace:
        # Keep local generator rows out of the provider trace unless recovery is selected.
        self._native_calls += 1
        self._hint_calls += 1
        local = DiscoveryTrace(self._message, self._profile)
        local.native(reused=True)
        return local

    def recover_hints(self, local: DiscoveryTrace) -> None:
        if (local._message != self._message or local._profile is not self._profile
                or self._events or local._origin != "stanza"):
            self._failure = "native_trace_mismatch"
            return
        self.native(reused=True)
        self._failure = self._failure or local._failure
        self._events, self._bytes = local._events, local._bytes
        self._stages, self._indices = local._stages, local._indices
        self._native_spans = local._native_spans

    def suggestions(self, count: int) -> None:
        self._suggestions = count

    def native(self, *, proof: bool = False, reused: bool = False) -> None:
        self._native_calls += int(not reused)
        self._proof_calls += int(proof)
        if not proof:
            self._origin = "stanza"
            self._ordinal = 0

    def native_mention(self, start: int, end: int, name: str | None, generator: str) -> None:
        self.capture(
            "received",
            lambda: self._add(
                "received", f"mention:{start}:{end}", "mention", (start, end), label=name, generator=generator
            ),
        )

    def native_fact(self, member: str, assertion: Range, left: Range, right: Range, label: str) -> None:
        self.capture(
            "received",
            lambda: self._add(
                "received",
                member,
                "relationship",
                assertion,
                subject=left,
                target=right,
                label=label,
                generator="sentence",
                polarity="positive",
                modality="asserted",
            ),
        )

    def proposal(
        self, stage: Stage, proposal: ProviderSemanticProposal, candidate: StanzaOnlyCandidateV1 | None = None
    ) -> None:
        self.capture(stage, lambda: self._proposal(stage, proposal, candidate))

    def native_graph(
        self,
        mentions: tuple[ProviderMention, ...],
        facts: tuple[ProviderFact, ...],
        actions: tuple[ProviderActionState, ...],
    ) -> None:
        self.capture("received", lambda: self._proposal("received", _NativeRows(mentions, facts, actions), None))

    def _proposal(
        self, stage: Stage, proposal: ProviderSemanticProposal | _NativeRows, candidate: StanzaOnlyCandidateV1 | None
    ) -> None:
        text = self._message.text
        parent: Stage | None = None
        if stage == "selected":
            parent = "received"
        elif stage == "converted":
            parent = "selected" if self._origin == "stanza" else "received"
        elif stage == "bound":
            parent = "converted"
        spans: dict[str, Range | None] = {}
        quotes = {(q.member_id, q.field, q.ordinal): (q.start, q.end) for q in candidate.quotes} if candidate else {}
        for mention in proposal.mentions:
            key = mention.local_id
            if candidate:
                span = quotes.get((key, "mention", 0))
            elif self._origin == "stanza" and (match := re.fullmatch(r"mention:(\d+):(\d+)", key)):
                start, end = map(int, match.groups())
                span = (start, end) if end <= len(text) and text[start:end] == mention.mention_quote else None
            else:
                context = _unique(text, mention.mention_context_quote, (0, len(text)))
                span = _unique(text, mention.mention_quote, context)
            spans[key] = span
            generator = "native_graph" if stage == "received" else None
            if parent == "selected" and (self._origin, self._ordinal, parent, key) not in self._indices:
                generator = "nominal_augmentation"
            self._add(
                stage,
                key,
                "mention",
                span,
                parent=parent,
                label=mention.proposed_type,
                generator=generator,
                reason="unbound_mention" if span is None else None,
            )
        for fact in proposal.facts:
            key = fact.local_id
            span = (
                quotes.get((key, f"{key}.assertion", 0))
                if candidate
                else _unique(text, fact.assertion_quote, (0, len(text)))
            )
            self._add(
                stage,
                key,
                "relationship" if isinstance(fact.object, ProviderEntityObject) else "scalar",
                span,
                parent=parent,
                label=fact.predicate_id,
                subject=spans.get(fact.subject_entity_ref),
                target=spans.get(fact.object.entity_ref) if isinstance(fact.object, ProviderEntityObject) else None,
                attribution=spans.get(fact.attributed_to_entity_ref) if fact.attributed_to_entity_ref else None,
                cue=_unique(text, fact.predicate_anchor_quote, span),
                times=tuple(pos for t in fact.temporal_qualifier_quotes if (pos := _unique(text, t, span))),
                generator="native_graph" if stage == "received" else None,
                polarity=fact.polarity,
                modality=fact.commitment,
            )
        groups = (
            proposal.action_states
            if isinstance(proposal, _NativeRows)
            else (*proposal.action_states, *proposal.corrections, *proposal.retractions)
        )
        for group in groups:
            span = _unique(text, group.assertion_quote, (0, len(text)))
            if candidate and isinstance(group, ProviderActionState):
                action = quotes.get((group.local_id, "action", 0))
                if action is not None:
                    self._action_mentions[f"occurrence:{action[0]}:{action[1]}"] = group.local_id
            self._add(stage, group.local_id, "group", span, parent=parent, generator=group.kind)
        if candidate:
            for key in candidate.rejected_members:
                self._add(stage, key, "rejection", None, parent=parent, reason="invalid_source_evidence")

    def proof_collision(self, reason: str) -> None:
        self.capture("proof", lambda: self._add("proof", reason, "rejection", None, origin="proof", reason=reason))

    def rejection(self, member: str, reason: str) -> None:
        self.capture(
            "converted", lambda: self._add("converted", member, "rejection", None, parent="received", reason=reason)
        )

    def source(
        self,
        stage: Literal["verified", "proof"],
        entities: tuple[SourceEntity, ...],
        facts: tuple[SourceRelationship, ...],
        *,
        generator: str | None = None,
    ) -> None:
        def record() -> None:
            spans = {item.member_id: _span(item.span) for item in entities}
            parent: Stage | None = "bound" if stage == "verified" else None
            origin: Origin = "proof" if stage == "proof" else self._origin
            for entity in entities:
                member = entity.member_id
                self._add(
                    stage,
                    member,
                    "mention",
                    _span(entity.span),
                    label=entity.proposed_type,
                    parent_member=self._action_mentions.get(member) if parent else None,
                    parent=parent,
                    origin=origin,
                    generator=generator,
                )
            for fact in facts:
                key = fact.member_id
                if parent and (origin, self._ordinal, parent, key) not in self._indices:
                    key = key.rpartition(":")[0]
                self._add(
                    stage,
                    fact.member_id,
                    "relationship" if isinstance(fact.object, str) else "scalar",
                    _span(fact.span),
                    parent=parent,
                    parent_member=key,
                    origin=origin,
                    generator=generator,
                    subject=spans.get(fact.subject_member_id),
                    target=spans.get(fact.object) if isinstance(fact.object, str) else None,
                    label=fact.predicate,
                    qualification=fact.qualification,
                    reason=fact.reason,
                    attribution=spans.get(fact.attributed_to_member_id) if fact.attributed_to_member_id else None,
                    polarity=fact.polarity,
                    modality=fact.modality,
                )

        self.capture(stage, record)

    def _returned(self, result: ExtractionResult) -> None:

        observed = {item.member: item for stage in ("verified", "proof") for item in self._stages[stage].rows}
        for entity in result.entities:
            src = observed.get(entity.member_id)
            origin = src.origin if src else self._origin
            self._add(
                "returned",
                entity.member_id,
                "mention",
                _span(entity.span),
                label=entity.proposed_type,
                reason=entity.disposition,
                origin=origin,
                parent="proof" if origin == "proof" else "verified",
            )
        for edge in result.relationships:
            src = observed.get(edge.member_id)
            if edge.inference is not None:
                self._add(
                    "returned",
                    edge.member_id,
                    "group",
                    _span(edge.span),
                    origin="inference",
                    reason=edge.disposition,
                    label=edge.predicate,
                    generator="derived",
                )
                continue
            origin = src.origin if src else self._origin
            self._add(
                "returned",
                edge.member_id,
                src.kind if src else "group",
                _span(edge.span),
                origin=origin,
                parent="proof" if origin == "proof" else "verified",
                label=edge.predicate,
                subject=src.subject if src else None,
                target=src.object if src else None,
                attribution=_span(edge.attribution_span),
                qualification=edge.qualification,
                reason=edge.disposition,
                modality=edge.modality,
                polarity=edge.polarity,
            )
        if self._stages["received"].status == "not_reached":
            terminal = self._attempts[-1].outcome if self._attempts else "no_dispatch"
            self._stages["received"] = _Observation("unavailable", result.source_diagnostics.reason or terminal)

    def revoke(self) -> None:
        """Discard semantic material even when this trace was already published."""
        self._pending = None
        self._failure = "permission_lost"
        self._result_origin = None
        self._stages = {stage: _Observation("unavailable") for stage in _STAGES}
        self._native_spans.clear()
        self._indices.clear()
        self._action_mentions.clear()
        self._incomplete.clear()
        self._rejections.clear()
        self._suggestions = 0

    def _redact_rejected(self, result: ExtractionResult) -> None:
        # Transport can reject just one member, including a group with provider-named children.
        # Preserve the generated row keys, ancestry, offsets and closed reasons for loss analysis.
        rejected = {entry.member_id for entry in result.source_diagnostics.members
                    if entry.stage in ("transport", "binding") and entry.disposition == "rejected"}
        rejected.update(row.member for stage in ("converted", "bound") for row in self._stages[stage].rows
                        if row.origin == "luna" and row.kind == "rejection")
        hidden: set[str] = set()
        for name in ("received", "converted", "bound"):
            rows = self._stages[name].rows
            for i, row in enumerate(rows):
                if row.origin == "luna" and (row.member in rejected or hidden.intersection(row.parents)):
                    hidden.add(row.key)
                    rows[i] = row.model_copy(update={"member": row.key, "label": None})

    def finish(self, result: ExtractionResult) -> None:
        self._pending = None
        if result.source != SourceReference.from_message(self._message):
            raise ValueError("Discovery result source mismatch")
        self._result_origin = result.source_diagnostics.origin
        self._attempts = result.source_diagnostics.dispatches
        self._elapsed = (perf_counter() - self._started) * 1000
        self.capture("returned", lambda: self._returned(result))
        if self._profile.mode in ("experiments", "grounded"):
            self._redact_rejected(result)
        self._publish(result.source)

    def finish_denied(self, source: SourceStage) -> None:
        if source.message != self._message:
            raise ValueError("Discovery source mismatch")
        self.revoke()
        self._attempts = source.source_diagnostics.dispatches
        self._elapsed = (perf_counter() - self._started) * 1000
        self._publish(SourceReference.from_message(self._message))

    def _publish(self, source: SourceReference) -> None:
        if self.allowed:
            try:
                self._profile.publish(source, self)
            except _CAPTURE_ERRORS:
                _LOG.warning("Source discovery receipt unavailable")

    def export(self) -> dict[str, object]:
        if not self.allowed:
            raise PermissionError("Discovery permission expired")
        stages = {}
        for name, observation in self._stages.items():
            stages[name] = {
                "status": "unavailable" if self._failure else observation.status,
                "reason": None if self._failure == "permission_lost" else self._failure or observation.reason,
                "rows": [] if self._failure else [row.model_dump(mode="json") for row in observation.rows],
            }
        attempts = [
            {
                "ordinal": item.ordinal,
                "outcome": item.outcome,
                "dispatched": item.dispatched,
                "incomplete_reason": self._incomplete.get(item.ordinal),
                "rejection_reason": self._rejections.get(item.ordinal),
                "input_tokens": self._tokens.get(item.ordinal, (None, None))[0],
                "output_tokens": self._tokens.get(item.ordinal, (None, None))[1],
            }
            for item in self._attempts
        ]
        complete = not self._failure and all(s.status not in ("partial", "unavailable") for s in self._stages.values())
        return {
            "complete": complete,
            "stages": stages,
            "attempts": attempts,
            "source_sha256": self._message.digest,
            "origin": self._result_origin,
            "elapsed_ms": round(self._elapsed, 3),
            "native_calls": self._native_calls,
            "native_proof_calls": self._proof_calls,
            "native_hint_calls": self._hint_calls,
            "suggestion_count": self._suggestions,
            "producer": self._origin,
            "batch": self._ordinal,
        }

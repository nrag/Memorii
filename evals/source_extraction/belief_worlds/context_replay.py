"""Invocation-local, authorized rolling history for the direct trial."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    ExtractionResult,
    GraphSnapshot,
    ResolvedStage,
    SourceMessage,
    SourceReference,
)
from memorii.core.semantic_ingestion.context_prompts import SchemaHint

from .producer import ExtractorSession
from .replay import (
    Delivery,
    RecordedOutcome,
    ReplayGraph,
    ReplayInputError,
    ReplayStep,
    _Context,
    _continue_evaluation,
    _position,
    _Reader,
    _validate_message,
)
from .replay_context import ReplayProfile


class _GrantedReader(_Reader):
    grant_context: _Context | None = None

    def _check(self, snapshot: GraphSnapshot) -> None:
        super()._check(snapshot)
        if self.grant_context is not None and not self.grant_context.current():
            raise OSError("prior_sources_not_authorized")


@dataclass(frozen=True)
class HistoryRead:
    message: SourceMessage
    reader: _Reader
    snapshot: GraphSnapshot
    hints: tuple[SchemaHint, ...]
    sources: tuple[SourceMessage, ...]
    _current: Callable[[HistoryRead], bool]

    def current(self) -> bool:
        return self._current(self)


class DirectHistory:
    def __init__(self, scope: str, clock: Callable[[], datetime], profile: ReplayProfile, *,
                 snapshot_ttl: timedelta = timedelta(minutes=3)) -> None:
        self.snapshot_ttl = snapshot_ttl
        self.scope, self.clock, self.profile = scope, clock, profile
        self.graph = ReplayGraph(scope=scope)
        self.steps: list[ReplayStep] = []

    def fork(self) -> DirectHistory:
        branch = DirectHistory(self.scope, self.clock, self.profile, snapshot_ttl=self.snapshot_ttl)
        branch.graph = self.graph
        return branch

    def begin(self, message: SourceMessage) -> HistoryRead:
        message = _validate_message(message, self.scope)
        graph = self.graph
        if any((d.message.source_id, d.message.revision) == (message.source_id, message.revision)
               for d in graph.deliveries):
            raise ReplayInputError("duplicate_source_envelope")
        if graph.cutoff is not None and message.observed_at < graph.cutoff:
            raise ReplayInputError("out_of_order_source_envelope")
        reader = _GrantedReader(graph, message, self.clock, profile=self.profile, snapshot_ttl=self.snapshot_ttl)
        snapshot = reader.open_snapshot(scope=self.scope, as_of=reader.as_of)
        context = reader.context()
        receipts = tuple(d.receipt for d in graph.deliveries)
        if (context is None or tuple(context.deliveries) != receipts or context.grant is None
                or not set(receipts).issubset(context.grant.allowed_sources) or not context.current()):
            raise ReplayInputError("prior_sources_not_authorized")
        reader.grant_context = context

        def current(candidate: HistoryRead) -> bool:
            now = self.clock()
            return (candidate is issued and self.graph is graph and now.utcoffset() is not None and now < snapshot.expires_at
                    and context.current())

        cut = graph._cut()
        active = tuple(p for p in graph._active_at(cut) if p.status == "supported" and p.applicable(reader.as_of)
                       and p.evidence)
        eligible = [e for e in graph.entities if e.cursor <= cut.cursor and e.knowledge_ordinal <= cut.ordinal
                    and e.name.strip() and e.evidence.span is not None and e.name in e.evidence.span.quote
                    and graph._evidence_visible(e.evidence, cut)]
        eligible.sort(key=lambda e: (e.name.casefold() not in message.text.casefold(), -e.cursor, e.name.casefold()))
        hints = []
        seen: set[str] = set()
        for entity in eligible:
            if entity.name in seen:
                continue
            predicates = sorted({p.predicate for p in active if p.subject_id == entity.entity_id or
                                 isinstance(p.object, EntityReference) and p.object.entity_id == entity.entity_id})
            hints.append(SchemaHint(name=entity.name, type_label=entity.proposed_type, predicates=tuple(predicates[:8])))
            seen.add(entity.name)
            if len(hints) == 24:
                break
        issued = HistoryRead(message, reader, snapshot, tuple(hints), tuple(d.message for d in graph.deliveries), current)
        return issued

    def advance(self, read: HistoryRead, resolved: ResolvedStage, result: ExtractionResult,
                session: ExtractorSession) -> dict[str, object]:
        if (not read.current() or read.reader._graph is not self.graph or resolved.source.message != read.message
                or read.reader.snapshot != read.snapshot
                or (resolved.read_context.snapshot != read.snapshot and not (
                    resolved.read_context.snapshot is None and (
                        resolved.read_context.reason == "graph_not_needed"
                        or (resolved.read_context.status == "complete"
                            and all(entity.literal is not None for entity in resolved.source.entities)))))
                or result.read_context != resolved.read_context
                or result.source != SourceReference.from_message(read.message)
                or not session.extractor.source_processing_is_authorized(read.message)
                or any(not session.extractor.source_processing_is_authorized(item) for item in read.sources)):
            raise ReplayInputError("history_read_stale_or_unauthorized")
        graph = self.graph
        position = _position(graph, read.message.observed_at)
        delivery = Delivery(graph.cursor + 1, read.message, position, graph.knowledge_ordinal + 1)
        updated = replace(graph, cursor=delivery.cursor, cutoff=position, knowledge_ordinal=delivery.knowledge_ordinal,
                          deliveries=(*graph.deliveries, delivery))
        step = _continue_evaluation(session.extractor, resolved, result, read.reader, graph, updated,
                                    session.qualification, session.policy, self.clock, position, self.profile)
        if not read.current() or not session.extractor.source_processing_is_authorized(read.message) or any(
            not session.extractor.source_processing_is_authorized(item) for item in read.sources
        ):
            raise ReplayInputError("history_read_stale_or_unauthorized")
        outcome = RecordedOutcome(step.source, step.resolved, step.result, step.admitted, step.failures, step.reads)
        delivery = replace(delivery, outcome=outcome)
        self.graph = replace(step.after, deliveries=(*graph.deliveries, delivery))
        step = replace(step, after=self.graph, recorded_outcome=outcome)
        self.steps.append(step)
        return {
            "before": {"entities": len(graph.entities), "propositions": len(graph.propositions)},
            "after": {"entities": len(self.graph.entities), "propositions": len(self.graph.propositions)},
            "read_hits": sum(len(row.matches) for row in step.reads.identity) +
                         sum(len(row.propositions) for row in step.reads.propositions),
            "admitted": [{"member_id": effect.member_id, "disposition": effect.disposition,
                          "proposition": effect.proposition.model_dump(mode="json")} for effect in step.admitted],
            "failures": [{"member_id": item.member_id, "reason": item.reason, "family": item.family}
                         for item in step.failures],
            "inventory": {"entities": [{"name": e.name, "type": e.proposed_type,
                                         "evidence": e.evidence.model_dump(mode="json")} for e in self.graph.entities],
                          "propositions": [p.model_dump(mode="json") for p in self.graph.propositions]},
        }

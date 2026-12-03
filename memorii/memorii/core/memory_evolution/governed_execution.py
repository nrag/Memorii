"""Continuation projection for a verified, complete task observation cohort."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from memorii.core.memory_evolution.execution import (
    ActionEvent,
    ContinuationDecision,
    ContinuationResolutionStatus,
    WorkStateSnapshot,
    WorkStateStatus,
    reduce_work_states,
    resolve_continuation,
)
from memorii.core.memory_evolution.graph_observation_records import ObservedActionRevision, ObservedCitationRecord
from memorii.core.memory_evolution.graph_observation_streams import (
    ActionRevisionStreamRecord,
    CitationStreamRecord,
    GraphObservationStreamRecord,
    ProvenanceStreamRecord,
)
from memorii.core.memory_evolution.models import MemoryScope


class ExecutionObservationUnavailableError(ValueError):
    """The cohort cannot safely support a continuation decision."""


@dataclass(frozen=True)
class ScopedExecutionContinuation:
    decision: ContinuationDecision
    selected_action: ObservedActionRevision | None = None
    selected_citations: tuple[ObservedCitationRecord, ...] = ()
    supporting_action_revision_ids: tuple[str, ...] = ()
    work_state: WorkStateSnapshot | None = None


def project_execution_continuation(
    *,
    stream: tuple[GraphObservationStreamRecord, ...],
    task_scope: MemoryScope,
    task_source_ids: frozenset[str],
    system_as_of: datetime,
    reference_time: datetime | None = None,
) -> ScopedExecutionContinuation:
    """Project native action evidence inside the protected observation owner."""

    valid_at = system_as_of if reference_time is None else reference_time
    if not task_scope.task_id or system_as_of.utcoffset() is None or valid_at.utcoffset() is None:
        raise ExecutionObservationUnavailableError("continuation requires an exact task and timezone-aware read coordinates")

    citations: dict[str, list[ObservedCitationRecord]] = defaultdict(list)
    provenance = {}
    for item in stream:
        if isinstance(item, CitationStreamRecord):
            citation = item.payload
            if citation.cited_record_kind == "action_revision" and not citation.boundary:
                citations[citation.cited_record_id].append(citation)
        elif isinstance(item, ProvenanceStreamRecord):
            provenance[item.primary_key] = item.payload

    events: list[ActionEvent] = []
    evidence: dict[str, tuple[ObservedActionRevision, tuple[ObservedCitationRecord, ...]]] = {}
    branch_actions: dict[str, str] = {}
    for item in stream:
        if not isinstance(item, ActionRevisionStreamRecord):
            continue
        revision = item.payload
        branch_id = revision.execution_branch_id
        sources = frozenset(revision.source_ids)
        if revision.boundary or branch_id is None or sources.isdisjoint(task_source_ids):
            continue
        if not sources.issubset(task_source_ids):
            raise ExecutionObservationUnavailableError("action revision crosses the exact task scope")
        if revision.system_interval.start.utcoffset() is None:
            raise ExecutionObservationUnavailableError("action revision has no protected system time")
        event_time = revision.valid_interval.start if revision.valid_interval else revision.system_interval.start
        if event_time.utcoffset() is None or (
            revision.valid_interval is not None
            and revision.valid_interval != revision.temporal_decision_binding.decision_closure.resolved_interval
        ):
            raise ExecutionObservationUnavailableError("action event time differs from its retained decision")
        if revision.system_interval.start > system_as_of or event_time > valid_at:
            continue
        try:
            state = WorkStateStatus(revision.action_state)
        except ValueError as exc:
            raise ExecutionObservationUnavailableError("action state has no execution lifecycle meaning") from exc
        if state is WorkStateStatus.UNKNOWN:
            raise ExecutionObservationUnavailableError("action state has no execution lifecycle meaning")
        if branch_actions.setdefault(branch_id, revision.logical_action_id) != revision.logical_action_id:
            raise ExecutionObservationUnavailableError("execution branch has conflicting logical action identity")

        revision_id = revision.action_revision_id
        revision_citations = tuple(citations[revision_id])
        if (
            frozenset(citation.source_id for citation in revision_citations) != sources
            or any(citation.source_id != citation.source_span.source_id for citation in revision_citations)
            or not revision.provenance_ids
        ):
            raise ExecutionObservationUnavailableError("action revision is missing exact source evidence")
        for provenance_id in revision.provenance_ids:
            binding = provenance.get(provenance_id)
            if (
                binding is None
                or binding.boundary
                or binding.record_kind != "action_revision"
                or binding.record_id != revision_id
                or frozenset(binding.source_ids) != sources
            ):
                raise ExecutionObservationUnavailableError("action provenance differs from retained source evidence")
        evidence[revision_id] = (revision, revision_citations)
        events.append(
            ActionEvent(
                event_id=revision_id,
                target_entity_ids=[branch_id],
                task_id=task_scope.task_id,
                session_id=task_scope.session_id,
                user_id=task_scope.user_id,
                scope_key=task_scope.scope_key,
                event_time=event_time,
                transaction_time=revision.system_interval.start,
                explicit_status=state,
                evidence_event_ids=[revision_id],
            )
        )

    snapshot = reduce_work_states(events)
    if snapshot.ambiguous_branch_ids:
        return ScopedExecutionContinuation(
            decision=ContinuationDecision(
                status=ContinuationResolutionStatus.AMBIGUOUS,
                rationale="one or more task branches have unresolved lifecycle ambiguity",
                candidate_branch_ids=snapshot.ambiguous_branch_ids,
            ),
            work_state=snapshot,
        )
    decision = resolve_continuation(
        snapshot,
        (),
        requested_scope_key=task_scope.scope_key,
        requested_task_id=task_scope.task_id,
        requested_session_id=task_scope.session_id,
        requested_user_id=task_scope.user_id,
    )
    if decision.action_event_id is None:
        return ScopedExecutionContinuation(decision=decision, work_state=snapshot)
    selected = next(state for state in snapshot.states if state.last_event_id == decision.action_event_id)
    selected_action, selected_citations = evidence[decision.action_event_id]
    return ScopedExecutionContinuation(
        decision=decision,
        selected_action=selected_action,
        selected_citations=selected_citations,
        supporting_action_revision_ids=tuple(selected.evidence_event_ids),
        work_state=snapshot,
    )

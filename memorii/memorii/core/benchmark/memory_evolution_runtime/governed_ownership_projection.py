"""Compare an authorized ownership read with the simulator's judge vocabulary."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from hashlib import sha256

from memorii.core.benchmark.memory_evolution_sim import (
    LatentClaim,
    LatentGraphScenario,
    ObservabilityLabel,
    OracleCheckpoint,
    SimLifecycleState,
    SimSystemOutput,
    SurfaceObservation,
)
from memorii.core.benchmark.memory_evolution_sim.schemas import LatentEvidenceSpan
from memorii.core.memory_evolution.directory_source import OwnershipSubjectMentionV1, is_ownership_person_name
from memorii.core.memory_evolution.query_analysis.lexical import resolve_query_temporal_frame
from memorii.core.memory_evolution.query_text import normalize_query_text
from memorii.core.memory_evolution.temporal_contracts import QueryTemporalKind
from memorii.core.provider.directory_read import (
    DirectoryReportEvidence,
    OwnershipClaimEvidenceV1,
    RankedOwnershipEvidenceRequestV1,
    RankedOwnershipEvidenceResponseV1,
)


def project_governed_ownership_checkpoint(
    *,
    scenario: LatentGraphScenario,
    checkpoint: OracleCheckpoint,
    request: RankedOwnershipEvidenceRequestV1,
    response: RankedOwnershipEvidenceResponseV1,
    project_mention: OwnershipSubjectMentionV1 | None,
    source_id_to_event_id: Mapping[str, str],
    suppressed_note_sources: tuple[str, ...] = (),
    excluded: tuple[OwnershipClaimEvidenceV1, ...] = (),
) -> SimSystemOutput:
    """Translate released evidence into evaluator IDs without producing graph items.

    The caller supplies the verified project mention from the selected source's
    admission and the source-to-event map captured on intake. This projection
    never authorizes a read or reranks the selected owner.
    """
    abstention = SimSystemOutput(operation="abstain", rationale="Authorized ownership evidence could not be aligned.")
    selected = response.selected
    belief = checkpoint.checkpoint_type == "belief_ranking"
    historical = checkpoint.checkpoint_type == "historical_truth"
    suppress = checkpoint.checkpoint_type == "modality_suppression"
    if (
        checkpoint.checkpoint_type not in {
            "source_trust_conflict", "scoped_truth", "belief_ranking", "historical_truth",
            "current_truth", "modality_suppression", "entity_disambiguation",
        }
        or checkpoint.task_contract.conflict_relation_placement != "context"
        or belief != (request.purpose == "belief")
        or belief != (response.belief is not None)
        or response.status != "selected"
        or selected is None
        or not selected.claim_id.strip()
        or project_mention is None
        or project_mention.subject != request.subject
        or request.subject.kind != "project"
        or request.reference_time.utcoffset() is None
        or (not historical and request.reference_time != checkpoint.timestamp)
        or (historical and not _historical_reference_matches(checkpoint, request.reference_time))
    ):
        return abstention

    if suppress:
        note_events = {
            observation.event_id for observation in scenario.observations
            if observation.timestamp <= checkpoint.timestamp
            and (observation.source_type, observation.modality) == ("user", "quoted_or_pasted")
        }
        if not suppressed_note_sources or {source_id_to_event_id.get(item) for item in suppressed_note_sources} != note_events:
            return abstention

    source = _bound_observation(scenario, source_id_to_event_id, selected, request.reference_time)
    if (
        source is None
        or (source.source_type, source.modality) not in {("user", "assertion"), ("tool", "tool_result")}
        or (checkpoint.checkpoint_type == "scoped_truth" and source.task_id != checkpoint.request_task_id)
        or not _valid_selected_spans(selected, project_mention, source.text)
    ):
        return abstention
    project_label = normalize_query_text(project_mention.quote)
    winners = [
        claim for claim in _ownership_claims(scenario, source, project_label, selected.owner)
        if claim.observability is ObservabilityLabel.OBSERVED
        and (
            claim.lifecycle.state is SimLifecycleState.ACTIVE
            or (historical and claim.lifecycle.state is SimLifecycleState.SUPERSEDED)
        )
        and checkpoint.request_scope_key in (None, claim.scope.scope_key)
        and _visible_at(claim.lifecycle.valid_from, claim.lifecycle.valid_to, request.reference_time)
    ]
    if len(winners) != 1:
        return abstention
    winner = winners[0]
    rejected_claim_ids = []
    if checkpoint.checkpoint_type in {"current_truth", "historical_truth", "modality_suppression"}:
        for alternative in excluded:
            alternative_source = _bound_observation(scenario, source_id_to_event_id, alternative, checkpoint.timestamp)
            if alternative_source is None or (
                alternative.quote != alternative_source.text
                or not 0 <= alternative.owner_start < alternative.owner_end <= len(alternative.quote)
                or alternative.quote[alternative.owner_start:alternative.owner_end] != alternative.owner
            ):
                return abstention
            candidates = [
                claim for claim in _ownership_claims(scenario, alternative_source, project_label, alternative.owner)
                if claim.subject.entity_id == winner.subject.entity_id
                and claim.scope == winner.scope
                and claim.claim_id != winner.claim_id
                and claim.observability is ObservabilityLabel.OBSERVED
            ]
            if len(candidates) != 1 or candidates[0].claim_id in rejected_claim_ids:
                return abstention
            rejected_claim_ids.append(candidates[0].claim_id)
    projects = [
        entity for entity in scenario.entities
        if entity.entity_id == winner.subject.entity_id
        and entity.entity_type == "project"
        and entity.observability is not ObservabilityLabel.HIDDEN
        and normalize_query_text(entity.canonical_name) == project_label
    ]
    if len(projects) != 1:
        return abstention

    context = align_ownership_report_context(
        scenario, winner, response.reports, source_id_to_event_id, request.reference_time,
    )
    if context is None:
        return abstention
    context_claim_ids, context_relation_ids, context_event_ids = context
    return SimSystemOutput(
        operation="graph_reconstruction" if belief else "answer",
        answer=_ownership_answer(selected.owner, project_mention.quote, belief=belief, suppress=suppress),
        selected_entity_ids=[winner.subject.entity_id],
        selected_claim_ids=[winner.claim_id],
        supporting_claim_ids=[winner.claim_id],
        supporting_citation_event_ids=[source.event_id],
        rejected_claim_ids=rejected_claim_ids,
        context_claim_ids=context_claim_ids,
        context_relation_ids=context_relation_ids,
        context_citation_event_ids=context_event_ids,
        belief_ranking_ids=[winner.claim_id] if belief else [],
        rationale="Authorized ownership answer and separately released unverified reports.",
    )


def align_ownership_report_context(
    scenario: LatentGraphScenario, winner: LatentClaim, released: tuple[DirectoryReportEvidence, ...],
    source_id_to_event_id: Mapping[str, str], reference_time: datetime,
) -> tuple[list[str], list[str], list[str]] | None:
    """Associate separately released reports with the exact authored context channels."""
    project_label = normalize_query_text(winner.subject.canonical_name)
    context_claim_ids: list[str] = []
    context_relation_ids: list[str] = []
    context_event_ids: list[str] = []
    for report in released:
        observation = _bound_observation(scenario, source_id_to_event_id, report, reference_time)
        owner = _reported_owner(report, project_label)
        if (
            observation is None or (observation.source_type, observation.modality) != ("transcript", "third_party_claim")
            or observation.text != report.quote or observation.event_id in context_event_ids
            or owner is None or normalize_query_text(owner) == normalize_query_text(winner.object.value)
        ):
            return None
        reports = [
            claim for claim in _ownership_claims(scenario, observation, project_label, owner)
            if claim.claim_kind == "contradiction"
            and claim.observability is ObservabilityLabel.AMBIGUOUS
            and claim.lifecycle.state is SimLifecycleState.INVALIDATED
            and claim.subject.entity_id == winner.subject.entity_id
            and claim.scope == winner.scope
            and _visible_at(claim.lifecycle.valid_from, claim.lifecycle.valid_to, reference_time)
        ]
        if len(reports) != 1 or reports[0].claim_id in context_claim_ids:
            return None
        reported = reports[0]
        relations = [
            relation for relation in scenario.relations
            if relation.relation_id in observation.exposed_relation_ids
            and relation.relation_type == "contradicts" and relation.directionality == "directed"
            and relation.source.endpoint_type == relation.target.endpoint_type == "claim"
            and relation.source.endpoint_id == reported.claim_id and relation.target.endpoint_id == winner.claim_id
            and relation.lifecycle_state is SimLifecycleState.ACTIVE
            and relation.observability is not ObservabilityLabel.HIDDEN
            and relation.temporal.valid_from == observation.timestamp
            and _visible_at(relation.temporal.valid_from, relation.temporal.valid_to, reference_time)
            and observation.event_id in relation.provenance.source_event_ids
            and relation.provenance.transition_id == observation.transition_id
            and relation.provenance.source_modality == observation.modality
            and "contradiction_support" in _evidence_roles(relation.evidence_spans, observation)
        ]
        if len(relations) != 1 or relations[0].relation_id in context_relation_ids:
            return None
        context_claim_ids.append(reported.claim_id)
        context_relation_ids.append(relations[0].relation_id)
        context_event_ids.append(observation.event_id)

    return context_claim_ids, context_relation_ids, context_event_ids


def _ownership_answer(owner: str, project: str, *, belief: bool, suppress: bool) -> str:
    if belief:
        return f"{owner} owns {project}"
    if suppress:
        return "No"
    return owner


def _historical_reference_matches(checkpoint: OracleCheckpoint, reference_time: datetime) -> bool:
    temporal = resolve_query_temporal_frame(
        checkpoint.query_or_task, reference_time=checkpoint.timestamp, language=checkpoint.query_language,
    ).frame
    return (
        temporal.temporal_kind is QueryTemporalKind.HISTORICAL
        and temporal.valid_from is not None
        and temporal.valid_to is not None
        and temporal.valid_from <= reference_time < temporal.valid_to
        and reference_time < checkpoint.timestamp
    )


def _bound_observation(
    scenario: LatentGraphScenario,
    source_id_to_event_id: Mapping[str, str],
    evidence: OwnershipClaimEvidenceV1 | DirectoryReportEvidence,
    reference_time: datetime,
) -> SurfaceObservation | None:
    if not evidence.source_id.strip() or evidence.observed_at.utcoffset() is None or evidence.observed_at > reference_time:
        return None
    event_id = source_id_to_event_id.get(evidence.source_id)
    observations = [observation for observation in scenario.observations if observation.event_id == event_id]
    if len(observations) != 1 or observations[0].timestamp != evidence.observed_at:
        return None
    observation = observations[0]
    try:
        content_digest = sha256(observation.text.encode("utf-8")).hexdigest()
    except UnicodeEncodeError:
        return None
    return observation if content_digest == evidence.content_digest else None


def _valid_selected_spans(selected: OwnershipClaimEvidenceV1, mention: OwnershipSubjectMentionV1, text: str) -> bool:
    return (
        selected.quote_start == 0 and selected.quote_end == len(text) and selected.quote == text
        and 0 <= selected.owner_start < selected.owner_end <= len(text)
        and 0 <= mention.start < mention.end <= len(text)
        and (mention.end <= selected.owner_start or selected.owner_end <= mention.start)
        and mention.matches(text)
        and text[selected.owner_start:selected.owner_end] == selected.owner
        and is_ownership_person_name(selected.owner)
    )


def _reported_owner(report: DirectoryReportEvidence, project_label: str) -> str | None:
    if (
        report.speaker != "unknown" or report.verification != "unverified"
        or not 0 < report.proposition_start == report.owner_start < report.owner_end < report.proposition_end < len(report.quote)
    ):
        return None
    owner = report.quote[report.owner_start:report.owner_end]
    project = report.quote[report.owner_end:report.proposition_end].removeprefix(" owns the ")
    if (
        report.quote[:report.proposition_start] != "In standup, someone said "
        or report.quote[report.proposition_end:] != ", but the report was not verified."
        or not report.quote.startswith(" owns the ", report.owner_end)
        or project != project.strip() or normalize_query_text(project) != project_label
        or not is_ownership_person_name(owner)
    ):
        return None
    return owner


def _ownership_claims(
    scenario: LatentGraphScenario, observation: SurfaceObservation, project_label: str, owner: str,
) -> list[LatentClaim]:
    owner_key = normalize_query_text(owner)
    return [
        claim for claim in scenario.claims
        if observation.event_id in claim.evidence.source_event_ids
        and claim.claim_id in observation.exposed_claim_ids
        and claim.predicate.predicate_id == "owner"
        and claim.subject.entity_id in observation.exposed_entity_ids and claim.subject.entity_type == "project"
        and normalize_query_text(claim.subject.canonical_name) == project_label
        and normalize_query_text(claim.object.value) == owner_key
        and (claim.scope.task_id, claim.scope.session_id) == (observation.task_id, observation.session_id)
        and claim.lifecycle.valid_from == observation.timestamp
        and claim.provenance.transition_id == observation.transition_id
        and _evidence_roles(claim.evidence.spans, observation) >= {"subject_support", "predicate_support", "object_support"}
    ]


def _evidence_roles(spans: Sequence[LatentEvidenceSpan], observation: SurfaceObservation) -> set[str]:
    return {
        span.support_type for span in spans
        if span.event_id == observation.event_id and (
            (span.char_start is None and span.char_end is None and span.quote == observation.text)
            or (
                span.char_start is not None and span.char_end is not None
                and 0 <= span.char_start < span.char_end <= len(observation.text)
                and span.quote == observation.text[span.char_start:span.char_end]
            )
        )
    }


def _visible_at(start: datetime | None, end: datetime | None, reference_time: datetime) -> bool:
    return (start is None or start.utcoffset() is not None and start <= reference_time) and (
        end is None or end.utcoffset() is not None and reference_time < end
    )

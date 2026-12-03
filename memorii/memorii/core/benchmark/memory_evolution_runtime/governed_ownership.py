"""Benchmark evaluation of a governed ownership session's released evidence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from memorii.core.benchmark.memory_evolution_runtime.governed_ownership_projection import (
    project_governed_ownership_checkpoint,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeCheckpointReadRequest,
    RuntimeObservation,
    runtime_checkpoint_batches,
    runtime_observation,
    runtime_read_request,
)
from memorii.core.benchmark.memory_evolution_sim import (
    JudgeAggregate,
    LatentGraphScenario,
    SimSystemOutput,
    judge_sim_checkpoint,
)
from memorii.core.memory_evolution.directory_source import OwnershipSubjectMentionV1, OwnershipSubjectV1
from memorii.core.memory_evolution.models import MemoryGraphNodeType, MemoryGraphSnapshot
from memorii.core.provider.directory_read import (
    OwnershipClaimEvidenceV1,
    RankedOwnershipEvidenceRequestV1,
    RankedOwnershipEvidenceResponseV1,
)


@dataclass(frozen=True)
class OwnershipIntake:
    source_id: str
    role: Literal["ownership_assertion", "unverified_report", "pasted_note", "source_only"]
    subject: OwnershipSubjectV1


@dataclass(frozen=True)
class ObservedOwnershipClaim:
    source_id: str
    source_digest: str
    preparation_fingerprint: str
    segment_id: str
    operation_fence_id: str
    claim_id: str
    subject_binding_digest: str
    subject_logical_entity_id: str
    source_terminal_digest: str


@dataclass(frozen=True)
class ObservedOwnershipPrefix:
    graph_revision: str
    observation_revision: str
    claims: tuple[ObservedOwnershipClaim, ...]
    source_only_ids: tuple[str, ...]
    unverified_report_ids: tuple[str, ...]
    pasted_note_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class GovernedOwnershipRead:
    request: RankedOwnershipEvidenceRequestV1
    response: RankedOwnershipEvidenceResponseV1
    selected_subject: OwnershipSubjectMentionV1
    prefix: ObservedOwnershipPrefix
    excluded: tuple[OwnershipClaimEvidenceV1, ...] = ()


class GovernedOwnershipSession(Protocol):
    def ingest(self, position: int, observation: RuntimeObservation, /) -> OwnershipIntake | None: ...

    def read_checkpoint(self, request: RuntimeCheckpointReadRequest, /) -> GovernedOwnershipRead | None: ...


@dataclass(frozen=True)
class GovernedOwnershipScore:
    judge: JudgeAggregate
    output: SimSystemOutput
    observed_prefix: ObservedOwnershipPrefix | None
    observations_seen: int
    observations_outside_enrollment: int
    issues: tuple[str, ...]


def ownership_read_matches_graph(
    read: GovernedOwnershipRead, snapshot: MemoryGraphSnapshot, source_only_ids: set[str],
) -> bool:
    """Tie each authorized read channel to truthful snapshot or retention evidence."""
    selected = read.response.selected
    if selected is None:
        return False
    candidates = (selected, *read.excluded)
    if read.response.belief is not None:
        candidates += tuple(candidate for tier in read.response.belief.tiers for candidate in tier)
    claim_sources = {
        node.canonical_id: frozenset(node.source_record_ids)
        for node in snapshot.nodes if node.node_type == MemoryGraphNodeType.CLAIM
    }
    return (
        all(candidate.source_id in claim_sources.get(candidate.claim_id, ()) for candidate in candidates)
        and {item.source_id for item in read.response.reports}.issubset(source_only_ids)
        and set(read.prefix.pasted_note_ids).issubset(source_only_ids)
    )


def evaluate_governed_ownership_scenario(
    *, scenario: LatentGraphScenario, session: GovernedOwnershipSession,
) -> tuple[GovernedOwnershipScore, ...]:
    """Use the benchmark's chronological schedule and judges without fabricating graph items."""
    source_events: dict[str, str] = {}
    intakes: dict[str, OwnershipIntake] = {}
    scores: list[GovernedOwnershipScore] = []
    outside_enrollment = 0
    for batch in runtime_checkpoint_batches(scenario):
        for position, observation in batch.observations:
            result = session.ingest(position, runtime_observation(observation))
            if result is None:
                outside_enrollment += 1
                continue
            if not result.source_id or result.source_id in source_events:
                raise ValueError("governed ownership intake did not return a unique source identity")
            source_events[result.source_id] = observation.event_id
            intakes[result.source_id] = result
        read = session.read_checkpoint(runtime_read_request(batch.checkpoint))
        issues = _audit_ownership_prefix(read, intakes)
        output = (
            project_governed_ownership_checkpoint(
                scenario=scenario, checkpoint=batch.checkpoint, request=read.request, response=read.response,
                project_mention=read.selected_subject, source_id_to_event_id=source_events,
                suppressed_note_sources=read.prefix.pasted_note_ids,
                excluded=read.excluded,
            )
            if read is not None and not issues
            else SimSystemOutput(operation="abstain", rationale="Verified ownership intake or read evidence is unavailable.")
        )
        scores.append(GovernedOwnershipScore(
            judge=judge_sim_checkpoint(scenario=scenario, checkpoint=batch.checkpoint, output=output),
            output=output, observed_prefix=read.prefix if read is not None else None,
            observations_seen=len(intakes) + outside_enrollment, observations_outside_enrollment=outside_enrollment,
            issues=issues,
        ))
    return tuple(scores)


def _audit_ownership_prefix(
    read: GovernedOwnershipRead | None, intakes: dict[str, OwnershipIntake],
) -> tuple[str, ...]:
    if read is None or read.response.selected is None:
        return ("ranked_read_unavailable",)
    prefix = read.prefix
    expected_claims = {key for key, value in intakes.items() if value.role == "ownership_assertion"}
    expected_reports = {key for key, value in intakes.items() if value.role == "unverified_report"}
    expected_released_reports = {key for key in expected_reports if intakes[key].subject == read.request.subject}
    expected_source_only = {key for key, value in intakes.items() if value.role != "ownership_assertion"}
    requested_subject_digest = read.request.subject.binding_digest()
    issues: list[str] = []
    claims = {item.source_id: item for item in prefix.claims}
    if len(claims) != len(prefix.claims) or claims.keys() != expected_claims:
        issues.append("committed_claim_sources_mismatch")
    subject_targets: dict[str, str] = {}
    for claim in prefix.claims:
        intake = intakes.get(claim.source_id)
        if (
            intake is None
            or claim.subject_binding_digest != intake.subject.binding_digest()
            or subject_targets.setdefault(claim.subject_binding_digest, claim.subject_logical_entity_id)
            != claim.subject_logical_entity_id
        ):
            issues.append("committed_claim_subject_mismatch")
            break
    if len({item.claim_id for item in prefix.claims}) != len(prefix.claims):
        issues.append("committed_claim_id_reused")
    selected = read.response.selected
    if (
        (committed := claims.get(selected.source_id)) is None
        or committed.claim_id != selected.claim_id
        or committed.subject_binding_digest != requested_subject_digest
    ):
        issues.append("selected_claim_missing_from_verified_graph")
    if read.response.belief is not None and any(
        (record := claims.get(candidate.source_id)) is None
        or record.claim_id != candidate.claim_id
        or record.subject_binding_digest != requested_subject_digest
        for tier in read.response.belief.tiers for candidate in tier
    ):
        issues.append("ranked_claim_missing_from_verified_graph")
    if any(
        (
            (record := claims.get(candidate.source_id)) is None
            or record.claim_id != candidate.claim_id
            or record.subject_binding_digest != requested_subject_digest
            or candidate.claim_id == selected.claim_id
        )
        for candidate in read.excluded
    ) or len({candidate.claim_id for candidate in read.excluded}) != len(read.excluded):
        issues.append("excluded_claim_missing_from_verified_graph")
    if set(prefix.source_only_ids) != expected_source_only or len(prefix.source_only_ids) != len(expected_source_only):
        issues.append("source_only_intake_mismatch")
    expected_notes = {key for key, value in intakes.items() if value.role == "pasted_note"}
    if set(prefix.pasted_note_ids) != expected_notes or len(prefix.pasted_note_ids) != len(expected_notes):
        issues.append("pasted_note_retention_mismatch")
    if (
        set(prefix.unverified_report_ids) != expected_reports
        or len(prefix.unverified_report_ids) != len(expected_reports)
        or {item.source_id for item in read.response.reports} != expected_released_reports
        or len(read.response.reports) != len(expected_released_reports)
    ):
        issues.append("unverified_report_context_mismatch")
    return tuple(issues)

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta
from hashlib import sha256

import pytest
from memorii.core.benchmark.calibration.policy import DEFAULT_LIVE_CERTIFICATION_POLICY
from memorii.core.benchmark.memory_evolution_runtime.governed_ownership import (
    GovernedOwnershipRead,
    ObservedOwnershipClaim,
    ObservedOwnershipPrefix,
    OwnershipIntake,
    evaluate_governed_ownership_scenario,
)
from memorii.core.benchmark.memory_evolution_runtime.governed_ownership_projection import (
    project_governed_ownership_checkpoint,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeCheckpointReadRequest,
    RuntimeObservation,
)
from memorii.core.benchmark.memory_evolution_sim import (
    JudgeVerdict,
    LatentGraphScenario,
    OracleCheckpoint,
    SimSystemOutput,
    generate_memory_evolution_sim_scenarios,
    judge_sim_checkpoint,
)
from memorii.core.benchmark.memory_evolution_sim.channel_contract import channel_algebra_violations
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import DirectoryFixtureInputs
from memorii.core.memory_evolution.directory_source import OwnershipSubjectMentionV1, OwnershipSubjectV1
from memorii.core.provider.directory_read import (
    DirectoryReportEvidence,
    OwnershipBeliefEvidenceV1,
    OwnershipClaimEvidenceV1,
    OwnershipReportContradictionV1,
    RankedOwnershipEvidenceRequestV1,
    RankedOwnershipEvidenceResponseV1,
)


@dataclass(frozen=True)
class _CheckpointInput:
    scenario: LatentGraphScenario
    checkpoint: OracleCheckpoint
    project_mention: OwnershipSubjectMentionV1 | None
    request: RankedOwnershipEvidenceRequestV1
    selected: OwnershipClaimEvidenceV1
    report: DirectoryReportEvidence
    source_ids: dict[str, str]

    def project(self, response: RankedOwnershipEvidenceResponseV1 | None = None) -> SimSystemOutput:
        return project_governed_ownership_checkpoint(
            scenario=self.scenario,
            checkpoint=self.checkpoint,
            request=self.request,
            response=response or RankedOwnershipEvidenceResponseV1(
                status="selected", selected=self.selected, reports=(self.report,),
            ),
            project_mention=self.project_mention,
            source_id_to_event_id=self.source_ids,
        )


@pytest.fixture(scope="module")
def worlds_with_fixtures() -> tuple[list[LatentGraphScenario], list[DirectoryFixtureInputs]]:
    policy = DEFAULT_LIVE_CERTIFICATION_POLICY
    fixtures: list[DirectoryFixtureInputs] = []
    worlds = generate_memory_evolution_sim_scenarios(
        seed=19, profile=policy.profile, scenario_count=policy.scenarios_per_replicate,
        min_events=policy.minimum_events, max_events=policy.maximum_events, noise_rate=policy.noise_rate,
        on_directory_fixture=fixtures.append,
    )
    return list(worlds), fixtures


def _checkpoint_input(scenario: LatentGraphScenario, fixture: DirectoryFixtureInputs, owner: str) -> _CheckpointInput:
    checkpoint, = scenario.checkpoints
    directory = fixture.invocation().source
    directory_source = scenario.observations[directory.observation_index]
    report_source, = (item for item in scenario.observations if item.modality == "third_party_claim")
    owner_start = directory_source.text.index(owner)
    reported_owner = "Iris"
    report_owner_start = report_source.text.index(reported_owner)
    subject = OwnershipSubjectV1(
        connector_namespace=fixture.directory_authority, tenant_partition_id="tenant:fixture",
        fact_scope="user:fixture", kind="project", external_id=directory.external_subject_reference,
    )
    selected = OwnershipClaimEvidenceV1(
        claim_id="runtime:owner-claim", source_id="runtime:directory-source", observed_at=directory_source.timestamp,
        content_digest=sha256(directory_source.text.encode("utf-8")).hexdigest(),
        quote=directory_source.text, quote_start=0, quote_end=len(directory_source.text),
        owner=owner, owner_start=owner_start, owner_end=owner_start + len(owner),
    )
    report = DirectoryReportEvidence(
        source_id="runtime:report-source", observed_at=report_source.timestamp,
        content_digest=sha256(report_source.text.encode("utf-8")).hexdigest(), quote=report_source.text,
        owner_start=report_owner_start, owner_end=report_owner_start + len(reported_owner),
        proposition_start=report_owner_start, proposition_end=report_source.text.index(", but"),
    )
    return _CheckpointInput(
        scenario=scenario, checkpoint=checkpoint,
        project_mention=OwnershipSubjectMentionV1(
            subject=subject, start=directory.subject_start, end=directory.subject_start + len(directory.subject_quote),
            quote=directory.subject_quote,
        ),
        request=RankedOwnershipEvidenceRequestV1(subject=subject, reference_time=checkpoint.timestamp),
        selected=selected, report=report,
        source_ids={selected.source_id: directory_source.event_id, report.source_id: report_source.event_id},
    )


@pytest.fixture(scope="module")
def ownership(worlds_with_fixtures: tuple[list[LatentGraphScenario], list[DirectoryFixtureInputs]]) -> _CheckpointInput:
    worlds, fixtures = worlds_with_fixtures
    value = _checkpoint_input(worlds[13], fixtures[13], "Owen")
    assert value.checkpoint.checkpoint_type == "source_trust_conflict"
    assert value.selected.content_digest == "3f74f2a4190a651dc5cdd53d9bd2773e0f26b7c3ff41a1f29492081d67c2a5a7"
    assert value.report.content_digest == "1f1e2e82b7765a42386a4cc464eaa6db4cd32a0a5cefcc2bbae284187c44dfdb"
    assert (value.selected.owner_start, value.selected.owner_end) == (54, 58)
    assert (value.report.proposition_start, value.report.proposition_end) == (25, 62)
    return value


def test_original_belief_judge_requires_a_released_ranking_and_directed_contradiction(
    worlds_with_fixtures: tuple[list[LatentGraphScenario], list[DirectoryFixtureInputs]],
) -> None:
    worlds, fixtures = worlds_with_fixtures
    value = _checkpoint_input(worlds[18], fixtures[18], "Bob")
    assert value.checkpoint.checkpoint_type == "belief_ranking"
    value = replace(value, request=value.request.model_copy(update={"purpose": "belief"}))
    _assert_empty_abstention(value.project())

    contradiction = OwnershipReportContradictionV1(
        report_source_id=value.report.source_id, claim_id=value.selected.claim_id,
    )
    belief = OwnershipBeliefEvidenceV1(tiers=((value.selected,),), contradictions=(contradiction,))
    with pytest.raises(ValueError, match="released reports"):
        RankedOwnershipEvidenceResponseV1(status="selected", selected=value.selected, belief=belief)

    output = value.project(RankedOwnershipEvidenceResponseV1(
        status="selected", selected=value.selected, reports=(value.report,), belief=belief,
    ))
    assert output.belief_ranking_ids == value.checkpoint.expected_claim_ids
    assert output.context_relation_ids == value.checkpoint.expected_relation_ids
    assert output.supporting_citation_event_ids == value.checkpoint.expected_citation_event_ids
    assert judge_sim_checkpoint(scenario=value.scenario, checkpoint=value.checkpoint, output=output).verdict is JudgeVerdict.PASS


def test_original_judges_accept_report_as_separate_context(ownership: _CheckpointInput) -> None:
    output = ownership.project()
    checkpoint = ownership.checkpoint
    assert output.answer == "Owen"
    assert output.selected_entity_ids == checkpoint.expected_entity_ids
    assert output.selected_claim_ids == output.supporting_claim_ids == checkpoint.expected_claim_ids
    assert output.supporting_citation_event_ids == checkpoint.expected_citation_event_ids
    assert output.context_claim_ids == checkpoint.expected_excluded_claim_ids
    assert output.context_relation_ids == checkpoint.expected_relation_ids
    assert output.context_citation_event_ids == [ownership.source_ids[ownership.report.source_id]]
    assert output.selected_relation_ids == output.supporting_relation_ids == []
    assert output.context_entity_ids == []
    assert not channel_algebra_violations(output)
    assert judge_sim_checkpoint(scenario=ownership.scenario, checkpoint=checkpoint, output=output).verdict is JudgeVerdict.PASS

    changed_expectations = checkpoint.model_copy(update={
        "expected_entity_ids": [], "expected_claim_ids": [], "expected_relation_ids": [],
        "expected_citation_event_ids": [], "expected_excluded_claim_ids": [], "expected_answer": "Iris",
    })
    assert replace(ownership, checkpoint=changed_expectations).project() == output


def test_missing_report_is_not_inferred_from_latent_graph(ownership: _CheckpointInput) -> None:
    output = ownership.project(RankedOwnershipEvidenceResponseV1(status="selected", selected=ownership.selected))
    assert output.answer == "Owen"
    assert output.context_claim_ids == output.context_relation_ids == output.context_citation_event_ids == []
    assert judge_sim_checkpoint(
        scenario=ownership.scenario, checkpoint=ownership.checkpoint, output=output,
    ).verdict is JudgeVerdict.FAIL


@pytest.mark.parametrize(
    "defect", ["none", "substituted_claim", "report_in_graph", "unreleased_report", "foreign_subject"],
)
def test_runtime_scores_governed_ownership_after_structural_prefix_audit(
    ownership: _CheckpointInput, defect: str,
) -> None:
    requests: list[RuntimeCheckpointReadRequest] = []
    visible_inputs: list[tuple[int, RuntimeObservation]] = []
    selected = ownership.selected
    report = ownership.report
    prior_source_id = "runtime:prior-source"
    assert ownership.project_mention is not None
    def observed_claim(source_id: str, claim_id: str) -> ObservedOwnershipClaim:
        return ObservedOwnershipClaim(
            source_id=source_id, source_digest=source_id + "-digest", preparation_fingerprint="prepared",
            segment_id="segment-0", operation_fence_id=source_id + "-fence", claim_id=claim_id,
            subject_binding_digest=ownership.request.subject.binding_digest(), subject_logical_entity_id="project:atlas",
            source_terminal_digest=source_id + "-terminal",
        )

    claims = (
        observed_claim(prior_source_id, "runtime:prior-claim"),
        observed_claim(selected.source_id, "substituted" if defect == "substituted_claim" else selected.claim_id),
    )
    if defect == "foreign_subject":
        foreign = ownership.request.subject.model_copy(update={"fact_scope": "task:foreign"})
        claims = claims[0], replace(claims[1], subject_binding_digest=foreign.binding_digest())
    if defect == "report_in_graph":
        claims += (observed_claim(report.source_id, "runtime:report-claim"),)
    read = GovernedOwnershipRead(
        request=ownership.request,
        response=RankedOwnershipEvidenceResponseV1(
            status="selected", selected=selected, reports=() if defect == "unreleased_report" else (report,),
        ),
        selected_subject=ownership.project_mention,
        prefix=ObservedOwnershipPrefix("graph-revision", "observation-revision", claims, (report.source_id,), (report.source_id,)),
    )

    class Session:
        def ingest(self, position: int, visible: RuntimeObservation) -> OwnershipIntake | None:
            visible_inputs.append((position, visible))
            if visible.text == selected.quote:
                return OwnershipIntake(selected.source_id, "ownership_assertion", ownership.request.subject)
            if visible.text == report.quote:
                return OwnershipIntake(report.source_id, "unverified_report", ownership.request.subject)
            if "Priya owns the Atlas Billing Migration project" in visible.text:
                return OwnershipIntake(prior_source_id, "ownership_assertion", ownership.request.subject)
            return None

        def read_checkpoint(self, request: RuntimeCheckpointReadRequest) -> GovernedOwnershipRead:
            requests.append(request)
            return read

    score, = evaluate_governed_ownership_scenario(scenario=ownership.scenario, session=Session())
    assert len(requests) == 1
    assert requests[0].query_or_task == ownership.checkpoint.query_or_task
    assert requests[0].reference_time == ownership.checkpoint.timestamp
    assert score.observations_seen == len(visible_inputs) == sum(
        item.timestamp <= ownership.checkpoint.timestamp for item in ownership.scenario.observations
    )
    assert score.observations_outside_enrollment == score.observations_seen - 3
    assert all(not hasattr(item, "event_id") and not hasattr(item, "trust_level") for _, item in visible_inputs)
    if defect == "none":
        assert score.judge.verdict is JudgeVerdict.PASS
        assert score.issues == ()
        assert score.output.context_citation_event_ids == [ownership.source_ids[report.source_id]]
    else:
        assert score.output.operation == "abstain"
        assert score.judge.verdict is not JudgeVerdict.PASS
        assert score.issues


@pytest.mark.parametrize("replacement", [
    "swapped_ids", "report_bytes", "report_span", "owner", "subject", "missing_subject", "reference", "future_report",
])
def test_invalid_evidence_has_no_judge_channels(ownership: _CheckpointInput, replacement: str) -> None:
    altered = ownership
    if replacement == "swapped_ids":
        altered = replace(altered, source_ids={
            ownership.selected.source_id: ownership.source_ids[ownership.report.source_id],
            ownership.report.source_id: ownership.source_ids[ownership.selected.source_id],
        })
    elif replacement == "report_bytes":
        altered = replace(altered, report=ownership.report.model_copy(update={"quote": ownership.selected.quote}))
    elif replacement == "report_span":
        altered = replace(altered, report=ownership.report.model_copy(update={"owner_start": ownership.report.owner_start + 1}))
    elif replacement == "owner":
        altered = replace(altered, selected=ownership.selected.model_copy(update={"owner": "Iris"}))
    elif replacement == "subject":
        other_subject = ownership.request.subject.model_copy(update={"external_id": "different-project"})
        altered = replace(altered, request=ownership.request.model_copy(update={"subject": other_subject}))
    elif replacement == "missing_subject":
        altered = replace(altered, project_mention=None)
    elif replacement == "reference":
        altered = replace(altered, request=ownership.request.model_copy(update={
            "reference_time": ownership.checkpoint.timestamp + timedelta(microseconds=1),
        }))
    else:
        earlier = ownership.report.observed_at - timedelta(microseconds=1)
        altered = replace(
            altered, request=ownership.request.model_copy(update={"reference_time": earlier}),
            checkpoint=ownership.checkpoint.model_copy(update={"timestamp": earlier}),
        )
    _assert_empty_abstention(altered.project())


@pytest.mark.parametrize("change", ["duplicate_claim", "duplicate_relation", "reversed_relation"])
def test_substituted_or_ambiguous_latent_matches_fail_closed(ownership: _CheckpointInput, change: str) -> None:
    matched = ownership.project()
    relation, = (item for item in ownership.scenario.relations if item.relation_id in matched.context_relation_ids)
    report, = (item for item in ownership.scenario.claims if item.claim_id in matched.context_claim_ids)
    if change == "duplicate_claim":
        scenario = ownership.scenario.model_copy(update={"claims": [*ownership.scenario.claims, report]})
    elif change == "duplicate_relation":
        scenario = ownership.scenario.model_copy(update={"relations": [*ownership.scenario.relations, relation]})
    else:
        reversed_relation = relation.model_copy(update={"source": relation.target, "target": relation.source})
        scenario = ownership.scenario.model_copy(update={"relations": [
            reversed_relation if item.relation_id == relation.relation_id else item
            for item in ownership.scenario.relations
        ]})
    _assert_empty_abstention(replace(ownership, scenario=scenario).project())


def test_denied_authority_has_no_judge_channels(ownership: _CheckpointInput) -> None:
    _assert_empty_abstention(ownership.project(RankedOwnershipEvidenceResponseV1(status="denied")))


def _assert_empty_abstention(output: SimSystemOutput) -> None:
    assert output == SimSystemOutput(operation="abstain", rationale=output.rationale)

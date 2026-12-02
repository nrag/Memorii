"""Join governed live results to independently regenerated fixture coordinates."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from typing import Literal

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from memorii.core.benchmark.artifact_rows import BenchmarkReportSummary, SimScenarioResultRow
from memorii.core.benchmark.artifact_rows.reports import RuntimeProviderHealth
from memorii.core.benchmark.calibration import gates
from memorii.core.benchmark.calibration.models import CalibrationReport, DecisionCostReport
from memorii.core.benchmark.calibration.policy import LiveCertificationPolicy
from memorii.core.benchmark.governed_provider_evidence import (
    CheckpointReadAnchor,
    GovernedProviderEvidence,
    GovernedRuntimeReceipts,
    QueryDispatchEvidence,
    QueryInvocationEvidence,
    provider_dispatch_sequence_digest,
)
from memorii.core.benchmark.memory_evolution_runtime.artifacts import runtime_summary_metrics
from memorii.core.benchmark.memory_evolution_runtime.models import RuntimeSuiteRows
from memorii.core.benchmark.memory_evolution_sim.decisions import expected_sim_output_for_checkpoint
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import (
    DirectoryFixtureArchive,
    DirectoryFixtureArchiveEntry,
    DirectoryFixtureInputs,
)
from memorii.core.benchmark.memory_evolution_sim.generation import generate_memory_evolution_sim_scenarios
from memorii.core.benchmark.reproducibility import LiveInstallationSource
from memorii.domain.enums import ProviderAttemptStatus
from tests.unit.core.benchmark.memory_evolution_runtime_test_helpers import runtime_checkpoint_row

_QUERY_MODEL = "gpt-4.1-mini"
_POLICY = LiveCertificationPolicy(seeds=(19,), scenarios_per_replicate=9)
_INSTALLATION = LiveInstallationSource(revision="a" * 40, source_tree_digest="b" * 64, wheel_sha256="c" * 64)
_Mutation = Literal[
    "none", "scenario-success", "missing-checkpoint", "wrong-family", "wrong-expected-citation", "wrong-output",
    "query-on-local-checkpoint", "unreported-query-attempt",
]


def _provider_health(query_calls: int, query_failures: int) -> RuntimeProviderHealth:
    total = 1 + query_calls
    successful = total - query_failures
    statuses = {"succeeded": 1}
    if query_calls > query_failures:
        statuses["structured_query_succeeded"] = query_calls - query_failures
    if query_failures:
        statuses["structured_query_failed"] = query_failures
    return RuntimeProviderHealth(
        effective_decision_mode="hybrid",
        attempted_calls=total,
        extraction_attempted_calls=1,
        structured_query_attempted_calls=query_calls,
        structured_query_failures=query_failures,
        provider_successes=successful,
        provider_failures=query_failures,
        fallbacks=0,
        provider_success_rate=successful / total,
        status="pass" if query_failures == 0 else "fail",
        clean_runtime_gate=query_failures == 0,
        provider_attempt_status_counts=statuses,
        execution_source="live_llm",
        dry_run=False,
        provider_metadata={"model": _QUERY_MODEL},
        policy={},
    )


def _build_signed_report(
    root: Path,
    *,
    mutation: _Mutation = "none",
    query_calls: int = 1,
    query_failures: int = 0,
) -> Ed25519PrivateKey:
    authored: list[DirectoryFixtureInputs] = []
    worlds = generate_memory_evolution_sim_scenarios(
        seed=19,
        profile=_POLICY.profile,
        scenario_count=_POLICY.scenarios_per_replicate,
        min_events=_POLICY.minimum_events,
        max_events=_POLICY.maximum_events,
        noise_rate=_POLICY.noise_rate,
        on_directory_fixture=authored.append,
    )
    assert [checkpoint.checkpoint_type for checkpoint in worlds[1].checkpoints] == ["current_truth", "historical_truth"]
    scenario_rows = []
    checkpoint_rows = []
    read_rows = []
    dispatches = []
    invocations = []
    for scenario_index, world in enumerate(worlds):
        family = "entity_split" if world is worlds[1] and mutation == "wrong-family" else world.family
        count = 0
        for checkpoint_index, checkpoint in enumerate(world.checkpoints):
            historical = checkpoint.checkpoint_type == "historical_truth"
            if historical and mutation == "missing-checkpoint":
                continue
            failed = historical and mutation == "scenario-success"
            expected = checkpoint.model_dump(mode="json")
            if historical and mutation == "wrong-expected-citation":
                expected["expected_citation_event_ids"] = []
            query = query_calls > 0 and (
                (scenario_index, checkpoint_index) == (0, 0) if mutation == "query-on-local-checkpoint"
                else checkpoint.checkpoint_type == "belief_ranking"
            )
            invocation_id = "a" * 32 if query else None
            dispatch_digest = None
            if invocation_id is not None:
                dispatch = QueryDispatchEvidence(
                    scenario_index=scenario_index, ordinal=1, request_digest="1" * 64,
                    requested_model=_QUERY_MODEL, actual_model=None if query_failures else _QUERY_MODEL,
                    outcome="sdk_error" if query_failures else "response_received",
                    status=ProviderAttemptStatus.PROVIDER_ERROR if query_failures else ProviderAttemptStatus.SUCCEEDED,
                    invocation_id=invocation_id,
                )
                dispatch_digest = provider_dispatch_sequence_digest((dispatch.signature(),))
                dispatches.append(dispatch)
                invocations.append(QueryInvocationEvidence(
                    scenario_index=scenario_index, checkpoint_index=checkpoint_index, invocation_id=invocation_id,
                    request_digests=(dispatch.request_digest,), dispatch_digest=dispatch_digest,
                ))
            read_rows.append(CheckpointReadAnchor(
                scenario_index=scenario_index, checkpoint_index=checkpoint_index,
                scenario_id=world.scenario_id, checkpoint_id=checkpoint.checkpoint_id,
                disposition="invoked" if query else "local_read", invocation_id=invocation_id,
                dispatch_digest=dispatch_digest,
            ))
            output = {} if historical and mutation == "wrong-output" else expected_sim_output_for_checkpoint(checkpoint).model_dump(mode="json")
            checkpoint_rows.append(
                runtime_checkpoint_row(
                    scenario_id=world.scenario_id,
                    checkpoint_id=checkpoint.checkpoint_id,
                    checkpoint_type=checkpoint.checkpoint_type,
                    query_or_task=checkpoint.query_or_task,
                    expected=expected,
                    output=output,
                    family=family,
                    profile=world.profile,
                    decision_mode="hybrid",
                    effective_decision_mode="hybrid",
                    final_output_source="live_llm",
                    success=not failed,
                    passed=not failed,
                    verdict="fail" if failed else "pass",
                    review_required=failed,
                    failure_buckets=["missing_provenance"] if failed else [],
                ).model_copy(update={"llm_call_made": query and mutation != "unreported-query-attempt"})
            )
            count += 1
        scenario_rows.append(
            SimScenarioResultRow(
                scenario_id=world.scenario_id,
                semantic_world_fingerprint=world.semantic_world_fingerprint,
                family=family,
                profile=world.profile,
                decision_mode="hybrid",
                effective_decision_mode="hybrid",
                checkpoint_count=count,
                success=True,
                checkpoints_passed=count,
                checkpoints_failed=0,
            )
        )

    key = Ed25519PrivateKey.from_private_bytes(b"\x03" * 32)
    archive = DirectoryFixtureArchive(
        enrollment_public_key=key.public_key().public_bytes_raw().hex(),
        entries=tuple(
            DirectoryFixtureArchiveEntry(inputs=fixture, receipt=fixture.invocation().issue_receipt(key))
            for fixture in authored
        ),
    )
    archive_bytes = archive.model_dump_json().encode()
    corpus = json.dumps([world.model_dump(mode="json") for world in worlds], indent=2, sort_keys=True).encode()
    summary = runtime_summary_metrics(
        RuntimeSuiteRows(
            scenario_rows=scenario_rows,
            checkpoint_rows=checkpoint_rows,
            judge_rows=[],
            llm_rows=[],
            effective_mode="hybrid",
        )
    )
    health = _provider_health(query_calls, query_failures)
    summary = summary.model_copy(
        update={
            "runtime_provider_health": health,
            "provider_successes": health.provider_successes,
            "provider_failures": health.provider_failures,
        }
    )
    report = BenchmarkReportSummary(
        suite=_POLICY.suite,
        mode=_POLICY.mode,
        profile=_POLICY.profile,
        seed=19,
        fixture_fingerprint="controlled-fixture",
        evaluation_fingerprint="controlled-evaluation",
        system_fingerprint="controlled-system",
        source_revision=_INSTALLATION.revision,
        source_tree_digest=_INSTALLATION.source_tree_digest,
        source_state="clean",
        report_content_digest="0" * 64,
        artifact_manifest_digest="d" * 64,
        scenario_count=len(scenario_rows),
        event_count=sum(len(world.observations) for world in worlds),
        checkpoint_count=len(checkpoint_rows),
        passed=len(scenario_rows),
        failed=0,
        llm_calls=health.attempted_calls,
        provider_successes=health.provider_successes,
        provider_failures=health.provider_failures,
        fallbacks=0,
        execution_source="live_llm",
        final_output_source_counts=summary.final_output_source_counts,
        fixture_hashes={
            "directory_inputs": sha256(archive_bytes).hexdigest(),
            "latent_graphs": sha256(corpus).hexdigest(),
        },
        scenario_results=scenario_rows,
        checkpoint_results=checkpoint_rows,
        calibration=CalibrationReport(event_count=0, labeled_event_count=0),
        decision_quality=DecisionCostReport(decision_cost_total=0, decision_cost_mean=0),
        runtime=summary,
        runtime_graph_summary=summary.runtime_graph_summary,
        runtime_graph_alignments_summary=summary.runtime_graph_alignments_summary,
        runtime_provider_health=health,
        runtime_failure_bucket_counts=summary.runtime_failure_bucket_counts,
        long_horizon_slice_counts=summary.long_horizon_slice_counts,
    ).with_content_digest()
    run_dir = root / _POLICY.suite / _POLICY.mode / "run"
    run_dir.mkdir(parents=True)
    (run_dir / "report.json").write_text(report.model_dump_json(), encoding="utf-8")
    (run_dir / "installation_source.json").write_text(_INSTALLATION.model_dump_json(), encoding="utf-8")
    (run_dir / "latent_graphs.json").write_bytes(corpus)
    (run_dir / "directory_inputs.json").write_bytes(archive_bytes)
    (run_dir / "governed_runtime_receipts.json").write_text(GovernedRuntimeReceipts(
        checkpoint_reads=tuple(read_rows), extraction_terminals=(),
    ).model_dump_json(), encoding="utf-8")
    (run_dir / "governed_provider_evidence.json").write_text(GovernedProviderEvidence(
        dispatches=tuple(dispatches), extraction_terminals=(), query_invocations=tuple(invocations),
    ).model_dump_json(), encoding="utf-8")
    (run_dir / "runtime_checkpoint_results.jsonl").write_text(
        "".join(f"{row.model_dump_json()}\n" for row in checkpoint_rows),
        encoding="utf-8",
    )
    return key


def _load(root: Path, key: Ed25519PrivateKey, monkeypatch: pytest.MonkeyPatch) -> list[BenchmarkReportSummary]:
    # Exercise the statistical loader with a report supplied by its upstream
    # bundle boundary. Manifest and dispatch-inventory validation have separate tests.
    def load_validated_report(run_dir: Path, *, suite: str) -> BenchmarkReportSummary:
        report = BenchmarkReportSummary.model_validate_json((run_dir / "report.json").read_bytes())
        assert report.suite == suite and report.has_valid_content_digest()
        return report

    monkeypatch.setattr(gates, "validate_memory_evolution_run", load_validated_report)
    return gates.load_live_reports(
        root,
        suite=_POLICY.suite,
        mode=_POLICY.mode,
        profile=_POLICY.profile,
        directory_policy=_POLICY,
        directory_enrollment_key=key.public_key(),
        installation_source=_INSTALLATION,
        expected_query_model=_QUERY_MODEL,
    )


@pytest.mark.parametrize(
    "mutation", ["scenario-success", "missing-checkpoint", "wrong-family", "wrong-expected-citation", "wrong-output"]
)
def test_live_gate_rejects_scores_inconsistent_with_the_original_scenario(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: _Mutation,
) -> None:
    key = _build_signed_report(tmp_path, mutation=mutation)
    with pytest.raises(ValueError, match="scenario|checkpoint"):
        _load(tmp_path, key, monkeypatch)


@pytest.mark.parametrize(
    ("attempts", "failures"),
    [(0, 0), (1, 1)],
    ids=["no-query-dispatch", "no-successful-query-dispatch"],
)
def test_live_gate_requires_a_successful_physical_query_dispatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    attempts: int,
    failures: int,
) -> None:
    key = _build_signed_report(tmp_path, query_calls=attempts, query_failures=failures)
    with pytest.raises(ValueError, match="query"):
        _load(tmp_path, key, monkeypatch)


def test_live_gate_accepts_complete_scores_and_measured_query(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = _build_signed_report(tmp_path)
    (report,) = _load(tmp_path, key, monkeypatch)
    assert report.scenario_count == 9 and report.checkpoint_count == 11


@pytest.mark.parametrize("mutation", ["query-on-local-checkpoint", "unreported-query-attempt"])
def test_live_gate_rejects_query_evidence_outside_its_scored_checkpoint(tmp_path, monkeypatch, mutation):
    key = _build_signed_report(tmp_path, mutation=mutation)
    with pytest.raises(ValueError, match="query dispatch outside a model-assisted belief checkpoint"):
        _load(tmp_path, key, monkeypatch)

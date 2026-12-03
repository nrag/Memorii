"""Statistical acceptance gates for live memory-evolution benchmark runs."""

from __future__ import annotations

import json
import random
from collections import Counter
from collections.abc import Mapping, Sequence
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, TypeAlias

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from memorii.core.benchmark.artifact_rows import BenchmarkReportSummary, SimScenarioResultRow
from memorii.core.benchmark.artifact_validation import validate_memory_evolution_run
from memorii.core.benchmark.calibration.gate_validation import (
    resolve_live_gate_source_binding,
    validate_live_gate_configuration,
)
from memorii.core.benchmark.calibration.models import GateCoverageCertificate, GatePowerEstimate, ScenarioPassInterval
from memorii.core.benchmark.calibration.policy import LiveCertificationPolicy
from memorii.core.benchmark.calibration.simulation_models import GateSimulationModel
from memorii.core.benchmark.calibration.statistics import (
    certify_scenario_interval_coverage,
    estimate_live_gate_power,
    seed_cluster_scenario_pass_interval,
)
from memorii.core.benchmark.governed_execution_evidence import (
    GOVERNED_EXECUTION_EVIDENCE_FILENAME,
    GovernedExecutionEvidence,
)
from memorii.core.benchmark.governed_provider_evidence import (
    GOVERNED_PROVIDER_EVIDENCE_FILENAME,
    GOVERNED_RUNTIME_RECEIPTS_FILENAME,
    GovernedProviderEvidence,
    GovernedRuntimeReceipts,
    QueryDispatchEvidence,
)
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import (
    DirectoryFixtureArchive,
    DirectoryFixtureInputs,
)
from memorii.core.benchmark.memory_evolution_sim.generation import generate_memory_evolution_sim_scenarios
from memorii.core.benchmark.memory_evolution_sim.judges import judge_sim_checkpoint
from memorii.core.benchmark.memory_evolution_sim.schemas import JudgeVerdict, LatentGraphScenario
from memorii.core.benchmark.reproducibility import LiveInstallationSource, file_sha256
from memorii.domain.enums import ProviderAttemptStatus

NonNegativeCount: TypeAlias = Annotated[int, Field(ge=0)]
CountMap: TypeAlias = dict[str, NonNegativeCount]
_WORLD_LIST_ADAPTER = TypeAdapter(list[LatentGraphScenario])


class PairedDifferenceInterval(BaseModel):
    """Percentile interval for paired candidate-minus-baseline outcomes."""

    estimate: float
    lower: float
    upper: float
    pair_count: int = Field(ge=1)
    confidence_level: float = Field(gt=0.0, lt=1.0)
    resamples: int = Field(ge=1)
    seed: int = Field(ge=0)

    model_config = ConfigDict(extra="forbid")


class LiveGateSummary(BaseModel):
    """Auditable result of a multi-seed live benchmark gate."""

    suite: str
    mode: str
    profile: str
    run_count: int = Field(ge=0)
    seed_count: int = Field(ge=0)
    replicate_count: int = Field(ge=0)
    scenario_count: int = Field(ge=0)
    minimum_seed_count: int = Field(ge=1)
    minimum_scenarios_per_replicate: int = Field(ge=1)
    minimum_replicates_per_seed: int = Field(ge=1)
    scenario_pass_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    scenario_pass_interval: ScenarioPassInterval | None = None
    family_pass_intervals: dict[str, ScenarioPassInterval] = Field(default_factory=dict)
    family_scenario_counts: CountMap = Field(default_factory=dict)
    required_families: list[str] = Field(default_factory=list)
    baseline_difference_interval: PairedDifferenceInterval | None = None
    minimum_pass_rate_lower_bound: float = Field(ge=0.0, le=1.0)
    minimum_family_pass_rate_lower_bound: float = Field(ge=0.0, le=1.0)
    minimum_family_scenarios_per_seed: int = Field(ge=1)
    minimum_seed_pass_rate: float = Field(ge=0.0, le=1.0)
    confidence_level: float = Field(gt=0.0, lt=1.0)
    intraseed_correlation: float = Field(ge=0.0, lt=1.0)
    expected_seeds: list[int] = Field(default_factory=list)
    expected_replicates: list[int] = Field(default_factory=list)
    seed_pass_rates: dict[str, float] = Field(default_factory=dict)
    leave_one_seed_out_lower_bounds: dict[str, float] = Field(default_factory=dict)
    design_power_estimates: list[GatePowerEstimate] = Field(default_factory=list)
    null_acceptance_estimates: list[GatePowerEstimate] = Field(default_factory=list)
    interval_coverage_certificate: GateCoverageCertificate | None = None
    source_revision: str | None = None
    source_tree_digest: str | None = None
    source_state: Literal["clean"] | None = None
    policy_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    input_report_content_digests: list[str] = Field(default_factory=list)
    minimum_design_power: float = Field(ge=0.0, le=1.0)
    maximum_null_acceptance_probability: float = Field(ge=0.0, le=1.0)
    minimum_interval_coverage: float = Field(ge=0.0, le=1.0)
    maximum_provider_failure_rate: float = Field(ge=0.0, le=1.0)
    maximum_fallback_rate: float = Field(ge=0.0, le=1.0)
    provider_failure_rate: float = Field(ge=0.0, le=1.0)
    fallback_rate: float = Field(ge=0.0, le=1.0)
    critical_failure_bucket_counts: CountMap = Field(default_factory=dict)
    failure_reasons: list[str] = Field(default_factory=list)
    passed: bool

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_bound_certificate(self) -> LiveGateSummary:
        certificate = self.interval_coverage_certificate
        if certificate is None:
            return self
        configuration = certificate.configuration
        if configuration.source_revision != self.source_revision:
            raise ValueError("coverage certificate source revision does not match summary")
        if configuration.source_tree_digest != self.source_tree_digest:
            raise ValueError("coverage certificate source digest does not match summary")
        if configuration.input_report_content_digests != self.input_report_content_digests:
            raise ValueError("coverage certificate report digests do not match summary")
        if configuration.policy_digest != self.policy_digest:
            raise ValueError("coverage certificate policy digest does not match summary")
        return self


def load_live_reports(
    root: Path,
    *,
    suite: str,
    mode: str,
    profile: str,
    directory_policy: LiveCertificationPolicy | None = None,
    directory_enrollment_key: Ed25519PublicKey | None = None,
    installation_source: LiveInstallationSource | None = None,
    expected_query_model: str | None = None,
    expected_execution_identity_digest: str | None = None,
) -> list[BenchmarkReportSummary]:
    if (directory_policy is None) != (directory_enrollment_key is None):
        raise ValueError("governed live reports require both a fixture policy and a trusted directory enrollment key")
    reports: list[BenchmarkReportSummary] = []
    for report_path in sorted(root.glob(f"{suite}/{mode}/**/report.json")):
        report = validate_memory_evolution_run(report_path.parent, suite=suite)
        if report.profile != profile:
            continue
        if report.dry_run or report.execution_source == "fake_oracle":
            raise ValueError(f"live gate received a dry-run/fake-oracle report: {report_path}")
        if report.execution_source not in {"live_llm", "mixed"}:
            raise ValueError(f"live gate requires live provider execution: {report_path}")
        if report.provider_successes + report.provider_failures <= 0:
            raise ValueError(f"live gate report contains no provider calls: {report_path}")
        if report.mode != mode:
            raise ValueError(f"report mode {report.mode!r} does not match requested mode {mode!r}: {report_path}")
        worlds = None
        if directory_policy is not None and directory_enrollment_key is not None:
            worlds = _validate_live_directory_fixtures(report_path.parent, report, directory_policy, directory_enrollment_key)
        if installation_source is not None:
            declared = LiveInstallationSource.model_validate_json((report_path.parent / "installation_source.json").read_bytes())
            if (
                declared != installation_source
                or report.source_revision != declared.revision
                or report.source_tree_digest != declared.source_tree_digest
                or report.source_state != "clean"
            ):
                raise ValueError(f"live report does not match the expected installed source and wheel: {report_path}")
            health = report.runtime_provider_health
            if health is not None and health.model_identity_mismatches:
                raise ValueError(f"live report used an unverified provider model: {report_path}")
            if expected_query_model is not None:
                if health is None or health.provider_metadata.get("model") != expected_query_model:
                    raise ValueError(f"live report does not match the selected query model: {report_path}")
                if health.structured_query_attempted_calls <= health.structured_query_failures:
                    raise ValueError(f"live report has no successful dispatch for the selected query model: {report_path}")
            if worlds is not None:
                _validate_live_scenario_results(report, worlds)
                if expected_query_model is not None:
                    _validate_live_belief_queries(report_path.parent, report)
        if expected_execution_identity_digest is not None:
            execution = GovernedExecutionEvidence.model_validate_json(
                (report_path.parent / GOVERNED_EXECUTION_EVIDENCE_FILENAME).read_bytes()
            )
            if execution.identity.digest() != expected_execution_identity_digest:
                raise ValueError(f"live report does not match the expected production execution identity: {report_path}")
        reports.append(report)
    return reports


def _validate_live_directory_fixtures(
    run_dir: Path,
    report: BenchmarkReportSummary,
    policy: LiveCertificationPolicy,
    enrollment_key: Ed25519PublicKey,
) -> list[LatentGraphScenario]:
    if (report.suite, report.mode, report.profile) != (policy.suite, policy.mode, policy.profile):
        raise ValueError(f"report does not match the directory fixture policy: {run_dir}")
    if report.seed not in policy.seeds or report.inference_replicate not in policy.replicates:
        raise ValueError(f"report seed or replicate is outside the directory fixture policy: {run_dir}")
    archive_digest = report.fixture_hashes.get("directory_inputs")
    if archive_digest is None:
        raise ValueError(f"live gate requires signed directory fixture inputs: {run_dir}")
    raw_archive = (run_dir / "directory_inputs.json").read_bytes()
    if sha256(raw_archive).hexdigest() != archive_digest:
        raise ValueError(f"directory fixture archive does not match the report: {run_dir}")
    archive = DirectoryFixtureArchive.model_validate_json(raw_archive)
    if archive.enrollment_public_key != enrollment_key.public_bytes_raw().hex():
        raise ValueError(f"directory fixture archive uses a different enrollment key: {run_dir}")

    expected_inputs: list[DirectoryFixtureInputs] = []
    worlds = generate_memory_evolution_sim_scenarios(
        profile=policy.profile,
        scenario_count=policy.scenarios_per_replicate,
        seed=report.seed,
        min_events=policy.minimum_events,
        max_events=policy.maximum_events,
        noise_rate=policy.noise_rate,
        on_directory_fixture=expected_inputs.append,
    )
    if tuple(entry.inputs for entry in archive.entries) != tuple(expected_inputs):
        raise ValueError(f"directory fixture inputs differ from the approved generator: {run_dir}")
    original = json.dumps(_WORLD_LIST_ADAPTER.dump_python(worlds, mode="json"), indent=2, sort_keys=True).encode("utf-8")
    original_digest = sha256(original).hexdigest()
    if original_digest != report.fixture_hashes.get("latent_graphs") or original_digest != file_sha256(run_dir / "latent_graphs.json"):
        raise ValueError(f"original benchmark corpus differs from the approved generator: {run_dir}")
    archive.verify(tuple(tuple(world.observations) for world in worlds), require_signatures=True)
    return worlds


def _validate_live_scenario_results(report: BenchmarkReportSummary, worlds: Sequence[LatentGraphScenario]) -> None:
    """Join the statistical inputs to the independently regenerated original worlds."""
    if [row.scenario_id for row in report.scenario_results] != [world.scenario_id for world in worlds]:
        raise ValueError("live report scenario results differ from the approved corpus")
    expected_checkpoints = [
        (world, checkpoint)
        for world in worlds for checkpoint in sorted(world.checkpoints, key=lambda checkpoint: checkpoint.timestamp)
    ]
    if len(report.checkpoint_results) != len(expected_checkpoints) or any(
        (row.scenario_id, row.family, row.checkpoint_id, row.checkpoint_type, row.query_or_task, row.expected) != (
            world.scenario_id, world.family, expected.checkpoint_id, expected.checkpoint_type, expected.query_or_task, expected,
        )
        for row, (world, expected) in zip(report.checkpoint_results, expected_checkpoints, strict=True)
    ):
        raise ValueError("live report checkpoint results differ from the approved corpus")
    for row, (world, checkpoint) in zip(report.checkpoint_results, expected_checkpoints, strict=True):
        if row.success and (
            judge_sim_checkpoint(scenario=world, checkpoint=checkpoint, output=row.output).verdict is not JudgeVerdict.PASS
        ):
            raise ValueError("live report passing checkpoint output fails the unchanged judge")
    passed = Counter(row.scenario_id for row in report.checkpoint_results if row.success)
    for row, world in zip(report.scenario_results, worlds, strict=True):
        if (row.family, row.profile, row.semantic_world_fingerprint, row.checkpoint_count, row.checkpoints_passed) != (
            world.family, world.profile, world.semantic_world_fingerprint, len(world.checkpoints), passed[world.scenario_id],
        ):
            raise ValueError("live report scenario outcome disagrees with its approved checkpoint results")


def _validate_live_belief_queries(run_dir: Path, report: BenchmarkReportSummary) -> None:
    receipts = GovernedRuntimeReceipts.model_validate_json((run_dir / GOVERNED_RUNTIME_RECEIPTS_FILENAME).read_bytes())
    evidence = GovernedProviderEvidence.model_validate_json((run_dir / GOVERNED_PROVIDER_EVIDENCE_FILENAME).read_bytes())
    scored = {(row.scenario_id, row.checkpoint_id): row for row in report.checkpoint_results}
    successful = {
        (attempt.scenario_index, attempt.invocation_id) for attempt in evidence.dispatches
        if isinstance(attempt, QueryDispatchEvidence) and attempt.status == ProviderAttemptStatus.SUCCEEDED
    }
    for read in receipts.checkpoint_reads:
        row = scored[read.scenario_id, read.checkpoint_id]
        belief = row.checkpoint_type == "belief_ranking"
        if read.invocation_id is not None and (not belief or not row.llm_call_made):
            raise ValueError("live report has query dispatch outside a model-assisted belief checkpoint")
        if belief and row.success and (read.scenario_index, read.invocation_id) not in successful:
            raise ValueError("passing belief checkpoint has no successful query dispatch")


def evaluate_live_gate(
    reports: Sequence[BenchmarkReportSummary],
    *,
    suite: str,
    mode: str,
    profile: str,
    minimum_seed_count: int = 10,
    minimum_scenarios_per_replicate: int = 25,
    minimum_replicates_per_seed: int = 2,
    minimum_pass_rate_lower_bound: float = 0.90,
    minimum_family_pass_rate_lower_bound: float = 0.75,
    minimum_family_scenarios_per_seed: int = 2,
    minimum_seed_pass_rate: float = 0.0,
    maximum_provider_failure_rate: float = 0.05,
    maximum_fallback_rate: float = 0.05,
    baseline_reports: Sequence[BenchmarkReportSummary] = (),
    bootstrap_seed: int = 0,
    bootstrap_resamples: int = 2000,
    confidence_level: float = 0.95,
    design_target_scenario_reliability: float = 0.98,
    minimum_design_power: float = 0.0,
    maximum_null_acceptance_probability: float = 1.0,
    minimum_interval_coverage: float = 0.0,
    design_trials: int = 200,
    intraseed_correlation: float = 0.05,
    simulation_intraseed_correlation_points: Sequence[float] = (0.05,),
    simulation_models: Sequence[GateSimulationModel] = tuple(GateSimulationModel),
    coverage_reliability_points: Sequence[float] = (0.50, 0.90, 0.98),
    required_families: Sequence[str] = (),
    expected_seeds: Sequence[int] = (),
    expected_replicates: Sequence[int] = (),
    source_revision: str | None = None,
    policy_digest: str | None = None,
) -> LiveGateSummary:
    correlation_points, declared_models, reliability_points = validate_live_gate_configuration(
        minimum_seed_count=minimum_seed_count,
        minimum_scenarios_per_replicate=minimum_scenarios_per_replicate,
        minimum_replicates_per_seed=minimum_replicates_per_seed,
        minimum_pass_rate_lower_bound=minimum_pass_rate_lower_bound,
        minimum_family_pass_rate_lower_bound=minimum_family_pass_rate_lower_bound,
        minimum_family_scenarios_per_seed=minimum_family_scenarios_per_seed,
        minimum_seed_pass_rate=minimum_seed_pass_rate,
        maximum_provider_failure_rate=maximum_provider_failure_rate,
        maximum_fallback_rate=maximum_fallback_rate,
        confidence_level=confidence_level,
        design_target_scenario_reliability=design_target_scenario_reliability,
        minimum_design_power=minimum_design_power,
        maximum_null_acceptance_probability=maximum_null_acceptance_probability,
        minimum_interval_coverage=minimum_interval_coverage,
        intraseed_correlation=intraseed_correlation,
        simulation_intraseed_correlation_points=simulation_intraseed_correlation_points,
        simulation_models=simulation_models,
        coverage_reliability_points=coverage_reliability_points,
    )
    by_run: dict[str, list[SimScenarioResultRow]] = {}
    runs_by_seed: dict[int, set[int]] = {}
    failure_counts: dict[str, int] = {}
    provider_failures = 0
    provider_calls = 0
    fallbacks = 0
    fixture_fingerprints: set[str] = set()
    evaluation_fingerprints: set[str] = set()
    system_fingerprints: set[str] = set()
    report_content_digests: set[str] = set()
    report_source_revisions: set[str] = set()
    report_source_tree_digests: set[str] = set()
    report_source_states: set[str] = set()
    failure_reasons: list[str] = []
    required_family_set = set(required_families)
    families_by_run: dict[str, dict[str, int]] = {}
    for report in reports:
        if report.suite != suite or report.mode != mode or report.profile != profile:
            raise ValueError(f"report identity does not match gate: {report.suite}/{report.mode}/{report.profile}")
        if report.dry_run or report.execution_source not in {"live_llm", "mixed"}:
            failure_reasons.append("non_live_execution_source")
        if not report.has_valid_content_digest():
            raise ValueError(f"report content digest is invalid: {report.run_id}")
        if report.report_content_digest in report_content_digests:
            failure_reasons.append(f"duplicate_report_content_digest:{report.report_content_digest}")
        report_content_digests.add(report.report_content_digest)
        report_source_revisions.add(report.source_revision)
        report_source_tree_digests.add(report.source_tree_digest)
        report_source_states.add(report.source_state)
        rows = report.scenario_results
        run_key = f"{report.seed}:{report.inference_replicate}"
        if run_key in by_run:
            failure_reasons.append(f"duplicate_seed_replicate:{run_key}")
        by_run.setdefault(run_key, []).extend(rows)
        run_family_counts = families_by_run.setdefault(run_key, {})
        for row in rows:
            family = row.family
            if family:
                run_family_counts[family] = run_family_counts.get(family, 0) + 1
        runs_by_seed.setdefault(report.seed, set()).add(report.inference_replicate)
        fixture_fingerprints.add(report.fixture_fingerprint)
        evaluation_fingerprints.add(report.evaluation_fingerprint)
        system_fingerprints.add(report.system_fingerprint)
        for bucket, count in report.critical_failure_bucket_counts.items():
            failure_counts[bucket] = failure_counts.get(bucket, 0) + count
        provider_failures += report.provider_failures
        provider_calls += report.provider_successes + report.provider_failures
        fallbacks += report.fallbacks
    bound_source_revision, bound_source_tree_digest, source_is_clean = resolve_live_gate_source_binding(
        report_revisions=report_source_revisions,
        report_tree_digests=report_source_tree_digests,
        report_states=report_source_states,
        requested_revision=source_revision,
    )
    if not source_is_clean:
        failure_reasons.append("non_certifying_source_state:" + ",".join(sorted(report_source_states)))

    values_by_seed_scenario: dict[int, dict[str, list[float]]] = {}
    family_values: dict[str, dict[int, dict[str, list[float]]]] = {}
    duplicate_scenario_keys: set[str] = set()
    semantic_world_units: dict[str, set[tuple[int, str]]] = {}
    for run_key, rows in by_run.items():
        seed_text, _replicate_text = run_key.split(":", maxsplit=1)
        seed_scenarios = values_by_seed_scenario.setdefault(int(seed_text), {})
        seen_scenarios: set[str] = set()
        for row in rows:
            scenario_id = row.scenario_id
            if not scenario_id:
                raise ValueError(f"live report run {run_key} contains a scenario without an ID")
            if scenario_id in seen_scenarios:
                duplicate_scenario_keys.add(f"{run_key}:{scenario_id}")
                continue
            seen_scenarios.add(scenario_id)
            semantic_world_fingerprint = row.semantic_world_fingerprint
            if not semantic_world_fingerprint:
                raise ValueError(f"live report run {run_key} contains a scenario without a semantic-world fingerprint")
            semantic_world_units.setdefault(semantic_world_fingerprint, set()).add((int(seed_text), scenario_id))
            seed_scenarios.setdefault(scenario_id, []).append(1.0 if row.success else 0.0)
            family = row.family
            if family:
                family_values.setdefault(family, {}).setdefault(int(seed_text), {}).setdefault(scenario_id, []).append(
                    1.0 if row.success else 0.0
                )
    family_count = len(required_family_set or family_values)
    endpoint_count = max(1, family_count + 1)
    simultaneous_confidence = 1.0 - ((1.0 - confidence_level) / endpoint_count)
    interval = seed_cluster_scenario_pass_interval(
        values_by_seed_scenario,
        confidence_level=simultaneous_confidence,
        intraseed_correlation=intraseed_correlation,
    )
    scenario_pass_rate = interval.estimate if interval else None
    family_intervals = {
        family: family_interval
        for family, values in sorted(family_values.items())
        if (
            family_interval := seed_cluster_scenario_pass_interval(
                values,
                confidence_level=simultaneous_confidence,
                intraseed_correlation=intraseed_correlation,
            )
        )
        is not None
    }
    family_scenario_counts = {
        family: sum(len(scenarios) for scenarios in values.values()) for family, values in sorted(family_values.items())
    }
    seed_pass_rates: dict[str, float] = {}
    for run_seed, scenarios in sorted(values_by_seed_scenario.items()):
        seed_interval = seed_cluster_scenario_pass_interval(
            {run_seed: scenarios},
            confidence_level=confidence_level,
            intraseed_correlation=0.0,
        )
        if seed_interval is not None:
            seed_pass_rates[str(run_seed)] = seed_interval.estimate
            if seed_interval.estimate < minimum_seed_pass_rate:
                failure_reasons.append(
                    f"seed_pass_rate:{run_seed}:{seed_interval.estimate:.4f}<{minimum_seed_pass_rate:.4f}"
                )
    leave_one_seed_out_lower_bounds: dict[str, float] = {}
    if len(values_by_seed_scenario) > 1:
        for omitted_seed in sorted(values_by_seed_scenario):
            reduced = {seed: scenarios for seed, scenarios in values_by_seed_scenario.items() if seed != omitted_seed}
            sensitivity_interval = seed_cluster_scenario_pass_interval(
                reduced,
                confidence_level=confidence_level,
                intraseed_correlation=intraseed_correlation,
            )
            if sensitivity_interval is not None:
                leave_one_seed_out_lower_bounds[str(omitted_seed)] = sensitivity_interval.lower
    for run_key, counts in sorted(families_by_run.items()):
        missing = sorted(required_family_set - set(counts))
        if missing:
            failure_reasons.append(f"missing_required_families:{run_key}:{','.join(missing)}")
        unexpected = sorted(set(counts) - required_family_set) if required_family_set else []
        if unexpected:
            failure_reasons.append(f"unexpected_scenario_families:{run_key}:{','.join(unexpected)}")
    for family in sorted(required_family_set):
        values = family_values.get(family, {})
        underpowered = sorted(
            seed for seed in runs_by_seed if len(values.get(seed, {})) < minimum_family_scenarios_per_seed
        )
        if underpowered:
            failure_reasons.append(
                f"insufficient_family_scenarios_per_seed:{family}:" + ",".join(str(seed) for seed in underpowered)
            )
        family_interval = family_intervals.get(family)
        if family_interval is None:
            failure_reasons.append(f"no_family_outcomes:{family}")
        elif family_interval.lower < minimum_family_pass_rate_lower_bound:
            failure_reasons.append(
                f"family_pass_rate_lower_bound:{family}:"
                f"{family_interval.lower:.4f}<{minimum_family_pass_rate_lower_bound:.4f}"
            )
    if len(runs_by_seed) < minimum_seed_count:
        failure_reasons.append(f"insufficient_seed_count:{len(runs_by_seed)}<{minimum_seed_count}")
    if expected_seeds and set(runs_by_seed) != set(expected_seeds):
        missing = sorted(set(expected_seeds) - set(runs_by_seed))
        unexpected = sorted(set(runs_by_seed) - set(expected_seeds))
        failure_reasons.append(
            "seed_matrix_mismatch:"
            f"missing={','.join(str(seed) for seed in missing)}:"
            f"unexpected={','.join(str(seed) for seed in unexpected)}"
        )
    if expected_replicates:
        expected_replicate_set = set(expected_replicates)
        mismatched = {
            seed: (
                sorted(expected_replicate_set - replicates),
                sorted(replicates - expected_replicate_set),
            )
            for seed, replicates in runs_by_seed.items()
            if replicates != expected_replicate_set
        }
        if mismatched:
            failure_reasons.append(
                "replicate_matrix_mismatch:"
                + ";".join(
                    f"{seed}:missing={','.join(str(value) for value in missing)}:"
                    f"unexpected={','.join(str(value) for value in unexpected)}"
                    for seed, (missing, unexpected) in sorted(mismatched.items())
                )
            )
    under_replicated_seeds = sorted(
        seed for seed, replicates in runs_by_seed.items() if len(replicates) < minimum_replicates_per_seed
    )
    if under_replicated_seeds:
        failure_reasons.append(
            "insufficient_replicates_per_seed:" + ",".join(str(seed) for seed in under_replicated_seeds)
        )
    if duplicate_scenario_keys:
        failure_reasons.append("duplicate_scenario_outcomes")
    duplicate_semantic_worlds = sorted(
        fingerprint for fingerprint, units in semantic_world_units.items() if len(units) > 1
    )
    if duplicate_semantic_worlds:
        failure_reasons.append("duplicate_semantic_worlds")
    if len(fixture_fingerprints) > 1:
        failure_reasons.append("mixed_fixture_configurations")
    if len(evaluation_fingerprints) > 1:
        failure_reasons.append("mixed_evaluation_configurations")
    if len(system_fingerprints) > 1:
        failure_reasons.append("mixed_system_configurations")
    underpowered_seeds = sorted(
        run_key for run_key, rows in by_run.items() if len(rows) < minimum_scenarios_per_replicate
    )
    if underpowered_seeds:
        failure_reasons.append("insufficient_scenarios_per_replicate:" + ",".join(underpowered_seeds))
    if interval is None:
        failure_reasons.append("no_scenario_outcomes")
    elif interval.lower < minimum_pass_rate_lower_bound:
        failure_reasons.append(f"pass_rate_lower_bound:{interval.lower:.4f}<{minimum_pass_rate_lower_bound:.4f}")
    if failure_counts:
        failure_reasons.append("critical_failure_buckets_present")

    baseline_interval: PairedDifferenceInterval | None = None
    if baseline_reports:
        candidate_outcomes = _scenario_outcomes(reports)
        baseline_outcomes = _scenario_outcomes(baseline_reports)
        if set(candidate_outcomes) != set(baseline_outcomes):
            failure_reasons.append("baseline_incomplete_pairing")
        baseline_fixture_fingerprints = {report.fixture_fingerprint for report in baseline_reports}
        baseline_evaluation_fingerprints = {report.evaluation_fingerprint for report in baseline_reports}
        if baseline_fixture_fingerprints != fixture_fingerprints:
            failure_reasons.append("baseline_fixture_configuration_mismatch")
        elif baseline_evaluation_fingerprints != evaluation_fingerprints:
            failure_reasons.append("baseline_evaluation_configuration_mismatch")
        elif set(candidate_outcomes) == set(baseline_outcomes):
            baseline_interval = _paired_baseline_interval(
                reports,
                baseline_reports,
                seed=bootstrap_seed,
                resamples=bootstrap_resamples,
                confidence_level=confidence_level,
            )
            if baseline_interval is None:
                failure_reasons.append("baseline_pairing_unavailable")
    if baseline_interval is not None and baseline_interval.lower < -0.05:
        failure_reasons.append(f"baseline_noninferiority:{baseline_interval.lower:.4f}<-0.0500")
    provider_failure_rate = provider_failures / max(1, provider_calls)
    fallback_rate = fallbacks / max(1, provider_calls)
    if provider_calls == 0:
        failure_reasons.append("no_live_provider_calls")
    if provider_failure_rate > maximum_provider_failure_rate:
        failure_reasons.append(f"provider_failure_rate:{provider_failure_rate:.4f}>{maximum_provider_failure_rate:.4f}")
    if fallback_rate > maximum_fallback_rate:
        failure_reasons.append(f"fallback_rate:{fallback_rate:.4f}>{maximum_fallback_rate:.4f}")
    design_power_estimates: list[GatePowerEstimate] = []
    null_acceptance_estimates: list[GatePowerEstimate] = []
    interval_coverage_certificate: GateCoverageCertificate | None = None
    design_is_enforced = (
        minimum_design_power > 0.0
        or maximum_null_acceptance_probability < 1.0
        or minimum_interval_coverage > 0.0
    )
    if design_is_enforced and values_by_seed_scenario and report_source_states == {"clean"}:
        if bound_source_revision is None:
            raise ValueError("design certification requires a source-bound input report")
        planned_seed_count = minimum_seed_count
        scenarios_per_seed = minimum_scenarios_per_replicate
        replicates_per_scenario = minimum_replicates_per_seed
        decision_point_count = len(declared_models) * len(correlation_points) * 2
        decision_confidence_level = 1.0 - ((1.0 - confidence_level) / decision_point_count)
        power_args = {
            "minimum_pass_rate_lower_bound": minimum_pass_rate_lower_bound,
            "seed_count": planned_seed_count,
            "scenarios_per_seed": scenarios_per_seed,
            "replicates_per_scenario": replicates_per_scenario,
            "interval_intraseed_correlation": intraseed_correlation,
            "trials": design_trials,
            "confidence_level": simultaneous_confidence,
            "decision_confidence_level": decision_confidence_level,
        }
        design_power_estimates = [
            estimate_live_gate_power(
                true_scenario_reliability=design_target_scenario_reliability,
                simulation_intraseed_correlation=simulation_correlation,
                simulation_model=simulation_model,
                seed=bootstrap_seed + index,
                **power_args,
            )
            for index, (simulation_correlation, simulation_model) in enumerate(
                (correlation, model)
                for correlation in correlation_points
                for model in declared_models
            )
        ]
        null_acceptance_estimates = [
            estimate_live_gate_power(
                true_scenario_reliability=minimum_pass_rate_lower_bound,
                simulation_intraseed_correlation=simulation_correlation,
                simulation_model=simulation_model,
                seed=bootstrap_seed + len(design_power_estimates) + index,
                **power_args,
            )
            for index, (simulation_correlation, simulation_model) in enumerate(
                (correlation, model)
                for correlation in correlation_points
                for model in declared_models
            )
        ]
        interval_coverage_certificate = certify_scenario_interval_coverage(
            reliability_points=reliability_points,
            seed_count=planned_seed_count,
            scenarios_per_seed=scenarios_per_seed,
            replicates_per_scenario=replicates_per_scenario,
            interval_intraseed_correlation=intraseed_correlation,
            simulation_intraseed_correlation_points=correlation_points,
            trials=design_trials,
            interval_confidence_level=simultaneous_confidence,
            certificate_confidence_level=confidence_level,
            seed=bootstrap_seed,
            source_revision=bound_source_revision,
            source_tree_digest=bound_source_tree_digest or "",
            source_state="clean" if report_source_states == {"clean"} else "dirty",
            input_report_content_digests=sorted(report_content_digests),
            simulation_models=declared_models,
            policy_digest=policy_digest,
        )
        minimum_power_lower_bound = min(
            estimate.acceptance_probability_lower_bound for estimate in design_power_estimates
        )
        maximum_null_upper_bound = max(
            estimate.acceptance_probability_upper_bound for estimate in null_acceptance_estimates
        )
        if minimum_power_lower_bound < minimum_design_power:
            failure_reasons.append(
                "insufficient_design_power:"
                f"{minimum_power_lower_bound:.4f}<{minimum_design_power:.4f}"
            )
        if maximum_null_upper_bound > maximum_null_acceptance_probability:
            failure_reasons.append(
                "excess_null_acceptance_probability:"
                f"{maximum_null_upper_bound:.4f}>"
                f"{maximum_null_acceptance_probability:.4f}"
            )
        if (
            interval_coverage_certificate.minimum_coverage_lower_confidence_bound
            < minimum_interval_coverage
        ):
            failure_reasons.append(
                "insufficient_interval_coverage:"
                f"{interval_coverage_certificate.minimum_coverage_lower_confidence_bound:.4f}<"
                f"{minimum_interval_coverage:.4f}"
            )
    return LiveGateSummary(
        suite=suite,
        mode=mode,
        profile=profile,
        run_count=len(reports),
        seed_count=len(runs_by_seed),
        replicate_count=len(by_run),
        scenario_count=interval.scenario_count if interval is not None else 0,
        minimum_seed_count=minimum_seed_count,
        minimum_scenarios_per_replicate=minimum_scenarios_per_replicate,
        minimum_replicates_per_seed=minimum_replicates_per_seed,
        scenario_pass_rate=scenario_pass_rate,
        scenario_pass_interval=interval,
        family_pass_intervals=family_intervals,
        family_scenario_counts=family_scenario_counts,
        required_families=sorted(required_family_set),
        baseline_difference_interval=baseline_interval,
        minimum_pass_rate_lower_bound=minimum_pass_rate_lower_bound,
        minimum_family_pass_rate_lower_bound=minimum_family_pass_rate_lower_bound,
        minimum_family_scenarios_per_seed=minimum_family_scenarios_per_seed,
        minimum_seed_pass_rate=minimum_seed_pass_rate,
        confidence_level=confidence_level,
        intraseed_correlation=intraseed_correlation,
        expected_seeds=sorted(expected_seeds),
        expected_replicates=sorted(expected_replicates),
        seed_pass_rates=seed_pass_rates,
        leave_one_seed_out_lower_bounds=leave_one_seed_out_lower_bounds,
        design_power_estimates=design_power_estimates,
        null_acceptance_estimates=null_acceptance_estimates,
        interval_coverage_certificate=interval_coverage_certificate,
        source_revision=bound_source_revision,
        source_tree_digest=bound_source_tree_digest,
        source_state="clean" if report_source_states == {"clean"} else None,
        policy_digest=policy_digest,
        input_report_content_digests=sorted(report_content_digests),
        minimum_design_power=minimum_design_power,
        maximum_null_acceptance_probability=maximum_null_acceptance_probability,
        minimum_interval_coverage=minimum_interval_coverage,
        maximum_provider_failure_rate=maximum_provider_failure_rate,
        maximum_fallback_rate=maximum_fallback_rate,
        provider_failure_rate=provider_failure_rate,
        fallback_rate=fallback_rate,
        critical_failure_bucket_counts=dict(sorted(failure_counts.items())),
        failure_reasons=failure_reasons,
        passed=not failure_reasons,
    )


def evaluate_live_gate_with_policy(
    reports: Sequence[BenchmarkReportSummary],
    *,
    policy: LiveCertificationPolicy,
    source_revision: str,
    baseline_reports: Sequence[BenchmarkReportSummary] = (),
) -> LiveGateSummary:
    """Evaluate reports using the immutable repository-owned certification policy."""

    return evaluate_live_gate(
        reports,
        suite=policy.suite,
        mode=policy.mode,
        profile=policy.profile,
        minimum_seed_count=len(policy.seeds),
        minimum_scenarios_per_replicate=policy.scenarios_per_replicate,
        minimum_replicates_per_seed=len(policy.replicates),
        minimum_pass_rate_lower_bound=policy.minimum_pass_rate_lower_bound,
        minimum_family_pass_rate_lower_bound=policy.minimum_family_pass_rate_lower_bound,
        minimum_family_scenarios_per_seed=policy.minimum_family_scenarios_per_seed,
        minimum_seed_pass_rate=policy.minimum_seed_pass_rate,
        maximum_provider_failure_rate=policy.maximum_provider_failure_rate,
        maximum_fallback_rate=policy.maximum_fallback_rate,
        baseline_reports=baseline_reports,
        bootstrap_seed=policy.bootstrap_seed,
        bootstrap_resamples=policy.bootstrap_resamples,
        confidence_level=policy.confidence_level,
        design_target_scenario_reliability=policy.design_target_scenario_reliability,
        minimum_design_power=policy.minimum_design_power,
        maximum_null_acceptance_probability=policy.maximum_null_acceptance_probability,
        minimum_interval_coverage=policy.minimum_interval_coverage,
        design_trials=policy.monte_carlo_trials,
        intraseed_correlation=policy.interval_intraseed_correlation,
        simulation_intraseed_correlation_points=policy.simulation_intraseed_correlation_points,
        simulation_models=policy.simulation_models,
        coverage_reliability_points=policy.coverage_reliability_points,
        required_families=policy.required_families,
        expected_seeds=policy.seeds,
        expected_replicates=policy.replicates,
        source_revision=source_revision,
        policy_digest=policy.digest(),
    )


def _paired_baseline_interval(
    reports: Sequence[BenchmarkReportSummary],
    baseline_reports: Sequence[BenchmarkReportSummary],
    *,
    seed: int,
    resamples: int,
    confidence_level: float,
) -> PairedDifferenceInterval | None:
    if not baseline_reports:
        return None
    candidate_by_run = _scenario_outcomes_by_run(reports)
    baseline_by_run = _scenario_outcomes_by_run(baseline_reports)
    if candidate_by_run.keys() != baseline_by_run.keys():
        return None
    for run_key in sorted(candidate_by_run):
        if candidate_by_run[run_key].keys() != baseline_by_run[run_key].keys():
            return None

    candidate = _collapse_scenario_outcomes(candidate_by_run)
    baseline = _collapse_scenario_outcomes(baseline_by_run)
    if candidate.keys() != baseline.keys():
        return None
    differences_by_seed_scenario: dict[int, dict[str, float]] = {}
    for seed_id in sorted(candidate):
        if candidate[seed_id].keys() != baseline[seed_id].keys():
            return None
        differences_by_seed_scenario[seed_id] = {
            scenario_id: candidate[seed_id][scenario_id] - baseline[seed_id][scenario_id]
            for scenario_id in sorted(candidate[seed_id])
        }
    differences = [
        difference for scenarios in differences_by_seed_scenario.values() for difference in scenarios.values()
    ]
    if not differences or not differences_by_seed_scenario:
        return None
    seed_means = [sum(scenarios.values()) / len(scenarios) for scenarios in differences_by_seed_scenario.values()]
    rng = random.Random(seed)
    seed_ids = sorted(differences_by_seed_scenario)
    bootstrap: list[float] = []
    for _ in range(resamples):
        sampled_seed_means = []
        for _ in seed_ids:
            sampled_seed = rng.choice(seed_ids)
            scenarios = differences_by_seed_scenario[sampled_seed]
            scenario_ids = sorted(scenarios)
            sampled_scenario_differences: list[float] = []
            for _ in scenario_ids:
                sampled_scenario = rng.choice(scenario_ids)
                sampled_scenario_differences.append(scenarios[sampled_scenario])
            sampled_seed_means.append(sum(sampled_scenario_differences) / len(sampled_scenario_differences))
        bootstrap.append(sum(sampled_seed_means) / len(sampled_seed_means))
    bootstrap.sort()
    alpha = (1.0 - confidence_level) / 2.0
    return PairedDifferenceInterval(
        estimate=sum(seed_means) / len(seed_means),
        lower=_percentile(bootstrap, alpha),
        upper=_percentile(bootstrap, 1.0 - alpha),
        pair_count=len(differences),
        confidence_level=confidence_level,
        resamples=resamples,
        seed=seed,
    )


def _scenario_outcomes(reports: Sequence[BenchmarkReportSummary]) -> dict[str, float]:
    outcomes: dict[str, float] = {}
    for report in reports:
        for row in report.scenario_results:
            key = f"{report.seed}:{report.inference_replicate}:{row.scenario_id}"
            outcomes[key] = 1.0 if row.success else 0.0
    return outcomes


def _scenario_outcomes_by_run(
    reports: Sequence[BenchmarkReportSummary],
) -> dict[tuple[int, int], dict[str, float]]:
    outcomes: dict[tuple[int, int], dict[str, float]] = {}
    for report in reports:
        run_key = (report.seed, report.inference_replicate)
        run_outcomes = outcomes.setdefault(run_key, {})
        for row in report.scenario_results:
            scenario_id = row.scenario_id
            if scenario_id in run_outcomes:
                raise ValueError(f"duplicate scenario outcome for run {run_key}: {scenario_id}")
            run_outcomes[scenario_id] = 1.0 if row.success else 0.0
    return outcomes


def _collapse_scenario_outcomes(
    outcomes_by_run: Mapping[tuple[int, int], Mapping[str, float]],
) -> dict[int, dict[str, float]]:
    """Collapse inference repeats to the gate's unique scenario estimand."""

    outcomes_by_seed: dict[int, dict[str, list[float]]] = {}
    for (seed, _replicate), scenarios in outcomes_by_run.items():
        seed_scenarios = outcomes_by_seed.setdefault(seed, {})
        for scenario_id, outcome in scenarios.items():
            seed_scenarios.setdefault(scenario_id, []).append(outcome)
    return {
        seed: {
            scenario_id: 1.0 if all(value == 1.0 for value in values) else 0.0
            for scenario_id, values in scenarios.items()
        }
        for seed, scenarios in outcomes_by_seed.items()
    }


def _percentile(values: Sequence[float], probability: float) -> float:
    position = (len(values) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    fraction = position - lower
    return values[lower] + (values[upper] - values[lower]) * fraction

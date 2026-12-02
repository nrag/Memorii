"""Runtime-backed memory evolution benchmark suite runner."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterator
from pathlib import Path

from memorii.core.benchmark.artifact_validation import (
    finalize_memory_evolution_run,
    validate_memory_evolution_run,
    write_json_atomic,
)
from memorii.core.benchmark.governed_execution_evidence import GOVERNED_EXECUTION_EVIDENCE_FILENAME
from memorii.core.benchmark.governed_provider_evidence import (
    GOVERNED_PROVIDER_EVIDENCE_FILENAME,
    GOVERNED_RUNTIME_RECEIPTS_FILENAME,
)
from memorii.core.benchmark.memory_evolution_runtime import (
    run_runtime_scenarios,
    runtime_summary_metrics,
    runtime_warning_policy,
    write_runtime_artifacts,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeScenarioInputs,
    RuntimeScenarioSession,
    runtime_checkpoint_batches,
    runtime_observation,
    runtime_read_request,
)
from memorii.core.benchmark.memory_evolution_sim import LatentGraphScenario
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import (
    DirectoryFixtureArchive,
    DirectoryFixtureArchiveEntry,
    DirectoryFixtureInputs,
)
from memorii.tools.benchmark_registry import BenchmarkSuiteRunner, FunctionBenchmarkSuiteRunner
from memorii.tools.benchmark_suites.common import ALL_DECISION_MODES, require_memorii_only
from memorii.tools.benchmark_suites.memory_evolution_artifacts import (
    print_memory_evolution_summary,
    write_memory_evolution_artifacts,
)
from memorii.tools.benchmark_suites.memory_evolution_scenarios import (
    load_memory_evolution_scenarios,
)
from memorii.tools.benchmark_suites.runtime_dependencies import (
    BenchmarkRuntimeDependencies,
    GovernedMemoryEvolutionSessionFactory,
)

SUITE_NAME = "memory_evolution_runtime_v1"


def _run_memory_evolution_runtime_suite(
    args: argparse.Namespace,
    *,
    prompt_root: Path,
    dependencies: BenchmarkRuntimeDependencies,
) -> int:
    factory = dependencies.memory_evolution_session_factory
    collect_provider_evidence = dependencies.collect_governed_provider_evidence
    execution_identity = dependencies.governed_execution_identity
    collect_execution_evidence = dependencies.collect_governed_execution_evidence
    directory_archive = None
    if factory is None:
        scenarios, fixture_source = load_memory_evolution_scenarios(args)
    else:
        enrollment = dependencies.directory_fixture_enrollment
        if enrollment is None and not args.dry_run:
            raise ValueError("governed live runtime requires signed directory fixture enrollment")
        if dependencies.live_installation_source is None and not args.dry_run:
            raise ValueError("governed live runtime requires verified source and wheel provenance")
        if collect_provider_evidence is None and not args.dry_run:
            raise ValueError("governed live runtime requires independent provider dispatch evidence")
        if not args.dry_run and (execution_identity is None or collect_execution_evidence is None):
            raise ValueError("governed live runtime requires independently observed execution authority")
        directory_fixtures: list[DirectoryFixtureInputs] = []
        scenarios, fixture_source = load_memory_evolution_scenarios(args, on_directory_fixture=directory_fixtures.append)
        directory_archive = DirectoryFixtureArchive(
            enrollment_public_key=enrollment.verification_key.public_bytes_raw().hex() if enrollment is not None else None,
            entries=tuple(
                DirectoryFixtureArchiveEntry(
                    inputs=fixture, receipt=enrollment.authorize(fixture.invocation()) if enrollment is not None else None,
                )
                for fixture in directory_fixtures
            ),
        )
        directory_archive.verify(tuple(tuple(scenario.observations) for scenario in scenarios), require_signatures=not args.dry_run)
    modes = ["rule", "llm", "hybrid"] if args.mode == "all" else [args.mode]
    exit_code = 0
    for mode in modes:
        session_factory: Callable[[], RuntimeScenarioSession] | None = None
        if factory is not None and directory_archive is not None:
            indexed_fixtures = enumerate(zip(directory_archive.entries, scenarios, strict=True))
            session_factory = _session_factory_for_fixtures(factory, indexed_fixtures)
        runtime_rows = run_runtime_scenarios(
            scenarios=scenarios,
            mode=mode,
            dry_run=args.dry_run,
            allow_live=args.allow_live,
            prompt_root=prompt_root,
            live_client_factory=dependencies.create_live_client,
            provider_factory=dependencies.memory_evolution_provider_factory,
            session_factory=session_factory,
        )
        provider_evidence = collect_provider_evidence() if collect_provider_evidence is not None else None
        execution_evidence = collect_execution_evidence() if collect_execution_evidence is not None else None
        if execution_evidence is not None:
            if execution_evidence.identity != execution_identity or runtime_rows.governed_receipts is None:
                raise ValueError("governed live execution evidence does not match the measured deployment")
            execution_evidence.verify_receipts(runtime_rows.governed_receipts, scenario_count=len(scenarios))
        summary = runtime_summary_metrics(
            runtime_rows,
            provider_evidence=provider_evidence,
            extraction_model=execution_evidence.identity.extraction_model if execution_evidence is not None else None,
        )
        provider_health = summary.runtime_provider_health
        run_dir = write_memory_evolution_artifacts(
            scenarios=scenarios,
            scenario_rows=runtime_rows.scenario_rows,
            checkpoint_rows=runtime_rows.checkpoint_rows,
            judge_rows=runtime_rows.judge_rows,
            llm_rows=runtime_rows.llm_rows,
            suite=SUITE_NAME,
            mode=mode,
            storage_root=args.storage_root,
            fixture_source=fixture_source,
            args=args,
            runtime_report=summary,
            warning_policy=runtime_warning_policy(),
            directory_archive=directory_archive,
            installation_source=dependencies.live_installation_source,
            governed_execution_identity_digest=execution_identity.digest() if execution_identity is not None else None,
        )
        write_runtime_artifacts(run_dir=run_dir, rows=runtime_rows)
        if provider_evidence is not None:
            write_json_atomic(run_dir / GOVERNED_PROVIDER_EVIDENCE_FILENAME, provider_evidence)
            write_json_atomic(run_dir / GOVERNED_RUNTIME_RECEIPTS_FILENAME, runtime_rows.governed_receipts)
        if execution_evidence is not None:
            write_json_atomic(run_dir / GOVERNED_EXECUTION_EVIDENCE_FILENAME, execution_evidence)
        finalize_memory_evolution_run(run_dir)
        validate_memory_evolution_run(run_dir, suite=SUITE_NAME)
        print_memory_evolution_summary(
            suite=SUITE_NAME,
            mode=mode,
            profile=args.sim_profile,
            run_dir=run_dir,
            scenarios=scenarios,
            scenario_rows=runtime_rows.scenario_rows,
            checkpoint_rows=runtime_rows.checkpoint_rows,
            llm_rows=runtime_rows.llm_rows,
        )
        if not args.defer_live_gate and not provider_health.clean_runtime_gate:
            exit_code = 1
        if getattr(args, "fail_on_benchmark_failure", False) and any(
            not row.success for row in runtime_rows.checkpoint_rows
        ):
            exit_code = 1
    return exit_code


def _session_factory_for_fixtures(
    factory: GovernedMemoryEvolutionSessionFactory,
    fixtures: Iterator[tuple[int, tuple[DirectoryFixtureArchiveEntry, LatentGraphScenario]]],
) -> Callable[[], RuntimeScenarioSession]:
    def open_session() -> RuntimeScenarioSession:
        index, (entry, scenario) = next(fixtures)
        visible = RuntimeScenarioInputs(
            observations=tuple(runtime_observation(observation) for observation in scenario.observations),
            checkpoints=tuple(
                runtime_read_request(batch.checkpoint, checkpoint_index=position)
                for position, batch in enumerate(runtime_checkpoint_batches(scenario))
            ),
        )
        return factory(index, entry, visible)

    return open_session


def run(args: argparse.Namespace, prompt_root: Path, *, dependencies: BenchmarkRuntimeDependencies) -> int:
    require_memorii_only(args, SUITE_NAME)
    return _run_memory_evolution_runtime_suite(args, prompt_root=prompt_root, dependencies=dependencies)


def build_runner(*, dependencies: BenchmarkRuntimeDependencies) -> BenchmarkSuiteRunner:
    return FunctionBenchmarkSuiteRunner(
        SUITE_NAME,
        lambda args, prompt_root: run(args, prompt_root, dependencies=dependencies),
        ALL_DECISION_MODES,
    )

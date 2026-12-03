"""Expose and execute the repository-owned live certification policy."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from memorii.core.benchmark.calibration.design_audit import (
    audit_live_certification_design,
)
from memorii.core.benchmark.calibration.policy import DEFAULT_LIVE_CERTIFICATION_POLICY
from memorii.core.benchmark.governed_execution_evidence import GovernedExecutionIdentity
from memorii.core.benchmark.reproducibility import LiveInstallationSource
from memorii.core.llm_config import LLMRuntimeConfig
from memorii.core.semantic_ingestion.production_authority import (
    VerifiedProductionHostAuthority,
    verified_production_authority_inputs,
)
from memorii.tools.benchmark_suites.runtime_dependencies import (
    BenchmarkRuntimeDependencies,
    DirectoryFixtureEnrollment,
    GovernedMemoryEvolutionReplicate,
)
from memorii.tools.run_benchmark import BenchmarkApplication

if TYPE_CHECKING:
    from memorii.core.benchmark.directory_checkpoint import DirectoryCheckpointRuntimeInputs
    from memorii.core.benchmark.memory_evolution_runtime.native_session import NativeSessionAccess
    from memorii.core.benchmark.memory_evolution_runtime.runtime_session import RuntimeScenarioInputs
    from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import DirectoryFixtureArchiveEntry


@dataclass(frozen=True)
class LiveCertificationRuntimeInputs:
    """Installed host inputs selected by the protected deployment launcher."""

    authority: VerifiedProductionHostAuthority
    supported_families: frozenset[str]
    fixture_enrollment: DirectoryFixtureEnrollment
    grant_access: Callable[[int, int, Path, int, DirectoryFixtureArchiveEntry, RuntimeScenarioInputs], NativeSessionAccess]

    def bind_replicate(
        self, seed: int, replicate: int, storage: Path, *, query_config: LLMRuntimeConfig,
        execution_identity: GovernedExecutionIdentity,
    ) -> GovernedMemoryEvolutionReplicate:
        """Open the package-owned runtime with grants from this production authority."""
        from memorii.core.benchmark.memory_evolution_runtime.native_query import GovernedBeliefQueryRuntime
        from memorii.core.benchmark.memory_evolution_runtime.native_session import NativeSessionAccess
        from memorii.core.provider.service import ProviderMemoryService

        def open_access(index: int, entry: DirectoryFixtureArchiveEntry, visible: RuntimeScenarioInputs) -> NativeSessionAccess:
            access = self.grant_access(seed, replicate, storage, index, entry, visible)
            if (
                type(access) is not NativeSessionAccess
                or type(access.provider) is not ProviderMemoryService
                or not access.provider.has_governed_certification_authority(self.authority)
            ):
                raise ValueError("native scenario provider lacks the selected governed host authority")
            if access.authorize_query_egress is None:
                raise ValueError("native scenario provider lacks governed query egress")
            return replace(access, belief_query_runtime=GovernedBeliefQueryRuntime(query_config))

        return GovernedMemoryEvolutionReplicate.bind_native(
            open_access, execution_identity=execution_identity, production_authority=self.authority,
        )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("describe")
    subparsers.add_parser("github-matrix")
    subparsers.add_parser("preflight")
    run_parser = subparsers.add_parser("run-replicate")
    run_parser.add_argument("--storage-root", required=True)
    run_parser.add_argument("--seed", type=int, required=True)
    run_parser.add_argument("--replicate", type=int, required=True)
    checkpoint = subparsers.add_parser("prove-directory-checkpoint")
    checkpoint.add_argument("--storage-root", type=Path, required=True)
    checkpoint.add_argument("--authority-root", type=Path, required=True)
    return parser


def main(
    argv: list[str] | None = None,
    *,
    directory_checkpoint: DirectoryCheckpointRuntimeInputs | None = None,
    live_runtime: LiveCertificationRuntimeInputs | None = None,
    live_installation_source: LiveInstallationSource | None = None,
    governed_execution_identity: GovernedExecutionIdentity | None = None,
) -> int:
    args = _parser().parse_args(argv)
    policy = DEFAULT_LIVE_CERTIFICATION_POLICY
    if args.command == "describe":
        print(
            json.dumps(
                {
                    "digest": policy.digest(),
                    "policy": policy.model_dump(mode="json"),
                },
                sort_keys=True,
            )
        )
        return 0
    if args.command == "github-matrix":
        print(json.dumps(policy.github_matrix(), separators=(",", ":"), sort_keys=True))
        return 0
    if args.command == "preflight":
        audit = audit_live_certification_design(policy)
        print(json.dumps(audit.model_dump(mode="json"), sort_keys=True))
        return 0 if audit.passed else 1
    if args.command == "prove-directory-checkpoint":
        if directory_checkpoint is None:
            print("Directory checkpoint requires protected launcher authority.", file=sys.stderr)
            return 1
        from memorii.core.benchmark.directory_checkpoint import (
            DirectoryCheckpointRuntimeInputs,
            run_directory_checkpoint,
        )

        if type(directory_checkpoint) is not DirectoryCheckpointRuntimeInputs:
            print("Directory checkpoint authority has an invalid type.", file=sys.stderr)
            return 1
        try:
            evidence = run_directory_checkpoint(
                storage_root=args.storage_root,
                authority_root=args.authority_root,
                inputs=directory_checkpoint,
            )
        except (OSError, ValueError):
            print("Directory checkpoint authority or admission is unavailable.", file=sys.stderr)
            return 1
        print(json.dumps(evidence, sort_keys=True))
        return 0 if evidence["status"] == "directory_checkpoint_verified" else 1
    if args.seed not in policy.seeds:
        raise ValueError(f"seed {args.seed} is not part of the live certification policy")
    if args.replicate not in policy.replicates:
        raise ValueError(f"replicate {args.replicate} is not part of the live certification policy")
    if type(live_runtime) is not LiveCertificationRuntimeInputs:
        print("Live certification requires a protected governed runtime.", file=sys.stderr)
        return 1
    try:
        _, material, _ = verified_production_authority_inputs(live_runtime.authority)
    except ValueError:
        print("Live certification production authority is unavailable.", file=sys.stderr)
        return 1
    ownership = material.ownership_intake_authority
    if ownership is None or not ownership.governed_entity_statements:
        print("Live certification requires enrolled ownership and identity authority.", file=sys.stderr)
        return 1
    missing_families = sorted(set(policy.required_families) - live_runtime.supported_families)
    if missing_families:
        print("Live certification runtime is missing families " + ", ".join(missing_families), file=sys.stderr)
        return 1
    if type(live_installation_source) is not LiveInstallationSource:
        print("Live certification requires verified source and wheel provenance.", file=sys.stderr)
        return 1
    if type(governed_execution_identity) is not GovernedExecutionIdentity:
        print("Live certification requires the measured production execution identity.", file=sys.stderr)
        return 1
    if (
        ownership.extraction_model is None
        or ownership.extraction_model != governed_execution_identity.extraction_model
        or ownership.extraction_model_release_sha256 != governed_execution_identity.extraction_model_release_sha256
    ):
        print("Live certification extraction model does not match the measured production execution identity.", file=sys.stderr)
        return 1
    from memorii.core.benchmark.memory_evolution_runtime.runner import validate_runtime_live_safety

    _, query_config = validate_runtime_live_safety(mode=policy.mode, dry_run=False, allow_live=True)
    replicate = live_runtime.bind_replicate(
        args.seed, args.replicate, Path(args.storage_root).resolve(), query_config=query_config,
        execution_identity=governed_execution_identity,
    )
    dependencies = BenchmarkRuntimeDependencies(
        memory_evolution_session_factory=replicate.open_session, directory_fixture_enrollment=live_runtime.fixture_enrollment,
        live_installation_source=live_installation_source,
        collect_governed_provider_evidence=replicate.collect_provider_evidence,
        governed_execution_identity=governed_execution_identity,
        collect_governed_execution_evidence=replicate.collect_governed_execution_evidence,
    )
    return BenchmarkApplication(dependencies=dependencies).run(
        [
            "--suite",
            policy.suite,
            "--mode",
            policy.mode,
            "--allow-live",
            "--defer-live-gate",
            "--storage-root",
            args.storage_root,
            "--sim-profile",
            policy.profile,
            "--sim-scenario-count",
            str(policy.scenarios_per_replicate),
            "--sim-min-events",
            str(policy.minimum_events),
            "--sim-max-events",
            str(policy.maximum_events),
            "--sim-noise-rate",
            str(policy.noise_rate),
            "--seed",
            str(args.seed),
            "--inference-replicate",
            str(args.replicate),
        ]
    )


if __name__ == "__main__":
    raise SystemExit(main())

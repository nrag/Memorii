from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from importlib.resources import as_file, files
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from memorii.core.benchmark.artifact_rows import FinalOutputSource
from memorii.core.benchmark.governed_execution_evidence import (
    GovernedExecutionEvidence,
    GovernedExecutionIdentity,
    observe_governed_writer,
)
from memorii.core.benchmark.governed_provider_evidence import (
    GovernedProviderEvidence,
    ObservedScenarioProviderEvidence,
    collect_measured_provider_evidence,
)
from memorii.core.benchmark.memory_evolution_runtime.native_session import (
    NativeCertificationSession,
    NativeSessionAccess,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeScenarioInputs,
    RuntimeScenarioSession,
)
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import (
    DirectoryFixtureArchiveEntry,
    DirectoryFixtureInvocation,
    DirectoryFixtureInvocationReceipt,
)
from memorii.core.benchmark.reproducibility import LiveInstallationSource
from memorii.core.llm_config import LLMRuntimeConfig
from memorii.core.llm_eval.fake_client import EvalFakeClient
from memorii.core.llm_provider.base import LLMStructuredClient
from memorii.core.llm_provider.factory import LLMClientFactory
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion.production_authority import VerifiedProductionHostAuthority

_DEFAULT_HOTPOTQA_DATASET = files("memorii.core.benchmark.fixture_sets").joinpath("hotpotqa_sample.json")


class ExecutionBackend(StrEnum):
    FAKE_ORACLE = "fake_oracle"
    LIVE_PROVIDER = "live_provider"


class DryRunDecisionStrategy(StrEnum):
    ORACLE_ADAPTERS = "oracle_adapters"
    CLIENT_ADAPTERS = "client_adapters"


@dataclass(frozen=True)
class LLMClientBinding:
    """A client and its authoritative execution provenance."""

    client: LLMStructuredClient
    backend: ExecutionBackend
    provider_name: str

    def __post_init__(self) -> None:
        if not self.provider_name.strip():
            raise ValueError("provider_name must not be empty")
        actual_provider = getattr(self.client, "provider_name", "")
        if actual_provider and actual_provider != self.provider_name:
            raise ValueError("binding provider_name does not match the client")

    @property
    def final_output_source(self) -> FinalOutputSource:
        return "fake_oracle" if self.backend == ExecutionBackend.FAKE_ORACLE else "live_llm"


FakeClientBindingFactory = Callable[[], LLMClientBinding]
LiveClientBindingFactory = Callable[[LLMRuntimeConfig], LLMClientBinding]
MemoryEvolutionProviderFactory = Callable[..., ProviderMemoryService]
GovernedMemoryEvolutionSessionFactory = Callable[[int, DirectoryFixtureArchiveEntry, RuntimeScenarioInputs], RuntimeScenarioSession]


@dataclass(frozen=True)
class GovernedMemoryEvolutionReplicate:
    open_session: GovernedMemoryEvolutionSessionFactory
    collect_provider_evidence: Callable[[], GovernedProviderEvidence]
    collect_governed_execution_evidence: Callable[[], GovernedExecutionEvidence] | None = None

    @classmethod
    def bind_native(
        cls, grant_access: Callable[[int, DirectoryFixtureArchiveEntry, RuntimeScenarioInputs], NativeSessionAccess],
        *, execution_identity: GovernedExecutionIdentity | None = None,
        production_authority: VerifiedProductionHostAuthority | None = None,
    ) -> GovernedMemoryEvolutionReplicate:
        """Build scenario sessions from machine-owned ports and collect actual SDK evidence."""
        if (execution_identity is None) != (production_authority is None):
            raise ValueError("governed execution evidence requires the selected production authority")
        sessions: dict[int, tuple[NativeCertificationSession, ProviderMemoryService]] = {}

        def open_session(
            index: int, entry: DirectoryFixtureArchiveEntry, visible: RuntimeScenarioInputs,
        ) -> NativeCertificationSession:
            if index in sessions:
                raise ValueError("a governed scenario cannot open twice in one replicate")
            access = grant_access(index, entry, visible)
            if access.fixture != entry.inputs or entry.receipt is None:
                raise ValueError("native session access did not bind the certified fixture")
            session = NativeCertificationSession(index, access)
            sessions[index] = (session, access.provider)
            return session

        @cache
        def finalized_observations() -> tuple[ObservedScenarioProviderEvidence, ...]:
            return tuple(sessions[index][0].provider_evidence() for index in sorted(sessions))

        def collect() -> GovernedProviderEvidence:
            return collect_measured_provider_evidence(finalized_observations())

        def collect_execution() -> GovernedExecutionEvidence:
            assert execution_identity is not None and production_authority is not None
            return GovernedExecutionEvidence(
                identity=execution_identity,
                writers=tuple(observe_governed_writer(
                    scenario_index=row.scenario_index, provider=sessions[row.scenario_index][1],
                    authority=production_authority, terminals=row.terminals,
                ) for row in finalized_observations()),
            )

        return cls(open_session, collect, collect_execution if execution_identity is not None else None)


@dataclass(frozen=True)
class DirectoryFixtureEnrollment:
    verification_key: Ed25519PublicKey
    authorize: Callable[[DirectoryFixtureInvocation], DirectoryFixtureInvocationReceipt]


def default_fake_client_binding() -> LLMClientBinding:
    client = EvalFakeClient()
    return LLMClientBinding(
        client=client,
        backend=ExecutionBackend.FAKE_ORACLE,
        provider_name=client.provider_name,
    )


def default_live_client_binding(config: LLMRuntimeConfig) -> LLMClientBinding:
    client = LLMClientFactory.from_config(config)
    return LLMClientBinding(
        client=client,
        backend=ExecutionBackend.LIVE_PROVIDER,
        provider_name=client.provider_name,
    )


@contextmanager
def hotpotqa_default_dataset_path() -> Iterator[Path]:
    """Yield the package-owned HotPotQA sample as a real filesystem path."""

    with as_file(_DEFAULT_HOTPOTQA_DATASET) as dataset_path:
        yield dataset_path


@dataclass(frozen=True)
class BenchmarkRuntimeDependencies:
    """Explicit composition-root dependencies for benchmark execution."""

    fake_client_binding_factory: FakeClientBindingFactory = default_fake_client_binding
    live_client_binding_factory: LiveClientBindingFactory = default_live_client_binding
    dry_run_decision_strategy: DryRunDecisionStrategy = DryRunDecisionStrategy.ORACLE_ADAPTERS
    memory_evolution_provider_factory: MemoryEvolutionProviderFactory | None = None
    memory_evolution_session_factory: GovernedMemoryEvolutionSessionFactory | None = None
    directory_fixture_enrollment: DirectoryFixtureEnrollment | None = None
    live_installation_source: LiveInstallationSource | None = None
    collect_governed_provider_evidence: Callable[[], GovernedProviderEvidence] | None = None
    governed_execution_identity: GovernedExecutionIdentity | None = None
    collect_governed_execution_evidence: Callable[[], GovernedExecutionEvidence] | None = None

    def bind_llm_client(
        self,
        *,
        dry_run: bool,
        config: LLMRuntimeConfig,
    ) -> LLMClientBinding:
        binding = (
            self.fake_client_binding_factory()
            if dry_run
            else self.live_client_binding_factory(config)
        )
        expected_backend = (
            ExecutionBackend.FAKE_ORACLE if dry_run else ExecutionBackend.LIVE_PROVIDER
        )
        if binding.backend != expected_backend:
            raise ValueError(
                f"{'dry' if dry_run else 'live'} execution requires "
                f"{expected_backend.value} provenance"
            )
        return binding

    def use_oracle_adapters(self, *, dry_run: bool) -> bool:
        return dry_run and self.dry_run_decision_strategy == DryRunDecisionStrategy.ORACLE_ADAPTERS

    def create_live_client(self, config: LLMRuntimeConfig) -> LLMStructuredClient:
        return self.bind_llm_client(dry_run=False, config=config).client

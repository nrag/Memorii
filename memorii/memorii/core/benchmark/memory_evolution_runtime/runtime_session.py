"""Runtime benchmark session boundary and legacy provider implementation."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol

from memorii.core.benchmark.memory_evolution_runtime.extractors import (
    RecordedExtractionRun,
    RecordingMemoryExtractor,
    build_runtime_extractor,
    recorded_extraction_runs,
)
from memorii.core.benchmark.memory_evolution_runtime.ingestion import (
    IngestionContext,
    SurfaceIngestionResult,
    ingest_surface_observation,
)
from memorii.core.benchmark.memory_evolution_runtime.provider_composition import provider_composition_failure_buckets
from memorii.core.benchmark.memory_evolution_sim import LatentGraphScenario, OracleCheckpoint, SurfaceObservation
from memorii.core.llm_config import LLMRuntimeConfig
from memorii.core.llm_provider.base import LLMStructuredClient
from memorii.core.llm_provider.structured_query_dispatch import StructuredQueryDispatch
from memorii.core.memory_evolution import (
    MemoryEvolutionResult,
    MemoryGraphSnapshot,
    ProductionRetrievalDecision,
    RetrievalPurpose,
    WorkStateSnapshot,
)
from memorii.core.memory_evolution.admission import (
    is_protected_admission_record,
    source_admission_index_record_id,
    source_admission_source_digest,
)
from memorii.core.memory_evolution.atomic_store import PreplanningOperationControl
from memorii.core.memory_evolution.bootstrap_profile import ProfileInputOutcome
from memorii.core.memory_evolution.directory_report import read_ownership_report
from memorii.core.memory_evolution.directory_source import read_ownership_source
from memorii.core.memory_evolution.query_analysis.runtime_factory import build_production_query_analyzer
from memorii.core.memory_plane import MemoryPlaneService
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.provider.models import ProviderEvolutionOutcome
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion.contracts import BootstrapGraphTerminalReloadV3, PreparedSource
from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatch

if TYPE_CHECKING:
    from memorii.core.benchmark.memory_evolution_runtime.governed_ownership import GovernedOwnershipRead
    from memorii.core.benchmark.memory_evolution_runtime.native_checkpoint import NativeCheckpointSelection


@dataclass(frozen=True)
class RuntimeObservation:
    """Surface presented to a native runtime without evaluator identities."""

    timestamp: datetime
    text: str
    source_type: Literal["user", "assistant", "tool", "verified_observation", "transcript"]
    modality: str
    task_id: str | None
    session_id: str | None
    user_id: str | None


@dataclass(frozen=True)
class RuntimePendingExtraction:
    prepared_source: PreparedSource
    operation: PreplanningOperationControl


@dataclass(frozen=True)
class RuntimeSourceOnlyReceipt:
    """Protected retention and semantic denial for an enrolled nonassertion."""

    source: CanonicalMemoryRecord
    profile_outcome: CanonicalMemoryRecord

    def verify(self, observation: RuntimeObservation) -> None:
        source = self.source
        proof = read_ownership_source(source)
        if proof is None or not is_protected_admission_record(
            source, record_id=source.memory_id, source_kind="semantic_ingestion_source",
        ):
            raise ValueError("runtime retention receipt has no authenticated source")
        raw = observation.text.encode("utf-8")
        index_id = source_admission_index_record_id(proof.delivery_identity.delivery_key_digest)
        if (
            source.text != observation.text or proof.content_digest != sha256(raw).hexdigest()
            or proof.source_time != observation.timestamp
            or not proof.subject.matches(observation.text)
            or source.memory_id != f"semantic_ingestion:source:{proof.delivery_identity.delivery_key_digest}"
            or not is_protected_admission_record(
                self.profile_outcome, record_id=index_id + ":outcome", source_kind="semantic_ingestion_profile_outcome",
            )
        ):
            raise ValueError("runtime retention receipt does not match the authored occurrence")
        if observation.modality == "third_party_claim" and observation.source_type == "transcript":
            if proof.kind != "anonymous_report" or read_ownership_report(source) is None:
                raise ValueError("runtime report lacks separately retained unverified evidence")
        elif (
            observation.modality != "quoted_or_pasted" or observation.source_type != "user"
            or proof.kind != "participant_assertion"
        ):
            raise ValueError("runtime soft evidence cannot suppress an authoritative observation")
        outcome = ProfileInputOutcome.model_validate(self.profile_outcome.content)
        if (
            outcome.kind != "unsupported_input" or outcome.reason != "unsupported_grammar"
            or outcome.source_admission.source_id != source.memory_id
            or outcome.source_admission.source_digest != source_admission_source_digest(source)
            or outcome.source_admission.delivery_key_digest != proof.delivery_identity.delivery_key_digest
            or outcome.source_admission.required_scope_set_digest != proof.required_scope_set_digest
        ):
            raise ValueError("runtime soft evidence lacked its exact source-only outcome")


@dataclass(frozen=True)
class RuntimeIntakeReceipt:
    source_ids: tuple[str, ...]
    evolution_outcomes: tuple[ProviderEvolutionOutcome, ...] = ()
    evolution_results: tuple[MemoryEvolutionResult, ...] = ()
    verified_extraction_terminals: tuple[BootstrapGraphTerminalReloadV3, ...] = ()
    verified_pending_extractions: tuple[RuntimePendingExtraction, ...] = ()
    provider_dispatches: tuple[ProjectAssertionDispatch, ...] = ()
    source_only: tuple[RuntimeSourceOnlyReceipt, ...] = ()
    action_task_id: str | None = None


@dataclass(frozen=True)
class RuntimeCheckpointReadRequest:
    """Visible query and caller scope supplied to a production retrieval boundary."""

    query_or_task: str
    reference_time: datetime
    query_language: str
    task_id: str | None
    session_id: str | None
    user_id: str | None
    top_k: int = 8
    checkpoint_index: int | None = None


@dataclass(frozen=True)
class RuntimeScenarioInputs:
    """Authored inputs for grant resolution without evaluator expectations."""

    observations: tuple[RuntimeObservation, ...]
    checkpoints: tuple[RuntimeCheckpointReadRequest, ...]


@dataclass(frozen=True)
class RuntimeCheckpointRead:
    retrieval_decision: ProductionRetrievalDecision | None
    composition_failures: tuple[str, ...] = ()
    provider_invocation_id: str | None = None
    provider_dispatches: tuple[StructuredQueryDispatch, ...] = ()
    ownership_evidence: GovernedOwnershipRead | None = None
    structural_evidence: NativeCheckpointSelection | None = None


@dataclass(frozen=True)
class RuntimeCheckpointBatch:
    checkpoint: OracleCheckpoint
    observations: tuple[tuple[int, SurfaceObservation], ...]
    is_terminal: bool


def runtime_checkpoint_batches(
    scenario: LatentGraphScenario, *, legacy_order: bool = False,
) -> Iterator[RuntimeCheckpointBatch]:
    """Advance one chronological surface prefix per checkpoint."""
    observations = sorted(
        enumerate(scenario.observations), key=lambda item: (item[1].timestamp, item[1].event_id if legacy_order else ""),
    )
    checkpoints = sorted(
        scenario.checkpoints, key=lambda item: (item.timestamp, item.checkpoint_id if legacy_order else ""),
    )
    consumed = 0
    for index, checkpoint in enumerate(checkpoints):
        start = consumed
        while consumed < len(observations) and observations[consumed][1].timestamp <= checkpoint.timestamp:
            consumed += 1
        yield RuntimeCheckpointBatch(checkpoint, tuple(observations[start:consumed]), index == len(checkpoints) - 1)


def runtime_observation(observation: SurfaceObservation) -> RuntimeObservation:
    return RuntimeObservation(
        timestamp=observation.timestamp, text=observation.text, source_type=observation.source_type,
        modality=observation.modality, task_id=observation.task_id,
        session_id=observation.session_id, user_id=observation.user_id,
    )


def runtime_read_request(checkpoint: OracleCheckpoint, *, checkpoint_index: int | None = None) -> RuntimeCheckpointReadRequest:
    return RuntimeCheckpointReadRequest(
        query_or_task=checkpoint.query_or_task, reference_time=checkpoint.timestamp,
        query_language=checkpoint.query_language, task_id=checkpoint.request_task_id or None,
        session_id=checkpoint.request_session_id or None, user_id=checkpoint.request_user_id or None,
        checkpoint_index=checkpoint_index,
    )


class RuntimeScenarioSession(Protocol):
    """One scenario's live provider state and observable benchmark evidence."""

    def ingest(self, position: int, observation: RuntimeObservation, /) -> RuntimeIntakeReceipt: ...

    def read_checkpoint(self, request: RuntimeCheckpointReadRequest) -> RuntimeCheckpointRead: ...

    def graph_snapshot(self) -> MemoryGraphSnapshot: ...

    def work_state(self) -> WorkStateSnapshot | None: ...

    def extraction_runs(self) -> Sequence[RecordedExtractionRun]: ...


class LegacyRuntimeScenarioSession:
    """Adapt the stock benchmark provider and recording extractor."""

    def __init__(
        self, *, provider: ProviderMemoryService, memory_plane: MemoryPlaneService, extractor: RecordingMemoryExtractor,
    ) -> None:
        self._provider = provider
        self._memory_plane = memory_plane
        self._extractor = extractor
        self._evolution_service = provider.memory_evolution_service
        self._context = IngestionContext()
        self._before_ids: set[str] = set()

    def ingest(self, observation: SurfaceObservation) -> SurfaceIngestionResult:
        result = ingest_surface_observation(
            provider=self._provider, memory_plane=self._memory_plane, observation=observation,
            context=self._context, before_ids=self._before_ids,
        )
        self._extractor.record_operation_outcomes(result.evolution_outcomes)
        self._extractor.record_evolution_results(result.evolution_results)
        self._before_ids = {record.memory_id for record in self._memory_plane.list_records()}
        return result

    def read_checkpoint(
        self, request: RuntimeCheckpointReadRequest, *, purpose: RetrievalPurpose, include_context: bool,
        include_conflicts: bool,
    ) -> RuntimeCheckpointRead:
        prefetch_result = self._provider.prefetch_result(
            request.query_or_task, reference_time=request.reference_time, top_k=request.top_k,
            include_context=include_context, include_conflicts=include_conflicts,
            purpose=purpose, query_language=request.query_language, task_id=request.task_id,
            session_id=request.session_id, user_id=request.user_id,
        )
        if prefetch_result.evolution_decision is None:
            raise RuntimeError("production prefetch omitted its evolution decision")
        return RuntimeCheckpointRead(
            retrieval_decision=prefetch_result.evolution_decision,
            composition_failures=tuple(provider_composition_failure_buckets(prefetch_result)),
        )

    def graph_snapshot(self) -> MemoryGraphSnapshot:
        return self._evolution_service.retrieve_graph_snapshot()

    def work_state(self) -> WorkStateSnapshot:
        return self._evolution_service.derive_work_state()

    def extraction_runs(self) -> Sequence[RecordedExtractionRun]:
        return recorded_extraction_runs(self._extractor)


def build_legacy_runtime_session(
    *, scenario: LatentGraphScenario, effective_mode: str, dry_run: bool, runtime_config: LLMRuntimeConfig,
    prompt_root: Path, live_client_factory: Callable[[LLMRuntimeConfig], LLMStructuredClient],
    provider_factory: Callable[..., ProviderMemoryService],
) -> LegacyRuntimeScenarioSession:
    extractor = build_runtime_extractor(
        scenario=scenario, effective_mode=effective_mode, dry_run=dry_run, runtime_config=runtime_config,
        prompt_root=prompt_root, live_client_factory=live_client_factory,
    )
    memory_plane = MemoryPlaneService()
    query_runtime_config = (
        runtime_config.model_copy(update={"provider": "none", "api_key": None}) if dry_run else runtime_config
    )
    query_analyzer = build_production_query_analyzer(
        runtime_config=query_runtime_config, prompt_root=prompt_root, client_factory=live_client_factory,
    )
    provider = provider_factory(
        memory_plane=memory_plane, memory_evolution_extractor=extractor,
        memory_evolution_query_analyzer=query_analyzer,
    )
    return LegacyRuntimeScenarioSession(provider=provider, memory_plane=memory_plane, extractor=extractor)

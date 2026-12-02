"""Runtime benchmark suite orchestration."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import cast

from memorii.core.benchmark.artifact_rows import (
    DecisionMode,
    RuntimeCheckpointResultRow,
    RuntimeExtractorTraceRow,
    RuntimeGraphAlignmentRow,
    SimScenarioResultRow,
)
from memorii.core.benchmark.decision_modes import resolve_benchmark_decision_mode
from memorii.core.benchmark.governed_provider_evidence import (
    CheckpointReadAnchor,
    DispatchSignature,
    ExtractionTerminalAnchor,
    GovernedRuntimeReceipts,
    PendingExtractionAnchor,
    provider_dispatch_sequence_digest,
)
from memorii.core.benchmark.memory_evolution_runtime.checkpoint_evaluation import (
    runtime_failure_buckets,
    runtime_ingestion_failure_buckets,
)
from memorii.core.benchmark.memory_evolution_runtime.checkpoint_projection import project_runtime_checkpoint
from memorii.core.benchmark.memory_evolution_runtime.governed_ownership import ownership_read_matches_graph
from memorii.core.benchmark.memory_evolution_runtime.governed_ownership_projection import (
    project_governed_ownership_checkpoint,
)
from memorii.core.benchmark.memory_evolution_runtime.graph_items import (
    graph_items_from_snapshot,
)
from memorii.core.benchmark.memory_evolution_runtime.ingestion_oracle import (
    IngestionPrefixAuditRow,
    audit_ingestion_prefix,
)
from memorii.core.benchmark.memory_evolution_runtime.models import (
    RuntimeGraphItem,
    RuntimeGraphSnapshotRow,
    RuntimeIngestionTraceRow,
    RuntimeSuiteRows,
)
from memorii.core.benchmark.memory_evolution_runtime.native_checkpoint_projection import (
    compare_native_ownership_checkpoint,
    project_native_structural_checkpoint,
)
from memorii.core.benchmark.memory_evolution_runtime.native_session import NativeCertificationSession
from memorii.core.benchmark.memory_evolution_runtime.result_rows import (
    build_runtime_checkpoint_result_row,
    extractor_trace_rows,
    runtime_final_output_source,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    LegacyRuntimeScenarioSession,
    RuntimeScenarioSession,
    build_legacy_runtime_session,
    runtime_checkpoint_batches,
    runtime_observation,
    runtime_read_request,
)
from memorii.core.benchmark.memory_evolution_sim import (
    JudgeAggregate,
    JudgeVerdict,
    LatentGraphScenario,
    OracleCheckpoint,
    SimSystemOutput,
    SurfaceObservation,
    judge_sim_checkpoint,
    sim_checkpoint_diagnostics,
)
from memorii.core.benchmark.reproducibility import canonical_json_digest
from memorii.core.env_config import load_memorii_environment
from memorii.core.llm_config import DecisionModeName, LLMDecisionRuntimeConfig, LLMLiveTestConfig, LLMRuntimeConfig
from memorii.core.llm_provider.base import LLMStructuredClient
from memorii.core.llm_provider.factory import LLMClientFactory
from memorii.core.memory_evolution import FallbackOutcome, ProviderAttemptStatus, RetrievalPurpose
from memorii.core.provider.service import ProviderMemoryService
from memorii.tools.run_live_llm_eval import validate_live_safety


@dataclass(frozen=True)
class RuntimeRetrievalInvocation:
    """Benchmark translation into the public production retrieval contract."""

    purpose: RetrievalPurpose
    include_context: bool
    include_conflicts: bool


def runtime_retrieval_invocation(checkpoint: OracleCheckpoint) -> RuntimeRetrievalInvocation:
    view = checkpoint.required_retrieval_view
    supported_views = {
        "current",
        "historical_at",
        "all_versions",
        "conflicts",
        "evidence_only",
    }
    if view not in supported_views:
        raise ValueError(f"Unsupported runtime retrieval view: {view}")
    if checkpoint.checkpoint_type == "execution_continuation":
        return RuntimeRetrievalInvocation(
            purpose=RetrievalPurpose.EXECUTION,
            include_context=False,
            include_conflicts=False,
        )
    graph_reconstruction = (
        "graph_reconstruction" in checkpoint.task_contract.allowed_operations
        and checkpoint.task_contract.belief_ranking_policy != "required"
    )
    if graph_reconstruction:
        return RuntimeRetrievalInvocation(
            purpose=RetrievalPurpose.GRAPH_AUDIT,
            include_context=True,
            include_conflicts=view in {"all_versions", "conflicts"},
        )
    if view in {"all_versions", "conflicts", "historical_at", "evidence_only"}:
        return RuntimeRetrievalInvocation(
            purpose=RetrievalPurpose.ANSWER,
            include_context=True,
            include_conflicts=True,
        )
    if view == "current":
        return RuntimeRetrievalInvocation(
            purpose=RetrievalPurpose.ANSWER,
            include_context=False,
            include_conflicts=False,
        )
    raise AssertionError(f"unhandled runtime retrieval view: {view}")


def validate_runtime_live_safety(
    *, mode: str, dry_run: bool, allow_live: bool
) -> tuple[DecisionMode, LLMRuntimeConfig]:
    env_snapshot = load_memorii_environment()
    runtime_config = LLMRuntimeConfig.from_env(env_snapshot.env)
    decision_config = (
        LLMDecisionRuntimeConfig(mode=decision_mode(mode))
        if mode != "auto"
        else LLMDecisionRuntimeConfig.from_env(env_snapshot.env)
    )
    effective_mode: DecisionMode = resolve_benchmark_decision_mode(
        decision_config=decision_config,
        runtime_config=runtime_config,
        dry_run=dry_run,
    )
    if effective_mode in {"llm", "hybrid"}:
        if not dry_run and not runtime_config.model:
            raise RuntimeError("live runtime benchmarks require an explicit MEMORII_LLM_MODEL")
        live_config = LLMLiveTestConfig.from_env(env_snapshot.env)
        validate_live_safety(
            modes=[effective_mode],
            dry_run=dry_run,
            allow_live=allow_live,
            runtime_config=runtime_config,
            live_config=live_config,
        )
        if not dry_run:
            runtime_config = runtime_config.model_copy(update={"max_retries": 0})
    return effective_mode, runtime_config


def decision_mode(mode: str) -> DecisionModeName:
    if mode in {"auto", "rule", "llm", "hybrid"}:
        return cast(DecisionModeName, mode)
    raise ValueError(f"Unsupported memory evolution runtime mode: {mode}")


def run_runtime_scenarios(
    *,
    scenarios: list[LatentGraphScenario],
    mode: str,
    dry_run: bool,
    allow_live: bool,
    prompt_root: Path,
    live_client_factory: Callable[[LLMRuntimeConfig], LLMStructuredClient] = LLMClientFactory.from_config,
    provider_factory: Callable[..., ProviderMemoryService] | None = None,
    session_factory: Callable[[], RuntimeScenarioSession] | None = None,
) -> RuntimeSuiteRows:
    if provider_factory is not None and session_factory is not None:
        raise ValueError("runtime benchmark requires exactly one provider or session factory")
    if provider_factory is None and session_factory is None:
        raise RuntimeError(
            "memory-evolution runtime benchmarks require the writer-safe preplanning provider composition, "
            "which is unavailable in the governed-source admission source-only configuration"
        )
    requested_mode = decision_mode(mode)
    effective_mode, runtime_config = validate_runtime_live_safety(mode=mode, dry_run=dry_run, allow_live=allow_live)
    scenario_rows: list[SimScenarioResultRow] = []
    checkpoint_rows: list[RuntimeCheckpointResultRow] = []
    judge_rows: list[JudgeAggregate] = []
    llm_rows: list[RuntimeExtractorTraceRow] = []
    graph_snapshots: list[RuntimeGraphSnapshotRow] = []
    graph_items: list[RuntimeGraphItem] = []
    alignments: list[RuntimeGraphAlignmentRow] = []
    runtime_failures: list[RuntimeCheckpointResultRow] = []
    ingestion_traces: list[RuntimeIngestionTraceRow] = []
    ingestion_prefix_audits: list[IngestionPrefixAuditRow] = []

    extraction_terminals: list[ExtractionTerminalAnchor] = []
    pending_extractions: list[PendingExtractionAnchor] = []
    checkpoint_reads: list[CheckpointReadAnchor] = []
    for scenario_index, scenario in enumerate(scenarios):
        session: RuntimeScenarioSession | LegacyRuntimeScenarioSession
        retained_source_only_ids: set[str] = set()
        authenticated_action_task_ids: set[str] = set()
        observed_extraction_statuses: list[ProviderAttemptStatus] = []
        if session_factory is not None:
            session = session_factory()
            ingest = partial(
                _ingest_native_observation, session, scenario_index, extraction_terminals, pending_extractions,
                retained_source_only_ids,
                authenticated_action_task_ids,
                observed_extraction_statuses,
            )
            audit_snapshot = session.audit_graph_snapshot if isinstance(session, NativeCertificationSession) else session.graph_snapshot
        else:
            assert provider_factory is not None
            session = build_legacy_runtime_session(
                scenario=scenario, effective_mode=effective_mode, dry_run=dry_run, runtime_config=runtime_config,
                prompt_root=prompt_root, live_client_factory=live_client_factory, provider_factory=provider_factory,
            )
            ingest = partial(_ingest_legacy_observation, session)
            audit_snapshot = session.graph_snapshot
        source_id_to_event_id: dict[str, str] = {}
        observed_prefix: list[SurfaceObservation] = []
        scenario_checkpoint_rows: list[RuntimeCheckpointResultRow] = []
        scenario_prefix_audits: list[IngestionPrefixAuditRow] = []
        extractor_provider_successes = 0
        extractor_provider_failures = 0
        extractor_fallbacks = 0
        for checkpoint_index, batch in enumerate(runtime_checkpoint_batches(scenario, legacy_order=session_factory is None)):
            checkpoint = batch.checkpoint
            checkpoint_run_start = len(session.extraction_runs())
            extraction_dispatch_start = len(observed_extraction_statuses)
            for position, observation in batch.observations:
                admitted_sources = ingest(position, observation)
                if session_factory is not None and source_id_to_event_id.keys() & admitted_sources.keys():
                    raise ValueError("native intake reused a canonical source across authored observations")
                source_id_to_event_id.update(admitted_sources)
                observed_prefix.append(observation)
                prefix_audit = audit_ingestion_prefix(
                    scenario=scenario,
                    observations=observed_prefix,
                    snapshot=audit_snapshot(),
                    source_id_to_event_id=source_id_to_event_id,
                    retained_source_only_ids=frozenset(retained_source_only_ids) if session_factory is not None else None,
                    authenticated_action_task_id=next(iter(authenticated_action_task_ids), None),
                )
                scenario_prefix_audits.append(prefix_audit)
                ingestion_prefix_audits.append(prefix_audit)
            prefix_runs = session.extraction_runs()
            ingestion_blocked = any(not audit.passed for audit in scenario_prefix_audits) or bool(
                runtime_ingestion_failure_buckets(prefix_runs)
            )
            work_state = session.work_state()
            retrieval_decision = None
            ownership_evidence = None
            structural_evidence = None
            composition_failures: tuple[str, ...] = ()
            provider_invocation_id = None
            query_dispatch_digest = None
            query_statuses: tuple[ProviderAttemptStatus, ...] = ()
            if not ingestion_blocked:
                # Keep the benchmark on the provider-facing production retrieval
                # contract. The benchmark may judge the result, but it must not
                # bypass the provider's decision boundary.
                read_request = runtime_read_request(checkpoint, checkpoint_index=checkpoint_index)
                if isinstance(session, LegacyRuntimeScenarioSession):
                    invocation = runtime_retrieval_invocation(checkpoint)
                    read = session.read_checkpoint(
                        read_request, purpose=invocation.purpose, include_context=invocation.include_context,
                        include_conflicts=invocation.include_conflicts,
                    )
                else:
                    read = session.read_checkpoint(read_request)
                retrieval_decision = read.retrieval_decision
                ownership_evidence = read.ownership_evidence
                structural_evidence = read.structural_evidence
                composition_failures = read.composition_failures
                provider_invocation_id = read.provider_invocation_id
                attempts = read.provider_dispatches
                query_statuses = tuple(attempt.provider_status for attempt in attempts)
                if attempts and (
                    provider_invocation_id is None or any(attempt.invocation_id != provider_invocation_id for attempt in attempts)
                    or tuple(attempt.ordinal for attempt in attempts) != tuple(range(1, len(attempts) + 1))
                ):
                    raise ValueError("structured dispatches do not match the returned invocation")
                if provider_invocation_id is not None:
                    query_dispatch_digest = provider_dispatch_sequence_digest(
                        (attempt.request_digest, attempt.requested_model, attempt.actual_model, attempt.provider_status, None, attempt.outcome)
                        for attempt in attempts
                    )
            if session_factory is not None:
                checkpoint_reads.append(CheckpointReadAnchor(
                    scenario_index=scenario_index, checkpoint_index=checkpoint_index,
                    scenario_id=scenario.scenario_id, checkpoint_id=checkpoint.checkpoint_id,
                    disposition=("ingestion_blocked" if ingestion_blocked else
                                 "local_read" if provider_invocation_id is None else "invoked"),
                    invocation_id=provider_invocation_id,
                    dispatch_digest=query_dispatch_digest,
                ))
            graph_snapshot = audit_snapshot()
            normalization = graph_items_from_snapshot(
                scenario_id=scenario.scenario_id,
                snapshot=graph_snapshot,
                source_id_to_event_id=source_id_to_event_id,
            )
            runtime_graph_items = normalization.items
            graph_snapshots.append(
                RuntimeGraphSnapshotRow(
                    scenario_id=scenario.scenario_id,
                    checkpoint_id=checkpoint.checkpoint_id,
                    checkpoint_index=checkpoint_index,
                    is_terminal=batch.is_terminal,
                    snapshot_id=graph_snapshot.snapshot_id,
                    nodes=list(graph_snapshot.nodes),
                    edges=list(graph_snapshot.edges),
                    validation_errors=[
                        *graph_snapshot.validation_errors,
                        *normalization.validation_errors,
                    ],
                    generated_at=graph_snapshot.generated_at.isoformat(),
                    source_run_id=graph_snapshot.source_run_id,
                )
            )
            graph_items.extend(runtime_graph_items)
            recorded_runs = session.extraction_runs()
            extractor_provider_successes = sum(
                run.provider_attempt_status == ProviderAttemptStatus.SUCCEEDED for run in recorded_runs
            )
            extractor_provider_failures = sum(
                run.provider_attempt_status
                in {
                    ProviderAttemptStatus.PROVIDER_ERROR,
                    ProviderAttemptStatus.INVALID_JSON,
                    ProviderAttemptStatus.SCHEMA_ERROR,
                }
                for run in recorded_runs
            )
            extractor_fallbacks = sum(run.fallback_outcome != FallbackOutcome.NOT_USED for run in recorded_runs)
            if session_factory is not None:
                extractor_provider_successes = observed_extraction_statuses.count(ProviderAttemptStatus.SUCCEEDED)
                extractor_provider_failures = len(observed_extraction_statuses) - extractor_provider_successes
            projection = project_runtime_checkpoint(
                scenario=scenario,
                checkpoint=checkpoint,
                graph_snapshot=graph_snapshot,
                graph_items=runtime_graph_items,
                source_id_to_event_id=source_id_to_event_id,
                work_state=work_state,
                retrieval_decision=retrieval_decision,
            )
            if structural_evidence is not None:
                structural = project_native_structural_checkpoint(
                    scenario=scenario, checkpoint=checkpoint, projection=projection,
                    selection=structural_evidence, source_only_ids=retained_source_only_ids,
                )
                if structural is None:
                    projection.output = SimSystemOutput(operation="abstain", rationale="Native structural evidence could not be verified.")
                    projection.stage_failure_buckets.append("native_checkpoint_evidence_mismatch")
                else:
                    projection.output = structural
            elif ownership_evidence is not None:
                if ownership_read_matches_graph(ownership_evidence, graph_snapshot, retained_source_only_ids):
                    projection.output = project_governed_ownership_checkpoint(
                        scenario=scenario, checkpoint=checkpoint, request=ownership_evidence.request,
                        response=ownership_evidence.response, project_mention=ownership_evidence.selected_subject,
                        source_id_to_event_id=source_id_to_event_id,
                        suppressed_note_sources=ownership_evidence.prefix.pasted_note_ids,
                        excluded=ownership_evidence.excluded,
                    )
                    projection.semantic_comparison = compare_native_ownership_checkpoint(
                        scenario=scenario, checkpoint=checkpoint, projection=projection,
                        read=ownership_evidence, output=projection.output,
                    )
                else:
                    projection.output = SimSystemOutput(operation="abstain", rationale="Native read evidence could not be verified.")
                    projection.stage_failure_buckets.append("native_checkpoint_evidence_mismatch")
            projection.stage_failure_buckets.extend(composition_failures)
            projection.stage_failure_buckets.extend(
                sorted(
                    {
                        f"production_ingestion_semantic_prefix_{issue.code}"
                        for audit in scenario_prefix_audits
                        if not audit.passed
                        for issue in audit.issues
                    }
                )
            )
            alignments.extend(
                RuntimeGraphAlignmentRow.from_alignment(
                    alignment,
                    scenario_id=scenario.scenario_id,
                    checkpoint_id=checkpoint.checkpoint_id,
                )
                for alignment in projection.alignments
            )
            raw_output = projection.output
            output = raw_output
            aggregate = (
                _ingestion_blocked_judge_aggregate(checkpoint)
                if ingestion_blocked
                else judge_sim_checkpoint(scenario=scenario, checkpoint=checkpoint, output=output)
            )
            diagnostics = sim_checkpoint_diagnostics(
                scenario=scenario, checkpoint=checkpoint, output=output, aggregate=aggregate
            )
            checkpoint_runs = session.extraction_runs()[checkpoint_run_start:]
            runtime_buckets = runtime_failure_buckets(
                checkpoint=checkpoint,
                output=output,
                projection=projection,
                graph_snapshot=graph_snapshot,
                recorded_runs=prefix_runs,
                ingestion_blocked=ingestion_blocked,
            )
            if (ownership_evidence is not None or structural_evidence is not None) and aggregate.verdict != JudgeVerdict.PASS:
                runtime_buckets = sorted([*runtime_buckets, "native_checkpoint_judge_failure"])
            success = not runtime_buckets
            final_output_source = runtime_final_output_source(
                effective_mode=effective_mode,
                dry_run=dry_run,
                recorded_runs=checkpoint_runs,
            )
            checkpoint_sdk_statuses = (*observed_extraction_statuses[extraction_dispatch_start:], *query_statuses)
            if (
                session_factory is not None and not dry_run and effective_mode in {"hybrid", "llm"}
                and ProviderAttemptStatus.SUCCEEDED in checkpoint_sdk_statuses
            ):
                final_output_source = "mixed"
            row = build_runtime_checkpoint_result_row(
                scenario=scenario,
                checkpoint=checkpoint,
                mode=requested_mode,
                effective_mode=effective_mode,
                final_output_source=final_output_source,
                success=success,
                aggregate=aggregate,
                diagnostics=diagnostics,
                runtime_buckets=runtime_buckets,
                graph_snapshot=graph_snapshot,
                projection=projection,
                raw_output=raw_output,
                output=output,
                provider_successes=extractor_provider_successes,
                provider_failures=extractor_provider_failures,
                fallbacks=extractor_fallbacks,
                fallback_used=any(run.fallback_outcome != FallbackOutcome.NOT_USED for run in checkpoint_runs),
                recorded_runs=prefix_runs,
                llm_call_observed=bool(checkpoint_sdk_statuses) if session_factory is not None else None,
            )
            checkpoint_rows.append(row)
            scenario_checkpoint_rows.append(row)
            judge_rows.append(aggregate)
            if not success:
                runtime_failures.append(row)
        scenario_runs = session.extraction_runs()
        extractor_call_rows = extractor_trace_rows(
            scenario=scenario,
            effective_mode=effective_mode,
            dry_run=dry_run,
            recorded_runs=scenario_runs,
        )
        llm_rows.extend(extractor_call_rows)
        ingestion_traces.extend(scenario_runs)
        scenario_success = all(row.success is True for row in scenario_checkpoint_rows)
        scenario_rows.append(
            SimScenarioResultRow(
                scenario_id=scenario.scenario_id,
                semantic_world_fingerprint=scenario.semantic_world_fingerprint,
                family=scenario.family,
                profile=scenario.profile,
                decision_mode=requested_mode,
                effective_decision_mode=effective_mode,
                checkpoint_count=len(scenario_checkpoint_rows),
                success=scenario_success,
                failure_mode=None if scenario_success else "one_or_more_runtime_checkpoints_failed",
                checkpoints_passed=sum(row.success for row in scenario_checkpoint_rows),
                checkpoints_failed=sum(not row.success for row in scenario_checkpoint_rows),
            )
        )
    return RuntimeSuiteRows(
        scenario_rows=scenario_rows,
        checkpoint_rows=checkpoint_rows,
        judge_rows=judge_rows,
        llm_rows=llm_rows,
        graph_snapshots=graph_snapshots,
        graph_items=graph_items,
        alignments=alignments,
        runtime_failures=runtime_failures,
        ingestion_traces=ingestion_traces,
        ingestion_prefix_audits=ingestion_prefix_audits,
        effective_mode=effective_mode,
        dry_run=dry_run,
        provider_metadata=_provider_metadata(
            runtime_config=runtime_config,
            effective_mode=effective_mode,
            dry_run=dry_run,
        ),
        governed_receipts=GovernedRuntimeReceipts(
            extraction_terminals=tuple(extraction_terminals), checkpoint_reads=tuple(checkpoint_reads),
            pending_extractions=tuple(pending_extractions),
        ) if session_factory is not None else None,
    )


def _ingest_native_observation(
    session: RuntimeScenarioSession, scenario_index: int, terminals: list[ExtractionTerminalAnchor],
    pending_extractions: list[PendingExtractionAnchor],
    retained_source_only_ids: set[str],
    authenticated_action_task_ids: set[str],
    observed_extraction_statuses: list[ProviderAttemptStatus],
    position: int, observation: SurfaceObservation,
) -> dict[str, str]:
    visible = runtime_observation(observation)
    receipt = session.ingest(position, visible)
    if any(not source_id for source_id in receipt.source_ids) or len(set(receipt.source_ids)) != len(receipt.source_ids):
        raise ValueError("native intake returned blank or repeated canonical source identities")
    source_only = {item.source.memory_id for item in receipt.source_only}
    if len(source_only) != len(receipt.source_only) or not source_only.issubset(receipt.source_ids):
        raise ValueError("native source-only proof does not match admitted sources")
    for item in receipt.source_only:
        item.verify(visible)
    action_task = receipt.action_task_id
    if action_task is not None:
        if (
            not action_task or source_only or (visible.source_type, visible.modality) != ("user", "assertion")
            or (authenticated_action_task_ids and action_task not in authenticated_action_task_ids)
        ):
            raise ValueError("native task does not match the authenticated execution cohort")
        authenticated_action_task_ids.add(action_task)
    by_source: dict[tuple[str, str, str], list[DispatchSignature]] = defaultdict(list)
    for attempt in sorted(receipt.provider_dispatches, key=lambda row: row.ordinal):
        if attempt.outcome == "dispatched":
            raise ValueError("native intake returned an unfinished provider dispatch")
        by_source[(attempt.source_id, attempt.source_digest, attempt.preparation_fingerprint)].append((
            attempt.request_digest, attempt.requested_model, attempt.actual_model, attempt.provider_status, attempt.failure_code,
            attempt.outcome,
        ))
    observed_coordinates: set[tuple[str, str, str]] = set()

    def consume(source_id: str, source_digest: str, preparation: str) -> str:
        coordinate = source_id, source_digest, preparation
        if coordinate in observed_coordinates:
            raise ValueError("native intake cannot assign dispatches to multiple occurrences of the same source preparation")
        observed_coordinates.add(coordinate)
        return provider_dispatch_sequence_digest(by_source.pop(coordinate, []))

    for terminal in receipt.verified_extraction_terminals:
        identity = terminal.final_write_identity
        outcome = terminal.canonical_source_result.canonical_source_result
        if identity.source_id in source_only or identity.source_id not in receipt.source_ids or (identity.source_id, identity.source_digest) != (
            outcome.source_id, outcome.source_digest,
        ) or identity.operation_fence_binding_digest != terminal.operation_fence_binding_digest:
            raise ValueError("native intake terminal does not match the admitted source and fence")
        terminals.append(ExtractionTerminalAnchor(
            scenario_index=scenario_index, operation_fence_digest=terminal.operation_fence_binding_digest,
            terminal_digest=outcome.record_digest, source_id=identity.source_id, source_digest=identity.source_digest,
            writer_commit_binding_digest=terminal.terminal_control.writer_commit_binding_digest,
            preparation_fingerprint=identity.preparation_fingerprint, disposition=outcome.final_status,
            dispatch_digest=consume(identity.source_id, identity.source_digest, identity.preparation_fingerprint),
        ))
    for pending in receipt.verified_pending_extractions:
        source, operation = pending.prepared_source, pending.operation
        fence = operation.operation_fence
        coordinate = source.source_id, source.source_digest, source.preparation_fingerprint
        if source.source_id in source_only or source.source_id not in receipt.source_ids or (fence.source_id, fence.source_digest) != coordinate[:2] or operation.state == "terminal":
            raise ValueError("pending extraction does not match the admitted source and fence")
        pending_extractions.append(PendingExtractionAnchor(
            scenario_index=scenario_index, operation_fence_digest=fence.binding_digest,
            source_id=source.source_id, source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
            operation_control_digest=canonical_json_digest(operation.model_dump(mode="json")),
            dispatch_digest=consume(*coordinate),
        ))
    if by_source:
        raise ValueError("native intake returned dispatches without verified operation evidence")
    retained_source_only_ids.update(source_only)
    observed_extraction_statuses.extend(attempt.provider_status for attempt in receipt.provider_dispatches)
    return {source_id: observation.event_id for source_id in receipt.source_ids}


def _ingest_legacy_observation(
    session: LegacyRuntimeScenarioSession, _position: int, observation: SurfaceObservation,
) -> dict[str, str]:
    return session.ingest(observation).source_id_to_event_id


def _ingestion_blocked_judge_aggregate(checkpoint: OracleCheckpoint) -> JudgeAggregate:
    """Represent an intentionally unevaluated downstream judge boundary."""

    return JudgeAggregate(
        checkpoint_id=checkpoint.checkpoint_id,
        verdict=JudgeVerdict.ABSTAIN,
        score=0.0,
        confidence=0.0,
        votes=[],
        required_judge_ids=list(checkpoint.required_judge_ids),
        critical_failure_buckets=[],
        review_required=True,
        rationale="not evaluated because ingestion prefix validation failed",
    )


def _provider_metadata(
    *,
    runtime_config: LLMRuntimeConfig,
    effective_mode: DecisionMode,
    dry_run: bool,
) -> dict[str, str]:
    if dry_run and effective_mode in {"llm", "hybrid"}:
        return {"backend": "fake_oracle", "provider": "fake"}
    if effective_mode == "rule":
        return {"backend": "rule", "provider": "none"}
    return {
        "backend": "live_provider",
        "provider": runtime_config.provider,
        "model": runtime_config.model or "provider_default",
        "timeout_seconds": str(runtime_config.timeout_seconds),
        "max_retries": str(runtime_config.max_retries),
    }

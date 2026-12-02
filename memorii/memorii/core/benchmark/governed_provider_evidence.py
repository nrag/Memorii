"""Join physical provider attempts to governed terminals and authorized reads."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.benchmark.artifact_rows import DecisionMode, FinalOutputSource, RuntimeProviderHealth
from memorii.core.benchmark.reproducibility import canonical_json_digest
from memorii.core.llm_provider.structured_query_dispatch import StructuredQueryDispatch
from memorii.core.memory_evolution.atomic_store import PreplanningOperationControl
from memorii.core.semantic_ingestion.contracts import BootstrapGraphTerminalReloadV3, PreparedSource
from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatch
from memorii.domain.enums import ExtractionFailureCode, ExtractionRunStatus, FallbackOutcome, ProviderAttemptStatus

GOVERNED_PROVIDER_EVIDENCE_FILENAME = "governed_provider_evidence.json"
GOVERNED_RUNTIME_RECEIPTS_FILENAME = "governed_runtime_receipts.json"

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_Index = Annotated[int, Field(ge=0)]
_Id = Annotated[str, Field(min_length=1, max_length=256)]
_Model = Annotated[str, Field(pattern=r"^[a-zA-Z0-9._:/-]{1,80}$")]
_Outcome = Literal["sdk_error", "response_received"]
DispatchSignature = tuple[str, str, str | None, ProviderAttemptStatus, ExtractionFailureCode | None, _Outcome]


def provider_dispatch_sequence_digest(attempts: Iterable[DispatchSignature]) -> str:
    return canonical_json_digest(list(attempts))


class _Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _ProviderDispatch(_Evidence):
    scenario_index: _Index
    ordinal: int = Field(ge=1)
    request_digest: _Digest
    requested_model: _Model
    actual_model: _Model | None
    outcome: _Outcome
    status: ProviderAttemptStatus
    validation_failure: ExtractionFailureCode | None = None

    @model_validator(mode="after")
    def validate_dispatch(self) -> _ProviderDispatch:
        if self.status == ProviderAttemptStatus.NOT_ATTEMPTED:
            raise ValueError("provider dispatch evidence requires an SDK call")
        if self.outcome == "sdk_error" and (self.actual_model is not None or self.status != ProviderAttemptStatus.PROVIDER_ERROR):
            raise ValueError("an SDK error requires a provider error without a response model")
        return self

    def signature(self) -> DispatchSignature:
        return self.request_digest, self.requested_model, self.actual_model, self.status, self.validation_failure, self.outcome


class ExtractionDispatchEvidence(_ProviderDispatch):
    lane: Literal["extraction"] = "extraction"
    operation_fence_digest: _Digest
    source_id: _Id
    source_digest: _Digest
    preparation_fingerprint: _Digest


class QueryDispatchEvidence(_ProviderDispatch):
    lane: Literal["query"] = "query"
    invocation_id: _Id


class _ExtractionFenceAnchor(_Evidence):
    scenario_index: _Index
    operation_fence_digest: _Digest
    source_id: _Id
    source_digest: _Digest
    preparation_fingerprint: _Digest
    dispatch_digest: _Digest


class ExtractionTerminalAnchor(_ExtractionFenceAnchor):
    terminal_digest: _Digest
    writer_commit_binding_digest: _Digest
    disposition: Literal["fully_committed", "partially_committed", "evidence_only", "rejected", "unresolved", "failed"]


class ExtractionTerminalEvidence(ExtractionTerminalAnchor):
    request_digests: tuple[_Digest, ...]
    extraction_status: ExtractionRunStatus
    fallback: FallbackOutcome = FallbackOutcome.NOT_USED


class PendingExtractionAnchor(_ExtractionFenceAnchor):
    operation_control_digest: _Digest


class PendingExtractionEvidence(PendingExtractionAnchor):
    request_digests: tuple[_Digest, ...]


class QueryInvocationEvidence(_Evidence):
    scenario_index: _Index
    checkpoint_index: _Index
    invocation_id: _Id
    request_digests: tuple[_Digest, ...]
    dispatch_digest: _Digest
    fallback: FallbackOutcome = FallbackOutcome.NOT_USED


class CheckpointReadAnchor(_Evidence):
    scenario_index: _Index
    checkpoint_index: _Index
    scenario_id: _Id
    checkpoint_id: _Id
    disposition: Literal["invoked", "local_read", "ingestion_blocked"]
    invocation_id: _Id | None
    dispatch_digest: _Digest | None = None

    @model_validator(mode="after")
    def validate_invocation(self) -> CheckpointReadAnchor:
        observed = self.disposition == "invoked"
        if observed != (self.invocation_id is not None) or observed != (self.dispatch_digest is not None):
            raise ValueError("only an executed structured read can carry an invocation ID")
        return self


class GovernedRuntimeReceipts(_Evidence):
    extraction_terminals: tuple[ExtractionTerminalAnchor, ...]
    checkpoint_reads: tuple[CheckpointReadAnchor, ...]
    pending_extractions: tuple[PendingExtractionAnchor, ...] = ()

    def verify_checkpoint_order(self, scenario_ids: tuple[str, ...], checkpoints: tuple[tuple[str, str], ...]) -> None:
        grouped: dict[str, list[str]] = defaultdict(list)
        for scenario_id, checkpoint_id in checkpoints:
            grouped[scenario_id].append(checkpoint_id)
        if set(grouped).difference(scenario_ids):
            raise ValueError("checkpoint order contains an unknown scenario")
        expected = {
            (scenario, index, scenario_id, checkpoint_id)
            for scenario, scenario_id in enumerate(scenario_ids)
            for index, checkpoint_id in enumerate(grouped.get(scenario_id, []))
        }
        actual = {
            (row.scenario_index, row.checkpoint_index, row.scenario_id, row.checkpoint_id)
            for row in self.checkpoint_reads
        }
        if actual != expected or len(actual) != len(self.checkpoint_reads):
            raise ValueError("governed runtime receipts do not cover the ordered benchmark checkpoints")
        if any(row.scenario_index >= len(scenario_ids) for row in (*self.extraction_terminals, *self.pending_extractions)):
            raise ValueError("governed terminal refers to a foreign scenario")


@dataclass(frozen=True)
class ObservedQueryInvocation:
    checkpoint_index: int
    invocation_id: str
    attempts: tuple[StructuredQueryDispatch, ...]


@dataclass(frozen=True)
class ObservedScenarioProviderEvidence:
    scenario_index: int
    extraction_attempts: tuple[ProjectAssertionDispatch, ...]
    terminals: tuple[BootstrapGraphTerminalReloadV3, ...]
    pending: tuple[tuple[PreparedSource, PreplanningOperationControl], ...] = ()
    queries: tuple[ObservedQueryInvocation, ...] = ()


_TERMINAL_EXTRACTION_STATUS = {
    "fully_committed": ExtractionRunStatus.SUCCEEDED,
    "partially_committed": ExtractionRunStatus.PARTIAL,
    "evidence_only": ExtractionRunStatus.ABSTAINED,
    "rejected": ExtractionRunStatus.FAILED,
    "unresolved": ExtractionRunStatus.FAILED,
    "failed": ExtractionRunStatus.FAILED,
}


def collect_measured_provider_evidence(
    scenarios: Iterable[ObservedScenarioProviderEvidence],
) -> GovernedProviderEvidence:
    """Reconcile the independent, complete SDK logs against retained outcomes."""
    dispatches: list[ExtractionDispatchEvidence | QueryDispatchEvidence] = []
    terminals: list[ExtractionTerminalEvidence] = []
    pending: list[PendingExtractionEvidence] = []
    queries: list[QueryInvocationEvidence] = []
    seen: set[int] = set()
    for scenario in scenarios:
        index = scenario.scenario_index
        attempts = scenario.extraction_attempts
        if (
            index < 0 or index in seen
            or tuple(row.ordinal for row in attempts) != tuple(range(1, len(attempts) + 1))
            or len({row.attempt_id for row in attempts}) != len(attempts)
        ):
            raise ValueError("scenario SDK inventory is incomplete or repeated")
        seen.add(index)
        grouped: dict[tuple[str, str, str], list[ProjectAssertionDispatch]] = defaultdict(list)
        for row in attempts:
            if row.outcome == "dispatched":
                raise ValueError("provider attempt has no observed completion")
            grouped[(row.source_id, row.source_digest, row.preparation_fingerprint)].append(row)
        coordinates: set[tuple[str, str, str]] = set()
        dispatches_before = len(dispatches)

        for terminal in scenario.terminals:
            identity = terminal.final_write_identity
            outcome = terminal.canonical_source_result.canonical_source_result
            if (
                (identity.source_id, identity.source_digest) != (outcome.source_id, outcome.source_digest)
                or identity.operation_fence_binding_digest != terminal.operation_fence_binding_digest
            ):
                raise ValueError("terminal source does not match its retained fence")
            rows = _take_extraction_dispatches(
                index, grouped, coordinates, (identity.source_id, identity.source_digest, identity.preparation_fingerprint),
                terminal.operation_fence_binding_digest,
            )
            dispatches.extend(rows)
            terminals.append(ExtractionTerminalEvidence(
                scenario_index=index, operation_fence_digest=terminal.operation_fence_binding_digest,
                source_id=identity.source_id, source_digest=identity.source_digest,
                preparation_fingerprint=identity.preparation_fingerprint,
                dispatch_digest=provider_dispatch_sequence_digest(row.signature() for row in rows),
                terminal_digest=outcome.record_digest, disposition=outcome.final_status,
                writer_commit_binding_digest=terminal.terminal_control.writer_commit_binding_digest,
                request_digests=tuple(dict.fromkeys(row.request_digest for row in rows)),
                extraction_status=_TERMINAL_EXTRACTION_STATUS[outcome.final_status],
            ))
        for source, operation in scenario.pending:
            fence = operation.operation_fence
            if (fence.source_id, fence.source_digest) != (source.source_id, source.source_digest) or operation.state == "terminal":
                raise ValueError("pending extraction does not match its retained fence")
            rows = _take_extraction_dispatches(
                index, grouped, coordinates, (source.source_id, source.source_digest, source.preparation_fingerprint),
                fence.binding_digest,
            )
            dispatches.extend(rows)
            pending.append(PendingExtractionEvidence(
                scenario_index=index, operation_fence_digest=fence.binding_digest,
                source_id=source.source_id, source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
                operation_control_digest=canonical_json_digest(operation.model_dump(mode="json")),
                request_digests=tuple(dict.fromkeys(row.request_digest for row in rows)),
                dispatch_digest=provider_dispatch_sequence_digest(row.signature() for row in rows),
            ))
        if grouped or len(dispatches) - dispatches_before != len(attempts):
            raise ValueError("physical SDK dispatches are missing retained extraction outcomes")
        for query in scenario.queries:
            if any(row.invocation_id != query.invocation_id for row in query.attempts):
                raise ValueError("query dispatch does not match its observed invocation")
            rows = tuple(
                QueryDispatchEvidence(
                    scenario_index=index, ordinal=row.ordinal, request_digest=row.request_digest,
                    requested_model=row.requested_model, actual_model=row.actual_model, status=row.provider_status,
                    outcome=row.outcome, invocation_id=query.invocation_id,
                )
                for row in query.attempts
            )
            dispatches.extend(rows)
            queries.append(QueryInvocationEvidence(
                scenario_index=index, checkpoint_index=query.checkpoint_index, invocation_id=query.invocation_id,
                request_digests=tuple(dict.fromkeys(row.request_digest for row in rows)),
                dispatch_digest=provider_dispatch_sequence_digest(row.signature() for row in rows),
            ))
    return GovernedProviderEvidence(
        dispatches=tuple(dispatches), extraction_terminals=tuple(terminals),
        query_invocations=tuple(queries), pending_extractions=tuple(pending),
    )


def _take_extraction_dispatches(
    scenario_index: int,
    grouped: dict[tuple[str, str, str], list[ProjectAssertionDispatch]],
    used: set[tuple[str, str, str]],
    coordinate: tuple[str, str, str],
    fence: str,
) -> tuple[ExtractionDispatchEvidence, ...]:
    if coordinate in used:
        raise ValueError("source preparation is claimed by more than one observed outcome")
    used.add(coordinate)
    source_id, source_digest, preparation = coordinate
    attempts = []
    for ordinal, row in enumerate(grouped.pop(coordinate, ()), start=1):
        if row.outcome == "dispatched":
            raise ValueError("provider attempt has no observed completion")
        attempts.append(ExtractionDispatchEvidence(
            scenario_index=scenario_index, ordinal=ordinal, request_digest=row.request_digest,
            requested_model=row.requested_model, actual_model=row.actual_model,
            outcome=row.outcome, status=row.provider_status, validation_failure=row.failure_code, operation_fence_digest=fence,
            source_id=source_id, source_digest=source_digest, preparation_fingerprint=preparation,
        ))
    return tuple(attempts)


_Dispatch = Annotated[ExtractionDispatchEvidence | QueryDispatchEvidence, Field(discriminator="lane")]


class GovernedProviderEvidence(_Evidence):
    """Provider calls and canonical outcomes collected independently in one replicate."""

    dispatches: tuple[_Dispatch, ...]
    extraction_terminals: tuple[ExtractionTerminalEvidence, ...]
    query_invocations: tuple[QueryInvocationEvidence, ...]
    pending_extractions: tuple[PendingExtractionEvidence, ...] = ()

    @model_validator(mode="after")
    def reconcile(self) -> GovernedProviderEvidence:
        outcomes = (*self.extraction_terminals, *self.pending_extractions)
        terminals = {(row.scenario_index, row.operation_fence_digest): row for row in outcomes}
        queries = {(row.scenario_index, row.invocation_id): row for row in self.query_invocations}
        if len(terminals) != len(outcomes) or len({
            (row.scenario_index, row.terminal_digest) for row in self.extraction_terminals
        }) != len(self.extraction_terminals):
            raise ValueError("extraction terminal evidence repeats a fence or outcome")
        if len(queries) != len(self.query_invocations) or len({
            (row.scenario_index, row.checkpoint_index) for row in self.query_invocations
        }) != len(queries):
            raise ValueError("query invocation evidence repeats an invocation or checkpoint")
        joined: dict[tuple[str, int, str], list[_ProviderDispatch]] = defaultdict(list)
        for attempt in self.dispatches:
            if isinstance(attempt, ExtractionDispatchEvidence):
                terminal = terminals.get((attempt.scenario_index, attempt.operation_fence_digest))
                if terminal is None or (
                    attempt.source_id, attempt.source_digest, attempt.preparation_fingerprint,
                ) != (terminal.source_id, terminal.source_digest, terminal.preparation_fingerprint):
                    raise ValueError("extraction dispatch does not join its authorized source terminal")
                joined[(attempt.lane, attempt.scenario_index, attempt.operation_fence_digest)].append(attempt)
            else:
                if (attempt.scenario_index, attempt.invocation_id) not in queries:
                    raise ValueError("query dispatch does not join an authorized invocation")
                joined[(attempt.lane, attempt.scenario_index, attempt.invocation_id)].append(attempt)
        self._verify_requests(terminals, joined, "extraction")
        self._verify_requests(queries, joined, "query")
        return self

    @staticmethod
    def _verify_requests(
        outcomes: dict[tuple[int, str], ExtractionTerminalEvidence | PendingExtractionEvidence] | dict[tuple[int, str], QueryInvocationEvidence],
        joined: dict[tuple[str, int, str], list[_ProviderDispatch]],
        lane: str,
    ) -> None:
        for (scenario, binding), outcome in outcomes.items():
            attempts = sorted(joined.get((lane, scenario, binding), []), key=lambda row: row.ordinal)
            if [attempt.ordinal for attempt in attempts] != list(range(1, len(attempts) + 1)) or (
                tuple(dict.fromkeys(attempt.request_digest for attempt in attempts)) != outcome.request_digests
            ):
                raise ValueError(f"{lane} dispatches do not cover the joined request sequence")
            if provider_dispatch_sequence_digest(attempt.signature() for attempt in attempts) != outcome.dispatch_digest:
                raise ValueError(f"{lane} dispatches do not match the recorded inventory")

    def verify_runtime_receipts(self, receipts: GovernedRuntimeReceipts) -> None:
        observed = {(row.scenario_index, row.operation_fence_digest): row for row in receipts.extraction_terminals}
        declared = {
            (row.scenario_index, row.operation_fence_digest): ExtractionTerminalAnchor(
                scenario_index=row.scenario_index, operation_fence_digest=row.operation_fence_digest,
                terminal_digest=row.terminal_digest, source_id=row.source_id, source_digest=row.source_digest,
                writer_commit_binding_digest=row.writer_commit_binding_digest,
                preparation_fingerprint=row.preparation_fingerprint, disposition=row.disposition, dispatch_digest=row.dispatch_digest,
            )
            for row in self.extraction_terminals
        }
        if observed != declared or len(observed) != len(receipts.extraction_terminals):
            raise ValueError("provider evidence does not match the independently observed extraction terminals")
        pending = {(row.scenario_index, row.operation_fence_digest): row for row in receipts.pending_extractions}
        declared_pending = {
            (row.scenario_index, row.operation_fence_digest): PendingExtractionAnchor(
                scenario_index=row.scenario_index, operation_fence_digest=row.operation_fence_digest,
                source_id=row.source_id, source_digest=row.source_digest, preparation_fingerprint=row.preparation_fingerprint,
                operation_control_digest=row.operation_control_digest, dispatch_digest=row.dispatch_digest,
            )
            for row in self.pending_extractions
        }
        if pending != declared_pending or len(pending) != len(receipts.pending_extractions):
            raise ValueError("provider evidence does not match the independently observed pending extractions")
        expected_reads = {
            (row.scenario_index, row.checkpoint_index, row.invocation_id, row.dispatch_digest)
            for row in receipts.checkpoint_reads if row.disposition == "invoked"
        }
        actual_reads = {(row.scenario_index, row.checkpoint_index, row.invocation_id, row.dispatch_digest) for row in self.query_invocations}
        if actual_reads != expected_reads:
            raise ValueError("provider evidence does not match the independently observed query invocations")

    def attempt_counts(self) -> Counter[str]:
        return Counter(
            attempt.status.value if attempt.lane == "extraction" else (
                "structured_query_succeeded" if attempt.status == ProviderAttemptStatus.SUCCEEDED else "structured_query_failed"
            )
            for attempt in self.dispatches
        )

    def fallback_counts(self) -> Counter[str]:
        return Counter(row.fallback.value for row in (*self.extraction_terminals, *self.query_invocations))

    def model_identity_mismatches(self, *, extraction_model: str, query_model: str | None) -> int:
        mismatches = 0
        for attempt in self.dispatches:
            selected_model = extraction_model if attempt.lane == "extraction" else query_model
            if attempt.actual_model is None:
                actual_matches = attempt.outcome == "sdk_error"
            elif attempt.lane == "extraction":
                actual_matches = attempt.actual_model == extraction_model
            else:
                actual_matches = re.fullmatch(
                    rf"{re.escape(attempt.requested_model)}(?:-\d{{4}}-\d{{2}}-\d{{2}})?", attempt.actual_model,
                ) is not None
            mismatches += int(attempt.requested_model != selected_model or not actual_matches)
        return mismatches

    def runtime_health(
        self, *, mode: DecisionMode | None, execution_source: FinalOutputSource, metadata: dict[str, str], extraction_model: str,
    ) -> RuntimeProviderHealth:
        if mode not in {"hybrid", "llm"} or execution_source not in {"live_llm", "mixed", "reused_runtime_state"}:
            raise ValueError("governed dispatch evidence requires a live provider runtime")
        attempts = self.attempt_counts()
        fallbacks = self.fallback_counts()
        extraction_status = Counter(row.extraction_status.value for row in self.extraction_terminals)
        pending_count = len(self.pending_extractions)
        if pending_count:
            extraction_status[ExtractionRunStatus.FAILED.value] += pending_count
        terminal_status = Counter(row.disposition for row in self.extraction_terminals)
        validation_failures = Counter(row.validation_failure.value for row in self.dispatches if row.validation_failure is not None)
        failed_terminals = {key: terminal_status[key] for key in ("rejected", "unresolved", "failed") if terminal_status[key]}
        successes = attempts[ProviderAttemptStatus.SUCCEEDED.value] + attempts["structured_query_succeeded"]
        failures = len(self.dispatches) - successes
        query_attempts = attempts["structured_query_succeeded"] + attempts["structured_query_failed"]
        fallback_count = sum(count for key, count in fallbacks.items() if key != FallbackOutcome.NOT_USED.value)
        model_mismatches = self.model_identity_mismatches(extraction_model=extraction_model, query_model=metadata.get("model"))
        partial = sum(
            row.extraction_status == ExtractionRunStatus.PARTIAL or row.disposition == "partially_committed"
            for row in self.extraction_terminals
        )
        failures_by_stage = {
            "runtime_provider_failure": failures,
            "runtime_provider_fallback": fallback_count,
            "runtime_output_validation_failure": validation_failures[ExtractionFailureCode.OUTPUT_VALIDATION.value],
            "runtime_partial_extraction": partial,
            "runtime_evolution_operation_failure": sum(failed_terminals.values()),
            "runtime_provider_model_mismatch": model_mismatches,
            "runtime_missing_evolution_outcome": pending_count,
        }
        buckets = [reason for reason, count in failures_by_stage.items() if count]
        healthy = bool(self.dispatches) and not buckets
        return RuntimeProviderHealth(
            effective_decision_mode=mode,
            attempted_calls=len(self.dispatches),
            extraction_attempted_calls=len(self.dispatches) - query_attempts,
            structured_query_attempted_calls=query_attempts,
            structured_query_failures=attempts["structured_query_failed"],
            model_identity_mismatches=model_mismatches,
            provider_successes=successes,
            provider_failures=failures,
            fallbacks=fallback_count,
            provider_success_rate=successes / len(self.dispatches) if self.dispatches else 0.0,
            status="pass" if healthy else "fail",
            clean_runtime_gate=healthy,
            failure_buckets=buckets,
            failure_classification_counts=dict(validation_failures),
            provider_attempt_status_counts=dict(attempts),
            extraction_status_counts=dict(extraction_status),
            fallback_outcome_counts=dict(fallbacks),
            output_validation_failures=validation_failures[ExtractionFailureCode.OUTPUT_VALIDATION.value],
            abstentions=extraction_status[ExtractionRunStatus.ABSTAINED.value],
            partial_extractions=partial,
            operation_outcome_count=len(self.extraction_terminals),
            committed_operations=terminal_status["fully_committed"] + terminal_status["partially_committed"],
            failed_operations=sum(failed_terminals.values()),
            missing_operation_outcomes=pending_count,
            operation_status_counts=dict(terminal_status),
            operation_failure_classification_counts=failed_terminals,
            execution_source=execution_source,
            dry_run=False,
            provider_metadata=metadata,
            policy={"provider_accounting": "observed_sdk_dispatches", "terminal_accounting": "canonical_fence_outcomes"},
        )

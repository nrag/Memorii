"""Run a benchmark scenario through the installed, authorized provider."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from memorii.core.benchmark.governed_provider_evidence import ObservedQueryInvocation, ObservedScenarioProviderEvidence
from memorii.core.benchmark.memory_evolution_runtime.extractors import RecordedExtractionRun
from memorii.core.benchmark.memory_evolution_runtime.governed_ownership import (
    GovernedOwnershipRead,
    ObservedOwnershipClaim,
    ObservedOwnershipPrefix,
)
from memorii.core.benchmark.memory_evolution_runtime.native_checkpoint import (
    NativeCheckpointSelection,
    select_native_execution_checkpoint,
    select_native_identity_checkpoint,
)
from memorii.core.benchmark.memory_evolution_runtime.native_graph import native_graph_snapshot
from memorii.core.benchmark.memory_evolution_runtime.native_query import GovernedBeliefQueryRuntime
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeCheckpointRead,
    RuntimeCheckpointReadRequest,
    RuntimeIntakeReceipt,
    RuntimeObservation,
    RuntimePendingExtraction,
    RuntimeSourceOnlyReceipt,
)
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import (
    DirectoryFixtureInputs,
    DirectoryFixtureSource,
)
from memorii.core.memory_evolution.admission import (
    ProtectedAdmissionIndex,
    is_protected_admission_record,
    source_admission_index_record_id,
)
from memorii.core.memory_evolution.atomic_store import DetachedSemanticObservationAuthority
from memorii.core.memory_evolution.directory_source import (
    DirectoryToolCompletionV1,
    HostObservedSourceV1,
    OwnershipSourceProof,
    OwnershipSubjectV1,
    VerifiedOwnershipSource,
    ownership_assertion_spans,
)
from memorii.core.memory_evolution.governed_execution import ScopedExecutionContinuation
from memorii.core.memory_evolution.graph_observation_public_contracts import (
    GraphObservationCohortSelector,
    GraphObservationPage,
    GraphObservationRequest,
)
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedHostIngress, DeliveryIdentity
from memorii.core.memory_evolution.models import (
    MemoryGraphEdge,
    MemoryGraphNode,
    MemoryGraphSnapshot,
    MemoryScope,
    SourceModality,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.provider.directory_read import OwnershipClaimEvidenceV1, RankedOwnershipEvidenceRequestV1
from memorii.core.provider.models import ProviderOperation, ProviderSyncResult
from memorii.core.provider.service import OwnershipEvidenceReadIngress, ProviderMemoryService
from memorii.core.semantic_ingestion.contracts import BootstrapGraphTerminalReloadV3, ClaimAssertion
from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatch


@dataclass(frozen=True)
class NativeActionDelivery:
    ingress: AuthenticatedHostIngress
    delivery: DeliveryIdentity
    task_id: str


@dataclass(frozen=True)
class NativeContinuationAccess:
    ingress: AuthenticatedHostIngress
    task_scope: MemoryScope


@dataclass(frozen=True)
class _ObservedGraph:
    authority: DetachedSemanticObservationAuthority
    pages_by_scope: tuple[tuple[GraphObservationPage, ...], ...]


@dataclass(frozen=True)
class NativeSessionAccess:
    """Machine-owned grants and transport bindings for a single isolated scenario."""

    provider: ProviderMemoryService
    fixture: DirectoryFixtureInputs
    observe_source: Callable[[DirectoryFixtureSource, bytes], tuple[OwnershipSourceProof, AuthenticatedHostIngress]]
    directory_connector: Callable[[str], bytes]
    admit_action: Callable[[int, RuntimeObservation], NativeActionDelivery | None]
    graph_requests: Callable[
        [tuple[str, ...], DetachedSemanticObservationAuthority],
        tuple[tuple[AuthenticatedHostIngress, GraphObservationRequest], ...],
    ]
    ownership_access: Callable[[RuntimeCheckpointReadRequest, OwnershipSubjectV1], OwnershipEvidenceReadIngress | None]
    continuation_access: Callable[[RuntimeCheckpointReadRequest], NativeContinuationAccess | None]
    extraction_attempts: Callable[[], tuple[ProjectAssertionDispatch, ...]]
    authorize_query_egress: Callable[[RuntimeCheckpointReadRequest, str], bool] | None = None
    belief_query_runtime: GovernedBeliefQueryRuntime | None = None
    require_current_grant: Callable[[], None] | None = None


class NativeCertificationSession:
    """Own ingestion, authorized graph observation, and native provider receipt collection."""

    def __init__(self, scenario_index: int, access: NativeSessionAccess) -> None:
        self._scenario_index = scenario_index
        self._access = access
        self._members: dict[str, tuple[DeliveryIdentity, AuthenticatedHostIngress]] = {}
        self._ownership_sources: dict[str, tuple[OwnershipSourceProof, bytes]] = {}
        self._retained_only: dict[str, RuntimeObservation] = {}
        self._graph_sources: list[str] = []
        self._action_scopes: dict[str, str] = {}
        self._query_invocations: dict[int, ObservedQueryInvocation] = {}
        self._last_graph_release: _ObservedGraph | None = None
        self._reference_time: datetime | None = None

    def _require_current_grant(self) -> None:
        if self._access.require_current_grant is not None:
            self._access.require_current_grant()

    def ingest(self, position: int, observation: RuntimeObservation, /) -> RuntimeIntakeReceipt:
        self._reference_time = observation.timestamp
        source = self._access.fixture.source_at(position, observation)
        proof: OwnershipSourceProof | None = None
        action_task: str | None = None
        if source is not None:
            admission, proof, ingress = self._submit_source(source, observation)
            delivery = proof.delivery_identity
        else:
            action = self._access.admit_action(position, observation)
            if action is None:
                return RuntimeIntakeReceipt(source_ids=())
            if (
                (observation.source_type, observation.modality) != ("user", "assertion")
                or action.task_id != self._access.fixture.execution_task_id()
                or action.delivery.normalized_delivery_id.value != self._access.fixture.action_delivery_reference(position)
            ):
                raise ValueError("an execution delivery requires an authored direct assertion")
            ingress, delivery = action.ingress, action.delivery
            action_task = action.task_id
            admission = self._access.provider.sync_event(
                operation=ProviderOperation.CHAT_USER_TURN, operation_id=delivery.normalized_delivery_id.value,
                content=observation.text, task_id=action.task_id, timestamp=observation.timestamp,
                source_modality=SourceModality.ASSERTION, authenticated_host_ingress=ingress,
            )

        source_id = f"semantic_ingestion:source:{delivery.delivery_key_digest}"
        if source_id not in admission.transcript_ids or source_id in self._members:
            raise ValueError("native writer did not admit the exact authored delivery once")
        self._members[source_id] = (delivery, ingress)
        self._last_graph_release = None
        if proof is not None:
            self._ownership_sources[source_id] = (proof, observation.text.encode("utf-8"))
        elif action_task is not None:
            self._action_scopes[source_id] = action_task
        receipt = self._read_intake_evidence(source_id, observation)
        if action_task is not None:
            receipt = replace(receipt, action_task_id=action_task)
        if receipt.source_only:
            self._retained_only[source_id] = observation
        if any(
            terminal.canonical_source_result.canonical_source_result.final_status in {"fully_committed", "partially_committed"}
            for terminal in receipt.verified_extraction_terminals
        ):
            self._graph_sources.append(source_id)
        return receipt

    def _submit_source(
        self, source: DirectoryFixtureSource, observation: RuntimeObservation,
    ) -> tuple[ProviderSyncResult, OwnershipSourceProof, AuthenticatedHostIngress]:
        from memorii.core.benchmark.directory_checkpoint import verify_fixture_delivery

        raw = observation.text.encode("utf-8")
        provider = self._access.provider
        if source.invocation_reference is not None and self._access.directory_connector(source.external_subject_reference) != raw:
            raise ValueError("directory connector did not reproduce the authenticated source bytes")
        proof, ingress = self._access.observe_source(source, raw)
        verify_fixture_delivery(source, proof)
        if isinstance(proof, HostObservedSourceV1) and proof.split_from_project is not None:
            parent = proof.split_from_project
            project = self._access.fixture.invocation().source
            if parent.subject.external_id != project.external_subject_reference or parent.quote != project.subject_quote:
                raise ValueError("service split evidence refers to a foreign fixture project")
        if isinstance(proof, DirectoryToolCompletionV1):
            admission = provider.submit_tool_result(proof=proof, original_bytes=raw, authenticated_host_ingress=ingress)
        else:
            admission = provider.submit_observed_source(proof=proof, original_bytes=raw, authenticated_host_ingress=ingress)
        return admission, proof, ingress

    def _read_intake_evidence(
        self, source_id: str, observation: RuntimeObservation | None = None,
    ) -> RuntimeIntakeReceipt:
        self._require_current_grant()
        provider = self._access.provider
        delivery, host_ingress = self._members[source_id]
        current = provider._resolve_ingress(host_ingress)
        profile = provider._bootstrap_profile
        suppression_view = provider._catalog_read_suppression_view
        if current is None or profile is None or suppression_view is None:
            raise ValueError("native source evidence is no longer authorized")
        attempts = tuple(row for row in self._access.extraction_attempts() if row.source_id == source_id)

        def read(_revision: int, records: tuple[CanonicalMemoryRecord, ...]) -> RuntimeIntakeReceipt:
            snapshot = {record.memory_id: record for record in records}
            index_id = source_admission_index_record_id(delivery.delivery_key_digest)
            index_row, source = snapshot.get(index_id), snapshot.get(source_id)
            if (
                index_row is None or source is None
                or not is_protected_admission_record(index_row, record_id=index_id, source_kind="semantic_ingestion_admission_index")
                or not is_protected_admission_record(source, record_id=source_id, source_kind="semantic_ingestion_source")
                or not suppression_view(records).keeps_record(source)
            ):
                raise ValueError("native source evidence has an unavailable admission")
            index = ProtectedAdmissionIndex.model_validate(index_row.content)
            scopes = index.authorize(delivery=delivery, ingress=current)
            if scopes is None:
                raise ValueError("native source evidence is outside its current authorized scope")
            expected_task = self._action_scopes.get(source_id)
            if expected_task is not None and (source.task_id != expected_task or f"task:{expected_task}" not in scopes.scopes):
                raise ValueError("native action was not retained in the authenticated task")
            fence = index.operation_fence_binding
            base = RuntimeIntakeReceipt(source_ids=(source_id,), provider_dispatches=attempts)
            result = provider._semantic_atomic_store.observe_admitted_source_outcome_v3(
                operation_fence=fence, source=source, required_scopes=scopes, snapshot=snapshot, verified_profile=profile,
                require_prepared_source=bool(attempts),
            )
            if observation is not None and observation.modality in {"quoted_or_pasted", "third_party_claim"}:
                outcome = snapshot.get(index_id + ":outcome")
                if outcome is None or attempts or result is not None:
                    raise ValueError("a source-only admission requires a protected outcome without provider calls")
                only = RuntimeSourceOnlyReceipt(source, outcome)
                only.verify(observation)
                return replace(base, source_only=(only,))
            if isinstance(result, BootstrapGraphTerminalReloadV3):
                return replace(base, verified_extraction_terminals=(result,))
            if result is None:
                return base
            prepared, operation = result
            return replace(base, verified_pending_extractions=(RuntimePendingExtraction(prepared, operation),))

        receipt = provider._memory_plane.read_verified_write_snapshot_linearized(read)
        if not isinstance(receipt, RuntimeIntakeReceipt) or provider._resolve_ingress(host_ingress) != current:
            raise ValueError("native source evidence changed before release")
        self._require_current_grant()
        return receipt

    def read_checkpoint(self, request: RuntimeCheckpointReadRequest) -> RuntimeCheckpointRead:
        self._require_current_grant()
        self._reference_time = request.reference_time
        query_invocation: ObservedQueryInvocation | None = None
        query_denied = False

        def authorize_belief() -> bool:
            nonlocal query_invocation, query_denied
            runtime = self._access.belief_query_runtime
            if runtime is None:
                return True
            if request.checkpoint_index in self._query_invocations:
                raise ValueError("a checkpoint already has an observed query invocation")
            authorize = self._access.authorize_query_egress
            accepted, query_invocation = runtime.confirm(request, authorize=authorize) if authorize is not None else (False, None)
            query_denied = not accepted
            if query_invocation is not None:
                self._query_invocations[query_invocation.checkpoint_index] = query_invocation
            return accepted

        ownership = self._read_ownership(request, authorize_belief=authorize_belief)
        structural = None if query_denied else self._read_structural(request, ownership)
        read = RuntimeCheckpointRead(
            retrieval_decision=structural.decision if structural is not None else None,
            ownership_evidence=ownership,
            structural_evidence=structural,
            provider_invocation_id=query_invocation.invocation_id if query_invocation is not None else None,
            provider_dispatches=query_invocation.attempts if query_invocation is not None else (),
            composition_failures=("governed_belief_query_unavailable",) if query_denied else (
                () if ownership is not None or structural is not None else ("governed_checkpoint_unavailable",)
            ),
        )
        self._require_current_grant()
        return read

    def _read_structural(
        self, request: RuntimeCheckpointReadRequest, ownership: GovernedOwnershipRead | None,
    ) -> NativeCheckpointSelection | None:
        provider = self._access.provider
        continuation_access = self._access.continuation_access(request)
        ranked = ownership.response if ownership is not None else None
        if ranked is None:
            subjects = {
                proof.subject.subject.binding_digest(): proof.subject.subject for proof, _ in self._ownership_sources.values()
                if isinstance(proof, DirectoryToolCompletionV1)
                and proof.subject.subject.task_id == request.task_id
                and proof.source_time <= request.reference_time
            }
            if len(subjects) == 1:
                subject = next(iter(subjects.values()))
                scoped = self._access.ownership_access(request, subject)
                if scoped is not None:
                    ranked = provider.retrieve_context(
                        RankedOwnershipEvidenceRequestV1(subject=subject, reference_time=request.reference_time),
                        opaque_host_ingress=scoped,
                    )
        if continuation_access is not None:
            task_scope = continuation_access.task_scope
            graph = self._capture_graph_authority()
            action_sources = tuple(
                source_id for source_id in self._graph_sources
                if self._action_scopes.get(source_id) == task_scope.task_id
            )
            if not action_sources or request.task_id not in (None, task_scope.task_id):
                return None
            continuation = provider.resolve_execution_continuation(
                host_ingress=continuation_access.ingress, task_scope=task_scope,
                cohort_selector=GraphObservationCohortSelector(
                    seed_source_ids=tuple(sorted(action_sources)), seed_operation_ids=(),
                    include_referenced_boundary_entities=True,
                ),
                expected_graph_revision=graph.graph.graph_revision,
                expected_observation_revision=graph.observation.head.observation_revision,
                reference_time=request.reference_time,
            )
            if not isinstance(continuation, ScopedExecutionContinuation):
                return None
            return select_native_execution_checkpoint(
                request, self.graph_snapshot(), continuation=continuation, ranked_project=ranked,
            )
        if ownership is not None and (
            ownership.request.purpose == "belief" or ownership.request.reference_time != request.reference_time
        ):
            return None
        selection = select_native_identity_checkpoint(request, self.graph_snapshot(), ranked_project=ranked)
        if selection is not None and ownership is not None and selection.operation == "answer":
            rejected = list(dict.fromkeys([
                *selection.decision.rejected_record_ids, *(candidate.claim_id for candidate in ownership.excluded),
            ]))
            return replace(selection, decision=selection.decision.model_copy(update={"rejected_record_ids": rejected}))
        return selection

    def _read_ownership(
        self, visible: RuntimeCheckpointReadRequest, *, authorize_belief: Callable[[], bool],
    ) -> GovernedOwnershipRead | None:
        from memorii.core.benchmark.directory_checkpoint import resolve_governed_ownership_query

        sources = {
            source_id: pair for source_id, pair in self._ownership_sources.items()
            if pair[0].subject.subject.task_id == visible.task_id
        }
        request = resolve_governed_ownership_query(
            visible.query_or_task, reference_time=visible.reference_time,
            language=visible.query_language, sources=sources.values(),
        )
        if request is None:
            return None
        access = self._access.ownership_access(visible, request.subject)
        if access is None:
            return None
        if request.purpose == "belief" and not authorize_belief():
            return None
        provider = self._access.provider
        response = provider.retrieve_context(request, opaque_host_ingress=access)
        selected = response.selected
        if selected is None or selected.source_id not in sources:
            return None
        selected_proof, selected_raw = sources[selected.source_id]
        if not _matches_ranked_source(selected.source_id, selected_proof, selected_raw, selected):
            return None
        excluded = []
        for source_id, (proof, raw) in sources.items():
            if (
                source_id == selected.source_id or proof.source_time > visible.reference_time
                or proof.subject.subject != request.subject
                or ownership_assertion_spans(VerifiedOwnershipSource(proof, raw.decode("utf-8"))) is None
            ):
                continue
            alternatives = provider.retrieve_context(
                RankedOwnershipEvidenceRequestV1(
                    subject=request.subject, reference_time=proof.source_time, purpose="belief",
                ),
                opaque_host_ingress=access,
            ).belief
            matches = [
                candidate for tier in alternatives.tiers for candidate in tier if candidate.source_id == source_id
            ] if alternatives is not None else []
            if len(matches) != 1 or not _matches_ranked_source(source_id, proof, raw, matches[0]):
                return None
            excluded.append(matches[0])
        authority = self._capture_graph_authority()
        claims = []
        for candidate in (selected, *excluded):
            reloads = self._read_intake_evidence(candidate.source_id).verified_extraction_terminals
            if len(reloads) != 1:
                return None
            reload = reloads[0]
            records = tuple(
                row.record for row in authority.semantic_state.materialized_records
                if isinstance(row.record, ClaimAssertion) and row.record.claim_assertion_id == candidate.claim_id
                and row.source_id == candidate.source_id
            )
            if len(records) != 1 or (identity := records[0].claim_identity) is None:
                return None
            source_identity = reload.final_write_identity
            outcome = reload.canonical_source_result.canonical_source_result
            segments = {
                member.reduction.native_compilation.operation_input.normalized_proposal.segment_id
                for group in authority.group_requests for member in group.ordered_operation_inputs
                if member.operation_id == records[0].operation_id
            }
            if len(segments) != 1:
                return None
            claims.append(ObservedOwnershipClaim(
                candidate.source_id, source_identity.source_digest, source_identity.preparation_fingerprint,
                next(iter(segments)), outcome.operation_fence_id, candidate.claim_id, request.subject.binding_digest(),
                identity.assertion_key_at_recording.slot.subject_logical_entity_id, outcome.record_digest,
            ))
        source_only = {key: item for key, item in self._retained_only.items() if key in sources}
        prefix = ObservedOwnershipPrefix(
            graph_revision=authority.graph.graph_revision,
            observation_revision=authority.observation.head.observation_revision,
            claims=tuple(claims), source_only_ids=tuple(sorted(source_only)),
            unverified_report_ids=tuple(sorted(key for key, item in source_only.items() if item.modality == "third_party_claim")),
            pasted_note_ids=tuple(sorted(key for key, item in source_only.items() if item.modality == "quoted_or_pasted")),
        )
        return GovernedOwnershipRead(request, response, selected_proof.subject, prefix, tuple(excluded))

    def _capture_graph_authority(self) -> DetachedSemanticObservationAuthority:
        provider = self._access.provider
        timed = provider._memory_plane.read_timed_write_snapshot(now=provider._now_provider)
        return provider._semantic_atomic_store.read_detached_observation_authority(
            write_revision=timed.write_revision, records=timed.records, snapshot_created_at=timed.created_at,
        )

    def graph_snapshot(self) -> MemoryGraphSnapshot:
        self._require_current_grant()
        if not self._graph_sources:
            return MemoryGraphSnapshot(snapshot_id=f"native-empty:{self._access.fixture.partition}")
        authority = self._capture_graph_authority()
        requests = self._access.graph_requests(tuple(self._graph_sources), authority)
        source_ids = [source_id for _, request in requests for source_id in request.cohort_selector.seed_source_ids]
        if len(set(source_ids)) != len(source_ids) or set(source_ids) != set(self._graph_sources):
            raise ValueError("native graph observation did not request the complete admitted source cohort")
        release = _ObservedGraph(authority, tuple(self._observe_graph(ingress, request) for ingress, request in requests))
        snapshot = self._project_graph(release)
        self._last_graph_release = release
        return snapshot

    def audit_graph_snapshot(self) -> MemoryGraphSnapshot:
        """Reproject evidence already observed after this scenario's latest admission."""
        self._require_current_grant()
        if self._last_graph_release is None:
            return self.graph_snapshot()
        return self._project_graph(self._last_graph_release)

    def _project_graph(self, release: _ObservedGraph) -> MemoryGraphSnapshot:
        nodes: dict[str, MemoryGraphNode] = {}
        edges: dict[str, MemoryGraphEdge] = {}
        for pages in release.pages_by_scope:
            snapshot = native_graph_snapshot(
                pages=pages, authority=release.authority, reference_time=self._reference_time or pages[0].system_as_of,
            )
            for node in snapshot.nodes:
                if nodes.setdefault(node.node_id, node) != node:
                    raise ValueError("native graph scopes disagree on the same node")
            for edge in snapshot.edges:
                if edges.setdefault(edge.edge_id, edge) != edge:
                    raise ValueError("native graph scopes disagree on the same relation")
        snapshot = MemoryGraphSnapshot(
            snapshot_id=release.authority.observation.head.observation_revision,
            nodes=sorted(nodes.values(), key=lambda item: item.node_id),
            edges=sorted(edges.values(), key=lambda item: item.edge_id),
        )
        self._require_current_grant()
        return snapshot

    def _observe_graph(
        self, ingress: AuthenticatedHostIngress, request: GraphObservationRequest,
    ) -> tuple[GraphObservationPage, ...]:
        if request.cursor is not None:
            raise ValueError("native graph observation requires the first page")
        provider = self._access.provider
        pages: list[GraphObservationPage] = []
        while True:
            self._require_current_grant()
            page = provider.observe_graph(host_ingress=ingress, request=request)
            self._require_current_grant()
            if not isinstance(page, GraphObservationPage):
                raise ValueError("native graph observation is unavailable")
            pages.append(page)
            if page.next_cursor is None:
                break
            if page.stream_end_position <= page.stream_start_position or page.next_cursor == request.cursor:
                raise ValueError("native graph observation cursor made no progress")
            request = request.model_copy(update={"cursor": page.next_cursor})
        return tuple(pages)

    def work_state(self) -> None:
        # The authorized checkpoint reader owns action selection.
        return None

    def extraction_runs(self) -> Sequence[RecordedExtractionRun]:
        # Native provider statistics come from the independent SDK inventory.
        return ()

    def provider_evidence(self) -> ObservedScenarioProviderEvidence:
        self._require_current_grant()
        receipts = [self._read_intake_evidence(source_id) for source_id in self._members]
        evidence = ObservedScenarioProviderEvidence(
            scenario_index=self._scenario_index, extraction_attempts=self._access.extraction_attempts(),
            terminals=tuple(terminal for receipt in receipts for terminal in receipt.verified_extraction_terminals),
            pending=tuple((item.prepared_source, item.operation) for receipt in receipts for item in receipt.verified_pending_extractions),
            queries=tuple(self._query_invocations[index] for index in sorted(self._query_invocations)),
        )
        self._require_current_grant()
        return evidence


def _matches_ranked_source(source_id: str, proof: OwnershipSourceProof, raw: bytes, evidence: OwnershipClaimEvidenceV1) -> bool:
    return (
        evidence.source_id == source_id and evidence.content_digest == proof.content_digest
        and evidence.observed_at == proof.source_time and evidence.quote.encode("utf-8") == raw
    )

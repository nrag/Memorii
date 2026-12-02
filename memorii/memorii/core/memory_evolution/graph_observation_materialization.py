"""Detached cohort materialization for the public graph-observation runtime.

The provider deliberately obtains all semantic authority from the exact record
tuple supplied by paging plus the detached observation authority that tuple
reconstructs.  It has no memory-plane read path of its own.  Ingestion
observation records and graph mutation records are materialized separately and
merged into one complete stream; a partial or duplicated cohort is denied.
Temporal and trust claim projections are exposed separately from their own
retained projection publications, selected by the requested view/time and
never derived from graph deltas.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal, TypeAlias, TypeVar

from memorii.core.memory_evolution.atomic_store import (
    DetachedSemanticObservationAuthority,
    PreplanningStoreError,
    SemanticIngestionAtomicStore,
    group_commit_seal_member_id,
    source_retention_seal_member_id,
)
from memorii.core.memory_evolution.graph_effect_contracts import (
    CanonicalIngestionObservationRecord,
    IngestionObservationDelta,
    SourceFinalizationObservationDelta,
)
from memorii.core.memory_evolution.graph_ingestion_time_contracts import (
    ProductionIngestionTimeAttestation,
    SourceRetentionTimeAttestation,
    TransactionGroupCommitTimeAttestation,
)
from memorii.core.memory_evolution.graph_observation_cohort import (
    ResolvedObservationMembership,
    resolve_observation_membership,
)
from memorii.core.memory_evolution.graph_observation_contracts import GraphObservationView
from memorii.core.memory_evolution.graph_observation_ingestion_projection import (
    materialize_ingestion_observation_stream,
)
from memorii.core.memory_evolution.graph_observation_native_projection import (
    NativeGraphObservationProjectionError,
    NativeGraphObservationStreamRecord,
    project_boundary_entity_revision,
    project_native_graph_observation_stream,
)
from memorii.core.memory_evolution.graph_observation_paging import (
    DetachedGraphObservationRecords,
    GraphObservationCohortInput,
    IngestionTimeObservationCohortInput,
    ObservationCohortUnavailableError,
    TaskExecutionObservationVisibility,
)
from memorii.core.memory_evolution.graph_observation_public_contracts import (
    AuthenticatedGraphObservationContext,
    GraphObservationAuthorizationDecision,
    GraphObservationRequestCoordinates,
    IngestionTimeAttestationRequestCoordinates,
    attestation_order_key,
)
from memorii.core.memory_evolution.graph_observation_records import (
    ObservedTemporalClaimProjection,
    ObservedTrustClaimProjection,
)
from memorii.core.memory_evolution.graph_observation_snapshot_contracts import (
    GraphObservationCohortPreimage,
    GraphObservationRecordKey,
)
from memorii.core.memory_evolution.graph_observation_streams import (
    ActionRevisionStreamRecord,
    CitationStreamRecord,
    GraphObservationStreamRecord,
    ProvenanceStreamRecord,
    TemporalClaimProjectionStreamRecord,
    TrustClaimProjectionStreamRecord,
)
from memorii.core.memory_evolution.graph_planning import (
    PlanningCommitValues,
    materialize_canonical_planning_payload,
)
from memorii.core.memory_evolution.graph_records import (
    CitationRecord,
    EntityRevision,
    ProvenanceRecord,
    TypeEvidence,
    graph_record_id,
)
from memorii.core.memory_evolution.models import MemoryScope
from memorii.core.memory_evolution.observation_activation_runtime import (
    ObservationActivationRuntimeError,
    derive_projection_observation_identity,
    emit_registered_observation_artifact,
    projection_observation_identity_root_selected,
    validate_registered_artifact,
)
from memorii.core.memory_evolution.observation_ledger_contracts import (
    ObservationGroupResultLocator,
    ObservationLedgerActivation,
    ObservationLedgerEntry,
)
from memorii.core.memory_evolution.projection_history import (
    ProjectionHistoryError,
    ProjectionHistoryRepository,
)
from memorii.core.memory_evolution.semantic_state import (
    ActiveTemporalProjectionPointer,
    ActiveTrustProjectionPointer,
    TemporalProjectionRecord,
    TemporalProjectionView,
    TrustProjectionRecord,
    TrustProjectionView,
)
from memorii.core.memory_evolution.time_contracts import TimeInterval
from memorii.core.memory_evolution.typed_value_artifact_reader import ProtectedTypedValueArtifactReaderLimits
from memorii.core.memory_evolution.typed_value_model_codec import TypedValueModelCodecCapacityError
from memorii.core.memory_evolution.typed_value_publication import VerifiedTypedValuePublication
from memorii.core.memory_evolution.typed_value_registry_history import ProtectedTypedValueRegistryHistory
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import record_digest as _memory_record_digest
from memorii.core.semantic_ingestion.contracts import (
    BootstrapGraphGroupCommitReloadV3,
    BootstrapNativeActionStateEffectV3,
    BootstrapNativeCorrectionEffectV3,
    BootstrapNativeEvidenceProjectionV3,
    BootstrapNativeFactEffectV3,
    BootstrapNativeIdentityEffectV3,
    BootstrapNativeRetractionEffectV3,
    decode_semantic_contract,
)
from memorii.core.storage_administration.revoked_identity_view import (
    RefreshingRevokedIdentityView,
    RevokedIdentityServingGate,
    RevokedIdentityView,
    identities_from_directive_records,
)
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

if TYPE_CHECKING:
    from memorii.core.memory_evolution.graph_effect_contracts import GraphRevisionDelta
    from memorii.core.memory_evolution.graph_observation_streams import (
        OperationIntroductionStreamRecord,
        OperationTerminalOutcomeStreamRecord,
        SourceIntroductionStreamRecord,
        SourceTerminalOutcomeStreamRecord,
    )
    from memorii.core.semantic_ingestion.contracts import (
        BootstrapGraphGroupCommitRequestV3,
        BootstrapGraphOperationStoreMaterializationInputV3,
        BootstrapNativeAcceptedOperationEffectV3,
        BootstrapNativeOperationCompilationV3,
    )
    from memorii.core.semantic_ingestion.event_replay import SemanticMemoryEvent

    IngestionObservationStreamRecord: TypeAlias = (
        SourceIntroductionStreamRecord
        | OperationIntroductionStreamRecord
        | OperationTerminalOutcomeStreamRecord
        | SourceTerminalOutcomeStreamRecord
    )


class AtomicStoreGraphObservationCohortProvider:
    """Build a cohort from one replay-verified detached atomic-store image.

    Ingestion observation records are emitted from the retained ledger
    mutations.  Every selected accepted graph mutation is additionally
    projected through the registered native projection owner using the
    retained group request, per-version commit-event-derived system intervals,
    and the verified graph mutation inventory.  Entity revisions referenced
    through a selected delta's reference edges but changed by no selected
    delta are emitted as boundary records from their own retained native
    authority.  Returning a subset is forbidden: the paging runtime turns this
    provider's typed failures into its non-disclosing denial response.
    """

    def __init__(
        self, *, atomic_store: SemanticIngestionAtomicStore,
        registry_history: ProtectedTypedValueRegistryHistory,
        registry_publication: VerifiedTypedValuePublication,
        limits: ProtectedTypedValueArtifactReaderLimits,
        revoked_view: RevokedIdentityServingGate | None = None,
    ) -> None:
        self._atomic_store = atomic_store
        self._history = registry_history
        self._publication = registry_publication
        self._limits = limits
        self._revoked_view = revoked_view

    def _revocation_keeps(
        self, records: tuple, *, view: RevokedIdentityServingGate | None = None,
    ) -> tuple:
        """Observation streams exclude revoked identities (design 6.2.1).

        The exclusion is a deterministic identity-set filter applied to
        every stream before the merge, so paging stays exact across
        cursors; retained bytes stay in the integrity projections and the
        owner forensic surface.
        """

        view = self._revoked_view if view is None else view
        if view is None:
            return records

        def walk(value: object) -> bool:
            if isinstance(value, str):
                return (
                    view.is_revoked_entity(value)
                    or view.is_revoked_claim(value)
                    or view.is_revoked_source(value)
                    or view.is_revoked_record(value)
                )
            if isinstance(value, dict):
                return any(walk(item) for item in value.values())
            if isinstance(value, (list, tuple)):
                return any(walk(item) for item in value)
            return False

        kept = []
        for record in records:
            dump = getattr(record, "model_dump", None)
            body = dump(mode="python") if callable(dump) else record
            if not walk(body):
                kept.append(record)
        return tuple(kept)

    def graph_observation_input(
        self, *, snapshot: DetachedGraphObservationRecords,
        context: AuthenticatedGraphObservationContext,
        decision: GraphObservationAuthorizationDecision, authorized_scope: MemoryScope,
        request: GraphObservationRequestCoordinates, maximum_stream_records: int,
        maximum_snapshot_bytes: int,
    ) -> GraphObservationCohortInput:
        authority, membership = self._membership(snapshot, context, authorized_scope, request)
        ingestion = materialize_ingestion_observation_stream(
            membership=membership,
            records=self._ingestion_records(membership), history=self._history,
            publication=self._publication, limits=self._limits,
        )
        native = self._native_projection_records(
            authority=authority, membership=membership,
        )
        retained_native = native
        boundary = self._boundary_stream_records(authority=authority, membership=membership)
        projections = project_observed_claim_projections(
            projection_history=authority.projection_history,
            view=request.view, valid_at=request.valid_at,
            system_as_of=request.system_as_of,
            graph_revision=authority.graph.graph_revision,
            history=self._history, publication=self._publication, limits=self._limits,
            authorize_records=lambda records: _authorized_projection_digests(
                records, authority=authority, membership=membership,
                tenant_partition_id=context.tenant_partition_id, authorized_scope=authorized_scope,
            ),
        )
        ingestion = self._revocation_keeps(ingestion)
        native = self._revocation_keeps(native)
        boundary = self._revocation_keeps(boundary)
        kept_projections = self._revocation_keeps(projections.records)
        stream = _merge_observation_streams(ingestion, (*native, *boundary, *kept_projections))
        if len(stream) > maximum_stream_records:
            raise ObservationCohortUnavailableError("observation stream record ceiling exceeded")
        import dataclasses

        if kept_projections == projections.records:
            kept_projection_view = projections
        else:
            kept_projection_view = dataclasses.replace(
                projections, records=kept_projections
            )
        preimage = self._preimage(
            authority, membership, decision, request, (*ingestion, *native),
            (*boundary, *kept_projections),
            kept_projection_view,
        )
        def resolve_task_execution_visibility() -> TaskExecutionObservationVisibility | None:
            return self._task_execution_visibility(
                authority=authority, membership=membership, native=retained_native,
                tenant_partition_id=context.tenant_partition_id, task_scope=request.scope_constraint,
            )

        return GraphObservationCohortInput(
            cohort_preimage=preimage, stream=stream, resolve_task_execution_visibility=resolve_task_execution_visibility,
        )

    def _task_execution_visibility(
        self, *, authority: DetachedSemanticObservationAuthority,
        membership: ResolvedObservationMembership, native: tuple[GraphObservationStreamRecord, ...],
        tenant_partition_id: str, task_scope: MemoryScope,
    ) -> TaskExecutionObservationVisibility | None:
        task_id, view = task_scope.task_id, self._revoked_view
        if not task_id or view is None:
            return None

        # A caller-chosen seed subset cannot omit a task's newer terminal state.
        task_coordinates = {
            (axis, value) for axis, value in enumerate(task_scope.identity) if value is not None
        }
        task_sources: set[str] = set()
        sources_with_terminal_groups: set[str] = set()
        for entry in authority.observation.entries:
            delta = entry.delta
            scopes = delta.governance_carrier_artifact.required_outcome_scopes
            if scopes.tenant_partition_id != tenant_partition_id:
                continue
            source_coordinates = {
                (axis, value) for scope in scopes.scopes
                for axis, value in enumerate(scope.identity) if value is not None
            }
            if source_coordinates != task_coordinates:
                continue
            if isinstance(delta, SourceFinalizationObservationDelta):
                task_sources.add(delta.source_id)
            else:
                sources_with_terminal_groups.add(delta.source_id)
        if not sources_with_terminal_groups.issubset(task_sources) or not task_sources.issubset(membership.source_ids):
            return None

        action_ids = {
            row.primary_key for row in native
            if isinstance(row, ActionRevisionStreamRecord) and task_sources.intersection(row.payload.source_ids)
        }
        action_rows = tuple(
            row for row in native
            if (isinstance(row, ActionRevisionStreamRecord) and row.primary_key in action_ids)
            or (isinstance(row, CitationStreamRecord) and row.payload.cited_record_id in action_ids)
            or (isinstance(row, ProvenanceStreamRecord) and row.payload.record_id in action_ids)
        )

        def current(records: tuple[CanonicalMemoryRecord, ...]) -> bool:
            try:
                if isinstance(view, RefreshingRevokedIdentityView):
                    views = (view.sample_snapshot(records),)
                else:
                    views = (
                        view, RevokedIdentityView(identities_from_directive_records(records, verify=True)),
                    )
                return all(
                    not current_view.is_revoked_task(task_id)
                    and not any(current_view.is_revoked_source(source_id) for source_id in task_sources)
                    and self._revocation_keeps(action_rows, view=current_view) == action_rows
                    for current_view in views
                )
            except (OSError, ValueError):
                return False

        # A revoked terminal revision must never make its predecessor the active branch again.
        if not current(authority.records):
            return None
        return TaskExecutionObservationVisibility(source_ids=frozenset(task_sources), is_current=current)

    def ingestion_time_input(
        self, *, snapshot: DetachedGraphObservationRecords,
        context: AuthenticatedGraphObservationContext,
        decision: GraphObservationAuthorizationDecision, authorized_scope: MemoryScope,
        request: IngestionTimeAttestationRequestCoordinates, maximum_stream_records: int,
        maximum_snapshot_bytes: int,
    ) -> IngestionTimeObservationCohortInput:
        """Resolve the cohort's sealed attestations through verified retained joins.

        Selection is only-from-bound-digests: a source seal is reached through
        the finalization outcome's schema-2 ``source_retention_attestation_digest``
        join, and a group seal through the retained schema-3 group core's
        ``transaction_group_commit_attestation_digest`` join.  Legacy or
        unsealed cohorts are typed denials, never empty pages and never
        synthesized attestations; a cohort with no ingestion results at all is
        a valid empty stream.  No timestamp is ever read as a time witness.
        """
        authority, membership = self._membership(snapshot, context, authorized_scope, request)
        attestations = _sealed_ingestion_time_attestations(
            atomic_store=self._atomic_store, reader_history=self._history,
            limits=self._limits, snapshot_records=snapshot.records,
            authority=authority, membership=membership,
        )
        if len(attestations) > maximum_stream_records:
            raise ObservationCohortUnavailableError("observation stream record ceiling exceeded")
        return IngestionTimeObservationCohortInput(
            cohort_preimage=_ingestion_time_cohort_preimage(
                authority, membership, decision,
                snapshot_records=snapshot.records, history=self._history, limits=self._limits,
            ),
            stream=attestations,
        )

    def _membership(
        self, snapshot: DetachedGraphObservationRecords,
        context: AuthenticatedGraphObservationContext, authorized_scope: MemoryScope,
        request: GraphObservationRequestCoordinates | IngestionTimeAttestationRequestCoordinates,
    ) -> tuple[DetachedSemanticObservationAuthority, ResolvedObservationMembership]:
        try:
            authority = self._atomic_store.read_detached_observation_authority(
                write_revision=snapshot.memory_plane_write_revision,
                records=snapshot.records,
                snapshot_created_at=snapshot.created_at,
            )
        except PreplanningStoreError as exc:
            raise ObservationCohortUnavailableError(
                "detached observation authority is unavailable"
            ) from exc
        if authority.graph.graph_revision != request.expected_graph_revision:
            raise ObservationCohortUnavailableError("graph revision differs from request")
        if authority.observation.head.observation_revision != request.expected_observation_revision:
            raise ObservationCohortUnavailableError("observation revision differs from request")
        return authority, resolve_observation_membership(
            authority, context, authorized_scope, request.cohort_selector,
        )

    def _native_projection_records(
        self, *, authority: DetachedSemanticObservationAuthority,
        membership: ResolvedObservationMembership,
    ) -> tuple[GraphObservationStreamRecord, ...]:
        """Project every selected accepted graph mutation exactly once."""
        if not membership.graph_deltas:
            return ()
        requests: dict[str, list[BootstrapGraphGroupCommitRequestV3]] = {}
        for group_request in authority.group_requests:
            requests.setdefault(group_request.transaction_group_id, []).append(group_request)
        emitted: list[GraphObservationStreamRecord] = []
        for delta in membership.graph_deltas:
            matches = requests.get(delta.transaction_group_id, ())
            if len(matches) != 1:
                raise ObservationCohortUnavailableError(
                    "retained group request for a selected graph mutation is not unique"
                )
            request = matches[0]
            if (request.operation_ids != delta.operation_ids
                    or not set(delta.operation_ids).issubset(membership.operation_ids)):
                raise ObservationCohortUnavailableError(
                    "retained group request does not close the selected graph mutation"
                )
            commit_values = _commit_values(authority=authority, delta=delta)
            system_intervals = _event_derived_system_intervals(
                authority=authority,
                versions=tuple(
                    (change.record_kind, change.record_id, change.after_digest)
                    for change in delta.record_changes
                ),
            )
            covered: set[tuple[str, str]] = set()
            for item in request.ordered_operation_inputs:
                if item.reduction.native_terminal.status != "accepted":
                    continue
                projected = self._project_operation(
                    item=item, request=request, delta=delta, authority=authority,
                    commit_values=commit_values, system_intervals=system_intervals,
                    covered=covered,
                )
                emitted.extend(projected)
            # Converse of the per-operation intent joins: the union of every
            # accepted operation's record intents must close the whole group's
            # committed record changes.  Non-accepted operations carry no
            # intents or effects (the effect-materialization contract denies
            # "nonaccepting native materialization has effects"), so a change
            # covered by no accepted intent is unobserved by anything and
            # denies instead of being silently dropped.
            uncovered = sorted(
                {(change.record_kind, change.record_id) for change in delta.record_changes}
                - covered
            )
            if uncovered:
                raise ObservationCohortUnavailableError(
                    "committed graph mutation is not closed by the accepted operations' "
                    "record intents: " + ", ".join(f"{kind} {record_id}" for kind, record_id in uncovered)
                )
        return tuple(emitted)

    def _boundary_stream_records(
        self, *, authority: DetachedSemanticObservationAuthority,
        membership: ResolvedObservationMembership,
    ) -> tuple[GraphObservationStreamRecord, ...]:
        """Emit every referenced-but-unchanged entity revision as a boundary record.

        A boundary entity is referenced through a selected delta's retained
        reference edges but is not itself changed by any selected delta.  Its
        observed payload derives only from the retained native record, its own
        retained type evidence, and its own retained commit events; a missing
        record, ambiguous authority, or unretained commit events deny instead
        of inventing a payload or a time.
        """
        referenced: set[str] = set()
        changed_entities: set[str] = set()
        for delta in membership.graph_deltas:
            for change in delta.record_changes:
                if change.record_kind == "entity_revision":
                    changed_entities.add(change.record_id)
                referenced.update(
                    edge.target.target_id
                    for edge in change.reference_edges_added
                    if edge.target.kind == "entity_revision"
                )
        boundary_ids = sorted(referenced - changed_entities)
        if not boundary_ids:
            return ()
        retained: dict[str, EntityRevision] = {}
        retained_type_evidence = tuple(
            record.payload for record in authority.graph.records
            if isinstance(record.payload, TypeEvidence)
        )
        for record in authority.graph.records:
            payload = record.payload
            if not isinstance(payload, EntityRevision):
                continue
            prior = retained.get(payload.entity_revision_id)
            if prior is not None and prior.logical_entity_id != payload.logical_entity_id:
                raise ObservationCohortUnavailableError("retained entity authority is ambiguous")
            retained[payload.entity_revision_id] = payload
        emitted: list[GraphObservationStreamRecord] = []
        for entity_revision_id in boundary_ids:
            payload = retained.get(entity_revision_id)
            if payload is None:
                raise ObservationCohortUnavailableError(
                    "referenced boundary entity revision is not retained by the detached authority"
                )
            owning = tuple(
                event for batch in authority.event_batches for event in batch.events
                if event.payload.record_kind == "entity_revision"
                and event.payload.record_id == entity_revision_id
                and event.payload.record_digest == payload.record_digest
            )
            if len(owning) != 1:
                raise ObservationCohortUnavailableError(
                    "boundary entity revision has no unique retained owning commit event"
                )
            interval = _event_derived_system_intervals(
                authority=authority,
                versions=((
                    "entity_revision", entity_revision_id, payload.record_digest,
                ),),
            )[("entity_revision", entity_revision_id)]
            emitted.append(project_boundary_entity_revision(
                payload,
                retained_type_evidence=retained_type_evidence,
                system_interval=interval,
                history=self._history, publication=self._publication, limits=self._limits,
            ))
        return tuple(emitted)

    def _project_operation(
        self, *, item: BootstrapGraphOperationStoreMaterializationInputV3,
        request: BootstrapGraphGroupCommitRequestV3, delta: GraphRevisionDelta,
        authority: DetachedSemanticObservationAuthority,
        commit_values: PlanningCommitValues,
        system_intervals: Mapping[tuple[str, str], TimeInterval],
        covered: set[tuple[str, str]],
    ) -> tuple[NativeGraphObservationStreamRecord, ...]:
        compilation: BootstrapNativeOperationCompilationV3 = (
            item.reduction.native_compilation
        )
        effect: BootstrapNativeAcceptedOperationEffectV3 | None = (
            item.reduction.effect_materialization.accepted_effect
        )
        intents = item.reduction.effect_materialization.record_intents
        if effect is None or not intents:
            raise ObservationCohortUnavailableError(
                "accepted graph mutation lacks its retained accepted effect or intents"
            )
        changes = {
            (change.record_kind, change.record_id): change
            for change in delta.record_changes
        }
        if len(changes) != len(delta.record_changes):
            raise ObservationCohortUnavailableError(
                "retained graph mutation has duplicate record identities"
            )
        materialized = []
        for intent in intents:
            record = materialize_canonical_planning_payload(
                intent.canonical_after_record, commit_values=commit_values,
                authorizing_transaction_group_id=request.transaction_group_id,
            )
            identity = (record.record_kind, graph_record_id(record))
            change = changes.get(identity)
            if ((intent.record_kind, intent.record_id) != identity
                    or change is None or change.after_digest != record.record_digest):
                raise ObservationCohortUnavailableError(
                    "accepted graph mutation is not the retained committed inventory"
                )
            materialized.append(record)
            covered.add(identity)
        evidence_pairs = []
        for projection in _accepted_evidence_projections(effect):
            citation = materialize_canonical_planning_payload(
                projection.citation_record.planning_payload, commit_values=commit_values,
                authorizing_transaction_group_id=request.transaction_group_id,
            )
            provenance = materialize_canonical_planning_payload(
                projection.provenance_record.planning_payload, commit_values=commit_values,
                authorizing_transaction_group_id=request.transaction_group_id,
            )
            if not isinstance(citation, CitationRecord) or not isinstance(provenance, ProvenanceRecord):
                raise ObservationCohortUnavailableError(
                    "retained evidence pair does not materialize to its canonical records"
                )
            # Converse closure: every accepted-effect evidence pair must itself
            # be retained as committed records of this selected delta; a pair
            # whose citation or provenance is outside the committed inventory
            # denies instead of observing uncommitted evidence.
            for record in (citation, provenance):
                change = changes.get((record.record_kind, graph_record_id(record)))
                if change is None or change.after_digest != record.record_digest:
                    raise ObservationCohortUnavailableError(
                        "accepted effect evidence pair is not part of the committed "
                        "record inventory"
                    )
            evidence_pairs.append((citation, provenance))
        lookup = _native_entity_lookup(
            operation_records=tuple(materialized), authority=authority,
        )
        # Every projected native record is a changed record of a selected delta
        # and carries boundary=False; referenced-but-unchanged entities are
        # emitted separately by _boundary_stream_records with boundary=True.
        try:
            return project_native_graph_observation_stream(
                compilation=compilation,
                accepted_effect=effect,
                retained_native_records=tuple(materialized),
                evidence_pairs=tuple(evidence_pairs),
                commit_values=commit_values,
                authorizing_transaction_group_id=request.transaction_group_id,
                native_entity_lookup=lookup,
                system_intervals=system_intervals,
                history=self._history,
                publication=self._publication,
                limits=self._limits,
            )
        except NativeGraphObservationProjectionError as exc:
            raise ObservationCohortUnavailableError(
                f"graph mutation projection is unavailable: {exc}"
            ) from exc

    @staticmethod
    def _ingestion_records(
        membership: ResolvedObservationMembership,
    ) -> tuple[CanonicalIngestionObservationRecord, ...]:
        records = [
            mutation.record
            for entry in membership.group_entries
            if isinstance(entry.delta, IngestionObservationDelta)
            for mutation in entry.delta.record_mutations
        ]
        records.extend(delta.source_outcome for delta in membership.source_finalizations)
        return tuple(records)

    @staticmethod
    def _preimage(
        authority: DetachedSemanticObservationAuthority,
        membership: ResolvedObservationMembership,
        decision: GraphObservationAuthorizationDecision,
        request: GraphObservationRequestCoordinates,
        changed_stream: tuple[GraphObservationStreamRecord, ...],
        boundary_stream: tuple[GraphObservationStreamRecord, ...],
        projections: ObservedProjectionPublicationSelection,
    ) -> GraphObservationCohortPreimage:
        reference = authority.references
        certificate = reference.audit_certificate
        if certificate is None:
            raise ObservationCohortUnavailableError("reference audit certificate is unavailable")
        changed_keys = {
            (item.record_kind, item.primary_key): GraphObservationRecordKey(
                record_kind=item.record_kind, primary_key=item.primary_key,
            )
            for item in changed_stream
        }
        keys = tuple(changed_keys[key] for key in sorted(changed_keys))
        boundary_keys_map = {
            (item.record_kind, item.primary_key): GraphObservationRecordKey(
                record_kind=item.record_kind, primary_key=item.primary_key,
            )
            for item in boundary_stream
        }
        boundary_keys = tuple(boundary_keys_map[key] for key in sorted(boundary_keys_map))
        return GraphObservationCohortPreimage(
            seed_source_ids=membership.seed_source_ids, seed_operation_ids=membership.seed_operation_ids,
            source_ids=membership.source_ids, operation_ids=membership.operation_ids,
            operation_fence_ids=membership.operation_fence_ids, include_referenced_boundary_entities=True,
            authorized_scope_identity=decision.authorized_scope_identity,
            authorization_policy_revision=decision.policy_revision,
            authorization_decision_digest=decision.decision_digest,
            graph_revision_delta_ids=tuple(delta.graph_revision_delta_id for delta in membership.graph_deltas),
            graph_revision_delta_digests=tuple(delta.delta_digest for delta in membership.graph_deltas),
            ingestion_observation_delta_ids=tuple(entry.delta.observation_delta_id for entry in membership.group_entries) + tuple(delta.observation_delta_id for delta in membership.source_finalizations),
            ingestion_observation_delta_digests=tuple(entry.delta.delta_digest for entry in membership.group_entries) + tuple(delta.delta_digest for delta in membership.source_finalizations),
            reference_schema_manifest_fingerprint=reference.manifest_fingerprint,
            reference_ledger_high_watermark=reference.high_watermark, reference_ledger_digest=reference.ledger_digest,
            reference_audit_certificate_digest=certificate.certificate_digest, complete=True,
            graph_revision=authority.graph.graph_revision, observation_revision=authority.observation.head.observation_revision,
            memory_plane_write_revision=authority.write_revision,
            temporal_projection_generation_digest=projections.temporal_generation_digest,
            temporal_projection_pointer_digest=projections.temporal_pointer_digest,
            trust_projection_generation_digest=projections.trust_generation_digest,
            trust_projection_pointer_digest=projections.trust_pointer_digest,
            observation_schema_fingerprint=_observation_schema_fingerprint(membership),
            changed_record_keys=keys, boundary_record_keys=boundary_keys,
        )


_SealAttestationT = TypeVar(
    "_SealAttestationT", SourceRetentionTimeAttestation, TransactionGroupCommitTimeAttestation,
)
_SEAL_MEMBER_CONTENT_KEYS = frozenset({"semantic_ingestion_kind", "artifact"})
_GROUP_PRIMARY_CONTENT_KEYS = frozenset({"semantic_ingestion_kind", "request_hex", "reload_hex"})


def _sealed_ingestion_time_attestations(
    *, atomic_store: SemanticIngestionAtomicStore,
    reader_history: ProtectedTypedValueRegistryHistory,
    limits: ProtectedTypedValueArtifactReaderLimits,
    snapshot_records: tuple[CanonicalMemoryRecord, ...],
    authority: DetachedSemanticObservationAuthority,
    membership: ResolvedObservationMembership,
) -> tuple[ProductionIngestionTimeAttestation, ...]:
    """Select and fully validate one cohort's sealed ingestion-time attestations.

    Every attestation is reached only through its result-bound digest join and
    validated against the exact retained record, terminal outcome, group core,
    and committed event batch of the same snapshot under the store's seal
    authority and composed clock identity.  Legacy or unsealed cohorts deny;
    any missing, duplicated, substituted, mixed-fence, invalid-order, or
    absent-digest anomaly denies the whole cohort.  A cohort with no ingestion
    results at all yields an empty stream.
    """
    seal_authority = atomic_store.ingestion_time_seal_reader_authority()
    if seal_authority is None:
        raise ObservationCohortUnavailableError(
            "ingestion-time seal publication is unavailable for this store"
        )
    seal_history, _seal_publication, clock_identity = seal_authority
    if seal_history is not reader_history:
        raise ObservationCohortUnavailableError(
            "ingestion-time seal authority differs from the reader's registry history"
        )
    records: dict[str, CanonicalMemoryRecord] = {}
    for record in snapshot_records:
        if record.memory_id in records:
            raise ObservationCohortUnavailableError(
                "detached snapshot retains a duplicated record identity"
            )
        records[record.memory_id] = record
    emitted: list[ProductionIngestionTimeAttestation] = [
        _source_retention_seal(
            final, records=records, seal_history=seal_history,
            clock_identity=clock_identity, limits=limits,
        )
        for final in membership.source_finalizations
    ]
    for entry in membership.group_entries:
        delta = entry.delta
        if not isinstance(delta, IngestionObservationDelta):
            raise ObservationCohortUnavailableError(
                "selected group entry does not name a terminal group"
            )
        seal = _group_commit_seal(
            entry, records=records, authority=authority,
            seal_history=seal_history, clock_identity=clock_identity, limits=limits,
        )
        if seal is not None:
            emitted.append(seal)
    ordered = tuple(sorted(emitted, key=attestation_order_key))
    order_keys = tuple(attestation_order_key(item) for item in ordered)
    if len(set(order_keys)) != len(order_keys):
        raise ObservationCohortUnavailableError(
            "cohort retains a duplicated ingestion-time attestation identity"
        )
    return ordered


def _decode_seal_member(
    member: CanonicalMemoryRecord,
    *,
    expected_type: type[_SealAttestationT], source_kind: str, ingestion_kind: str,
    schema_id: str, history: ProtectedTypedValueRegistryHistory,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> _SealAttestationT:
    """Decode one seal member's registered artifact after its exact record shape.

    The member must be the immutable committed internal-control execution
    record the minting CAS wrote, carrying exactly the registered artifact
    bytes.  The registered decode re-verifies artifact integrity and the typed
    contract's own time-order rules; any failure is a substituted member.
    """
    if (
        member.source_kind != source_kind
        or member.domain is not MemoryDomain.EXECUTION
        or member.status is not CommitStatus.COMMITTED
        or member.visibility is not MemoryRecordVisibility.INTERNAL_CONTROL
        or set(member.content) != _SEAL_MEMBER_CONTENT_KEYS
        or member.content.get("semantic_ingestion_kind") != ingestion_kind
        or not isinstance(member.content.get("artifact"), str)
    ):
        raise ObservationCohortUnavailableError(
            "ingestion-time seal member is substituted"
        )
    try:
        value = validate_registered_artifact(
            member.content["artifact"].encode("utf-8"),
            schema_id=schema_id, history=history, limits=limits,
        )
    except ValueError as exc:
        raise ObservationCohortUnavailableError(
            "ingestion-time seal member is substituted"
        ) from exc
    if type(value) is not expected_type or value.attestation_id != member.memory_id:
        raise ObservationCohortUnavailableError(
            "ingestion-time seal member is substituted"
        )
    return value


def _source_retention_seal(
    final: SourceFinalizationObservationDelta,
    *, records: Mapping[str, CanonicalMemoryRecord],
    seal_history: ProtectedTypedValueRegistryHistory, clock_identity: str,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> SourceRetentionTimeAttestation:
    """Resolve one finalization's admission seal through its schema-2 binding.

    The chain is finalization delta -> schema-2 outcome ->
    ``source_retention_attestation_digest`` -> admission member memory id ->
    registered artifact, validated against the retained source record of the
    same snapshot (retention instant and complete record digest), the cohort's
    fence identity, and the store's composed clock.  An outcome whose writes
    predate seals (schema 1) denies the cohort; nothing is ever synthesized.
    """
    outcome = final.source_outcome
    if outcome.source_result_schema_version != 2:
        raise ObservationCohortUnavailableError(
            "legacy source finalization predates ingestion-time seals"
        )
    bound_digest = outcome.source_retention_attestation_digest
    if bound_digest is None:
        raise ObservationCohortUnavailableError(
            "schema-2 source outcome lacks its retention attestation digest"
        )
    member = records.get(source_retention_seal_member_id(final.delivery_key_digest))
    if member is None:
        raise ObservationCohortUnavailableError(
            "source retention seal member is absent"
        )
    attestation = _decode_seal_member(
        member, expected_type=SourceRetentionTimeAttestation,
        source_kind="semantic_ingestion_source_retention_attestation",
        ingestion_kind="source_retention_attestation",
        schema_id="SourceRetentionTimeAttestation",
        history=seal_history, limits=limits,
    )
    retained = records.get(final.source_id)
    if retained is None:
        raise ObservationCohortUnavailableError(
            "retained source record is absent from the sealed snapshot"
        )
    if (
        attestation.attestation_digest != bound_digest
        or attestation.source_id != final.source_id
        or attestation.operation_fence_id != final.operation_fence_id
        or attestation.retained_at != retained.timestamp
        or attestation.source_record_digest != _memory_record_digest(retained)
        or attestation.clock_identity != clock_identity
    ):
        raise ObservationCohortUnavailableError(
            "source retention seal does not bind its retained admission anchor"
        )
    return attestation


def _group_commit_seal(
    entry: ObservationLedgerEntry,
    *, records: Mapping[str, CanonicalMemoryRecord],
    authority: DetachedSemanticObservationAuthority,
    seal_history: ProtectedTypedValueRegistryHistory, clock_identity: str,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> TransactionGroupCommitTimeAttestation | None:
    """Resolve one group entry's seal through its schema-3 core binding.

    The chain is group entry -> retained primary record -> reload ->
    persisted result -> schema-3 core ``transaction_group_commit_attestation_digest``
    -> group member memory id -> registered artifact, validated against the
    entry's locator coordinates, the core's operation and revision fields, the
    committed delta digest, and the persisted batch digest of the unique
    retained event batch.  A group core at schema 1 or 2 denies the cohort.
    A valid noncommitting group returns ``None`` (no seal exists to emit); one
    that carries a seal anyway denies as a substituted publication.
    """
    delta = entry.delta
    if not isinstance(delta, IngestionObservationDelta):
        raise ObservationCohortUnavailableError(
            "selected group entry does not name a terminal group"
        )
    locator = entry.result_locator
    if not isinstance(locator, ObservationGroupResultLocator):
        raise ObservationCohortUnavailableError(
            "group entry result locator is substituted"
        )
    primary = records.get(locator.immutable_record_id)
    if (
        primary is None
        or primary.source_kind != "semantic_ingestion_bootstrap_graph_v3_group_commit_primary"
        or set(primary.content) != _GROUP_PRIMARY_CONTENT_KEYS
        or primary.content.get("semantic_ingestion_kind")
        != "bootstrap_graph_v3_group_commit_primary"
    ):
        raise ObservationCohortUnavailableError(
            "group result primary record is absent or substituted"
        )
    try:
        reload_contract = decode_semantic_contract(
            bytes.fromhex(primary.content["reload_hex"]),
            BootstrapGraphGroupCommitReloadV3,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ObservationCohortUnavailableError(
            "group result primary record is absent or substituted"
        ) from exc
    if reload_contract.group_result_schema_version != 3:
        raise ObservationCohortUnavailableError(
            "legacy group result predates ingestion-time seals"
        )
    core = reload_contract.persisted_result.core
    if (
        reload_contract.persisted_result.result_digest != entry.result_digest
        or core.group_result_schema_version != 3
        or reload_contract.source_operation_id != locator.source_operation_id
        or reload_contract.transaction_group_id != locator.transaction_group_id
        or reload_contract.operation_ids != locator.operation_ids
        or reload_contract.request_ctv_digest != locator.request_ctv_digest
    ):
        raise ObservationCohortUnavailableError(
            "group result digest join is substituted"
        )
    member = records.get(group_commit_seal_member_id(locator.immutable_record_id))
    if core.disposition != "committed":
        if core.transaction_group_commit_attestation_digest is not None or member is not None:
            raise ObservationCohortUnavailableError(
                "noncommitting group result carries a group commit seal"
            )
        return None
    if member is None:
        raise ObservationCohortUnavailableError("group commit seal member is absent")
    attestation = _decode_seal_member(
        member, expected_type=TransactionGroupCommitTimeAttestation,
        source_kind="semantic_ingestion_transaction_group_commit_attestation",
        ingestion_kind="transaction_group_commit_attestation",
        schema_id="TransactionGroupCommitTimeAttestation",
        history=seal_history, limits=limits,
    )
    batches = tuple(
        batch for batch in authority.event_batches
        if batch.transaction_group_id == delta.transaction_group_id
    )
    if len(batches) != 1:
        raise ObservationCohortUnavailableError(
            "committed group lacks its unique retained event batch"
        )
    batch = batches[0]
    if (
        attestation.attestation_digest != core.transaction_group_commit_attestation_digest
        or attestation.source_id != delta.source_id
        or attestation.operation_fence_id != delta.operation_fence_id
        or attestation.transaction_group_id != delta.transaction_group_id
        or attestation.operation_ids != delta.operation_ids
        or attestation.graph_revision_before != core.graph_revision_before
        or attestation.graph_revision_after != core.graph_revision_after
        # The seal binds the applied SemanticGraphDelta digest, which the
        # persisted batch carries as its own graph_delta_digest (the same join
        # the store's reload validation makes); it is not the GraphRevisionDelta
        # digest the observation ledger names.
        or attestation.applied_graph_delta_digest != batch.graph_delta_digest
        or attestation.committed_batch_digest != batch.source_event_batch_digest
        or attestation.clock_identity != clock_identity
    ):
        raise ObservationCohortUnavailableError(
            "group commit seal does not bind its retained committed group"
        )
    return attestation


def _ingestion_time_cohort_preimage(
    authority: DetachedSemanticObservationAuthority,
    membership: ResolvedObservationMembership,
    decision: GraphObservationAuthorizationDecision,
    *, snapshot_records: tuple[CanonicalMemoryRecord, ...],
    history: ProtectedTypedValueRegistryHistory,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> GraphObservationCohortPreimage:
    """Build the ingestion-time cohort preimage from the same verified closure.

    The preimage names the resolved membership, its selected delta identities,
    and the reference certificate exactly like the graph-observation preimage.
    The endpoint selects no projection publications (null pairs) and its stream
    carries attestations rather than graph records (empty record-key tuples).
    """
    reference = authority.references
    certificate = reference.audit_certificate
    if certificate is None:
        raise ObservationCohortUnavailableError("reference audit certificate is unavailable")
    return GraphObservationCohortPreimage(
        seed_source_ids=membership.seed_source_ids, seed_operation_ids=membership.seed_operation_ids,
        source_ids=membership.source_ids, operation_ids=membership.operation_ids,
        operation_fence_ids=membership.operation_fence_ids, include_referenced_boundary_entities=True,
        authorized_scope_identity=decision.authorized_scope_identity,
        authorization_policy_revision=decision.policy_revision,
        authorization_decision_digest=decision.decision_digest,
        graph_revision_delta_ids=tuple(delta.graph_revision_delta_id for delta in membership.graph_deltas),
        graph_revision_delta_digests=tuple(delta.delta_digest for delta in membership.graph_deltas),
        ingestion_observation_delta_ids=tuple(entry.delta.observation_delta_id for entry in membership.group_entries) + tuple(delta.observation_delta_id for delta in membership.source_finalizations),
        ingestion_observation_delta_digests=tuple(entry.delta.delta_digest for entry in membership.group_entries) + tuple(delta.delta_digest for delta in membership.source_finalizations),
        reference_schema_manifest_fingerprint=reference.manifest_fingerprint,
        reference_ledger_high_watermark=reference.high_watermark, reference_ledger_digest=reference.ledger_digest,
        reference_audit_certificate_digest=certificate.certificate_digest, complete=True,
        graph_revision=authority.graph.graph_revision, observation_revision=authority.observation.head.observation_revision,
        memory_plane_write_revision=authority.write_revision,
        temporal_projection_generation_digest=None,
        temporal_projection_pointer_digest=None,
        trust_projection_generation_digest=None,
        trust_projection_pointer_digest=None,
        observation_schema_fingerprint=_ingestion_time_schema_fingerprint(
            membership, snapshot_records=snapshot_records, history=history, limits=limits,
        ),
        changed_record_keys=(), boundary_record_keys=(),
    )


def _ingestion_time_schema_fingerprint(
    membership: ResolvedObservationMembership,
    *, snapshot_records: tuple[CanonicalMemoryRecord, ...],
    history: ProtectedTypedValueRegistryHistory,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> str:
    """One exact observation schema fingerprint, even for an empty cohort.

    A nonempty cohort carries the one fingerprint of its selected deltas.  A
    cohort with no ingestion results at all still pages empty and carries the
    retained ledger activation's own fingerprint; an absent, duplicated, or
    unreadable activation denies instead of guessing one.
    """
    if membership.group_entries or membership.source_finalizations:
        return _observation_schema_fingerprint(membership)
    activations = tuple(
        record for record in snapshot_records
        if record.source_kind == "semantic_ingestion_observation_ledger_activation"
    )
    if len(activations) != 1 or not isinstance(activations[0].content.get("artifact"), str):
        raise ObservationCohortUnavailableError(
            "observation ledger activation is not uniquely retained"
        )
    try:
        value = validate_registered_artifact(
            activations[0].content["artifact"].encode("utf-8"),
            schema_id="ObservationLedgerActivation", history=history, limits=limits,
        )
    except ValueError as exc:
        raise ObservationCohortUnavailableError(
            "observation ledger activation is not uniquely retained"
        ) from exc
    if not isinstance(value, ObservationLedgerActivation):
        raise ObservationCohortUnavailableError(
            "observation ledger activation is not uniquely retained"
        )
    return value.observation_schema_fingerprint


@dataclass(frozen=True)
class ObservedProjectionPublicationSelection:
    """The separately selected projection publications of one observation.

    Each generation/pointer pair is either both present or both null.  A null
    selection means the detached image retains no verified projection history
    before the first publication of either kind; it cannot stand in for an
    unread, invalid, or unavailable history at a requested historical
    coordinate, which denies instead.
    """

    temporal_generation_digest: str | None
    temporal_pointer_digest: str | None
    trust_generation_digest: str | None
    trust_pointer_digest: str | None
    records: tuple[GraphObservationStreamRecord, ...]


def _authorized_projection_digests(
    projections: tuple[TemporalProjectionRecord | TrustProjectionRecord, ...],
    *,
    authority: DetachedSemanticObservationAuthority,
    membership: ResolvedObservationMembership,
    tenant_partition_id: str,
    authorized_scope: MemoryScope,
) -> frozenset[str]:
    """Authorize related native projections as whole versions, including boundary evidence."""
    changes = {(change.record_kind, change.record_id) for delta in membership.graph_deltas for change in delta.record_changes}
    selected_claims = {record_id for kind, record_id in changes if kind == "claim_assertion"}
    related_slots = {
        slot.model_dump_json() for row in projections if (slot := row.claim_slot_key) is not None
        and any(evidence.candidate_id in selected_claims for evidence in row.evidence)
    }
    relevant = [
        row for row in projections
        if (row.claim_slot_key is not None and row.claim_slot_key.model_dump_json() in related_slots)
        or (row.claim_slot_key is None and (row.source_record_kind, row.source_record_id) in changes)
    ]
    if not relevant:
        return frozenset()

    events: dict[tuple[str, str, str], list[SemanticMemoryEvent]] = {}
    for batch in authority.event_batches:
        for event in batch.events:
            payload = event.payload
            events.setdefault((payload.record_kind, payload.record_id, payload.record_digest), []).append(event)

    finals: dict[str, list[SourceFinalizationObservationDelta]] = {}
    for entry in authority.observation.entries:
        if isinstance(entry.delta, SourceFinalizationObservationDelta):
            finals.setdefault(entry.delta.source_id, []).append(entry.delta)
    retained = {
        record.memory_id for record in authority.records if record.source_kind == "semantic_ingestion_source"
        and record.domain == MemoryDomain.TRANSCRIPT and record.status == CommitStatus.COMMITTED
    }

    def exact_source(key: tuple[str, str, str]) -> SemanticMemoryEvent:
        matches = events.get(key, ())
        if len(matches) != 1:
            raise ObservationCohortUnavailableError("projection evidence has no exact retained event")
        event = matches[0]
        origins = finals.get(event.provenance.source_id, ())
        if len(origins) != 1 or event.provenance.source_id not in retained:
            raise ObservationCohortUnavailableError("projection evidence has no retained terminal source")
        scopes = origins[0].required_outcome_scopes
        if scopes.tenant_partition_id != tenant_partition_id or any(not authorized_scope.can_read(scope) for scope in scopes.scopes):
            raise ObservationCohortUnavailableError("projection boundary scope is unavailable")
        return event

    for row in relevant:
        if row.claim_slot_key is None:
            exact_source((row.source_record_kind, row.source_record_id, row.source_record_digest))
            continue
        for item in row.evidence:
            event = exact_source(("claim_assertion", item.candidate_id, item.candidate_digest))
            if (
                item.source_id != event.provenance.source_id or item.source_event_id != event.source_event_id
                or item.source_event_digest != event.source_event_digest or item.transaction_group_id != event.transaction_group_id
            ):
                raise ObservationCohortUnavailableError("projection evidence differs from its retained event")
    return frozenset(row.projection_digest for row in relevant)


def project_observed_claim_projections(
    *,
    projection_history: ProjectionHistoryRepository,
    view: GraphObservationView,
    valid_at: datetime | None,
    system_as_of: datetime,
    graph_revision: str,
    history: ProtectedTypedValueRegistryHistory,
    publication: VerifiedTypedValuePublication,
    limits: ProtectedTypedValueArtifactReaderLimits,
    authorize_records: Callable[[tuple[TemporalProjectionRecord | TrustProjectionRecord, ...]], frozenset[str]] | None = None,
) -> ObservedProjectionPublicationSelection:
    """Emit the observed temporal/trust claim projections of one cohort.

    The publications come from the projection history retained in the same
    detached memory-plane image, never from graph deltas or a live read.  A
    current view selects each kind through its active pointer and requires the
    active generation to bind the requested graph revision; a historical view
    requires a valid time and selects each kind through its pointer at the
    requested system time.  Each observed record copies its complete native
    projection payload, generation digest, publication pointer, and same-kind
    successor pointer, carries the cohort-derived boundary flag, and takes its
    ``observation_id`` from the registered identity root of the selected
    publication.  Every ambiguous, absent, or substituted value denies.
    """

    temporal, trust = _select_projection_publications(
        projection_history, view=view, valid_at=valid_at, system_as_of=system_as_of,
        graph_revision=graph_revision,
    )
    if temporal is None or trust is None:
        return ObservedProjectionPublicationSelection(None, None, None, None, ())
    if not projection_observation_identity_root_selected(history, publication):
        raise ObservationCohortUnavailableError(
            "projection observation identity root is not selected"
        )
    allowed = authorize_records((*temporal.projections, *trust.projections)) if authorize_records is not None else None
    records = (
        *_temporal_projection_records(
            temporal, projection_history=projection_history, history=history,
            publication=publication, limits=limits, authorized_digests=allowed,
        ),
        *_trust_projection_records(
            trust, projection_history=projection_history, history=history,
            publication=publication, limits=limits, authorized_digests=allowed,
        ),
    )
    return ObservedProjectionPublicationSelection(
        temporal_generation_digest=temporal.pointer.generation_digest,
        temporal_pointer_digest=temporal.pointer.pointer_digest,
        trust_generation_digest=trust.pointer.generation_digest,
        trust_pointer_digest=trust.pointer.pointer_digest,
        records=tuple(sorted(
            records, key=lambda item: (item.record_kind, item.primary_key)
        )),
    )


def _select_projection_publications(
    projection_history: ProjectionHistoryRepository,
    *,
    view: GraphObservationView,
    valid_at: datetime | None,
    system_as_of: datetime,
    graph_revision: str,
) -> tuple[TemporalProjectionView | None, TrustProjectionView | None]:
    """Apply the requested view/time to each kind's retained publication chain.

    A current view must not select a valid time; a historical view requires
    one, while the publication itself is selected at the requested system
    time.  The two kinds select independently through their own canonical
    rules; one kind's advance never substitutes or rewrites the other's
    coordinate.  A repository that retains no projection history at all is
    observable with null pairs before its first publication; anything absent
    or unreadable at a requested historical coordinate denies.
    """

    if view == "current" and valid_at is not None:
        raise ObservationCohortUnavailableError(
            "current projection view cannot select a valid time"
        )
    if view == "historical" and valid_at is None:
        raise ObservationCohortUnavailableError(
            "historical projection view requires a valid time"
        )
    try:
        bindings = projection_history.replay_bindings()
        if view == "current":
            if not bindings:
                return None, None
            temporal = projection_history.active_temporal_authority()
            trust = projection_history.active_trust_authority()
        elif view == "historical":
            if not bindings:
                raise ObservationCohortUnavailableError(
                    "selected projection publication is not retained in the detached image"
                )
            temporal = projection_history.historical_temporal(system_as_of=system_as_of)
            trust = projection_history.historical_trust(system_as_of=system_as_of)
        else:
            raise ObservationCohortUnavailableError(
                "requested projection view has no exact publication selection recipe"
            )
    except ProjectionHistoryError as exc:
        raise ObservationCohortUnavailableError(
            "selected projection publication is not retained in the detached image"
        ) from exc
    if view == "current":
        for kind, selected in (("temporal", temporal), ("trust", trust)):
            if selected.generation.base_graph_revision != graph_revision:
                raise ObservationCohortUnavailableError(
                    f"active {kind} projection generation does not bind the "
                    "requested graph revision"
                )
    return temporal, trust


def _temporal_projection_records(
    selected: TemporalProjectionView,
    *,
    projection_history: ProjectionHistoryRepository,
    history: ProtectedTypedValueRegistryHistory,
    publication: VerifiedTypedValuePublication,
    limits: ProtectedTypedValueArtifactReaderLimits,
    authorized_digests: frozenset[str] | None,
) -> tuple[GraphObservationStreamRecord, ...]:
    """Emit one observed temporal record per native projection of a publication."""
    successor = projection_history.publication_successor(
        "temporal", selected.pointer.pointer_digest
    )
    if not (successor is None or isinstance(successor, ActiveTemporalProjectionPointer)):
        raise ObservationCohortUnavailableError(
            "temporal projection successor pointer is substituted"
        )
    emitted: list[GraphObservationStreamRecord] = []
    for projection in selected.projections:
        if authorized_digests is not None and projection.projection_digest not in authorized_digests:
            continue
        payload = _emit_observed_projection(
            ObservedTemporalClaimProjection(
                observation_id=_derived_projection_identity(
                    "temporal", projection, selected.pointer,
                    history=history, publication=publication, limits=limits,
                ),
                projection=projection,
                generation_digest=selected.pointer.generation_digest,
                publication_pointer=selected.pointer,
                successor_publication_pointer=successor, boundary=True,
                record_digest="0" * 64,
            ),
            history=history, publication=publication, limits=limits,
        )
        emitted.append(TemporalClaimProjectionStreamRecord(
            record_kind="temporal_claim_projection", primary_key=payload.observation_id,
            record_digest=payload.record_digest, payload=payload,
        ))
    return tuple(emitted)


def _trust_projection_records(
    selected: TrustProjectionView,
    *,
    projection_history: ProjectionHistoryRepository,
    history: ProtectedTypedValueRegistryHistory,
    publication: VerifiedTypedValuePublication,
    limits: ProtectedTypedValueArtifactReaderLimits,
    authorized_digests: frozenset[str] | None,
) -> tuple[GraphObservationStreamRecord, ...]:
    """Emit one observed trust record per native projection of a publication."""
    successor = projection_history.publication_successor(
        "trust", selected.pointer.pointer_digest
    )
    if not (successor is None or isinstance(successor, ActiveTrustProjectionPointer)):
        raise ObservationCohortUnavailableError(
            "trust projection successor pointer is substituted"
        )
    emitted: list[GraphObservationStreamRecord] = []
    for projection in selected.projections:
        if authorized_digests is not None and projection.projection_digest not in authorized_digests:
            continue
        payload = _emit_observed_projection(
            ObservedTrustClaimProjection(
                observation_id=_derived_projection_identity(
                    "trust", projection, selected.pointer,
                    history=history, publication=publication, limits=limits,
                ),
                projection=projection,
                generation_digest=selected.pointer.generation_digest,
                publication_pointer=selected.pointer,
                successor_publication_pointer=successor, boundary=True,
                record_digest="0" * 64,
            ),
            history=history, publication=publication, limits=limits,
        )
        emitted.append(TrustClaimProjectionStreamRecord(
            record_kind="trust_claim_projection", primary_key=payload.observation_id,
            record_digest=payload.record_digest, payload=payload,
        ))
    return tuple(emitted)


def _derived_projection_identity(
    kind: Literal["temporal", "trust"],
    projection: TemporalProjectionRecord | TrustProjectionRecord,
    pointer: ActiveTemporalProjectionPointer | ActiveTrustProjectionPointer,
    *,
    history: ProtectedTypedValueRegistryHistory,
    publication: VerifiedTypedValuePublication,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> str:
    """Derive one projection's registered outward identity, or deny."""
    try:
        return derive_projection_observation_identity(
            kind, projection.repository_id, pointer.generation_digest,
            projection.projection_digest, history=history, publication=publication,
            limits=limits,
        )
    except (ObservationActivationRuntimeError, TypedValueModelCodecCapacityError) as exc:
        raise ObservationCohortUnavailableError(
            f"observed {kind} projection identity cannot be derived"
        ) from exc


_ObservedProjectionT = TypeVar(
    "_ObservedProjectionT", ObservedTemporalClaimProjection, ObservedTrustClaimProjection,
)


def _emit_observed_projection(
    payload: _ObservedProjectionT,
    *,
    history: ProtectedTypedValueRegistryHistory,
    publication: VerifiedTypedValuePublication,
    limits: ProtectedTypedValueArtifactReaderLimits,
) -> _ObservedProjectionT:
    """Emit one observed projection payload through the registered path.

    The registered emission supplies the real record digest and re-derives the
    identity; a record that is not identical to its own emission denies.
    """

    try:
        emitted = emit_registered_observation_artifact(
            payload, schema_id=type(payload).__name__, history=history,
            publication=publication, limits=limits,
        ).value
    except (ObservationActivationRuntimeError, TypedValueModelCodecCapacityError) as exc:
        raise ObservationCohortUnavailableError(
            "observed projection record cannot be emitted"
        ) from exc
    if type(emitted) is not type(payload) or emitted != payload.model_copy(
        update={"record_digest": emitted.record_digest}
    ):
        raise ObservationCohortUnavailableError(
            "observed projection record is substituted"
        )
    return emitted


def _accepted_evidence_projections(
    effect: BootstrapNativeAcceptedOperationEffectV3,
) -> tuple[BootstrapNativeEvidenceProjectionV3, ...]:
    """Select the exact retained evidence projections of each accepted arm.

    The correction arm retains its evidence projections on the replacement
    fact effect; every other accepted arm retains them directly.  This mirrors
    the projection owner's own arm dispatch without inventing a new selection.
    """
    if isinstance(effect, BootstrapNativeFactEffectV3):
        return effect.evidence_projections
    if isinstance(effect, BootstrapNativeCorrectionEffectV3):
        return effect.replacement_effect.evidence_projections
    if isinstance(
        effect,
        (BootstrapNativeRetractionEffectV3, BootstrapNativeActionStateEffectV3, BootstrapNativeIdentityEffectV3),
    ):
        return effect.evidence_projections
    raise ObservationCohortUnavailableError(
        "accepted operation arm has no exact observed projection recipe"
    )


def _commit_values(
    *, authority: DetachedSemanticObservationAuthority, delta: GraphRevisionDelta,
) -> PlanningCommitValues:
    """Bind the exact retained commit-event time of one graph mutation.

    The committed event batch is joined by its verified transaction group and
    must exactly close the delta's committed record inventory; its first event
    timestamp is the writer's committed coordinate.  No clock is sampled and no
    timestamp is guessed.
    """
    batches = tuple(
        batch for batch in authority.event_batches
        if batch.transaction_group_id == delta.transaction_group_id
    )
    if len(batches) != 1 or not batches[0].events:
        raise ObservationCohortUnavailableError(
            "committed graph mutation lacks its unique retained event batch"
        )
    events = {
        (event.payload.record_kind, event.payload.record_id): event.payload
        for event in batches[0].events
    }
    changes = {
        (change.record_kind, change.record_id): change
        for change in delta.record_changes
    }
    if (len(events) != len(batches[0].events)
            or len(changes) != len(delta.record_changes)
            or set(events) != set(changes)
            or any(
                change.after_digest != events[key].entity.record.record_digest
                for key, change in changes.items()
            )):
        raise ObservationCohortUnavailableError(
            "committed graph mutation differs from its retained event batch"
        )
    return PlanningCommitValues(
        transaction_group_id=delta.transaction_group_id,
        graph_revision_before=delta.graph_revision_before,
        graph_revision_after=delta.graph_revision_after,
        committed_at=batches[0].events[0].timestamp,
    )


def _event_derived_system_intervals(
    *, authority: DetachedSemanticObservationAuthority,
    versions: tuple[tuple[str, str, str], ...],
) -> dict[tuple[str, str], TimeInterval]:
    """Derive one commit-event-owned system interval per exact record version.

    The owning event is the retained event whose payload carries this exact
    record identity and digest.  The interval end is the successor event that
    advances this version, when one exists and is strictly later; a same-time
    successor keeps exact lineage with an unbounded end instead of inventing a
    positive interval.  Ambiguous ownership, ambiguous succession, or a
    successor that is not ordered after its owner denies.  No snapshot or
    request time is ever stamped on a record version.
    """
    intervals: dict[tuple[str, str], TimeInterval] = {}
    for record_kind, record_id, record_digest in versions:
        key = (record_kind, record_id)
        if key in intervals:
            continue
        owning: list[SemanticMemoryEvent] = []
        successors: list[SemanticMemoryEvent] = []
        for batch in authority.event_batches:
            for event in batch.events:
                payload = event.payload
                if payload.record_kind != record_kind or payload.record_id != record_id:
                    continue
                if payload.record_digest == record_digest:
                    owning.append(event)
                elif payload.prior_record_digest == record_digest:
                    successors.append(event)
        if len(owning) != 1:
            raise ObservationCohortUnavailableError(
                "record version has no unique owning commit event"
            )
        owner = owning[0]
        end: datetime | None = None
        if successors:
            if len(successors) > 1:
                raise ObservationCohortUnavailableError(
                    "record version has ambiguous successor commit events"
                )
            successor = successors[0]
            if successor.timestamp > owner.timestamp:
                end = successor.timestamp
            elif successor.timestamp < owner.timestamp:
                raise ObservationCohortUnavailableError(
                    "successor commit event is not ordered after its owning event"
                )
            # A same-time successor is ordered by sequence and retains exact
            # lineage with an unbounded end; no positive interval is invented.
        intervals[key] = TimeInterval(start=owner.timestamp, end=end)
    return intervals


def _native_entity_lookup(
    *, operation_records: tuple[object, ...], authority: DetachedSemanticObservationAuthority,
) -> dict[str, str]:
    """Resolve referenced entities' logical identities from retained authority.

    The lookup maps each entity revision id to its retained logical entity id;
    the projection owner constructs per-use-site observed references from
    these resolved identities.
    """
    lookup: dict[str, str] = {}

    def add(record: EntityRevision) -> None:
        prior = lookup.get(record.entity_revision_id)
        if prior is not None and prior != record.logical_entity_id:
            raise ObservationCohortUnavailableError("retained entity authority is ambiguous")
        lookup[record.entity_revision_id] = record.logical_entity_id

    for record in operation_records:
        if isinstance(record, EntityRevision):
            add(record)
    for snapshot_record in authority.graph.records:
        payload = snapshot_record.payload
        if isinstance(payload, EntityRevision):
            add(payload)
    return lookup


def _merge_observation_streams(
    ingestion: tuple[IngestionObservationStreamRecord, ...],
    native: tuple[GraphObservationStreamRecord, ...],
) -> tuple[GraphObservationStreamRecord, ...]:
    """Merge both sources into one sorted stream without duplicate identities."""
    merged: list[GraphObservationStreamRecord] = []
    identities: set[tuple[str, str]] = set()
    for source in (ingestion, native):
        for record in source:
            identity = (record.record_kind, record.primary_key)
            if identity in identities:
                raise ObservationCohortUnavailableError(
                    "merged observation stream has duplicate record identity"
                )
            identities.add(identity)
            merged.append(record)
    return tuple(sorted(merged, key=lambda item: (item.record_kind, item.primary_key)))


def _observation_schema_fingerprint(membership: ResolvedObservationMembership) -> str:
    """Require one exact schema binding across the selected ledger closure."""
    values = {entry.delta.observation_schema_fingerprint for entry in membership.group_entries}
    values.update(delta.observation_schema_fingerprint for delta in membership.source_finalizations)
    if len(values) != 1:
        raise ObservationCohortUnavailableError("selected observation deltas lack one schema fingerprint")
    return next(iter(values))


__all__ = [
    "AtomicStoreGraphObservationCohortProvider", "ObservedProjectionPublicationSelection",
    "project_observed_claim_projections",
]

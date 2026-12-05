"""Built-in local composition for the native V3 bootstrap graph transaction.

This is deliberately a small fail-closed compiler.  It consumes only the
persisted normalization/replay authority and the atomic store's own snapshot,
read-set and reference-ledger authority.  Until a target planner is installed,
ordinary proposals become durable unresolved graph results; it never invents a
graph target or an accepted effect.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING

from memorii.core.memory_evolution.bootstrap_graph_planning import (
    BootstrapCanonicalIdentityBindingAllocationProjectorV3,
    BootstrapNativeTargetResolutionProjectorV3,
    BuiltInBootstrapGraphTargetMaterializationPlannerV3,
    scoped_alias_reservation_for_decision,
)
from memorii.core.memory_evolution.capability_monitoring import CapabilityStatus
from memorii.core.memory_evolution.directory_source import HostObservedSourceV1, OwnershipSourceProof
from memorii.core.memory_evolution.graph_planning import GraphPlanningState
from memorii.core.memory_evolution.ingestion_contracts import encode_typed_value
from memorii.core.memory_evolution.scoped_alias_reservation import ScopedExternalAliasReservationV1
from memorii.core.memory_evolution.transaction_coordinator import GraphReadSetToken, SealedGraphStateSnapshot
from memorii.core.semantic_ingestion.bootstrap_graph_coordinator import BootstrapGraphDependentCoordinatorV3
from memorii.core.semantic_ingestion.bootstrap_graph_host import (
    BootstrapGraphAuthorityRequestV3,
    BootstrapGraphExecutionV3,
)
from memorii.core.semantic_ingestion.bootstrap_graph_repository import (
    AtomicStoreBootstrapCanonicalIdentityAuthorityRepositoryV3,
    AtomicStoreBootstrapGraphControlEpochRepositoryV3,
    AtomicStoreBootstrapGraphGroupCommitRepositoryV3,
    AtomicStoreBootstrapGraphPlanRepositoryV3,
    AtomicStoreBootstrapGraphTerminalPersistencePortV3,
    AtomicStoreBootstrapGraphTransactionAuthorityRepositoryV3,
)
from memorii.core.semantic_ingestion.bootstrap_graph_terminal_preparation import (
    DeterministicBootstrapGraphTerminalPreparationV3,
)
from memorii.core.semantic_ingestion.bootstrap_native_reducer import BootstrapNativeSemanticReducerV3
from memorii.core.semantic_ingestion.contracts import (
    CANONICAL_INGESTION_EXECUTION_GRAPH,
    BootstrapCanonicalIdentityAuthorityWriteRequestV3,
    BootstrapGraphAttemptConstructionInputsV3,
    BootstrapGraphControlEpochTransitionRequestV3,
    BootstrapGraphControlEpochUnavailableV3,
    BootstrapGraphDependentCoordinatorRequestV3,
    BootstrapGraphExecutionManifestGroupInputV3,
    BootstrapGraphOperationReductionV3,
    BootstrapGraphPlanAuthorizationSetV3,
    BootstrapGraphPlanCompilationV3,
    BootstrapGraphPreExecutionGroupEvidenceV3,
    BootstrapGraphPreparedSourceTerminalAuthorityV3,
    BootstrapGraphSnapshotAuthorityV3,
    BootstrapGraphTerminalHostAuthorityV3,
    BootstrapGraphTransactionAuthorityProjectionV3,
    BootstrapGraphTransactionAuthorityWriteRequestV3,
    BootstrapGroupPlanningAuthorizationV3,
    BootstrapIdentityReservationUseSetV3,
    BootstrapNativeOperationArtifactClosureV3,
    BootstrapNativeOperationCompilationV3,
    BootstrapNativeOperationEffectMaterializationV3,
    BootstrapNativeOperationReductionInputV3,
    BootstrapNativeOperationTerminalV3,
    BootstrapNativeTargetPlanningRequestV3,
    BootstrapNoReservationUseV3,
    BootstrapReservationUseAuthorizationV3,
    BootstrapTransactionGroupOperationPlanV3,
    BootstrapTransactionGroupPlanMemberV3,
    BootstrapTransactionGroupPlanV3,
    GraphDependentExecutionPolicyReferenceV3,
    GraphSemanticSnapshotBundleV3,
    OperationCapabilityExecutionBinding,
    PreparedSource,
    canonical_contract_value,
    contract_digest,
    decode_bootstrap_graph_atomic_member_payload_v3,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelPartialPreparedSourceV4,
        ModelPreparedSourceV3,
    )


def _merge_literal_date_inputs(
    base: tuple[BootstrapNativeOperationReductionInputV3, ...],
    additions: tuple[object, ...],
) -> tuple[BootstrapNativeOperationReductionInputV3, ...]:
    """Add independently qualified source authority without replacing other operations."""
    result = {item.operation_id: item for item in base}
    if len(result) != len(base):
        raise ValueError("normalization repeats an operation identity")
    for item in additions:
        if not isinstance(item, BootstrapNativeOperationReductionInputV3):
            raise ValueError("selected source operation has an invalid type")
        prior = result.get(item.operation_id)
        if (prior is None or prior.model_dump(exclude={"planning_construction_authority", "input_digest"})
                != item.model_dump(exclude={"planning_construction_authority", "input_digest"})
                or item.planning_construction_authority is None
                or (prior.planning_construction_authority is not None and prior != item)):
            raise ValueError("selected source operation conflicts with normalization")
        result[item.operation_id] = item
    return tuple(result[item.operation_id] for item in base)


def _selected_graph_operation_inputs(
    *, atomic_store: object, recovery_key_digest: str,
    base: tuple[BootstrapNativeOperationReductionInputV3, ...],
) -> tuple[BootstrapNativeOperationReductionInputV3, ...]:
    """Reconstruct each selected source authority before allocating graph identities."""
    reload_nominal = getattr(atomic_store, "reload_selected_nominal_operation_inputs", None)
    nominal = None if reload_nominal is None else reload_nominal(recovery_key_digest=recovery_key_digest)
    inputs = base if nominal is None else nominal
    for name in (
        "reload_selected_literal_date_operation_inputs",
        "reload_selected_source_clause_operation_inputs",
        "reload_selected_source_event_fact_operation_inputs",
        "reload_selected_source_nominal_date_operation_inputs",
    ):
        loader = getattr(atomic_store, name, None)
        selected = None if loader is None else loader(recovery_key_digest=recovery_key_digest)
        if selected is not None:
            inputs = _merge_literal_date_inputs(inputs, selected)
    return inputs


def _digest(value: object) -> str:
    return sha256(repr(value).encode("utf-8")).hexdigest()


def _terminal_prepared_source(
    *, request: BootstrapGraphAuthorityRequestV3, atomic_store: object,
) -> PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4:
    """Join the source's own versioned evidence to the store-verified record."""
    from memorii.core.semantic_ingestion.detected_source_contracts import PreparedSourceV2, validated_v1_graph_view
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelPartialPreparedSourceV4,
        ModelPreparedSourceV3,
    )

    terminal_source = request.prepared_source
    if isinstance(terminal_source, PreparedSourceV2 | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4):
        original = terminal_source
        terminal_source = atomic_store.load_bootstrap_graph_prepared_view(
            source_id=request.prepared_source.source_id, source_digest=request.prepared_source.source_digest,
            operation_fence_binding=request.operation_fence_binding,
        )
        expected = original if isinstance(original, ModelPreparedSourceV3 | ModelPartialPreparedSourceV4) else validated_v1_graph_view(original)
        if terminal_source is None or terminal_source != expected:
            raise ValueError("detected graph source differs from retained admission and detector proof")
    return terminal_source


def _active_capability_bindings(
    *,
    atomic_store: object,
    source: object,
    operation_inputs: tuple[object, ...],
    compilation: _BuiltInCompilation,
    capability_registry: object,
) -> tuple[OperationCapabilityExecutionBinding, ...] | None:
    """Seal active status coordinates for every operation that may promote."""
    accepted_ids = {
        reduction.operation_id
        for reduction in compilation.native.operation_reductions
        if reduction.native_terminal.status == "accepted"
    }
    if not accepted_ids:
        return ()
    status_reader = getattr(atomic_store, "current_capability_status", None)
    if not callable(status_reader):
        return None
    registered = {
        entry.capability_fingerprint
        for entry in capability_registry.capabilities
    }
    routes = {
        route.segment_id: route.route_digest
        for route in source.segment_language_routes.routes
    }
    bindings = []
    for item in operation_inputs:
        if item.operation_id not in accepted_ids:
            continue
        proposal_fingerprint = (
            item.operation_subject.bootstrap_analysis_provenance
            .proposal_capability_fingerprint
        )
        if proposal_fingerprint not in registered:
            return None
        status_coordinate = status_reader(proposal_fingerprint)
        authority = item.planning_construction_authority
        bundle = (
            None if authority is None else authority.arbitration_policy_bundle
        )
        route_digest = routes.get(item.operation_subject.segment_id)
        if status_coordinate is None or bundle is None or route_digest is None:
            return None
        raw_status, status_record_digest = status_coordinate
        status = CapabilityStatus.model_validate(raw_status)
        if status.status != "active":
            return None
        selection_digest = contract_digest(
            b"memorii.semantic-ingestion.builtin-capability-selection.v1",
            {
                "operation_id": item.operation_id,
                "capability_fingerprint": proposal_fingerprint,
                "capability_registry_snapshot_digest": (
                    capability_registry.snapshot_digest
                ),
                "capability_status_revision": str(status.status_revision),
                "capability_status_record_digest": status_record_digest,
                "monitoring_policy_digest": status.monitoring_policy_digest,
                "evidence_freshness_digest": status.evidence_freshness_digest,
            },
        )
        bindings.append(OperationCapabilityExecutionBinding.create(
            operation_id=item.operation_id,
            source_dependency_group_id=item.dependency_group.group_id,
            segment_id=item.operation_subject.segment_id,
            segment_language_route_digest=route_digest,
            proposal_capability_fingerprint=proposal_fingerprint,
            capability_fingerprint=proposal_fingerprint,
            capability_selection_digest=selection_digest,
            capability_registry_snapshot_digest=capability_registry.snapshot_digest,
            capability_status_revision=str(status.status_revision),
            capability_status_record_digest=status_record_digest,
            monitoring_policy_digest=status.monitoring_policy_digest,
            evidence_freshness_digest=status.evidence_freshness_digest,
            nli_mode="disabled",
            verifier_manifest_digest=None,
            temporal_policy_snapshot_digest=bundle.temporal_policy.snapshot_digest,
            trust_policy_fingerprint=bundle.trust_policy.fingerprint,
            trust_policy_snapshot_digest=bundle.trust_policy.snapshot_digest,
            arbitration_as_of=bundle.arbitration_as_of,
        ))
    return tuple(sorted(bindings, key=lambda binding: binding.operation_id))


@dataclass(frozen=True)
class _BuiltInCompilation:
    native: BootstrapGraphPlanCompilationV3
    scoped_alias_reservations: tuple[ScopedExternalAliasReservationV1, ...] = ()

    @property
    def plan(self) -> BootstrapTransactionGroupPlanV3:
        return self.native.transaction_group_plan

    @property
    def manifest_group_inputs(self) -> tuple[BootstrapGraphExecutionManifestGroupInputV3, ...]:
        reductions: dict[str, list[BootstrapGraphOperationReductionV3]] = {}
        for reduction in self.native.operation_reductions:
            reductions.setdefault(reduction.transaction_group_id, []).append(reduction)
        values = []
        for member in self.plan.group_members:
            group_reductions = tuple(sorted(reductions[member.transaction_group_id], key=lambda item: item.operation_id))
            values.append(BootstrapGraphExecutionManifestGroupInputV3.create(
                transaction_group_id=member.transaction_group_id,
                group_plan_member=member,
                compilation_request_digest=self.native.request_digest,
                compilation_artifact_digest=contract_digest(
                    b"memorii.bootstrap-graph.builtin.compilation-artifact.v3",
                    tuple(item.native_compilation.compilation_digest for item in group_reductions),
                ),
                independence_certificate_digest=contract_digest(
                    b"memorii.bootstrap-graph.builtin.independence-certificate.v3",
                    tuple(item.native_artifact_closure.closure_digest for item in group_reductions),
                ),
                ordered_operation_ids=member.operation_ids,
                proposed_delta_digest=contract_digest(
                    b"memorii.bootstrap-graph.builtin.proposed-delta.v3",
                    tuple(item.effect_materialization.materialization_digest for item in group_reductions),
                ),
                event_batch_digest=contract_digest(
                    b"memorii.bootstrap-graph.builtin.event-batch.v3",
                    tuple(item.native_terminal.terminal_digest for item in group_reductions),
                ),
            ))
        return tuple(values)

    def __getattr__(self, name: str) -> object:
        return getattr(self.native, name)


def _compile(
    *, request: object, epoch: object, operation_inputs: tuple[object, ...],
    sealed_snapshot: SealedGraphStateSnapshot, canonical_identity_authority: object | None,
    ownership_source: OwnershipSourceProof | None = None,
    ownership_source_text: str | None = None,
) -> _BuiltInCompilation:
    snapshot = GraphSemanticSnapshotBundleV3.create(
        graph_snapshot=sealed_snapshot.canonical_graph,
        base_read_set=sealed_snapshot.canonical_graph.read_set,
    )
    policy = request.graph_authority.execution_policy
    groups = request.source_dependency_groups
    expected_ids = tuple(operation_id for group in groups for operation_id in group.operation_ids)
    relevant_operations = tuple(
        sorted(
            (
                item
                for item in operation_inputs
                if item.operation_id in set(expected_ids)
            ),
            key=lambda item: item.operation_id,
        )
    )
    required_ids = tuple(sorted(expected_ids))
    if tuple(item.operation_id for item in relevant_operations) != required_ids:
        raise ValueError("retained bootstrap graph reduction authority is incomplete")
    by_operation = {item.operation_id: item for item in relevant_operations}
    state = GraphPlanningState.create(
        base_snapshot_digest=sealed_snapshot.snapshot_digest, records=(),
        codec_manifest_fingerprint=snapshot.graph_snapshot.codec_manifest_fingerprint,
        applied_planned_delta_digests=(),
    )
    # Retain both projections from the same sealed store snapshot.  Deriving
    # either token partition from normalization would create two authorities
    # for the graph state persisted by the plan member.
    read_token = sealed_snapshot.read_set
    reductions: list[BootstrapGraphOperationReductionV3] = []
    members = []
    scoped_aliases = []
    identity_decisions = () if canonical_identity_authority is None else canonical_identity_authority.authority.cluster_decisions
    for group in groups:
        plans = []
        group_scoped_aliases = []
        for operation_id in group.operation_ids:
            operation = by_operation[operation_id]
            plans.append(BootstrapTransactionGroupOperationPlanV3.create(
                operation_id=operation.operation_id, operation_execution_id=operation.operation_execution_id,
                proposal_digest=operation.normalized_proposal.proposal_digest,
                member_digests=(operation.operation_subject.member_digest,),
                segment_ids=(operation.operation_subject.segment_id,),
                dependency_group_ids=(group.group_id,), planning_result=None,
            ))
            if canonical_identity_authority is None:
                compilation = BootstrapNativeOperationCompilationV3.create(
                    transaction_group_id=group.group_id, operation_input=operation,
                    operation_id=operation.operation_id,
                    operation_execution_id=operation.operation_execution_id,
                    operation_member=operation.operation_member,
                    resolved_graph_targets=(), sealed_operations=(),
                    accepted_carriers=(), terminal_binding_sets=(),
                    terminal_status="unresolved", reason_codes=("graph_target_missing",),
                )
                materialization = BootstrapNativeOperationEffectMaterializationV3.create(
                    operation_execution_id=operation.operation_execution_id,
                    operation_id=operation.operation_id, terminal_status="unresolved",
                    accepted_effect=None, record_intents=(),
                    observation_disposition="unresolved",
                    observation_reason_codes=("graph_target_missing",),
                )
                terminal = BootstrapNativeOperationTerminalV3.create(
                    operation_execution_id=operation.operation_execution_id,
                    operation_id=operation.operation_id,
                    proposal_digest=operation.normalized_proposal.proposal_digest,
                    operation_kind=operation.operation_member.kind,
                    sealed_snapshot_digest=sealed_snapshot.snapshot_digest,
                    effective_read_set_digest=snapshot.base_read_set.read_set_digest,
                    native_compilation_digest=compilation.compilation_digest,
                    status="unresolved", reason_codes=("graph_target_missing",),
                    coverage_binding_digests=tuple(item.binding_digest for item in operation.coverage_bindings),
                    accepted_effect_digest=None, record_intent_digests=(),
                )
                closure = BootstrapNativeOperationArtifactClosureV3.create(
                    operation_execution_id=operation.operation_execution_id,
                    operation_id=operation.operation_id, terminal_digest=terminal.terminal_digest,
                    native_compilation_digest=compilation.compilation_digest,
                    accepted_effect_digest=None, record_intent_digests=(),
                    coverage_binding_digests=terminal.coverage_binding_digests,
                    graph_target_digests=(), planning_result_digest=None,
                )
                reductions.append(BootstrapGraphOperationReductionV3.create(
                    transaction_group_id=group.group_id, operation_id=operation.operation_id,
                    proposal_digest=operation.normalized_proposal.proposal_digest,
                    operation_execution_id=operation.operation_execution_id,
                    sealed_snapshot_digest=sealed_snapshot.snapshot_digest,
                    effective_read_set_digest=snapshot.base_read_set.read_set_digest,
                    native_compilation=compilation, native_terminal=terminal,
                    native_artifact_closure=closure,
                    effect_materialization=materialization,
                ))
                continue
            target_authority = BootstrapNativeTargetResolutionProjectorV3().project(
                operation_input=operation, transaction_group_id=group.group_id,
                sealed_snapshot=sealed_snapshot, effective_read_set=snapshot.base_read_set,
                current_planning_state=state, canonical_identity_authority=canonical_identity_authority,
            )
            target_request = BootstrapNativeTargetPlanningRequestV3.create(
                transaction_group_id=group.group_id, operation_input=operation,
                sealed_snapshot=sealed_snapshot, effective_read_set=snapshot.base_read_set,
                current_planning_state=state, target_resolution_authority=target_authority,
            )
            planned = BuiltInBootstrapGraphTargetMaterializationPlannerV3(
                ownership_source, ownership_source_text=ownership_source_text,
            ).plan(request=target_request)
            reduction = BootstrapNativeSemanticReducerV3().reduce(
                request=target_request, planning=planned,
            )
            reductions.append(reduction)
            if ownership_source is not None:
                for decision in identity_decisions:
                    if decision.kind != "new" or decision.seed_producer_operation_execution_id != operation.operation_execution_id:
                        continue
                    scoped_alias = scoped_alias_reservation_for_decision(
                        decision=decision, source=ownership_source, transaction_group_id=group.group_id,
                    )
                    if scoped_alias is not None and any(
                        intent.record_kind == "alias_revision" and intent.record_id == scoped_alias.alias_revision_id
                        for intent in reduction.effect_materialization.record_intents
                    ):
                        group_scoped_aliases.append(scoped_alias)
                        scoped_aliases.append(scoped_alias)
            if hasattr(planned, "planning_state_after"):
                state = planned.planning_state_after
        members.append(BootstrapTransactionGroupPlanMemberV3.create(
            transaction_group_id=group.group_id, source_dependency_group_digest=group.group_id,
            sealed_graph_snapshot_digest=sealed_snapshot.snapshot_digest, graph_read_set=read_token,
            sealed_graph_read_set=snapshot.base_read_set,
            reference_integrity_ledger_digest=(
                sealed_snapshot.reference_integrity.ledger_digest
            ),
            planning_state_before=state, operation_plans=tuple(plans), planning_state_after=state,
            required_reservation_digests=tuple(sorted(item.reservation_digest for item in group_scoped_aliases)),
        ))
    members = tuple(members)
    evidence = tuple(BootstrapGraphPreExecutionGroupEvidenceV3.create(
        request_digest=request.request_digest, normalization_replay_digest=request.normalization_replay.replay_digest,
        transaction_group_id=group.group_id, group_plan_member_digest=member.member_digest,
        graph_snapshot_digest=sealed_snapshot.snapshot_digest, sealed_read_set_digest=snapshot.base_read_set.read_set_digest,
        reconciliation_digest=_digest((request.request_digest, "reconciliation")),
        reference_closure_digest=_digest((request.request_digest, "reference")), graph_validation_attempts=(),
        causal_blockers=(), terminal_before_planning_proof_digests=(), control_epoch_digest=epoch.epoch_digest,
    ) for group, member in zip(groups, members, strict=True))
    inputs = BootstrapGraphAttemptConstructionInputsV3.create(
        request_digest=request.request_digest, normalization_replay_digest=request.normalization_replay.replay_digest,
        normalization_result_digest=request.normalization_replay.source_normalization_result.result_digest,
        source_alignment_digest=request.source_alignment.alignment_digest, graph_snapshot_digest=sealed_snapshot.snapshot_digest,
        sealed_read_set_digest=snapshot.base_read_set.read_set_digest,
        reconciliation_digest=(
            evidence[0].reconciliation_digest
            if evidence
            else _digest((request.request_digest, "reconciliation"))
        ),
        reference_closure_digest=(
            evidence[0].reference_closure_digest
            if evidence
            else _digest((request.request_digest, "reference"))
        ),
        execution_policy_reference_digest=policy.artifact_digest, control_epoch_digest=epoch.epoch_digest,
        ordered_pre_execution_evidence_digests=tuple(item.evidence_digest for item in evidence),
    )
    plan = BootstrapTransactionGroupPlanV3.create(
        request_digest=request.request_digest, normalization_replay_digest=request.normalization_replay.replay_digest,
        source_alignment_digest=request.source_alignment.alignment_digest, graph_snapshot_digest=sealed_snapshot.snapshot_digest,
        sealed_read_set_digest=snapshot.base_read_set.read_set_digest, fixed_point_rounds=1, group_members=members,
        canonical_group_order=tuple(item.transaction_group_id for item in members),
        execution_policy_reference_digest=policy.artifact_digest,
        operation_lease_binding_digest=epoch.operation_lease_binding.binding_digest,
        operation_fence_binding_digest=epoch.operation_fence_binding.binding_digest,
        writer_commit_binding_digest=epoch.writer_commit_binding.binding_digest, control_epoch_digest=epoch.epoch_digest,
    )
    reductions_by_group: dict[str, list[BootstrapGraphOperationReductionV3]] = {}
    for reduction in reductions:
        reductions_by_group.setdefault(reduction.transaction_group_id, []).append(reduction)
    manifest_group_inputs = tuple(
        BootstrapGraphExecutionManifestGroupInputV3.create(
            transaction_group_id=member.transaction_group_id,
            group_plan_member=member,
            compilation_request_digest=request.request_digest,
            compilation_artifact_digest=contract_digest(
                b"memorii.bootstrap-graph.builtin.compilation-artifact.v3",
                tuple(item.native_compilation.compilation_digest for item in sorted(
                    reductions_by_group[member.transaction_group_id],
                    key=lambda item: item.operation_id,
                )),
            ),
            independence_certificate_digest=contract_digest(
                b"memorii.bootstrap-graph.builtin.independence-certificate.v3",
                tuple(item.native_artifact_closure.closure_digest for item in sorted(
                    reductions_by_group[member.transaction_group_id],
                    key=lambda item: item.operation_id,
                )),
            ),
            ordered_operation_ids=member.operation_ids,
            proposed_delta_digest=contract_digest(
                b"memorii.bootstrap-graph.builtin.proposed-delta.v3",
                tuple(item.effect_materialization.materialization_digest for item in sorted(
                    reductions_by_group[member.transaction_group_id],
                    key=lambda item: item.operation_id,
                )),
            ),
            event_batch_digest=contract_digest(
                b"memorii.bootstrap-graph.builtin.event-batch.v3",
                tuple(item.native_terminal.terminal_digest for item in sorted(
                    reductions_by_group[member.transaction_group_id],
                    key=lambda item: item.operation_id,
                )),
            ),
        )
        for member in plan.group_members
    )
    return _BuiltInCompilation(BootstrapGraphPlanCompilationV3.create(
        request_digest=request.request_digest, normalization_replay_digest=request.normalization_replay.replay_digest,
        control_epoch_digest=epoch.epoch_digest, transaction_group_plan=plan,
        operation_reductions=tuple(reductions), manifest_group_inputs=manifest_group_inputs,
        attempt_construction_inputs=inputs, pre_execution_evidence=evidence,
    ), tuple(scoped_aliases))


@dataclass(frozen=True)
class _Compiler:
    operation_inputs: tuple[object, ...]
    sealed_snapshot: SealedGraphStateSnapshot
    canonical_identity_authority: object | None
    ownership_source: OwnershipSourceProof | None = None
    ownership_source_text: str | None = None

    def compile(self, *, request: object, control_epoch: object) -> _BuiltInCompilation:
        return _compile(
            request=request, epoch=control_epoch, operation_inputs=self.operation_inputs,
            sealed_snapshot=self.sealed_snapshot,
            canonical_identity_authority=self.canonical_identity_authority,
            ownership_source=self.ownership_source,
            ownership_source_text=self.ownership_source_text,
        )


@dataclass(frozen=True)
class _Authorizer:
    compilation: _BuiltInCompilation
    capability_bindings: tuple[OperationCapabilityExecutionBinding, ...]

    def _reservation_use(self, member: BootstrapTransactionGroupPlanMemberV3, fence_digest: str):
        reservations = tuple(
            item for item in self.compilation.scoped_alias_reservations
            if item.transaction_group_id == member.transaction_group_id
        )
        if not reservations:
            if member.required_reservation_digests:
                raise ValueError("bootstrap graph scoped alias reservation authority is unavailable")
            return BootstrapNoReservationUseV3.create(
                kind="none", transaction_group_id=member.transaction_group_id,
                planned_identity_reservation_digests=(),
            )
        if len(reservations) != 1 or member.required_reservation_digests != (reservations[0].reservation_digest,):
            raise ValueError("bootstrap graph scoped alias reservation authority is substituted")
        return BootstrapIdentityReservationUseSetV3.create(
            kind="identity_reservations", transaction_group_id=member.transaction_group_id,
            reservation_use_authorizations=(BootstrapReservationUseAuthorizationV3.create(
                transaction_group_id=member.transaction_group_id, reservation_digest=reservations[0].reservation_digest,
                operation_fence_binding_digest=fence_digest,
            ),),
        )

    def authorize(self, *, request: object, control_epoch: object, reloaded_plan: object) -> BootstrapGraphPlanAuthorizationSetV3:
        core = reloaded_plan.core
        raw_plan = next(item for item in core.members if item.kind == "bootstrap_transaction_group_plan")
        plan = BootstrapTransactionGroupPlanV3.model_validate(decode_bootstrap_graph_atomic_member_payload_v3(kind=raw_plan.kind, raw=raw_plan.canonical_payload))
        if core.control_epoch_digest != control_epoch.epoch_digest or plan.plan_digest != self.compilation.plan.plan_digest:
            raise ValueError("bootstrap graph plan authorization authority is substituted")
        authorizations = tuple(BootstrapGroupPlanningAuthorizationV3.create(
            request_digest=request.request_digest, transaction_group_id=member.transaction_group_id,
            group_plan_member_digest=member.member_digest, operation_ids=member.operation_ids,
            operation_plan_digests=tuple(item.operation_plan_digest for item in member.operation_plans),
            admission_authority_digest=contract_digest(
                b"memorii.bootstrap-graph.builtin.admission-authority.v3",
                {"request_digest": request.request_digest, "transaction_group_id": member.transaction_group_id,
                 "plan_digest": plan.plan_digest},
            ), capability_binding_digests=tuple(
                binding.binding_digest
                for binding in self.capability_bindings
                if binding.operation_id in member.operation_ids
            ),
            reservation_use_authority=self._reservation_use(
                member, control_epoch.operation_fence_binding.binding_digest,
            ), graph_read_set_digest=member.graph_read_set.read_set_digest,
            operation_lease_binding_digest=control_epoch.operation_lease_binding.binding_digest,
            operation_fence_binding_digest=control_epoch.operation_fence_binding.binding_digest,
            writer_commit_binding_digest=control_epoch.writer_commit_binding.binding_digest,
            control_epoch_digest=control_epoch.epoch_digest,
        ) for member in plan.group_members)
        return BootstrapGraphPlanAuthorizationSetV3.create(
            request_digest=request.request_digest, plan_digest=plan.plan_digest,
            control_epoch_digest=control_epoch.epoch_digest, authorizations=authorizations,
        )


class _BuiltInBootstrapGraphExecutionBuilderV3:
    def build(
        self, *, request: BootstrapGraphAuthorityRequestV3, atomic_store: object,
    ) -> BootstrapGraphExecutionV3 | None:
        """Build the concrete local graph execution without injection."""
        reload_ownership_source = getattr(atomic_store, "reload_ownership_source_with_text_for_graph", None)
        retained_ownership_source = (
            None if reload_ownership_source is None else reload_ownership_source(
                operation_fence=request.operation_fence_binding,
                required_scope_set_digest=request.required_outcome_scopes.required_scope_set_digest,
            )
        )
        ownership_source = None if retained_ownership_source is None else retained_ownership_source.proof
        ownership_source_text = None if retained_ownership_source is None else retained_ownership_source.text
        reduction_reload = atomic_store.reload_bootstrap_semantic_reduction_authority_v3(
            normalization_replay=request.normalization_replay
        )
        normalization_authority = atomic_store.reload_bootstrap_graph_normalization_authority_v3(
            normalization_replay=request.normalization_replay
        )
        if reduction_reload is None or normalization_authority is None:
            return None
        authority_repository = AtomicStoreBootstrapGraphTransactionAuthorityRepositoryV3(
            atomic_store=atomic_store
        )
        authority_reload = authority_repository.reload_for_recovery(
            recovery_key_digest=request.normalization_replay.recovery_key_digest,
            delivery_principal_binding_digest=request.operation_fence_binding.delivery_principal_binding_digest,
            required_outcome_scopes=request.required_outcome_scopes,
            operation_fence_binding=request.operation_fence_binding,
        )
        if authority_reload is None:
            graph_snapshot = atomic_store.graph_state_snapshot()
            snapshot = GraphSemanticSnapshotBundleV3.create(
                graph_snapshot=graph_snapshot, base_read_set=graph_snapshot.read_set,
            )
            policy_member = normalization_authority.authority_member
            policy = GraphDependentExecutionPolicyReferenceV3.create(
                repository_id="memorii.bootstrap-graph-normalization-authority-v3",
                repository_contract_fingerprint=contract_digest(
                    b"memorii.bootstrap-graph.normalization-policy-repository.v3",
                    "BootstrapGraphNormalizationAuthorityMemberV3",
                ),
                policy_digest=policy_member.execution_policy.policy_digest,
                artifact_digest=contract_digest(
                    b"memorii.bootstrap-graph.normalization-policy-artifact.v3",
                    policy_member.execution_policy_canonical_bytes,
                ),
            )
            capabilities = normalization_authority.authority_member.capability_registry
            authority = BootstrapGraphSnapshotAuthorityV3.create(
                source_id=request.prepared_source.source_id, source_digest=request.prepared_source.source_digest,
                preparation_fingerprint=request.prepared_source.preparation_fingerprint,
                normalization_replay_digest=request.normalization_replay.replay_digest,
                normalization_result_digest=request.normalization_replay.source_normalization_result.result_digest,
                source_alignment_digest=request.normalization_replay.source_normalization_request.source_alignment.alignment_digest,
                snapshot=snapshot, base_read_set_digest=snapshot.base_read_set.read_set_digest,
                required_scope_set_digest=request.required_outcome_scopes.required_scope_set_digest,
                delivery_principal_binding_digest=request.operation_fence_binding.delivery_principal_binding_digest,
                execution_policy=policy, capability_registry_snapshot=capabilities,
                operation_lease_binding=request.operation_lease_binding,
                operation_fence_binding=request.operation_fence_binding, writer_commit_binding=request.writer_commit_binding,
            )
            from memorii.core.semantic_ingestion.model_graph_authority import (
                ModelGraphAuthorityProjection,
                ModelGraphAuthorityWriteRequest,
                ModelGraphPreparedSourceAuthority,
            )
            from memorii.core.semantic_ingestion.model_prepared_source import (
                ModelPartialPreparedSourceV4,
                ModelPreparedSourceV3,
            )

            terminal_source = _terminal_prepared_source(request=request, atomic_store=atomic_store)
            is_model_source = isinstance(terminal_source, ModelPreparedSourceV3 | ModelPartialPreparedSourceV4)
            terminal_class = (ModelGraphPreparedSourceAuthority if is_model_source
                              else BootstrapGraphPreparedSourceTerminalAuthorityV3)
            projection_class = (ModelGraphAuthorityProjection if is_model_source
                                else BootstrapGraphTransactionAuthorityProjectionV3)
            write_class = (ModelGraphAuthorityWriteRequest if is_model_source
                           else BootstrapGraphTransactionAuthorityWriteRequestV3)
            prepared_terminal = terminal_class.create(
                prepared_source=terminal_source,
                execution_graph=CANONICAL_INGESTION_EXECUTION_GRAPH,
            )
            authority_projection = projection_class.create(
                normalization_authority=normalization_authority,
                graph_authority=authority,
                prepared_source_terminal=prepared_terminal,
            )
            authority_reload = authority_repository.publish_or_reload(
                request=write_class.create(
                    authority_projection=authority_projection,
                    delivery_principal_binding_digest=request.operation_fence_binding.delivery_principal_binding_digest,
                    required_outcome_scopes=request.required_outcome_scopes,
                    operation_fence_binding=request.operation_fence_binding,
                    operation_lease_binding=request.operation_lease_binding,
                    writer_commit_binding=request.writer_commit_binding,
                    expected_normalization_operation_generation=(
                        normalization_authority.normalization_operation_generation
                    ),
                    expected_normalization_artifact_generation=(
                        normalization_authority.normalization_artifact_generation
                    ),
                )
            )
        authority = authority_reload.publication_core.authority_projection.graph_authority
        core = {"schema_version": 3, "normalization_replay": request.normalization_replay,
                "source_alignment": request.normalization_replay.source_normalization_request.source_alignment,
                "source_dependency_groups": request.normalization_replay.source_normalization_request.source_alignment.source_dependency_groups,
                "graph_authority": authority, "delivery_principal_binding_digest": (
                    request.operation_fence_binding.delivery_principal_binding_digest
                ),
                "required_outcome_scopes": request.required_outcome_scopes}
        request_core_digest = contract_digest(b"memorii.semantic-ingestion.bootstrap-graph-request-core.v3", core)
        epochs = AtomicStoreBootstrapGraphControlEpochRepositoryV3(atomic_store=atomic_store)
        source_alignment = request.normalization_replay.source_normalization_request.source_alignment
        groups = source_alignment.source_dependency_groups
        transition = None
        current_epoch = epochs.load_current(request_core_digest=request_core_digest)
        if current_epoch is None:
            transition = BootstrapGraphControlEpochTransitionRequestV3.create(
                request_core_digest=request_core_digest, expected_epoch_digest=None, transition="initial",
                normalization_replay=request.normalization_replay, graph_authority=authority,
                delivery_principal_binding_digest=request.operation_fence_binding.delivery_principal_binding_digest, required_outcome_scopes=request.required_outcome_scopes,
                operation_fence=authority.operation_fence_binding,
                operation_lease=authority.operation_lease_binding,
                writer_commit=authority.writer_commit_binding,
            )
            epoch = epochs.transition_or_find(request=transition).epoch
        else:
            coordinator_request = BootstrapGraphDependentCoordinatorRequestV3.create(
                normalization_replay=request.normalization_replay,
                source_alignment=source_alignment, source_dependency_groups=groups,
                delivery_principal_binding_digest=request.operation_fence_binding.delivery_principal_binding_digest,
                required_outcome_scopes=request.required_outcome_scopes,
                graph_authority=authority, request_core_digest=request_core_digest,
                initial_control_epoch=current_epoch,
            )
            refreshed = epochs.refresh_current(
                request=coordinator_request, current_epoch=current_epoch
            )
            if isinstance(refreshed, BootstrapGraphControlEpochUnavailableV3):
                return None
            epoch = refreshed.epoch
        coordinator_request = BootstrapGraphDependentCoordinatorRequestV3.create(
            normalization_replay=request.normalization_replay,
            source_alignment=source_alignment, source_dependency_groups=groups,
            delivery_principal_binding_digest=request.operation_fence_binding.delivery_principal_binding_digest, required_outcome_scopes=request.required_outcome_scopes,
            graph_authority=authority, request_core_digest=request_core_digest, initial_control_epoch=epoch,
        )
        graph_state = atomic_store.semantic_replay_state()
        reference_integrity = atomic_store.reference_integrity_snapshot()
        graph_snapshot = atomic_store.graph_state_snapshot()
        confirmed_graph_state = atomic_store.semantic_replay_state()
        partition_versions = {
            item.partition_id: item.version
            for item in graph_snapshot.read_set.partition_versions
        }
        if (
            graph_state != confirmed_graph_state
            or partition_versions.get("canonical_graph") != graph_state.state_digest
            or partition_versions.get("reference_ledger")
            != reference_integrity.ledger_digest
        ):
            return None
        if ownership_source is not None and not atomic_store.verify_existing_scoped_alias_winner(
            subject=ownership_source.subject.subject, graph=graph_snapshot,
        ):
            return None
        if isinstance(ownership_source, HostObservedSourceV1) and ownership_source.split_from_project is not None and (
            not atomic_store.verify_existing_scoped_alias_winner(
                subject=ownership_source.split_from_project.subject, graph=graph_snapshot,
            )
        ):
            return None
        sealed_snapshot = SealedGraphStateSnapshot.create(
            graph_state=graph_state, canonical_graph=graph_snapshot,
            reference_integrity=reference_integrity,
            read_set=GraphReadSetToken.create(
                graph_revision=graph_state.graph_revision,
                replay_state_digest=graph_state.state_digest,
                reference_ledger_digest=reference_integrity.ledger_digest,
            ), system_as_of=graph_snapshot.system_as_of,
        )
        operation_inputs = _selected_graph_operation_inputs(
            atomic_store=atomic_store, recovery_key_digest=request.normalization_replay.recovery_key_digest,
            base=reduction_reload.authority_member.operation_inputs,
        )
        initial_state = GraphPlanningState.create(base_snapshot_digest=sealed_snapshot.snapshot_digest, records=(), codec_manifest_fingerprint=authority.snapshot.graph_snapshot.codec_manifest_fingerprint, applied_planned_delta_digests=())
        canonical_reload = None
        if operation_inputs:
            canonical_candidate = BootstrapCanonicalIdentityBindingAllocationProjectorV3().project(operation_inputs=operation_inputs, recovery_key_digest=request.normalization_replay.recovery_key_digest, sealed_snapshot=sealed_snapshot, effective_read_set=graph_snapshot.read_set, current_planning_state=initial_state, required_scope_set_digest=request.required_outcome_scopes.required_scope_set_digest, authorized_scope_identity=request.operation_fence_binding.delivery_principal_binding_digest, allocation_namespace_id=request.operation_fence_binding.allocation_namespace_id, allocation_policy_fingerprint=authority.execution_policy.policy_digest, allow_new_allocation=True, source_plan_checkpoint_digest=request_core_digest, publication_generation_digest=epoch.epoch_digest, ownership_source=ownership_source, ownership_source_text=ownership_source_text)
            canonical_reload = AtomicStoreBootstrapCanonicalIdentityAuthorityRepositoryV3(atomic_store=atomic_store).publish_or_reload(request=BootstrapCanonicalIdentityAuthorityWriteRequestV3.create(authority_reload=canonical_candidate, operation_fence_binding=request.operation_fence_binding, operation_lease_binding=request.operation_lease_binding, writer_commit_binding=request.writer_commit_binding, delivery_principal_binding_digest=request.operation_fence_binding.delivery_principal_binding_digest, required_outcome_scopes=request.required_outcome_scopes))
        compilation = _compile(
            request=coordinator_request, epoch=epoch, operation_inputs=operation_inputs,
            sealed_snapshot=sealed_snapshot, canonical_identity_authority=canonical_reload,
            ownership_source=ownership_source,
            ownership_source_text=ownership_source_text,
        )
        source = request.prepared_source
        artifact = source.governance_carrier_artifact
        capability_bindings = _active_capability_bindings(
            atomic_store=atomic_store,
            source=source,
            operation_inputs=operation_inputs,
            compilation=compilation,
            capability_registry=authority.capability_registry_snapshot,
        )
        if capability_bindings is None:
            return None
        # The terminal binds back to the admission seal through its registered
        # digest only: an absent member keeps the legacy schema-1 outcome, and
        # a substituted member fails closed inside the store accessor.
        seal_digest_accessor = getattr(
            atomic_store, "source_retention_attestation_digest", None
        )
        source_retention_attestation_digest = (
            None
            if seal_digest_accessor is None
            else seal_digest_accessor(
                delivery_key_digest=request.operation_fence_binding.delivery_key_digest,
                operation_fence=request.operation_fence_binding,
            )
        )
        from memorii.core.semantic_ingestion.model_graph_authority import ModelPartialGraphTerminalHostAuthorityV4
        from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4

        host_class = (ModelPartialGraphTerminalHostAuthorityV4 if isinstance(source, ModelPartialPreparedSourceV4)
                      else BootstrapGraphTerminalHostAuthorityV3)
        host = host_class.create(
            source_id=source.source_id, source_digest=source.source_digest,
            preparation_fingerprint=source.preparation_fingerprint,
            delivery_principal_binding_digest=request.operation_fence_binding.delivery_principal_binding_digest,
            delivery_key_digest=request.operation_fence_binding.delivery_key_digest,
            execution_graph_fingerprint=CANONICAL_INGESTION_EXECUTION_GRAPH.graph_fingerprint,
            source_retention_attestation_digest=source_retention_attestation_digest,
            segment_language_routes=source.segment_language_routes,
            segment_governance_carriers=source.segment_governance_carriers,
            message_admission_carriers=source.message_admission_carriers,
            governance_carrier_artifact=artifact,
            capability_bindings=tuple(sorted(
                capability_bindings,
                key=lambda value: encode_typed_value(
                    canonical_contract_value(value)
                ),
            )),
            required_outcome_scopes=artifact.required_outcome_scopes,
            operation_fence_binding=request.operation_fence_binding,
            **({"partial_source": source} if isinstance(source, ModelPartialPreparedSourceV4) else {}),
        )
        source_intent_factory = atomic_store.source_observation_intent_factory()
        coordinator = BootstrapGraphDependentCoordinatorV3(
            epoch_repository=epochs, plan_repository=AtomicStoreBootstrapGraphPlanRepositoryV3(atomic_store=atomic_store),
            terminal_port=AtomicStoreBootstrapGraphTerminalPersistencePortV3(atomic_store=atomic_store),
            compiler=_Compiler(operation_inputs, sealed_snapshot, canonical_reload, ownership_source, ownership_source_text),
            authorizer=_Authorizer(compilation, capability_bindings),
            group_commit_repository=AtomicStoreBootstrapGraphGroupCommitRepositoryV3(atomic_store=atomic_store),
            terminal_preparer=DeterministicBootstrapGraphTerminalPreparationV3(
                source_observation_intent_factory=(
                    source_intent_factory
                ),
            ), terminal_host_authority=host,
        )
        return BootstrapGraphExecutionV3(coordinator=coordinator, request=coordinator_request, transition=transition)


def build_builtin_bootstrap_graph_execution_v3(
    *, request: BootstrapGraphAuthorityRequestV3, atomic_store: object,
) -> BootstrapGraphExecutionV3 | None:
    return _BuiltInBootstrapGraphExecutionBuilderV3().build(request=request, atomic_store=atomic_store)


class BuiltInBootstrapGraphAuthorityProviderV3:
    """Historical fixture adapter; normal roots call the concrete function."""

    def acquire(
        self, *, request: BootstrapGraphAuthorityRequestV3, atomic_store: object,
    ) -> BootstrapGraphExecutionV3 | None:
        return build_builtin_bootstrap_graph_execution_v3(
            request=request, atomic_store=atomic_store,
        )


__all__ = [
    "BuiltInBootstrapGraphAuthorityProviderV3",
    "build_builtin_bootstrap_graph_execution_v3",
]

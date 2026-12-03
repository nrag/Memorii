"""Replay the original branch history through the activated native writer."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from memorii.core.benchmark.calibration.policy import DEFAULT_LIVE_CERTIFICATION_POLICY
from memorii.core.benchmark.directory_checkpoint_authority import (
    DiagnosticActivationAssertion,
    DiagnosticCheckpointAuthority,
    open_directory_checkpoint_writer,
)
from memorii.core.benchmark.directory_checkpoint_transport import build_directory_checkpoint_normalization
from memorii.core.benchmark.memory_evolution_runtime.checkpoint_projection import project_runtime_checkpoint
from memorii.core.benchmark.memory_evolution_runtime.graph_items import graph_items_from_snapshot
from memorii.core.benchmark.memory_evolution_runtime.native_checkpoint import select_native_execution_checkpoint
from memorii.core.benchmark.memory_evolution_runtime.native_checkpoint_projection import (
    project_native_structural_checkpoint,
)
from memorii.core.benchmark.memory_evolution_runtime.native_graph import native_graph_snapshot
from memorii.core.benchmark.memory_evolution_runtime.native_session import (
    NativeActionDelivery,
    NativeCertificationSession,
    NativeContinuationAccess,
    NativeSessionAccess,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import runtime_observation, runtime_read_request
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import DirectoryFixtureInputs
from memorii.core.benchmark.memory_evolution_sim.generation import generate_memory_evolution_sim_scenarios
from memorii.core.benchmark.memory_evolution_sim.judges import judge_sim_checkpoint
from memorii.core.benchmark.memory_evolution_sim.schemas import JudgeVerdict
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
    HostBootstrapMaterialPresentation,
    HostVerifiedBootstrapMaterial,
    HostVerifiedBootstrapReleaseEvidence,
)
from memorii.core.memory_evolution.directory_source import OwnershipSourceVerifier
from memorii.core.memory_evolution.execution import ContinuationResolutionStatus
from memorii.core.memory_evolution.governed_execution import ScopedExecutionContinuation
from memorii.core.memory_evolution.graph_observation_contracts import GraphObservationCohortSelector
from memorii.core.memory_evolution.graph_observation_host import (
    ProtectedGraphObservationConfiguration,
    build_host_graph_observation_runtime,
)
from memorii.core.memory_evolution.graph_observation_paging import ObservationRetentionBudget
from memorii.core.memory_evolution.graph_observation_public_contracts import (
    AuthenticatedGraphObservationContext,
    GraphObservationAuthorizationDecision,
    GraphObservationPage,
    GraphObservationPagePolicySnapshot,
    GraphObservationRequest,
)
from memorii.core.memory_evolution.graph_observation_streams import ActionRevisionStreamRecord
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedHostIngress,
    AuthenticatedIngressResolutionError,
    AuthenticatedSemanticSourceAuthority,
    AuthenticatedSemanticSourceInterval,
    DeliveryIdentity,
    RequiredOutcomeScopeSet,
    decode_artifact,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.memory_evolution.models import MemoryScope
from memorii.core.memory_evolution.observation_activation_runtime import emit_registered_observation_artifact
from memorii.core.memory_evolution.typed_value_artifact_integrity import TrustedTypedValueArtifactVerificationKey
from memorii.core.memory_evolution.typed_value_registry_configuration import (
    verify_configured_typed_value_registry_history,
)
from memorii.core.provider.models import ProviderOperation
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion.capability import BuiltInLocalHostSemanticIngestionCapability
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.storage_administration.revoked_identity_view import empty_revoked_view
from memorii.tools.semantic_ingestion_acceptance_watermark_store import FileTraceabilityReleaseWatermarkStore
from tests.fixtures.semantic_ingestion.directory_checkpoint_release import build_directory_checkpoint_release
from tests.fixtures.semantic_ingestion.scenario_fixture_authority import _ScenarioIngressResolver
from tests.integration.test_composed_graph_observation_service import _FixedContextResolver, _GrantingAuthorizer
from tests.integration.test_observation_ledger_activation import _registry_configuration
from tests.unit.core.memory_evolution.test_observation_activation_configuration import _signed_package


def test_original_branch_history_commits_and_resumes_after_reopen(tmp_path, monkeypatch) -> None:
    policy = DEFAULT_LIVE_CERTIFICATION_POLICY
    fixtures: list[DirectoryFixtureInputs] = []
    worlds = generate_memory_evolution_sim_scenarios(
        seed=19, profile=policy.profile, scenario_count=policy.scenarios_per_replicate,
        min_events=policy.minimum_events, max_events=policy.maximum_events, noise_rate=policy.noise_rate,
        on_directory_fixture=fixtures.append,
    )
    scenario_index, world = next(
        (index, item) for index, item in enumerate(worlds) if item.family == "abandoned_then_resumed_work"
    )
    fixture = fixtures[scenario_index]
    action_positions = sorted(
        (index for index, item in enumerate(world.observations) if " status is " in item.text),
        key=lambda index: world.observations[index].timestamp,
    )
    action_sources = [world.observations[position] for position in action_positions]
    assert len(action_sources) == 4
    task_id = fixture.execution_task_id()
    now = datetime.now(UTC).replace(microsecond=0)
    enrolled = {
        fixture.action_delivery_reference(position): observation.timestamp
        for position, observation in zip(action_positions, action_sources, strict=True)
    }

    class ActionIngressResolver(_ScenarioIngressResolver):
        def resolve(self, host_ingress, server_time):
            source_time = enrolled.get(host_ingress.principal_handle)
            if source_time is None:
                raise AuthenticatedIngressResolutionError("source outside execution enrollment")
            context = super().resolve(host_ingress, server_time)
            scopes = RequiredOutcomeScopeSet.create(tenant_partition_id="scenario-tenant", scopes=(f"task:{task_id}",))
            return context.model_copy(update={
                "required_outcome_scopes": scopes, "current_authorized_scopes": scopes,
                "semantic_source_authority": AuthenticatedSemanticSourceAuthority(
                    authority_class="authenticated_participant",
                    authenticated_provenance_class="authenticated_participant",
                    governing_principal_id="scenario-principal",
                    policy_revision="directory-checkpoint-ownership-trust-v1", provenance_digest="1" * 64,
                ),
                "semantic_source_interval": AuthenticatedSemanticSourceInterval(
                    start=source_time, end=None, authority_basis="authenticated_external_interval",
                    provenance_digest="2" * 64, policy_revision="directory-checkpoint-ownership-trust-v1",
                ),
            })

    class NoRemoteEgress:
        def current(self, **kwargs):
            raise AssertionError(f"local action must not request egress: {kwargs}")

    def no_sdk(**_kwargs):
        raise AssertionError("local action unexpectedly constructed the provider client")

    release, release_digest = build_directory_checkpoint_release(
        now=now, watermark_store=FileTraceabilityReleaseWatermarkStore(tmp_path / "watermark"),
    )
    lifecycle = decode_typed_value(decode_artifact(release.lifecycle_artifact).canonical_value_bytes)
    built = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=built.payloads, enabled=True)
    evidence_body = {
        "coordinate": profile.coordinate.model_dump(mode="python"),
        "signed_release_digest": profile.verification_digest,
        "bootstrap_anchor_digest": profile.artifacts.profile_manifest.component_root_digest,
        "external_root_digest": release.verifier_material.bootstrap_profile_trust_anchor_digest,
        "active_lifecycle_snapshot_digest": lifecycle["lifecycle_root_digest"],
        "lifecycle_state": "active", "trust_domain": "scenario_test", "verified_at": now,
    }
    evidence = HostVerifiedBootstrapReleaseEvidence(
        **evidence_body,
        evidence_digest=sha256(
            b"memorii.semantic_ingestion.host_verified_bootstrap_release_evidence.v1\0"
            + encode_typed_value(evidence_body),
        ).hexdigest(),
    )
    ingress_resolver = ActionIngressResolver()
    material = HostVerifiedBootstrapMaterial(
        artifact_payloads=built.payloads, release_evidence=evidence, authenticated_ingress_resolver=ingress_resolver,
        profile_enabled=True, trust_domain="scenario_test",
    )
    registry = _registry_configuration(tmp_path, complete=True)
    target, _, _ = _signed_package(tmp_path, monkeypatch, verify_configured_typed_value_registry_history(registry))
    egress = NoRemoteEgress()
    normalization = build_directory_checkpoint_normalization(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle()),
        egress_policy=egress, sources=(), sdk_factory=no_sdk, authorization_is_current=lambda: True,
        now_provider=lambda: now, governed_branch_actions=True,
    )
    capability = BuiltInLocalHostSemanticIngestionCapability(
        bootstrap_material_presentation=HostBootstrapMaterialPresentation(material=material, authentication_proof=b""),
        authorization_bytes=b"", authorization_verifier=None, policy_provider=normalization.policy_provider,
        current_bootstrap_release_verifier=None, typed_value_registry_configuration=registry,
        observation_activation_target_configuration=target,
    )
    key = Ed25519PrivateKey.generate()
    store = tmp_path / "branch-store"
    assertion = DiagnosticActivationAssertion(
        purpose="directory_checkpoint", wheel_sha256="d" * 64, fixture_sha256="2" * 64, storage_path=str(store),
        target_manifest_sha256=target.selected_manifest_sha256, release_digest=release_digest,
        profile_manifest_digest=profile.artifacts.profile_manifest.profile_digest,
        profile_verification_digest=profile.verification_digest, bootstrap_evidence_digest=evidence.evidence_digest,
        issued_at=now - timedelta(seconds=1), expires_at=now + timedelta(minutes=30),
        signing_key_reference="launcher", signature="0" * 128,
    )
    assertion = assertion.model_copy(update={"signature": key.sign(assertion.signing_preimage()).hex()})
    authority = DiagnosticCheckpointAuthority(
        assertion_bytes=assertion.model_dump_json().encode(),
        public_keys={"launcher": key.public_key().public_bytes_raw()}, verified_wheel_sha256="d" * 64,
        verified_fixture_sha256="2" * 64, storage_path=store, release=release,
    )

    scope = MemoryScope(task_id=task_id)

    def build_graph_reader(provider: ProviderMemoryService):
        runtime = provider._composed_semantic_runtime
        assert runtime is not None and runtime.atomic_store is not None
        history, activation = runtime.typed_value_registry_history, runtime.observation_activation_target
        assert history is not None and activation is not None
        limits = runtime.atomic_store._observation_artifact_limits

        def emit(value):
            return emit_registered_observation_artifact(
                value, schema_id=type(value).__name__, history=history, publication=activation.publication, limits=limits,
            ).value

        context = emit(AuthenticatedGraphObservationContext(
            principal_subject_id="scenario-principal", tenant_partition_id="scenario-tenant",
            authorized_scope_set_digest="a" * 64, authentication_session_id="action-scope", context_digest="0" * 64,
        ))
        page_policy = emit(GraphObservationPagePolicySnapshot(
            policy_revision="test-page-policy", minimum_total_page_size=1, maximum_total_page_size=100,
            cursor_schema_version=1, snapshot_maximum_age=timedelta(minutes=5), policy_digest="0" * 64,
        ))
        decision = emit(GraphObservationAuthorizationDecision(
            kind="authorized", authorized_scope_identity="task-scope", policy_revision="test-policy",
            page_policy_revision=page_policy.policy_revision, page_policy_digest=page_policy.policy_digest,
            expires_at=now + timedelta(minutes=5), decision_digest="0" * 64,
        ))
        read_key = Ed25519PrivateKey.generate()
        return build_host_graph_observation_runtime(
            revoked_view=empty_revoked_view(), memory_plane=provider._memory_plane, atomic_store=runtime.atomic_store,
            registry_history=history, activation_target=activation, now_provider=lambda: now,
            configuration=ProtectedGraphObservationConfiguration(
                context_resolver=_FixedContextResolver(context), authorizer=_GrantingAuthorizer(decision, page_policy, scope),
                cursor_signing_key=read_key, cursor_verification_key=TrustedTypedValueArtifactVerificationKey(
                    read_key.public_key().public_bytes_raw(),
                ),
                reader_limits=limits, retention_budget=ObservationRetentionBudget(
                    maximum_stream_records=1000, maximum_snapshot_bytes=10_000_000, maximum_retained_snapshots=10,
                    maximum_retained_bytes=40_000_000, maximum_tenant_snapshots=10, maximum_tenant_bytes=40_000_000,
                ),
            ),
        )

    def open_writer():
        return open_directory_checkpoint_writer(
            authority=authority, capability=replace(
                capability, source_normalization_host_bundle_builder=normalization.new_normalization_builder(),
            ),
            now_provider=lambda: now, egress_policy=egress, source_verifier=OwnershipSourceVerifier(lambda *_: None),
            graph_observation_runtime_factory=build_graph_reader,
        )

    def enroll_action(position, observation):
        assert position in action_positions
        assert runtime_observation(world.observations[position]) == observation
        reference = fixture.action_delivery_reference(position)
        ingress = AuthenticatedHostIngress(
            provider_identity="scenario-test-host", principal_handle=reference, session_handle="action-scope", received_at=now,
        )
        delivery = DeliveryIdentity.create(ingress_resolver.resolve(ingress, now).delivery_principal_binding, reference)
        return NativeActionDelivery(ingress=ingress, delivery=delivery, task_id=task_id)

    def unexpected_access(*_args):
        raise AssertionError("native execution intake accessed an unrelated host boundary")

    last_action = enroll_action(action_positions[-1], runtime_observation(action_sources[-1]))
    host_ingress, ref = last_action.ingress, last_action.delivery.normalized_delivery_id.value

    def graph_request(source_ids, graph):
        return GraphObservationRequest(
            scope_constraint=scope,
            cohort_selector=GraphObservationCohortSelector(
                seed_source_ids=tuple(sorted(source_ids)), seed_operation_ids=(), include_referenced_boundary_entities=True,
            ),
            view="current", expected_graph_revision=graph.graph.graph_revision,
            expected_observation_revision=graph.observation.head.observation_revision,
            valid_at=None, system_as_of=now, total_page_size=100, cursor=None,
        )

    writer = open_writer()
    intake = NativeCertificationSession(scenario_index, NativeSessionAccess(
        provider=writer, fixture=fixture, observe_source=unexpected_access, directory_connector=unexpected_access,
        admit_action=enroll_action, graph_requests=lambda sources, graph: ((host_ingress, graph_request(sources, graph)),),
        ownership_access=unexpected_access,
        continuation_access=lambda _: NativeContinuationAccess(ingress=host_ingress, task_scope=scope),
        extraction_attempts=normalization.attempts,
    ))
    source_ids = []
    for index, (position, observation) in enumerate(zip(action_positions, action_sources, strict=True)):
        visible = runtime_observation(observation)
        action = enroll_action(position, visible)
        accepted = intake.ingest(position, visible)
        source_id, = accepted.source_ids
        assert source_id == f"semantic_ingestion:source:{action.delivery.delivery_key_digest}"
        assert accepted.action_task_id == task_id and accepted.provider_dispatches == ()
        terminal, = accepted.verified_extraction_terminals
        assert terminal.canonical_source_result.canonical_source_result.final_status == "fully_committed"
        source_ids.append(source_id)
        rows = writer._semantic_atomic_store.graph_state_snapshot().records
        action_rows = [row for row in rows if row.payload.record_kind == "action_revision"]
        assert len(action_rows) == index + 1, accepted
    assert normalization.attempts() == ()

    checkpoint = world.checkpoints[0]
    checkpoint_request = runtime_read_request(checkpoint)
    native_read = intake.read_checkpoint(checkpoint_request)
    assert native_read.composition_failures == ()
    native_selection = native_read.structural_evidence
    assert native_selection is not None and native_read.retrieval_decision == native_selection.decision
    native_graph = intake.graph_snapshot()
    provider_evidence = intake.provider_evidence()
    assert len(provider_evidence.terminals) == len(action_sources)
    assert provider_evidence.extraction_attempts == () and provider_evidence.pending == ()

    writer = open_writer()
    runtime = writer._composed_semantic_runtime
    assert runtime is not None and runtime.atomic_store is not None
    plane = writer._memory_plane
    before_replay = plane.read_write_snapshot()
    replayed = writer.sync_event(
        operation=ProviderOperation.CHAT_USER_TURN, content=action_sources[-1].text,
        operation_id=ref, task_id=task_id, timestamp=action_sources[-1].timestamp, authenticated_host_ingress=host_ingress,
    )
    assert replayed.transcript_ids == [source_ids[-1]]
    assert plane.read_write_snapshot() == before_replay
    revision, records = plane.read_write_snapshot()
    detached = runtime.atomic_store.read_detached_observation_authority(
        write_revision=revision, records=records, snapshot_created_at=now,
    )
    request = graph_request(source_ids, detached)
    continuation = writer.resolve_execution_continuation(
        host_ingress=host_ingress, task_scope=scope, cohort_selector=request.cohort_selector,
        expected_graph_revision=detached.graph.graph_revision,
        expected_observation_revision=detached.observation.head.observation_revision,
        reference_time=checkpoint.timestamp,
    )
    assert isinstance(continuation, ScopedExecutionContinuation), continuation
    assert continuation.decision.status is ContinuationResolutionStatus.RESOLVED
    assert continuation.selected_action is not None
    assert continuation.selected_action.source_ids == (source_ids[-1],)
    assert len(continuation.supporting_action_revision_ids) == 2
    citation, = continuation.selected_citations
    text = action_sources[-1].text
    span = citation.source_span.projection_span
    assert (span.start, span.end) == (0, len(text))
    assert citation.source_id == source_ids[-1]
    page = writer.observe_graph(host_ingress=host_ingress, request=request)
    assert isinstance(page, GraphObservationPage) and page.next_cursor is None
    branch_actions = {
        action.payload.source_ids[0]: action.payload
        for action in page.records if isinstance(action, ActionRevisionStreamRecord)
    }
    assert {
        source: branch_actions[source].action_state for source in source_ids
    } == dict(zip(source_ids, ("started", "blocked", "started", "in_progress"), strict=True))
    assert continuation.work_state is not None
    abandoned = branch_actions[source_ids[1]]
    assert abandoned.execution_branch_id == branch_actions[source_ids[0]].execution_branch_id
    assert abandoned.execution_branch_id in continuation.work_state.suppressed_branch_ids
    assert abandoned.action_revision_id not in continuation.supporting_action_revision_ids

    reopened_graph = native_graph_snapshot(pages=(page,), authority=detached, reference_time=checkpoint.timestamp)
    assert {item.node_id: item for item in native_graph.nodes} == {item.node_id: item for item in reopened_graph.nodes}
    assert {item.edge_id: item for item in native_graph.edges} == {item.edge_id: item for item in reopened_graph.edges}
    selection = select_native_execution_checkpoint(checkpoint_request, reopened_graph, continuation=continuation)
    assert selection == native_selection
    assert native_selection.next_action == "Continue Atlas Cleanup Branch B"
    source_events = dict(zip(source_ids, (source.event_id for source in action_sources), strict=True))
    rows = graph_items_from_snapshot(scenario_id=world.scenario_id, snapshot=native_graph, source_id_to_event_id=source_events)
    assert not rows.validation_errors
    projection = project_runtime_checkpoint(
        scenario=world, checkpoint=checkpoint, graph_snapshot=native_graph, graph_items=rows.items,
        source_id_to_event_id=source_events, retrieval_decision=native_selection.decision,
    )
    assert projection.output.rejection_citation_event_ids == [action_sources[1].event_id]
    output = project_native_structural_checkpoint(
        scenario=world, checkpoint=checkpoint, projection=projection, selection=native_selection, source_only_ids=set(),
    )
    assert output is not None and output.next_action == native_selection.next_action
    evaluation = judge_sim_checkpoint(scenario=world, checkpoint=checkpoint, output=output)
    assert evaluation.verdict == JudgeVerdict.PASS, evaluation
    assert projection.semantic_comparison is not None and projection.semantic_comparison.passed, projection.semantic_comparison

    before_unknown = writer._semantic_atomic_store.graph_state_snapshot()
    unknown_ref = "scope-action:unknown-predecessor"
    unknown_time = action_sources[-1].timestamp + timedelta(seconds=1)
    enrolled[unknown_ref] = unknown_time
    unknown_ingress = host_ingress.model_copy(update={"principal_handle": unknown_ref})
    unknown = writer.sync_event(
        operation=ProviderOperation.CHAT_USER_TURN, content="Unallocated Branch status is in_progress.",
        operation_id=unknown_ref, task_id=task_id, timestamp=unknown_time, authenticated_host_ingress=unknown_ingress,
    )
    assert len(unknown.transcript_ids) == 1
    after_unknown = writer._semantic_atomic_store.graph_state_snapshot()
    assert after_unknown.graph_revision == before_unknown.graph_revision
    assert after_unknown.records == before_unknown.records
    assert normalization.attempts() == ()

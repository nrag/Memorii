import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from memorii.core.benchmark.calibration.policy import DEFAULT_LIVE_CERTIFICATION_POLICY
from memorii.core.benchmark.directory_checkpoint_authority import (
    DiagnosticActivationAssertion,
    DiagnosticCheckpointAuthority,
    open_directory_checkpoint_writer,
)
from memorii.core.benchmark.directory_checkpoint_transport import (
    DirectoryCheckpointEgressSource,
    build_directory_checkpoint_normalization,
)
from memorii.core.benchmark.memory_evolution_sim.generation import generate_memory_evolution_sim_scenarios
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
    HostBootstrapMaterialPresentation,
    HostVerifiedBootstrapMaterial,
    HostVerifiedBootstrapReleaseEvidence,
)
from memorii.core.memory_evolution.directory_source import (
    DirectoryToolCompletionV1,
    HostObservedSourceV1,
    OwnershipSourceDenied,
    OwnershipSourceEnrollment,
    OwnershipSourceVerifier,
    OwnershipSubjectMentionV1,
    OwnershipSubjectV1,
    VerifiedOwnershipSource,
    ownership_assertion_spans,
)
from memorii.core.memory_evolution.graph_records import AliasRevision, EntityRevision, RelationRevision, TypeEvidence
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedHostIngress,
    AuthenticatedSemanticEgressGovernance,
    AuthenticatedSemanticSourceAuthority,
    AuthenticatedSemanticSourceInterval,
    DeliveryIdentity,
    decode_artifact,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.memory_evolution.source_admission import step_one_source_digest
from memorii.core.memory_evolution.typed_value_registry_configuration import (
    verify_configured_typed_value_registry_history,
)
from memorii.core.provider.catalog_read_workflow import CatalogReadHostRequest
from memorii.core.provider.directory_read import RankedOwnershipEvidenceRequestV1
from memorii.core.provider.service import OwnershipEvidenceReadIngress
from memorii.core.scoped_context.authority import InProcessScopedReadAuthority, ScopedNamespaceGrantRow
from memorii.core.semantic_ingestion.capability import BuiltInLocalHostSemanticIngestionCapability
from memorii.core.semantic_ingestion.catalog_authority import (
    AuthenticatedPrincipalAgent,
    CatalogOwnerVisibilityGrant,
    FactScopeGrant,
    ResolvedStructuredSubmissionAuthority,
    SourceScopeGrant,
    StructuredFactReadAuthority,
    ThreePredicateSeedCatalogAuthorityRepository,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.egress import ProviderEgressBinding, ProviderEgressDecision
from memorii.core.semantic_ingestion.openai_responses_project_assertions import OPENAI_PROJECT_ASSERTIONS_MODEL
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.domain.enums import MemoryDomain
from memorii.tools.semantic_ingestion_acceptance_watermark_store import FileTraceabilityReleaseWatermarkStore
from tests.fixtures.semantic_ingestion.directory_checkpoint_release import build_directory_checkpoint_release
from tests.integration.test_observation_ledger_activation import _registry_configuration
from tests.unit.core.benchmark.test_directory_checkpoint_authority import _DirectoryIngressResolver
from tests.unit.core.memory_evolution.test_observation_activation_configuration import _signed_package


@pytest.mark.parametrize(("family", "whole_runner"), (
    pytest.param("entity_split", False, id="entity_split"),
    pytest.param("entity_definition_before_role_claims", False, id="entity_definition"),
    pytest.param("entity_alias_merge_and_relink", False, id="entity_alias"),
    pytest.param("same_entity_vocabulary_different_role", False, id="same_entity"),
    pytest.param("entity_definition_before_role_claims", True, id="full_identity_runner"),
))
def test_original_identity_sources_write_native_scope_and_citations(tmp_path, monkeypatch, family, whole_runner):
    now = datetime.now(UTC).replace(microsecond=0)
    policy = DEFAULT_LIVE_CERTIFICATION_POLICY
    fixtures = []
    worlds = generate_memory_evolution_sim_scenarios(
        seed=19, profile=policy.profile, scenario_count=policy.scenarios_per_replicate,
        min_events=policy.minimum_events, max_events=policy.maximum_events, noise_rate=policy.noise_rate,
        on_directory_fixture=fixtures.append,
    )
    world, fixture = next((world, fixture) for world, fixture in zip(worlds, fixtures, strict=True)
                          if world.family == family)
    project = fixture.invocation().source
    project_definition = next(source for source in fixture.sources if "alias" in world.observations[source.observation_index].text
                              or "also" in world.observations[source.observation_index].text)
    service_definition, = (source for source in fixture.sources if source.subject_kind == "service")
    host = _DirectoryIngressResolver()
    source_times = {
        entry.delivery_reference: world.observations[entry.observation_index].timestamp
        for entry in fixture.sources
    }

    class Resolver:
        def resolve(self, ingress, server_time):
            context = host.resolve(ingress, server_time)
            role = "enrolled_directory" if ingress.principal_handle == project.delivery_reference else "authenticated_participant"
            return context.model_copy(update={
                "semantic_source_authority": AuthenticatedSemanticSourceAuthority(
                    authority_class=role, authenticated_provenance_class=role,
                    governing_principal_id=context.delivery_principal_binding.principal_subject_id,
                    policy_revision="directory-checkpoint-ownership-trust-v1", provenance_digest="1" * 64,
                ),
                "semantic_source_interval": AuthenticatedSemanticSourceInterval(
                    start=source_times[ingress.principal_handle], end=None, authority_basis="authenticated_external_interval",
                    provenance_digest="2" * 64, policy_revision="directory-checkpoint-ownership-trust-v1",
                ),
                "semantic_egress_governance": AuthenticatedSemanticEgressGovernance(
                    classification="scenario_test", provider="openai", model=OPENAI_PROJECT_ASSERTIONS_MODEL,
                    region="test", retention_mode="fixture", training_use=False,
                ),
            })

    decisions = {}
    response_by_text = {}
    egress_sources = []

    class FixtureEgress:
        def current(self, *, binding, at):
            decision = decisions.get(binding)
            return decision if decision is not None and at < decision.expires_at else None

    def sdk_factory(**kwargs):
        assert kwargs["max_retries"] == 0

        def create(**request):
            text = request["input"][1]["content"][0]["text"]
            return SimpleNamespace(output_text=response_by_text[text], model=OPENAI_PROJECT_ASSERTIONS_MODEL)

        return SimpleNamespace(responses=SimpleNamespace(create=create))

    egress = FixtureEgress()
    release, release_digest = build_directory_checkpoint_release(
        now=now, watermark_store=FileTraceabilityReleaseWatermarkStore(tmp_path / "watermark")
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
        "lifecycle_state": "active",
        "trust_domain": "scenario_test",
        "verified_at": now,
    }
    evidence = HostVerifiedBootstrapReleaseEvidence(
        **evidence_body,
        evidence_digest=sha256(b"memorii.semantic_ingestion.host_verified_bootstrap_release_evidence.v1\0"
                               + encode_typed_value(evidence_body)).hexdigest(),
    )
    material = HostVerifiedBootstrapMaterial(
        artifact_payloads=built.payloads, release_evidence=evidence, authenticated_ingress_resolver=Resolver(),
        profile_enabled=True, trust_domain="scenario_test",
    )
    registry = _registry_configuration(tmp_path, complete=True)
    target, _, _ = _signed_package(tmp_path, monkeypatch, verify_configured_typed_value_registry_history(registry))
    key = Ed25519PrivateKey.generate()
    fixture_digest = sha256(fixture.model_dump_json().encode()).hexdigest()
    path = tmp_path / "store"
    assertion = DiagnosticActivationAssertion(
        purpose="directory_checkpoint", wheel_sha256="d" * 64, fixture_sha256=fixture_digest, storage_path=str(path),
        target_manifest_sha256=target.selected_manifest_sha256, release_digest=release_digest,
        profile_manifest_digest=profile.artifacts.profile_manifest.profile_digest,
        profile_verification_digest=profile.verification_digest, bootstrap_evidence_digest=evidence.evidence_digest,
        issued_at=now - timedelta(seconds=1), expires_at=now + timedelta(minutes=30), signing_key_reference="launcher",
        signature="0" * 128,
    )
    assertion = assertion.model_copy(update={"signature": key.sign(assertion.signing_preimage()).hex()})
    authority = DiagnosticCheckpointAuthority(
        assertion_bytes=assertion.model_dump_json().encode(), public_keys={"launcher": key.public_key().public_bytes_raw()},
        verified_wheel_sha256="d" * 64, verified_fixture_sha256=fixture_digest, storage_path=path, release=release,
    )
    enrollments = {}
    source_key = Ed25519PrivateKey.generate()
    verifier = OwnershipSourceVerifier(lambda enrollment_id, _context, _at: enrollments.get(enrollment_id))
    def prepare(coordinate):
        text = world.observations[coordinate.observation_index].text
        ingress = AuthenticatedHostIngress(
            provider_identity="scenario-test-host", principal_handle=coordinate.delivery_reference,
            session_handle="session", received_at=now,
        )
        context = Resolver().resolve(ingress, now)
        subject = OwnershipSubjectV1(
            connector_namespace="org_directory", tenant_partition_id=context.delivery_principal_binding.tenant_partition_id,
            fact_scope="fact:directory", kind=coordinate.subject_kind, external_id=coordinate.external_subject_reference,
        )
        mention = OwnershipSubjectMentionV1(subject=subject, start=coordinate.subject_start,
                                            end=coordinate.subject_start + len(coordinate.subject_quote), quote=coordinate.subject_quote)
        parent = None
        if coordinate == service_definition and family == "entity_split":
            start = text.index(project.subject_quote)
            parent = OwnershipSubjectMentionV1(
                subject=subject.model_copy(update={"kind": "project", "external_id": project.external_subject_reference}),
                start=start, end=start + len(project.subject_quote), quote=project.subject_quote,
            )
        kind = (
            "directory_tool_completion" if coordinate.invocation_reference is not None
            else "anonymous_report" if coordinate.modality == "third_party_claim"
            else "participant_assertion"
        )
        enrollment = OwnershipSourceEnrollment(
            enrollment_id=coordinate.delivery_reference, connector_namespace=subject.connector_namespace,
            fact_scope=subject.fact_scope, delivery_principal_binding_digest=context.delivery_principal_binding.binding_digest,
            required_scope_set_digest=context.required_outcome_scopes.required_scope_set_digest, public_key=source_key.public_key(),
            allowed_kinds=frozenset({kind}), valid_from=now - timedelta(seconds=1),
            expires_at=now + timedelta(minutes=30),
        )
        enrollments[enrollment.enrollment_id] = enrollment
        original = text.encode()
        common = dict(
            enrollment_id=enrollment.enrollment_id,
            delivery_identity=DeliveryIdentity.create(context.delivery_principal_binding, coordinate.delivery_reference),
            retained_message_reference=coordinate.delivery_reference, source_time=coordinate.timestamp,
            content_digest=sha256(original).hexdigest(), required_scope_set_digest=enrollment.required_scope_set_digest,
            subject=mention, signature="0" * 128,
        )
        proof = (
            DirectoryToolCompletionV1(kind=kind, invocation_reference=coordinate.invocation_reference, **common)
            if coordinate.invocation_reference is not None
            else HostObservedSourceV1(kind=kind, split_from_project=parent, **common)
        )
        signed = proof.model_copy(update={"signature": source_key.sign(proof.signed_bytes()).hex()})
        if parent is not None:
            moved = parent.model_copy(update={"start": parent.start + 1, "end": parent.end + 1})
            swapped = proof.model_copy(update={"split_from_project": moved})
            swapped = swapped.model_copy(update={"signature": source_key.sign(swapped.signed_bytes()).hex()})
            with pytest.raises(OwnershipSourceDenied, match="authenticated project statement"):
                verifier.verify(proof=swapped, original_bytes=original, ingress=context, server_time=now)
        else:
            legacy_wire = signed.model_dump(mode="python", exclude={"signature", "split_from_project"})
            assert signed.signed_bytes().endswith(encode_typed_value(legacy_wire))
        anchors = ownership_assertion_spans(VerifiedOwnershipSource(signed, text))
        if anchors is not None:
            source_id = f"semantic_ingestion:source:{signed.delivery_identity.delivery_key_digest}"
            assert context.semantic_egress_governance is not None
            binding = ProviderEgressBinding(
                tenant_id=subject.tenant_partition_id, source_id=source_id, segment_id="segment-0",
                source_digest=step_one_source_digest(
                    source_id=source_id, delivery_key_digest=signed.delivery_identity.delivery_key_digest, original_text=text,
                ),
                **context.semantic_egress_governance.model_dump(mode="python"),
            )
            decisions[binding] = ProviderEgressDecision.create(
                binding=binding, policy_id=signed.delivery_identity.delivery_key_digest, policy_revision=1,
                policy_fingerprint="3" * 64, expires_at=now + timedelta(minutes=30),
            )
            egress_sources.append(DirectoryCheckpointEgressSource(binding, original, context.delivery_principal_binding.binding_digest))
            response_by_text[text] = json.dumps({"abstained": False, "candidates": [{
                "predicate_id": "project_owner", "assertion_quote": text, "subject_quote": mention.quote,
                "predicate_anchor_quote": text[slice(*anchors.predicate)],
                "value_quote": text[slice(*anchors.owner)],
            }]})
        return signed, original, ingress

    prepared = [(source, prepare(source)) for source in sorted(fixture.sources, key=lambda item: item.timestamp)]
    normalization = build_directory_checkpoint_normalization(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle()),
        egress_policy=egress, sources=tuple(egress_sources), sdk_factory=sdk_factory, authorization_is_current=lambda: True,
        now_provider=lambda: now, governed_entity_statements=True,
    )
    capability = BuiltInLocalHostSemanticIngestionCapability(
        bootstrap_material_presentation=HostBootstrapMaterialPresentation(material=material, authentication_proof=b""),
        authorization_bytes=b"", authorization_verifier=None,  # type: ignore[arg-type]
        current_bootstrap_release_verifier=None, policy_provider=normalization.policy_provider,
        source_normalization_host_bundle_builder=normalization.new_normalization_builder(),
        typed_value_registry_configuration=registry, observation_activation_target_configuration=target,
    )
    reads = InProcessScopedReadAuthority(now_provider=lambda: now)
    authenticated = AuthenticatedPrincipalAgent(principal_id="scenario-principal", agent_id="scenario-agent")
    catalog = ThreePredicateSeedCatalogAuthorityRepository().resolve_base()
    fact_grant = FactScopeGrant(grant_id="entity-owner-fact", grant_version=1, fact_scope="fact:directory", authenticated=authenticated)
    visibility = CatalogOwnerVisibilityGrant(
        grant_id="entity-owner-visibility", grant_version=1, catalog_scope=catalog.catalog_scope,
        authenticated=authenticated, purpose="visibility_status",
    )
    read_requests = []

    def provision(service):
        service.ensure_catalog_seed_genesis()
        service.provision_structured_submission_authority(authority=ResolvedStructuredSubmissionAuthority(
            authenticated=authenticated, source_grant=SourceScopeGrant(
                grant_id="entity-owner-source", grant_version=1, source_scope="task:scenario-task", authenticated=authenticated,
            ), fact_grant=fact_grant, catalog_visibility_grant=visibility, catalog=catalog,
        ))
        read_requests.append(CatalogReadHostRequest(
            reads.provision(
                host_task_id="scenario-task", host_state_id="entity-owner-checkpoint",
                rows=(ScopedNamespaceGrantRow(
                    domain=MemoryDomain.SEMANTIC, user_id=authenticated.principal_id, agent_id=authenticated.agent_id,
                ),),
                expires_at=now + timedelta(minutes=30),
                structured_fact_read_authorities=(StructuredFactReadAuthority(
                    authenticated=authenticated, fact_grant=fact_grant, catalog_visibility_grant=visibility,
                ),),
            ), "scenario-task", "entity-owner-checkpoint", "scenario-tenant", "scenario-session",
            authenticated, "fact:directory", lambda: True,
        ))

    def open_writer(*, fresh, graph_factory=None):
        return open_directory_checkpoint_writer(
            authority=authority, capability=replace(capability, source_normalization_host_bundle_builder=normalization.new_normalization_builder()),
            now_provider=lambda: now, source_verifier=verifier, egress_policy=egress, governed_entity_statements=True,
            report_policy_digest=normalization.policy_digest, scoped_read_authority=reads,
            ownership_trust_policy=normalization.policy_provider.arbitration_bundle.trust_policy,
            provision_scoped_read=provision if fresh else None,
            graph_observation_runtime_factory=graph_factory,
        )

    if whole_runner:
        service = open_writer(fresh=True, graph_factory=lambda service: _protected_graph_observer(service, now))
        _assert_full_identity_runner(service, prepared, world, fixture, project, read_requests[0], normalization.attempts, now)
        return
    service = open_writer(fresh=True)
    source_ids = {}
    for coordinate, (proof, original, ingress) in prepared:
        submit = service.submit_tool_result if isinstance(proof, DirectoryToolCompletionV1) else service.submit_observed_source
        result = submit(proof=proof, original_bytes=original, authenticated_host_ingress=ingress)
        source_id, = result.transcript_ids
        source_ids[coordinate.observation_index] = source_id
    project_id = source_ids[project_definition.observation_index]
    service_id = source_ids[service_definition.observation_index]
    directory_id = source_ids[project.observation_index]
    service = open_writer(fresh=False)
    materialized = service._semantic_atomic_store.semantic_replay_state().materialized_records
    bare = tuple(row.record for row in materialized)
    types = {row.asserted_type: row for row in bare if isinstance(row, TypeEvidence)}
    assert set(types) == {"ProjectId", "ServiceId"}
    assert types["ProjectId"].source_evidence[0].source_id == project_id
    assert types["ServiceId"].source_evidence[0].source_id == service_id
    alias, = (row for row in bare if isinstance(row, AliasRevision) and row.normalized_alias_key == "atlas")
    assert alias.source_evidence[0].source_id == project_id
    splits = tuple(row for row in bare if isinstance(row, RelationRevision) and row.predicate_id == "split_from")
    owner, = (row for row in bare if isinstance(row, RelationRevision) and row.predicate_id == "service_owner")
    assert {row.logical_entity_id for row in bare if isinstance(row, EntityRevision) and row.lifecycle == "active"}.issuperset(
        {owner.subject_logical_entity_id, alias.logical_entity_id}
    )
    assert owner.subject_logical_entity_id != alias.logical_entity_id
    assert len(normalization.attempts()) == len(response_by_text) == 2
    if family == "entity_split":
        split, = splits
        assert owner.subject_logical_entity_id == split.subject_logical_entity_id
        assert split.object_logical_entity_id == alias.logical_entity_id
    else:
        assert splits == ()
    # The graph cohort contains committed native producers. The note and the
    # anonymous report have independently retained source-only evidence.
    source_events = {source_id: world.observations[index].event_id for index, source_id in source_ids.items()}
    source_only_ids = {
        source_ids[coordinate.observation_index] for coordinate, _ in prepared
        if coordinate.modality in {"quoted_or_pasted", "third_party_claim"}
    }
    directory_proof, directory_body, directory_ingress = next(
        row for coordinate, row in prepared if coordinate == project
    )
    ranked = service.retrieve_context(
        RankedOwnershipEvidenceRequestV1(subject=directory_proof.subject.subject, reference_time=world.checkpoints[-1].timestamp),
        opaque_host_ingress=OwnershipEvidenceReadIngress(directory_ingress, read_requests[0]),
    )
    assert ranked.status == "selected", ranked
    assert ranked.selected is not None
    assert ranked.selected.source_id == directory_id and ranked.selected.quote.encode() == directory_body
    assert all(report.source_id in source_only_ids for report in ranked.reports)
    assert len(ranked.reports) == sum(coordinate.modality == "third_party_claim" for coordinate, _ in prepared)
    _assert_protected_identity_reads(service, source_events, source_only_ids, world, ranked, now)


def _graph_scope():
    from memorii.core.memory_evolution.models import MemoryScope

    # Use the separately granted user/session/task axes from authenticated ingress.
    return MemoryScope(user_id="scenario-user", session_id="scenario-session", task_id="scenario-task")


def _protected_graph_request(sources, authority, now):
    from memorii.core.memory_evolution.graph_observation_contracts import GraphObservationCohortSelector
    from memorii.core.memory_evolution.graph_observation_public_contracts import GraphObservationRequest

    return GraphObservationRequest(
        scope_constraint=_graph_scope(), cohort_selector=GraphObservationCohortSelector(
            seed_source_ids=tuple(sorted(sources)), seed_operation_ids=(), include_referenced_boundary_entities=True,
        ),
        expected_graph_revision=authority.graph.graph_revision,
        expected_observation_revision=authority.observation.head.observation_revision,
        view="current", valid_at=None, system_as_of=now, total_page_size=100, cursor=None,
    )


def _protected_graph_observer(service, now):
    from memorii.core.memory_evolution.graph_observation_host import (
        ProtectedGraphObservationConfiguration,
        build_host_graph_observation_runtime,
    )
    from memorii.core.memory_evolution.graph_observation_paging import ObservationRetentionBudget
    from memorii.core.memory_evolution.graph_observation_public_contracts import (
        AuthenticatedGraphObservationContext,
        GraphObservationAuthorizationDecision,
        GraphObservationPagePolicySnapshot,
    )
    from memorii.core.memory_evolution.observation_activation_runtime import emit_registered_observation_artifact
    from memorii.core.memory_evolution.typed_value_artifact_integrity import TrustedTypedValueArtifactVerificationKey
    from memorii.core.storage_administration.revoked_identity_view import empty_revoked_view
    from tests.integration.test_composed_graph_observation_service import _FixedContextResolver, _GrantingAuthorizer

    semantic = service._composed_semantic_runtime
    store = service._semantic_atomic_store
    plane = service._memory_plane
    def emit(value):
        return emit_registered_observation_artifact(
            value, schema_id=type(value).__name__, history=semantic.typed_value_registry_history,
            publication=semantic.observation_activation_target.publication, limits=store._observation_artifact_limits,
        ).value

    context = emit(AuthenticatedGraphObservationContext(
        principal_subject_id="scenario-principal", tenant_partition_id="scenario-tenant",
        authorized_scope_set_digest="a" * 64, authentication_session_id="entity-read", context_digest="b" * 64,
    ))
    policy = emit(GraphObservationPagePolicySnapshot(
        policy_revision="entity-test", minimum_total_page_size=1, maximum_total_page_size=100,
        cursor_schema_version=1, snapshot_maximum_age=timedelta(minutes=5), policy_digest="0" * 64,
    ))
    decision = emit(GraphObservationAuthorizationDecision(
        kind="authorized", authorized_scope_identity="source-backed-entities",
        policy_revision="entity-test", page_policy_revision=policy.policy_revision, page_policy_digest=policy.policy_digest,
        expires_at=now + timedelta(minutes=1), decision_digest="c" * 64,
    ))
    key = Ed25519PrivateKey.generate()
    return build_host_graph_observation_runtime(
        configuration=ProtectedGraphObservationConfiguration(
            context_resolver=_FixedContextResolver(context), authorizer=_GrantingAuthorizer(decision, policy, _graph_scope()),
            cursor_signing_key=key, cursor_verification_key=TrustedTypedValueArtifactVerificationKey(key.public_key().public_bytes_raw()),
            reader_limits=store._observation_artifact_limits,
            retention_budget=ObservationRetentionBudget(
                maximum_stream_records=1000, maximum_snapshot_bytes=10_000_000, maximum_retained_snapshots=2,
                maximum_retained_bytes=20_000_000, maximum_tenant_snapshots=2, maximum_tenant_bytes=20_000_000,
            ),
        ),
        memory_plane=plane, atomic_store=store, registry_history=semantic.typed_value_registry_history,
        activation_target=semantic.observation_activation_target, now_provider=lambda: now, revoked_view=empty_revoked_view(),
    )


def _assert_protected_identity_reads(service, source_events, source_only_ids, world, ranked, now):
    from memorii.core.benchmark.memory_evolution_runtime.checkpoint_projection import project_runtime_checkpoint
    from memorii.core.benchmark.memory_evolution_runtime.graph_items import graph_items_from_snapshot
    from memorii.core.benchmark.memory_evolution_runtime.native_checkpoint import select_native_identity_checkpoint
    from memorii.core.benchmark.memory_evolution_runtime.native_checkpoint_projection import (
        project_native_structural_checkpoint,
    )
    from memorii.core.benchmark.memory_evolution_runtime.native_graph import native_graph_snapshot
    from memorii.core.benchmark.memory_evolution_runtime.runtime_session import runtime_read_request
    from memorii.core.benchmark.memory_evolution_sim.judges import judge_sim_checkpoint
    from memorii.core.benchmark.memory_evolution_sim.schemas import JudgeVerdict
    from memorii.core.memory_evolution.graph_observation_public_contracts import GraphObservationPage

    write_revision, records = service._memory_plane.read_write_snapshot()
    authority = service._semantic_atomic_store.read_detached_observation_authority(
        write_revision=write_revision, records=records, snapshot_created_at=now,
    )
    reader = _protected_graph_observer(service, now)
    request = _protected_graph_request(set(source_events) - source_only_ids, authority, now)
    pages = []
    seen_cursors = set()
    ingress = object()
    while True:
        page = reader.observe_graph(host_ingress=ingress, request=request)
        assert isinstance(page, GraphObservationPage), page
        pages.append(page)
        if page.next_cursor is None:
            break
        assert page.next_cursor not in seen_cursors
        seen_cursors.add(page.next_cursor)
        request = request.model_copy(update={"cursor": page.next_cursor})
    for checkpoint in world.checkpoints:
        snapshot = native_graph_snapshot(pages=tuple(pages), authority=authority, reference_time=checkpoint.timestamp)
        selected = select_native_identity_checkpoint(runtime_read_request(checkpoint), snapshot, ranked_project=ranked)
        assert selected is not None, (
            checkpoint.query_or_task,
            ranked.selected,
            [(node.node_id, node.label, node.lifecycle_state.value, node.properties) for node in snapshot.nodes],
            [(edge.edge_type.value, edge.source_node_id, edge.target_node_id) for edge in snapshot.edges],
        )
        graph_items = graph_items_from_snapshot(
            scenario_id=world.scenario_id, snapshot=snapshot, source_id_to_event_id=source_events,
        )
        assert not graph_items.validation_errors, graph_items.validation_errors
        projection = project_runtime_checkpoint(
            scenario=world, checkpoint=checkpoint, graph_snapshot=snapshot, graph_items=graph_items.items,
            source_id_to_event_id=source_events, retrieval_decision=selected.decision,
        )
        output = project_native_structural_checkpoint(
            scenario=world, checkpoint=checkpoint, projection=projection, selection=selected, source_only_ids=source_only_ids,
        )
        assert output is not None, checkpoint.query_or_task
        assert set(output.supporting_citation_event_ids) == set(checkpoint.expected_citation_event_ids), output
        assert projection.semantic_comparison is not None and projection.semantic_comparison.passed, (
            checkpoint.query_or_task, projection.semantic_comparison,
        )
        judged = judge_sim_checkpoint(scenario=world, checkpoint=checkpoint, output=output)
        assert judged.verdict is JudgeVerdict.PASS, judged.model_dump()


def _assert_full_identity_runner(service, prepared, world, fixture, project, read_request, attempts, now):
    from memorii.core.benchmark.governed_provider_evidence import collect_measured_provider_evidence
    from memorii.core.benchmark.memory_evolution_runtime.native_session import (
        NativeCertificationSession,
        NativeSessionAccess,
    )
    from memorii.core.benchmark.memory_evolution_runtime.runner import run_runtime_scenarios
    from memorii.core.benchmark.memory_evolution_sim.schemas import JudgeVerdict
    from memorii.core.prompts.registry import default_prompt_root

    delivered = {source.delivery_reference: coordinates for source, coordinates in prepared}
    directory_proof, directory_bytes, directory_ingress = delivered[project.delivery_reference]

    def observe_source(source, raw):
        proof, original, ingress = delivered[source.delivery_reference]
        assert raw == original
        return proof, ingress

    def directory_connector(external_id):
        assert external_id == project.external_subject_reference
        return directory_bytes

    def ownership_access(_request, subject):
        assert subject == directory_proof.subject.subject
        return OwnershipEvidenceReadIngress(directory_ingress, read_request)

    native = NativeCertificationSession(0, NativeSessionAccess(
        provider=service, fixture=fixture, observe_source=observe_source,
        directory_connector=directory_connector, admit_action=lambda _position, _observation: None,
        graph_requests=lambda sources, authority: ((directory_ingress, _protected_graph_request(sources, authority, now)),),
        ownership_access=ownership_access, continuation_access=lambda _request: None, extraction_attempts=attempts,
    ))
    result = run_runtime_scenarios(
        scenarios=[world], mode="rule", dry_run=True, allow_live=False, prompt_root=default_prompt_root(),
        session_factory=lambda: native,
    )
    assert len(result.ingestion_prefix_audits) == len(world.observations)
    failed = [row.model_dump() for row in result.ingestion_prefix_audits if not row.passed]
    assert not failed, failed
    assert not result.runtime_failures, result.runtime_failures
    assert all(judge.verdict is JudgeVerdict.PASS for judge in result.judge_rows), result.judge_rows
    evidence = collect_measured_provider_evidence((native.provider_evidence(),))
    assert len(evidence.dispatches) == len(attempts()) == 2
    assert result.governed_receipts is not None
    result.governed_receipts.verify_checkpoint_order(
        (world.scenario_id,), tuple((world.scenario_id, checkpoint.checkpoint_id) for checkpoint in world.checkpoints),
    )
    evidence.verify_runtime_receipts(result.governed_receipts)

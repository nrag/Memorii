import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from memorii.core.benchmark.calibration.policy import DEFAULT_LIVE_CERTIFICATION_POLICY
from memorii.core.benchmark.directory_checkpoint import (
    DirectoryCheckpointRuntimeInputs,
    _authored_project_alias,
    _Delivery,
    _observe_verified_prefix,
    _Replay,
    directory_checkpoint_fixture,
    resolve_governed_ownership_query,
    run_directory_checkpoint,
)
from memorii.core.benchmark.directory_checkpoint_authority import (
    DiagnosticActivationAssertion,
    DiagnosticCheckpointAuthority,
    open_directory_checkpoint_writer,
)
from memorii.core.benchmark.directory_checkpoint_transport import (
    DirectoryCheckpointEgressSource,
    build_directory_checkpoint_normalization,
)
from memorii.core.benchmark.memory_evolution_runtime.governed_ownership import (
    GovernedOwnershipRead,
    OwnershipIntake,
    evaluate_governed_ownership_scenario,
)
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import (
    DirectoryFixtureInputs,
    TaskScopedOwnershipFixtureSource,
)
from memorii.core.benchmark.memory_evolution_sim.generation import generate_memory_evolution_sim_scenarios
from memorii.core.benchmark.memory_evolution_sim.schemas import JudgeVerdict
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
    HostBootstrapMaterialPresentation,
    HostVerifiedBootstrapMaterial,
    HostVerifiedBootstrapReleaseEvidence,
)
from memorii.core.memory_evolution.deployment_authorization import Ed25519DeploymentAuthorizationKeyring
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
    read_ownership_source,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedHostIngress,
    AuthenticatedSemanticEgressGovernance,
    AuthenticatedSemanticSourceAuthority,
    AuthenticatedSemanticSourceInterval,
    DeliveryIdentity,
    RequiredOutcomeScopeSet,
    decode_artifact,
    decode_typed_value,
    encode_typed_value,
)
from memorii.core.memory_evolution.source_admission import step_one_source_digest
from memorii.core.memory_evolution.typed_value_registry_configuration import (
    verify_configured_typed_value_registry_history,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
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
from memorii.core.semantic_ingestion.current_bootstrap_v3_lanes import CurrentBootstrapV3InstalledLanes
from memorii.core.semantic_ingestion.egress import ProviderEgressBinding, ProviderEgressDecision
from memorii.core.semantic_ingestion.openai_responses_project_assertions import OPENAI_PROJECT_ASSERTIONS_MODEL
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.domain.enums import MemoryDomain
from memorii.tools.semantic_ingestion_acceptance_watermark_store import FileTraceabilityReleaseWatermarkStore
from tests.fixtures.semantic_ingestion.directory_checkpoint_release import build_directory_checkpoint_release
from tests.fixtures.semantic_ingestion.scenario_fixture_authority import (
    _ScenarioIngressResolver,
    _ScenarioPolicyProvider,
)
from tests.integration.test_observation_ledger_activation import _registry_configuration
from tests.unit.core.memory_evolution.test_observation_activation_configuration import _signed_package


class _DirectoryIngressResolver(_ScenarioIngressResolver):
    def __init__(self, task_scope: str | None = None):
        self.task_scope = task_scope

    def resolve(self, host_ingress, server_time):
        context = super().resolve(host_ingress, server_time)
        current = context.current_authorized_scopes
        task_scopes = (self.task_scope,) if self.task_scope is not None else ()
        return context.model_copy(update={
            "required_outcome_scopes": RequiredOutcomeScopeSet.create(
                tenant_partition_id=current.tenant_partition_id, scopes=(*current.scopes, *task_scopes),
            ),
            "current_authorized_scopes": RequiredOutcomeScopeSet.create(
                tenant_partition_id=current.tenant_partition_id,
                scopes=(*current.scopes, "fact:directory", *task_scopes),
            ),
        })


def test_diagnostic_assertion_binds_every_coordinate_and_rejects_before_store_open(tmp_path):
    now = datetime(2029, 1, 1, tzinfo=UTC)
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    assertion = DiagnosticActivationAssertion(
        purpose="directory_checkpoint",
        wheel_sha256="1" * 64,
        fixture_sha256="2" * 64,
        storage_path=str(tmp_path / "store"),
        target_manifest_sha256="3" * 64,
        release_digest="4" * 64,
        profile_manifest_digest="5" * 64,
        profile_verification_digest="6" * 64,
        bootstrap_evidence_digest="7" * 64,
        issued_at=now,
        expires_at=now + timedelta(hours=1),
        signing_key_reference="launcher",
        signature="0" * 128,
    )
    assertion = assertion.model_copy(update={"signature": private_key.sign(assertion.signing_preimage()).hex()})
    keyring = Ed25519DeploymentAuthorizationKeyring({"launcher": public_key})
    assert keyring.verify(
        signing_key_reference="launcher", preimage=assertion.signing_preimage(), signature=assertion.signature
    )
    tampered = assertion.model_copy(update={"storage_path": str(tmp_path / "other")})
    assert not keyring.verify(
        signing_key_reference="launcher", preimage=tampered.signing_preimage(), signature=tampered.signature
    )

    authority = DiagnosticCheckpointAuthority(
        assertion_bytes=tampered.model_dump_json().encode(),
        public_keys={"launcher": public_key},
        verified_wheel_sha256="1" * 64,
        verified_fixture_sha256="2" * 64,
        storage_path=tmp_path / "other",
        release=None,  # type: ignore[arg-type]
    )
    with pytest.raises(ValueError, match="signature"):
        open_directory_checkpoint_writer(authority=authority, capability=None, now_provider=lambda: now)  # type: ignore[arg-type]
    assert not authority.storage_path.exists()


@pytest.mark.parametrize("introduction", (
    "Atlas Billing Migration is a project also called Atlas.",
    "The Atlas Billing Migration project is also known as Atlas.",
    "Atlas is an alias for the Atlas Billing Migration project.",
))
def test_original_question_resolves_from_authenticated_alias_without_confusing_service(introduction):
    fixture, observations = directory_checkpoint_fixture()
    now = datetime(2031, 5, 18, 9, tzinfo=UTC)
    ingress = AuthenticatedHostIngress(
        provider_identity="scenario-test-host", principal_handle="host", session_handle="session", received_at=now,
    )
    context = _DirectoryIngressResolver().resolve(ingress, now)
    deliveries = []
    for source in fixture.sources:
        if source.invocation_reference is not None or source.modality == "third_party_claim":
            continue
        subject = OwnershipSubjectV1(
            connector_namespace="org_directory", tenant_partition_id="scenario-tenant", fact_scope="fact:directory",
            kind=source.subject_kind, external_id=source.external_subject_reference,
        )
        original = observations[source.observation_index].text
        is_introduction = "also known as" in original
        raw = (introduction if is_introduction else original).encode("utf-8")
        subject_start = introduction.index(source.subject_quote) if is_introduction else source.subject_start
        proof = HostObservedSourceV1(
            kind="participant_assertion", enrollment_id="enrollment",
            delivery_identity=DeliveryIdentity.create(context.delivery_principal_binding, source.delivery_reference),
            retained_message_reference=source.delivery_reference, source_time=source.timestamp,
            content_digest=sha256(raw).hexdigest(), required_scope_set_digest=context.required_outcome_scopes.required_scope_set_digest,
            subject=OwnershipSubjectMentionV1(subject=subject, start=subject_start,
                                              end=subject_start + len(source.subject_quote), quote=source.subject_quote),
            signature="0" * 128,
        )
        if is_introduction:
            assert _authored_project_alias(proof, raw) == "Atlas"
            assert _authored_project_alias(proof, raw.replace(b"Atlas", b"Alter")) is None
        deliveries.append((proof, raw))
    resolved = resolve_governed_ownership_query(
        "Which Atlas migration owner should be trusted today?", reference_time=now, language="en", sources=deliveries,
    )
    assert resolved is not None
    assert resolved.subject.external_id == fixture.invocation().source.external_subject_reference
    assert resolve_governed_ownership_query(
        "Which Atlas Platform Service owner should be trusted today?", reference_time=now, language="en", sources=deliveries,
    ) is None


@pytest.mark.parametrize("configured_release", (False, True), ids=("stock", "configured-luna"))
def test_signed_diagnostic_writer_startup_reopens_and_rejects_expired_authority(tmp_path, monkeypatch, configured_release):
    now = datetime.now(UTC).replace(microsecond=0)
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
        evidence_digest=sha256(
            b"memorii.semantic_ingestion.host_verified_bootstrap_release_evidence.v1\0"
            + encode_typed_value(evidence_body)
        ).hexdigest(),
    )
    material = HostVerifiedBootstrapMaterial(
        artifact_payloads=built.payloads,
        release_evidence=evidence,
        authenticated_ingress_resolver=_DirectoryIngressResolver(),
        profile_enabled=True,
        trust_domain="scenario_test",
    )
    registry = _registry_configuration(tmp_path, complete=True)
    target, _, _ = _signed_package(tmp_path, monkeypatch, verify_configured_typed_value_registry_history(registry))
    capability = BuiltInLocalHostSemanticIngestionCapability(
        bootstrap_material_presentation=HostBootstrapMaterialPresentation(material=material, authentication_proof=b""),
        authorization_bytes=b"",
        authorization_verifier=None,  # type: ignore[arg-type]
        policy_provider=_ScenarioPolicyProvider(),
        current_bootstrap_release_verifier=None,
        typed_value_registry_configuration=registry,
        observation_activation_target_configuration=target,
    )
    key = Ed25519PrivateKey.generate()
    assertion = DiagnosticActivationAssertion(
        purpose="directory_checkpoint",
        wheel_sha256="d" * 64,
        fixture_sha256="2" * 64,
        storage_path=str(tmp_path / "store"),
        target_manifest_sha256=target.selected_manifest_sha256,
        release_digest=release_digest,
        profile_manifest_digest=profile.artifacts.profile_manifest.profile_digest,
        profile_verification_digest=profile.verification_digest,
        bootstrap_evidence_digest=evidence.evidence_digest,
        issued_at=now - timedelta(seconds=1),
        expires_at=now + timedelta(minutes=30),
        signing_key_reference="launcher",
        signature="0" * 128,
    )
    assertion = assertion.model_copy(update={"signature": key.sign(assertion.signing_preimage()).hex()})
    authority = DiagnosticCheckpointAuthority(
        assertion_bytes=assertion.model_dump_json().encode(),
        public_keys={"launcher": key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)},
        verified_wheel_sha256="d" * 64,
        verified_fixture_sha256="2" * 64,
        storage_path=tmp_path / "store",
        release=release,
    )
    clock = [now]
    first = open_directory_checkpoint_writer(authority=authority, capability=capability, now_provider=lambda: clock[0])
    activated = first.activate_observation_ledger()
    assert activated.activation_digest is not None
    reopened = open_directory_checkpoint_writer(
        authority=authority, capability=capability, now_provider=lambda: clock[0]
    )
    assert reopened.activate_observation_ledger() == activated
    clock[0] = now + timedelta(minutes=31)
    with pytest.raises(ValueError, match="not current"):
        reopened.activate_observation_ledger()
    with pytest.raises(ValueError, match="not current"):
        open_directory_checkpoint_writer(authority=authority, capability=capability, now_provider=lambda: clock[0])
    invalid_path = tmp_path / "bad-release-store"
    invalid_assertion = assertion.model_copy(update={"storage_path": str(invalid_path)})
    invalid_assertion = invalid_assertion.model_copy(
        update={"signature": key.sign(invalid_assertion.signing_preimage()).hex()}
    )
    invalid_authority = replace(
        authority,
        assertion_bytes=invalid_assertion.model_dump_json().encode(),
        storage_path=invalid_path,
        release=replace(release, lifecycle_artifact=b"invalid"),
    )
    with pytest.raises(ValueError, match="release authorization"):
        open_directory_checkpoint_writer(authority=invalid_authority, capability=capability, now_provider=lambda: now)
    assert not invalid_path.exists()

    fixture, observations = directory_checkpoint_fixture()
    fixture_digest = sha256(fixture.model_dump_json().encode("utf-8")).hexdigest()
    invocation = fixture.invocation()
    coordinate = invocation.source
    fixture_key = Ed25519PrivateKey.generate()
    source_key = Ed25519PrivateKey.generate()
    ingress = AuthenticatedHostIngress(
        provider_identity="scenario-test-host", principal_handle="host", session_handle="session", received_at=now
    )
    context = material.authenticated_ingress_resolver.resolve(ingress, now)
    subject = OwnershipSubjectV1(
        connector_namespace="org_directory",
        tenant_partition_id=context.delivery_principal_binding.tenant_partition_id,
        fact_scope="fact:directory",
        kind=coordinate.subject_kind,
        external_id=coordinate.external_subject_reference,
    )
    enrollment = OwnershipSourceEnrollment(
        enrollment_id="directory-enrollment",
        connector_namespace=subject.connector_namespace,
        fact_scope=subject.fact_scope,
        delivery_principal_binding_digest=context.delivery_principal_binding.binding_digest,
        required_scope_set_digest=context.required_outcome_scopes.required_scope_set_digest,
        allowed_kinds=frozenset({"directory_tool_completion"}),
        public_key=source_key.public_key(),
        valid_from=now - timedelta(minutes=1),
        expires_at=now + timedelta(minutes=30),
    )
    source_verifier = OwnershipSourceVerifier(
        lambda enrollment_id, current, server_time: enrollment if enrollment_id == enrollment.enrollment_id else None
    )

    def observe_source(source, raw):
        proof = DirectoryToolCompletionV1(
            enrollment_id=enrollment.enrollment_id,
            delivery_identity=DeliveryIdentity.create(context.delivery_principal_binding, source.delivery_reference),
            retained_message_reference="directory-result",
            source_time=source.timestamp,
            content_digest=sha256(raw).hexdigest(),
            required_scope_set_digest=context.required_outcome_scopes.required_scope_set_digest,
            subject=OwnershipSubjectMentionV1(
                subject=subject,
                start=source.subject_start,
                end=source.subject_start + len(source.subject_quote),
                quote=source.subject_quote,
            ),
            invocation_reference=source.invocation_reference,
            signature="0" * 128,
        )
        return proof.model_copy(update={"signature": source_key.sign(proof.signed_bytes()).hex()}), ingress

    result_bytes = observations[coordinate.observation_index].text.encode("utf-8")
    signed_proof, signed_ingress = observe_source(coordinate, result_bytes)
    unscoped = _ScenarioIngressResolver().resolve(signed_ingress, now)
    with pytest.raises(OwnershipSourceDenied, match="authority is unavailable"):
        source_verifier.verify(proof=signed_proof, original_bytes=result_bytes, ingress=unscoped, server_time=now)
    authority_root = tmp_path / "authority-root"
    authority_root.mkdir()
    path = tmp_path / "checkpoint-store"
    checkpoint_assertion = assertion.model_copy(update={"fixture_sha256": fixture_digest, "storage_path": str(path)})
    checkpoint_assertion = checkpoint_assertion.model_copy(
        update={"signature": key.sign(checkpoint_assertion.signing_preimage()).hex()}
    )
    checkpoint_authority = replace(
        authority,
        assertion_bytes=checkpoint_assertion.model_dump_json().encode(),
        verified_fixture_sha256=fixture_digest,
        storage_path=path,
    )
    runtime = DirectoryCheckpointRuntimeInputs(
        authority=checkpoint_authority,
        authority_root=authority_root,
        capability=capability,
        source_verifier=source_verifier,
        observe_source=observe_source,
        fixture_receipt=invocation.issue_receipt(fixture_key),
        fixture_enrollment_key=fixture_key.public_key(),
        directory_connector=lambda subject_id: (
            result_bytes if subject_id == coordinate.external_subject_reference else b""
        ),
        now_provider=lambda: now,
    )
    with pytest.raises(ValueError, match="path binding"):
        run_directory_checkpoint(storage_root=tmp_path / "wrong-path", authority_root=authority_root, inputs=runtime)
    assert not path.exists()
    result = run_directory_checkpoint(storage_root=path, authority_root=authority_root, inputs=runtime)
    assert result["status"] == "directory_admission_verified"
    assert result["source_digest"] == coordinate.content_digest
    assert result["release_qualification"] is False
    _, retained = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path)).read_write_snapshot()
    saved = [record for record in retained if record.memory_id == result["source_id"]]
    assert len(saved) == 1
    assert saved[0].text.encode("utf-8") == result_bytes
    bad_path = tmp_path / "bad-bytes-store"
    bad_assertion = checkpoint_assertion.model_copy(update={"storage_path": str(bad_path)})
    bad_assertion = bad_assertion.model_copy(update={"signature": key.sign(bad_assertion.signing_preimage()).hex()})
    bad_runtime = replace(
        runtime,
        authority=replace(
            checkpoint_authority, assertion_bytes=bad_assertion.model_dump_json().encode(), storage_path=bad_path
        ),
        directory_connector=lambda subject_id: b"substituted result",
    )
    with pytest.raises(ValueError, match="different result"):
        run_directory_checkpoint(storage_root=bad_path, authority_root=authority_root, inputs=bad_runtime)

    fixtures: list[DirectoryFixtureInputs] = []
    policy = DEFAULT_LIVE_CERTIFICATION_POLICY
    scenarios = generate_memory_evolution_sim_scenarios(
        seed=19, profile=policy.profile, scenario_count=policy.scenarios_per_replicate,
        min_events=policy.minimum_events, max_events=policy.maximum_events, noise_rate=policy.noise_rate,
        on_directory_fixture=fixtures.append,
    )
    scoped_fixture, scoped_world = fixtures[5], scenarios[5]
    scope, = (source for source in scoped_fixture.sources if isinstance(source, TaskScopedOwnershipFixtureSource))
    scoped_observation = scoped_world.observations[scope.observation_index]
    scoped_raw = scoped_observation.text.encode("utf-8")
    scoped_resolver = _DirectoryIngressResolver(scope.fact_scope)
    scoped_context = scoped_resolver.resolve(ingress, now)
    scoped_subject = subject.model_copy(update={
        "fact_scope": scope.fact_scope, "external_id": scope.external_subject_reference,
    })
    global_subject = scoped_subject.model_copy(update={"fact_scope": "fact:directory"})
    assert scoped_subject.task_id == scope.task_id
    assert global_subject.task_id is None and global_subject.binding_digest() != scoped_subject.binding_digest()
    scoped_enrollment = replace(
        enrollment,
        enrollment_id="incident-enrollment",
        fact_scope=scope.fact_scope,
        required_scope_set_digest=scoped_context.required_outcome_scopes.required_scope_set_digest,
        allowed_kinds=frozenset({"participant_assertion"}),
        observed_task_reference=scope.observed_task_reference,
    )
    scoped_proof = HostObservedSourceV1(
        enrollment_id=scoped_enrollment.enrollment_id,
        delivery_identity=DeliveryIdentity.create(scoped_context.delivery_principal_binding, scope.delivery_reference),
        retained_message_reference="incident-assignment",
        source_time=scope.timestamp,
        content_digest=scope.content_digest,
        required_scope_set_digest=scoped_context.required_outcome_scopes.required_scope_set_digest,
        subject=OwnershipSubjectMentionV1(
            subject=scoped_subject, start=scope.subject_start,
            end=scope.subject_start + len(scope.subject_quote), quote=scope.subject_quote,
        ),
        kind="participant_assertion",
        signature="0" * 128,
    )
    scoped_proof = scoped_proof.model_copy(update={"signature": source_key.sign(scoped_proof.signed_bytes()).hex()})
    scoped_verifier = OwnershipSourceVerifier(lambda _id, _current, _at: scoped_enrollment)
    text = scoped_verifier.verify(proof=scoped_proof, original_bytes=scoped_raw, ingress=scoped_context, server_time=now)
    spans = ownership_assertion_spans(VerifiedOwnershipSource(scoped_proof, text))
    assert spans is not None and text[slice(*spans.predicate)] == "owner"
    owner_text = text.removesuffix(" temporarily; this assignment is task-local.").rsplit(" owner is ", 1)[1]
    assert text[slice(*spans.owner)] == owner_text
    wrong_task = OwnershipSourceVerifier(
        lambda _id, _current, _at: replace(scoped_enrollment, observed_task_reference="different-incident")
    )
    with pytest.raises(OwnershipSourceDenied, match="outside its authenticated task"):
        wrong_task.verify(proof=scoped_proof, original_bytes=scoped_raw, ingress=scoped_context, server_time=now)
    without_required_task = scoped_context.model_copy(update={"required_outcome_scopes": context.required_outcome_scopes})
    unbound = scoped_proof.model_copy(update={
        "required_scope_set_digest": context.required_outcome_scopes.required_scope_set_digest,
    })
    unbound = unbound.model_copy(update={"signature": source_key.sign(unbound.signed_bytes()).hex()})
    with pytest.raises(OwnershipSourceDenied, match="authority is unavailable"):
        scoped_verifier.verify(proof=unbound, original_bytes=scoped_raw, ingress=without_required_task, server_time=now)
    global_proof = unbound.model_copy(update={"subject": unbound.subject.model_copy(update={"subject": global_subject})})
    global_proof = global_proof.model_copy(update={"signature": source_key.sign(global_proof.signed_bytes()).hex()})
    global_verifier = OwnershipSourceVerifier(lambda _id, _current, _at: replace(
        scoped_enrollment, fact_scope="fact:directory",
        required_scope_set_digest=context.required_outcome_scopes.required_scope_set_digest,
    ))
    with pytest.raises(OwnershipSourceDenied, match="outside its authenticated task"):
        global_verifier.verify(proof=global_proof, original_bytes=scoped_raw, ingress=context, server_time=now)

    scoped_path = tmp_path / "incident-store"
    scoped_digest = sha256(scoped_fixture.model_dump_json().encode("utf-8")).hexdigest()
    scoped_assertion = assertion.model_copy(update={"storage_path": str(scoped_path), "fixture_sha256": scoped_digest})
    scoped_assertion = scoped_assertion.model_copy(update={"signature": key.sign(scoped_assertion.signing_preimage()).hex()})
    scoped_authority = replace(
        authority, assertion_bytes=scoped_assertion.model_dump_json().encode(),
        verified_fixture_sha256=scoped_digest, storage_path=scoped_path,
    )
    scoped_capability = replace(capability, bootstrap_material_presentation=HostBootstrapMaterialPresentation(
        material=replace(material, authenticated_ingress_resolver=scoped_resolver), authentication_proof=b"",
    ))
    for _ in range(2):
        scoped_writer = open_directory_checkpoint_writer(
            authority=scoped_authority, capability=scoped_capability, now_provider=lambda: now,
            source_verifier=scoped_verifier, source_only=True,
        )
        scoped_admission = scoped_writer.submit_observed_source(
            proof=scoped_proof, original_bytes=scoped_raw, authenticated_host_ingress=ingress,
        )
        retained_id, = scoped_admission.transcript_ids
        _, retained = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(scoped_path)).read_write_snapshot()
        committed_source, = (record for record in retained if record.memory_id == retained_id)
        assert committed_source.text == scoped_observation.text and committed_source.task_id == scope.task_id
        assert read_ownership_source(committed_source) == scoped_proof

    directory_coordinate = scoped_fixture.invocation().source
    directory_observation = scoped_world.observations[directory_coordinate.observation_index]
    directory_bytes = directory_observation.text.encode("utf-8")
    directory_proof, directory_ingress = observe_source(directory_coordinate, directory_bytes)
    directory_proof = directory_proof.model_copy(update={
        "subject": directory_proof.subject.model_copy(update={"subject": global_subject}),
    })
    directory_proof = directory_proof.model_copy(update={"signature": source_key.sign(directory_proof.signed_bytes()).hex()})
    directory_ingress = directory_ingress.model_copy(update={"principal_handle": "directory-tool"})
    incident_ingress = ingress.model_copy(update={"principal_handle": "incident-observer"})
    extraction_model = "gpt-6-luna" if configured_release else OPENAI_PROJECT_ASSERTIONS_MODEL

    class RankedIngressResolver:
        def resolve(self, host_ingress, server_time):
            is_incident = host_ingress == incident_ingress
            resolver = scoped_resolver if is_incident else _DirectoryIngressResolver()
            selected = scoped_proof if is_incident else directory_proof
            ctx = resolver.resolve(host_ingress, server_time)
            role = "authenticated_participant" if is_incident else "enrolled_directory"
            return ctx.model_copy(update={
                "semantic_source_authority": AuthenticatedSemanticSourceAuthority(
                    authority_class=role, authenticated_provenance_class=role,
                    governing_principal_id=ctx.delivery_principal_binding.principal_subject_id,
                    policy_revision="directory-checkpoint-ownership-trust-v1", provenance_digest="1" * 64,
                ),
                "semantic_source_interval": AuthenticatedSemanticSourceInterval(
                    start=selected.source_time, end=None, authority_basis="authenticated_external_interval",
                    provenance_digest="2" * 64, policy_revision="directory-checkpoint-ownership-trust-v1",
                ),
                "semantic_egress_governance": AuthenticatedSemanticEgressGovernance(
                    classification="scenario_test", provider="openai", model=extraction_model,
                    region="test", retention_mode="fixture", training_use=False,
                ),
            })

    ranked_resolver = RankedIngressResolver()
    policy_by_binding: dict[tuple[str, str], ProviderEgressDecision] = {}
    response_by_text: dict[str, str] = {}
    expected_owners: dict[str, str] = {}
    permitted_sources: list[DirectoryCheckpointEgressSource] = []
    for proof, raw, input_ingress in (
        (directory_proof, directory_bytes, directory_ingress), (scoped_proof, scoped_raw, incident_ingress),
    ):
        exact_text = raw.decode("utf-8")
        source_id = f"semantic_ingestion:source:{proof.delivery_identity.delivery_key_digest}"
        current_context = ranked_resolver.resolve(input_ingress, now)
        assert current_context.semantic_egress_governance is not None
        binding = ProviderEgressBinding(
            source_id=source_id, segment_id="segment-0", tenant_id=scoped_subject.tenant_partition_id,
            source_digest=step_one_source_digest(
                source_id=source_id, delivery_key_digest=proof.delivery_identity.delivery_key_digest,
                original_text=exact_text,
            ),
            **current_context.semantic_egress_governance.model_dump(mode="python"),
        )
        policy_by_binding[(binding.source_id, binding.source_digest)] = ProviderEgressDecision.create(
            binding=binding, policy_id=proof.delivery_identity.delivery_key_digest, policy_revision=1,
            policy_fingerprint="3" * 64, expires_at=now + timedelta(minutes=30),
        )
        permitted_sources.append(DirectoryCheckpointEgressSource(
            binding, raw, current_context.delivery_principal_binding.binding_digest,
        ))
        anchors = ownership_assertion_spans(VerifiedOwnershipSource(proof, exact_text))
        assert anchors is not None
        owner = exact_text[slice(*anchors.owner)]
        expected_owners[proof.subject.subject.fact_scope] = owner
        assertion_quote = exact_text[len(proof.subject.quote) + 1:] if proof == scoped_proof else exact_text
        response_by_text[exact_text] = json.dumps({"abstained": False, "candidates": [{
            "predicate_id": "project_owner", "assertion_quote": assertion_quote, "subject_quote": proof.subject.quote,
            "predicate_anchor_quote": exact_text[slice(*anchors.predicate)], "value_quote": owner,
        }]})

    class Egress:
        def current(self, *, binding, at):
            decision = policy_by_binding.get((binding.source_id, binding.source_digest))
            return decision if decision is not None and decision.binding == binding and at < decision.expires_at else None

    def sdk_factory(*, api_key, timeout, max_retries):
        assert max_retries == 0

        def create(**kwargs):
            text = kwargs["input"][1]["content"][0]["text"]
            assert kwargs["model"] == extraction_model
            return SimpleNamespace(output_text=response_by_text[text], model=extraction_model)

        return SimpleNamespace(responses=SimpleNamespace(create=create))

    egress = Egress()
    stock_policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    resource_policy = (
        stock_policy.for_extraction_model(extraction_model, release_sha256="9" * 64)
        if configured_release else stock_policy
    )
    normalization = build_directory_checkpoint_normalization(
        resource_policy=resource_policy,
        egress_policy=egress, sources=tuple(permitted_sources), sdk_factory=sdk_factory,
        authorization_is_current=lambda: True, now_provider=lambda: now,
    )
    ranked_path = tmp_path / "ranked-incident-store"
    ranked_assertion = scoped_assertion.model_copy(update={"storage_path": str(ranked_path)})
    ranked_assertion = ranked_assertion.model_copy(update={"signature": key.sign(ranked_assertion.signing_preimage()).hex()})
    ranked_authority = replace(scoped_authority, assertion_bytes=ranked_assertion.model_dump_json().encode(), storage_path=ranked_path)
    reads = InProcessScopedReadAuthority(now_provider=lambda: now)
    authenticated = AuthenticatedPrincipalAgent(principal_id="scenario-principal", agent_id="scenario-agent")
    catalog = ThreePredicateSeedCatalogAuthorityRepository().resolve_base()
    fact_grants = {
        value: FactScopeGrant(grant_id=f"scoped-owner-{value}", grant_version=1, fact_scope=value, authenticated=authenticated)
        for value in (global_subject.fact_scope, scope.fact_scope)
    }
    enrollments = {entry.enrollment_id: entry for entry in (enrollment, scoped_enrollment)}
    scoped_read_requests = {}

    def provision(service):
        service.ensure_catalog_seed_genesis()
        for subject, caller_task in ((global_subject, "scenario-task"), (scoped_subject, scope.task_id)):
            fact_grant = fact_grants[subject.fact_scope]
            visibility = CatalogOwnerVisibilityGrant(
                grant_id=f"scoped-owner-catalog-{caller_task}", grant_version=1, catalog_scope=catalog.catalog_scope,
                authenticated=authenticated, purpose="visibility_status",
            )
            source_grant = SourceScopeGrant(
                grant_id=f"scoped-owner-source-{caller_task}", grant_version=1,
                source_scope=f"task:{caller_task}", authenticated=authenticated,
            )
            service.provision_structured_submission_authority(authority=ResolvedStructuredSubmissionAuthority(
                authenticated=authenticated, source_grant=source_grant, fact_grant=fact_grant,
                catalog_visibility_grant=visibility, catalog=catalog,
            ))
            handle = reads.provision(
                host_task_id=caller_task, host_state_id="scoped-ownership-checkpoint",
                rows=(ScopedNamespaceGrantRow(
                    domain=MemoryDomain.SEMANTIC, user_id=authenticated.principal_id, agent_id=authenticated.agent_id,
                    task_id=subject.task_id,
                ),),
                expires_at=now + timedelta(minutes=30),
                structured_fact_read_authorities=(StructuredFactReadAuthority(
                    authenticated=authenticated, fact_grant=fact_grant, catalog_visibility_grant=visibility,
                ),),
            )
            scoped_read_requests[subject.fact_scope] = CatalogReadHostRequest(
                handle, caller_task, "scoped-ownership-checkpoint", subject.tenant_partition_id,
                "scenario-session", authenticated, subject.fact_scope, lambda: True,
            )

    def open_ranked(*, fresh):
        return open_directory_checkpoint_writer(
            authority=ranked_authority, capability=replace(
                scoped_capability, bootstrap_material_presentation=HostBootstrapMaterialPresentation(
                    material=replace(material, authenticated_ingress_resolver=ranked_resolver), authentication_proof=b"",
                ),
                source_normalization_host_bundle_builder=normalization.new_normalization_builder(),
                policy_provider=normalization.policy_provider,
            ),
            now_provider=lambda: now,
            source_verifier=OwnershipSourceVerifier(lambda selected, _current, _at: enrollments.get(selected)),
            egress_policy=egress, report_policy_digest=normalization.policy_digest, scoped_read_authority=reads,
            ownership_trust_policy=normalization.policy_provider.arbitration_bundle.trust_policy,
            provision_scoped_read=provision if fresh else None,
        )

    ranked_writer = open_ranked(fresh=True)
    active_fingerprint = CurrentBootstrapV3InstalledLanes(resource_policy=resource_policy).proposal_capability_fingerprint
    active_coordinate = ranked_writer._semantic_atomic_store.current_capability_status(active_fingerprint)
    assert active_coordinate is not None and active_coordinate[0].status == "active"
    if configured_release:
        stock_fingerprint = CurrentBootstrapV3InstalledLanes(resource_policy=stock_policy).proposal_capability_fingerprint
        assert ranked_writer._semantic_atomic_store.current_capability_status(stock_fingerprint) is None
    deliveries = []

    class ScopedSession:
        def ingest(self, position, visible):
            if position == directory_coordinate.observation_index:
                assert scoped_fixture.source_at(position, visible) == directory_coordinate
                proof, raw, caller = directory_proof, directory_bytes, directory_ingress
                result = ranked_writer.submit_tool_result(proof=proof, original_bytes=raw, authenticated_host_ingress=caller)
            elif position == scope.observation_index:
                assert scoped_fixture.source_at(position, visible) == scope
                proof, raw, caller = scoped_proof, scoped_raw, incident_ingress
                result = ranked_writer.submit_observed_source(proof=proof, original_bytes=raw, authenticated_host_ingress=caller)
            else:
                return None
            source_id, = result.transcript_ids
            intake = OwnershipIntake(source_id, "ownership_assertion", proof.subject.subject)
            deliveries.append(_Delivery(proof, raw, caller, intake))
            return intake

        def read_checkpoint(self, visible):
            nonlocal ranked_writer
            ranked_writer = open_ranked(fresh=False)
            request = resolve_governed_ownership_query(
                visible.query_or_task, reference_time=visible.reference_time, language=visible.query_language,
                sources=((directory_proof, directory_bytes),),
            )
            assert request is not None and request.subject == global_subject
            result = ranked_writer.retrieve_context(
                request,
                opaque_host_ingress=OwnershipEvidenceReadIngress(directory_ingress, scoped_read_requests[global_subject.fact_scope]),
            )
            journal = JsonlMemoryPlaneStore(ranked_authority.storage_path)
            revision, _ = journal.read_write_snapshot()
            prefix = _observe_verified_prefix(
                _Replay(ranked_writer, journal, revision, normalization.attempts()), deliveries, request.subject, lambda: now,
            )
            return GovernedOwnershipRead(request, result, directory_proof.subject, prefix)

    score, = evaluate_governed_ownership_scenario(scenario=scoped_world, session=ScopedSession())
    global_source_id, incident_source_id = (delivery.intake.source_id for delivery in deliveries)
    assert score.judge.verdict is JudgeVerdict.PASS and not score.issues
    assert score.output.supporting_citation_event_ids == [directory_observation.event_id]
    assert score.observed_prefix is not None
    assert len({claim.subject_logical_entity_id for claim in score.observed_prefix.claims}) == 2
    assert [attempt.source_id for attempt in normalization.attempts()] == [
        global_source_id, incident_source_id, incident_source_id,
    ]
    original_checkpoint, = scoped_world.checkpoints
    reference_time = original_checkpoint.timestamp
    ranked_writer = open_ranked(fresh=False)
    for desired_subject, caller, source_id, original_text in (
        (global_subject, directory_ingress, global_source_id, directory_observation.text),
        (scoped_subject, incident_ingress, incident_source_id, scoped_observation.text),
    ):
        if desired_subject == global_subject:
            request = resolve_governed_ownership_query(
                original_checkpoint.query_or_task, reference_time=reference_time,
                language=original_checkpoint.query_language,
                sources=((directory_proof, directory_bytes),),
            )
            assert request is not None and request.subject == global_subject
        else:
            request = RankedOwnershipEvidenceRequestV1(subject=desired_subject, reference_time=reference_time)
        result = ranked_writer.retrieve_context(
            request,
            opaque_host_ingress=OwnershipEvidenceReadIngress(caller, scoped_read_requests[desired_subject.fact_scope]),
        )
        assert result.status == "selected", (result, normalization.attempts())
        assert result.selected is not None and result.selected.source_id == source_id
        assert result.selected.owner == expected_owners[desired_subject.fact_scope]
        assert result.selected.quote == original_text
        assert result.selected.quote_start == 0 and result.selected.quote_end == len(original_text)
        assert not result.reports
    denied_read = ranked_writer.retrieve_context(
        RankedOwnershipEvidenceRequestV1(subject=scoped_subject, reference_time=reference_time),
        opaque_host_ingress=OwnershipEvidenceReadIngress(directory_ingress, scoped_read_requests[global_subject.fact_scope]),
    )
    assert denied_read.status == "denied" and denied_read.selected is None

    # Reopen the same signed sources through the installed replicate's intake
    # adapter and independently reload the native terminals for its inventory.
    from memorii.core.benchmark.governed_provider_evidence import collect_measured_provider_evidence
    from memorii.core.benchmark.memory_evolution_runtime.native_session import (
        NativeCertificationSession,
        NativeSessionAccess,
    )
    from memorii.core.benchmark.memory_evolution_runtime.runtime_session import runtime_observation

    native_deliveries = {
        directory_coordinate.observation_index: (directory_proof, directory_ingress),
        scope.observation_index: (scoped_proof, incident_ingress),
    }
    native = NativeCertificationSession(0, NativeSessionAccess(
        provider=ranked_writer, fixture=scoped_fixture,
        observe_source=lambda coordinate, _raw: native_deliveries[coordinate.observation_index],
        directory_connector=lambda _subject: directory_bytes,
        admit_action=lambda _position, _observation: None,
        graph_requests=lambda _sources, _state: (),
        ownership_access=lambda _request, _subject: None,
        continuation_access=lambda _request: None,
        extraction_attempts=normalization.attempts,
    ))
    for coordinate, expected in ((directory_coordinate, global_source_id), (scope, incident_source_id)):
        receipt = native.ingest(coordinate.observation_index, runtime_observation(scoped_world.observations[coordinate.observation_index]))
        terminal, = receipt.verified_extraction_terminals
        assert receipt.source_ids == (expected,) and terminal.final_write_identity.source_id == expected
    inventory = collect_measured_provider_evidence((native.provider_evidence(),))
    assert {row.source_id for row in inventory.extraction_terminals} == {global_source_id, incident_source_id}
    assert len(inventory.dispatches) == len(normalization.attempts()) == 3

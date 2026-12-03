from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from memorii.core.benchmark.directory_checkpoint_transport import (
    DirectoryCheckpointEgressSource,
    build_directory_checkpoint_arbitration_policy,
)
from memorii.core.benchmark.live_certification_grants import (
    CertificationActionGrant,
    CertificationContinuationGrant,
    CertificationGraphGrant,
    CertificationScenarioGrantBody,
    CertificationScenarioPorts,
    CertificationSourceGrant,
    SignedCertificationScenarioGrant,
    certification_ports_digest,
    certification_visible_digest,
    issue_scenario_grant,
    verify_scenario_grant,
)
from memorii.core.benchmark.memory_evolution_runtime.native_session import (
    NativeActionDelivery,
    NativeContinuationAccess,
)
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeCheckpointReadRequest,
    RuntimeObservation,
    RuntimeScenarioInputs,
)
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import (
    DirectoryFixtureArchiveEntry,
    DirectoryFixtureInputs,
    DirectoryFixtureSource,
)
from memorii.core.memory_evolution.directory_source import (
    DirectoryToolCompletionV1,
    HostOwnershipIntakeAuthority,
    OwnershipSourceEnrollment,
    OwnershipSourceVerifier,
    OwnershipSubjectMentionV1,
    OwnershipSubjectV1,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedHostIngress,
    AuthenticatedIngressContext,
    AuthenticatedSemanticEgressGovernance,
    DeliveryIdentity,
    DeliveryPrincipalBinding,
    RequiredOutcomeScopeSet,
)
from memorii.core.memory_evolution.models import MemoryScope
from memorii.core.memory_evolution.source_admission import step_one_source_digest
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion.egress import ProviderEgressBinding, ProviderEgressDecision

NOW = datetime(2026, 12, 1, tzinfo=UTC)
MODEL = "gpt-6-luna"
RELEASE_SHA = "a" * 64
EXECUTION_SHA = "b" * 64


@pytest.fixture
def authored():
    fixture_key, source_key, signer_key = (Ed25519PrivateKey.generate() for _ in range(3))
    observation = RuntimeObservation(NOW, "Atlas owner is Alice.", "tool", "tool_result", None, None, None)
    checkpoint = RuntimeCheckpointReadRequest("Who owns Atlas?", NOW, "en", None, None, None, checkpoint_index=0)
    visible = RuntimeScenarioInputs((observation,), (checkpoint,))
    source = DirectoryFixtureSource(
        delivery_reference="directory-delivery", observation_index=0,
        content_digest=sha256(observation.text.encode()).hexdigest(), timestamp=NOW, source_type="tool",
        modality="tool_result", subject_kind="project", external_subject_reference="atlas", subject_start=0,
        subject_quote="Atlas", invocation_reference="directory-invocation",
    )
    fixture = DirectoryFixtureInputs(partition="scenario-a", sources=(source,))
    entry = DirectoryFixtureArchiveEntry(inputs=fixture, receipt=fixture.invocation().issue_receipt(fixture_key))
    ingress = AuthenticatedHostIngress(provider_identity="test-host", principal_handle="test-user", session_handle="session", received_at=NOW)
    principal = DeliveryPrincipalBinding.create(
        principal_subject_id="test-user", tenant_partition_id="tenant-a", provider_identity=ingress.provider_identity,
    )
    scopes = RequiredOutcomeScopeSet.create(tenant_partition_id="tenant-a", scopes=("fact:directory",))
    delivery = DeliveryIdentity.create(principal, source.delivery_reference)
    proof = DirectoryToolCompletionV1(
        enrollment_id="test-enrollment", delivery_identity=delivery, retained_message_reference=source.delivery_reference,
        source_time=NOW, content_digest=source.content_digest, required_scope_set_digest=scopes.required_scope_set_digest,
        subject=OwnershipSubjectMentionV1(
            subject=OwnershipSubjectV1(
                connector_namespace="org_directory", tenant_partition_id="tenant-a", fact_scope="fact:directory",
                kind="project", external_id="atlas",
            ), start=0, end=5, quote="Atlas",
        ), signature="0" * 128, invocation_reference="directory-invocation",
    )
    proof = proof.model_copy(update={"signature": source_key.sign(proof.signed_bytes()).hex()})
    source_id = f"semantic_ingestion:source:{delivery.delivery_key_digest}"
    egress = ProviderEgressBinding(
        tenant_id="tenant-a", source_id=source_id,
        source_digest=step_one_source_digest(
            source_id=source_id, delivery_key_digest=delivery.delivery_key_digest, original_text=observation.text,
        ), segment_id="segment-0", classification="scenario_test", provider="openai", model=MODEL,
        region="us", retention_mode="zero-retention", training_use=False,
    )
    ports = CertificationScenarioPorts(
        sources=(CertificationSourceGrant(0, proof, ingress),),
        graph=(CertificationGraphGrant(MemoryScope(), ingress, (0,), 20),),
        egress_sources=(DirectoryCheckpointEgressSource(egress, observation.text.encode(), principal.binding_digest),),
        authorize_query_egress=lambda received, model: received == checkpoint and model == MODEL,
    )
    context = AuthenticatedIngressContext(
        delivery_principal_binding=principal, required_outcome_scopes=scopes, current_authorized_scopes=scopes,
        semantic_egress_governance=AuthenticatedSemanticEgressGovernance(
            **egress.model_dump(exclude={"tenant_id", "source_id", "source_digest", "segment_id"}),
        ),
    )
    enrollment = OwnershipSourceEnrollment(
        enrollment_id=proof.enrollment_id, connector_namespace="org_directory", fact_scope="fact:directory",
        delivery_principal_binding_digest=principal.binding_digest, required_scope_set_digest=scopes.required_scope_set_digest,
        allowed_kinds=frozenset({"directory_tool_completion"}), public_key=source_key.public_key(),
        valid_from=NOW - timedelta(seconds=1), expires_at=NOW + timedelta(minutes=1),
    )

    class Resolver:
        def resolve(self, host_ingress, server_time):
            assert host_ingress == ingress and server_time == NOW
            return context

    class Egress:
        open = True

        def current(self, *, binding, at):
            if self.open and binding == egress and at == NOW:
                return ProviderEgressDecision.create(
                    binding=binding, policy_id="scenario", policy_revision=1, policy_fingerprint="f" * 64,
                    expires_at=NOW + timedelta(minutes=1),
                )
            return None

    egress_policy = Egress()
    source_authority = HostOwnershipIntakeAuthority(
        source_verifier=OwnershipSourceVerifier(lambda enrollment_id, _context, _at: (
            enrollment if enrollment_id == enrollment.enrollment_id else None
        )), egress_policy=egress_policy, trust_policy=build_directory_checkpoint_arbitration_policy(NOW).trust_policy,
        enrollment_authority_digest="c" * 64, egress_authority_digest="d" * 64, report_policy_digest="e" * 64,
        extraction_model=MODEL, extraction_model_release_sha256=RELEASE_SHA,
    )

    def sign(*, selected_ports=ports):
        body = CertificationScenarioGrantBody(
            seed=7, replicate=1, scenario_index=0, partition=fixture.partition,
            visible_inputs_digest=certification_visible_digest(entry, visible), ports_digest=certification_ports_digest(selected_ports),
            execution_identity_digest=EXECUTION_SHA, extraction_model=MODEL, extraction_model_release_sha256=RELEASE_SHA,
            issued_at=NOW - timedelta(seconds=1), expires_at=NOW + timedelta(minutes=1),
            query_model=MODEL, query_checkpoint_indices=(0,),
        )
        return SignedCertificationScenarioGrant(body=body, signature=signer_key.sign(body.signed_bytes()).hex())

    def verify(grant=None, **overrides):
        expected = dict(
            key=signer_key.public_key(), ports=ports, seed=7, replicate=1, index=0, entry=entry, visible=visible,
            extraction_model=MODEL, extraction_model_release_sha256=RELEASE_SHA, execution_identity_digest=EXECUTION_SHA, now=NOW,
        )
        return verify_scenario_grant(grant if grant is not None else sign(), **(expected | overrides))

    def issue(**overrides):
        class Signer:
            def sign(self, preimage: bytes) -> str:
                return signer_key.sign(preimage).hex()

        expected = dict(
            signer=Signer(), verification_key=signer_key.public_key(), fixture_key=fixture_key.public_key(),
            source_authority=source_authority, ingress=Resolver(), entry=entry, visible=visible, ports=ports,
            seed=7, replicate=1, index=0, execution_identity_digest=EXECUTION_SHA, extraction_model=MODEL,
            extraction_model_release_sha256=RELEASE_SHA, issued_at=NOW, expires_at=NOW + timedelta(minutes=1),
            query_model=MODEL, query_checkpoint_indices=(0,),
        )
        return issue_scenario_grant(**(expected | overrides))

    return entry, visible, ports, sign, verify, source_authority, Resolver(), egress_policy, issue


def test_signed_scenario_binds_exact_source_and_current_query(authored):
    entry, visible, _, sign, verify, *_ = authored
    grant = SignedCertificationScenarioGrant.model_validate_json(sign().model_dump_json())
    verified = verify(grant)
    current = True
    access = verified.bind_access(
        provider=ProviderMemoryService(), extraction_attempts=tuple,
        now_provider=lambda: NOW, authorization_is_current=lambda: current,
    )
    source = entry.inputs.invocation().source
    raw = access.directory_connector(source.external_subject_reference)
    proof, _ = access.observe_source(source, raw)
    assert proof.content_digest == sha256(raw).hexdigest()
    assert access.authorize_query_egress is not None
    query = visible.checkpoints[0]
    assert access.authorize_query_egress(query, MODEL)
    assert not access.authorize_query_egress(replace(query, query_or_task="Foreign query"), MODEL)
    assert not access.authorize_query_egress(query, "other-model")
    current = False
    assert not access.authorize_query_egress(query, MODEL)
    with pytest.raises(ValueError, match="no longer current"):
        access.observe_source(source, raw)


@pytest.mark.parametrize("coordinate", ["replicate", "index", "execution_identity_digest", "extraction_model_release_sha256", "now"])
def test_scenario_grant_cannot_move_to_another_execution_or_expired_window(authored, coordinate):
    _, _, _, _, verify, *_ = authored
    wrong = 2 if coordinate in ("replicate", "index") else "0" * 64
    if coordinate == "now":
        wrong = NOW + timedelta(minutes=2)
    with pytest.raises(ValueError, match="does not match"):
        verify(**{coordinate: wrong})


def test_signature_and_visible_input_substitution_are_rejected(authored):
    _, visible, _, sign, verify, *_ = authored
    grant = sign()
    with pytest.raises(ValueError, match="signature is invalid"):
        verify(grant.model_copy(update={"signature": "0" * 128}))
    changed = replace(visible, checkpoints=(replace(visible.checkpoints[0], top_k=99),))
    with pytest.raises(ValueError, match="does not match"):
        verify(visible=changed)


def test_signed_foreign_graph_or_egress_scope_still_fails_closed(authored):
    _, _, ports, sign, verify, *_ = authored
    wrong_graph = replace(ports, graph=(replace(ports.graph[0], source_positions=(1,)),))
    with pytest.raises(ValueError, match="assign every delivery"):
        verify(sign(selected_ports=wrong_graph), ports=wrong_graph)
    wrong_row = replace(ports.egress_sources[0], original_bytes=b"Foreign source")
    wrong_egress = replace(ports, egress_sources=(wrong_row,))
    with pytest.raises(ValueError, match="exact signed source and model"):
        verify(sign(selected_ports=wrong_egress), ports=wrong_egress)


def test_scenario_preflights_independent_source_and_current_egress_authority(authored):
    _, _, _, _, verify, source_authority, resolver, egress, _ = authored
    scenario = verify()
    scenario.verify_source_enrollment(authority=source_authority, ingress=resolver, now=NOW)
    egress.open = False
    with pytest.raises(ValueError, match="egress does not have current production authority"):
        scenario.verify_source_enrollment(authority=source_authority, ingress=resolver, now=NOW)


@pytest.mark.parametrize("reader", ("graph", "continuation_missing_axis", "continuation_extra_axis"))
def test_release_issuer_denies_action_reads_outside_retained_scope(authored, reader):
    entry, visible, ports, _, verify, _, directory_resolver, _, issue = authored
    task_id = entry.inputs.execution_task_id()
    source = RuntimeObservation(NOW, "Atlas cleanup status is started.", "user", "assertion", None, None, None)
    visible = replace(visible, observations=(*visible.observations, source))
    action_ingress = ports.sources[0].ingress.model_copy(update={"principal_handle": "action-participant"})
    principal = DeliveryPrincipalBinding.create(
        principal_subject_id="action-participant", tenant_partition_id="tenant-a", provider_identity=action_ingress.provider_identity,
    )
    scopes = RequiredOutcomeScopeSet.create(tenant_partition_id="tenant-a", scopes=(f"task:{task_id}", "user:alice"))
    context = AuthenticatedIngressContext(
        delivery_principal_binding=principal, required_outcome_scopes=scopes, current_authorized_scopes=scopes,
    )
    delivery = NativeActionDelivery(
        action_ingress, DeliveryIdentity.create(principal, entry.inputs.action_delivery_reference(1)), task_id,
    )

    class Resolver:
        def resolve(self, host_ingress, server_time):
            if host_ingress == action_ingress:
                return context
            return directory_resolver.resolve(host_ingress, server_time)

    class UnreachableSigner:
        def sign(self, _preimage: bytes) -> str:
            pytest.fail("issuer called signer for an action outside its read scope")

    allowed = MemoryScope(task_id=task_id, user_id="alice")
    unrelated = MemoryScope(task_id=task_id)
    graph = CertificationGraphGrant(allowed, action_ingress, (1,), 20)
    continuation = CertificationContinuationGrant(0, NativeContinuationAccess(action_ingress, allowed))
    ports = replace(ports, actions=(CertificationActionGrant(1, delivery),),
                    graph=(*ports.graph, graph), continuations=(continuation,))
    grant = issue(ports=ports, visible=visible, ingress=Resolver())
    assert verify(grant, ports=ports, visible=visible).body.ports_digest == certification_ports_digest(ports)

    if reader == "graph":
        ports = replace(ports, graph=(*ports.graph[:-1], replace(graph, scope=unrelated)))
        denial = "graph scope does not cover the retained action"
    else:
        wrong_scope = unrelated if reader == "continuation_missing_axis" else allowed.model_copy(update={"session_id": "extra"})
        bad_continuation = replace(continuation, access=replace(continuation.access, task_scope=wrong_scope))
        ports = replace(ports, continuations=(bad_continuation,))
        denial = "continuation scope differs from the retained action"
    with pytest.raises(ValueError, match=denial):
        issue(ports=ports, visible=visible, ingress=Resolver(), signer=UnreachableSigner())


def test_release_issuer_seals_only_current_enrolled_inputs(authored):
    entry, _, _, _, verify, _, _, egress, issue = authored
    assert verify(issue()).body.issued_at == NOW
    with pytest.raises(ValueError, match="issuer signer differs"):
        issue(verification_key=Ed25519PrivateKey.generate().public_key())

    class UnreachableSigner:
        def sign(self, _preimage: bytes) -> str:
            pytest.fail("issuer called signer for an unauthorized scenario")

    with pytest.raises(ValueError, match="enrolled directory invocation"):
        issue(entry=entry.model_copy(update={"receipt": None}), signer=UnreachableSigner())
    egress.open = False
    with pytest.raises(ValueError, match="egress does not have current production authority"):
        issue(signer=UnreachableSigner())

from __future__ import annotations

import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from memorii.core.benchmark.artifact_validation import (
    ArtifactValidationError,
    finalize_memory_evolution_run,
    validate_memory_evolution_run,
)
from memorii.core.benchmark.calibration.gates import load_live_reports
from memorii.core.benchmark.calibration.policy import DEFAULT_LIVE_CERTIFICATION_POLICY
from memorii.core.benchmark.directory_checkpoint_transport import build_directory_checkpoint_arbitration_policy
from memorii.core.benchmark.governed_execution_evidence import (
    GovernedExecutionEvidence,
    GovernedExecutionIdentity,
    GovernedWriterObservation,
)
from memorii.core.benchmark.governed_provider_evidence import (
    ExtractionDispatchEvidence,
    GovernedProviderEvidence,
    ObservedQueryInvocation,
    ObservedScenarioProviderEvidence,
    collect_measured_provider_evidence,
    provider_dispatch_sequence_digest,
)
from memorii.core.benchmark.memory_evolution_runtime import runner
from memorii.core.benchmark.memory_evolution_runtime.ingestion_oracle import IngestionPrefixAuditRow
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeCheckpointRead,
    RuntimeIntakeReceipt,
    RuntimeObservation,
    RuntimeScenarioInputs,
)
from memorii.core.benchmark.reproducibility import (
    LiveInstallationSource,
    build_installable_package_fingerprint,
)
from memorii.core.llm_config import LLMRuntimeConfig
from memorii.core.llm_provider.structured_query_dispatch import StructuredQueryDispatch
from memorii.core.memory_evolution import MemoryGraphSnapshot
from memorii.core.memory_evolution.directory_source import HostOwnershipIntakeAuthority, OwnershipSourceVerifier
from memorii.core.memory_evolution.graph_effect_contracts import CanonicalSourceTerminalOutcomeRecord
from memorii.core.memory_evolution.ingestion_contracts import SemanticWriterCommitBinding
from memorii.core.provider.factory import build_provider_memory_service_from_env
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion.contracts import (
    BootstrapGraphCanonicalSourceResultV3,
    BootstrapGraphPlanAtomicWriteIdentityV3,
    BootstrapGraphTerminalControlV3,
    BootstrapGraphTerminalReloadV3,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    BootstrapV3OpenAIProjectAssertionsTransport,
    OpenAIResponsesApiClient,
)
from memorii.core.semantic_ingestion.production_authority import (
    build_verified_production_host_authority,
    verified_production_authority_inputs,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import ProjectAssertionDispatchRecorder
from memorii.core.semantic_ingestion.project_assertions import ProjectAssertionProviderProposalAdapter
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.storage_administration.revoked_identity_view import empty_revoked_view
from memorii.domain.enums import ProviderAttemptStatus
from memorii.tools.benchmark_suites.runtime_dependencies import (
    BenchmarkRuntimeDependencies,
    DirectoryFixtureEnrollment,
    GovernedMemoryEvolutionReplicate,
)
from memorii.tools.live_certification_policy import LiveCertificationRuntimeInputs, main
from memorii.tools.run_benchmark import BenchmarkApplication
from tests.fixtures.semantic_ingestion.host_bootstrap_authority import present_authenticated_host_bootstrap_material
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)
from tests.unit.core.semantic_ingestion.test_semantic_provider_composition import (
    TEST_NOW,
    DeterministicTestHostBootstrapMaterialVerifier,
    _built_in_local_capability,
)

_EXTRACTION_MODEL = "gpt-6-luna"
_EXTRACTION_RELEASE_SHA256 = "3" * 64


def _governed_execution_identity() -> GovernedExecutionIdentity:
    return GovernedExecutionIdentity.model_validate({
        **dict.fromkeys(GovernedExecutionIdentity.model_fields, "d" * 64),
        "trust_domain": "production",
        "extraction_model": _EXTRACTION_MODEL,
        "extraction_model_release_sha256": _EXTRACTION_RELEASE_SHA256,
    })


def _replicate_args(root: Path) -> list[str]:
    return ["run-replicate", "--seed", "19", "--replicate", "0", "--storage-root", str(root)]


def test_run_replicate_requires_protected_runtime_before_opening_store(tmp_path, capsys):
    root = tmp_path / "store"
    assert main(_replicate_args(root)) == 1
    assert "protected governed runtime" in capsys.readouterr().err
    assert not root.exists()


def _ownership_binding() -> HostOwnershipIntakeAuthority:
    class DeniedEgress:
        def current(self, *, binding, at):
            return None

    return HostOwnershipIntakeAuthority(
        source_verifier=OwnershipSourceVerifier(lambda _id, _ingress, _now: None), egress_policy=DeniedEgress(),
        trust_policy=build_directory_checkpoint_arbitration_policy(TEST_NOW).trust_policy,
        enrollment_authority_digest="1" * 64, egress_authority_digest="2" * 64, report_policy_digest="3" * 64,
    )


def test_production_receipt_binds_ownership_intake_without_allowing_loose_injection():
    ownership = _ownership_binding()
    capability = _built_in_local_capability()
    presentation = capability.bootstrap_material_presentation
    bound_material = replace(presentation.material, ownership_intake_authority=ownership)
    verifier = DeterministicTestHostBootstrapMaterialVerifier()
    unauthorized = replace(capability, bootstrap_material_presentation=replace(presentation, material=bound_material))
    assert build_verified_production_host_authority(
        host_bootstrap_capability=unauthorized, host_bootstrap_material_verifier=verifier, server_time=TEST_NOW,
    ) is None
    authorized = replace(capability, bootstrap_material_presentation=present_authenticated_host_bootstrap_material(bound_material))
    authority = build_verified_production_host_authority(
        host_bootstrap_capability=authorized, host_bootstrap_material_verifier=verifier, server_time=TEST_NOW,
    )
    assert authority is not None
    service = build_provider_memory_service_from_env(
        verified_production_host_authority=authority, now_provider=lambda: TEST_NOW, revoked_view=empty_revoked_view(),
    )
    assert service._ownership_source_verifier is ownership.source_verifier
    assert service._ownership_egress_policy is ownership.egress_policy
    assert service._ownership_read_trust_policy is ownership.trust_policy
    with pytest.raises(ValueError, match="verified diagnostic host"):
        ProviderMemoryService(_ownership_source_verifier=ownership.source_verifier, verified_production_host_authority=authority)
    for changed_ownership in (
        replace(ownership, report_policy_digest="4" * 64),
        replace(ownership, extraction_model=_EXTRACTION_MODEL, extraction_model_release_sha256=_EXTRACTION_RELEASE_SHA256),
    ):
        substituted = replace(authority, _material=replace(bound_material, ownership_intake_authority=changed_ownership))
        with pytest.raises(ValueError, match="host material is substituted"):
            build_provider_memory_service_from_env(verified_production_host_authority=substituted, revoked_view=empty_revoked_view())


def test_run_replicate_binds_complete_production_runtime(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("MEMORII_LLM_PROVIDER", "openai")
    monkeypatch.setenv("MEMORII_LLM_MODEL", "gpt-5.4-nano")
    monkeypatch.setenv("MEMORII_ENABLE_LIVE_LLM_TESTS", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-credential")
    capability = _built_in_local_capability()
    ownership = replace(
        _ownership_binding(), governed_entity_statements=True,
        extraction_model=_EXTRACTION_MODEL, extraction_model_release_sha256=_EXTRACTION_RELEASE_SHA256,
    )
    material = replace(capability.bootstrap_material_presentation.material, ownership_intake_authority=ownership)
    capability = replace(capability, bootstrap_material_presentation=present_authenticated_host_bootstrap_material(material))
    authority = build_verified_production_host_authority(
        host_bootstrap_capability=capability,
        host_bootstrap_material_verifier=DeterministicTestHostBootstrapMaterialVerifier(),
        server_time=TEST_NOW,
    )
    assert authority is not None
    _, verified_material, _ = verified_production_authority_inputs(authority)
    assert verified_material.ownership_intake_authority == ownership
    changed_release = replace(ownership, extraction_model_release_sha256="4" * 64)
    substituted = replace(authority, _material=replace(material, ownership_intake_authority=changed_release))
    with pytest.raises(ValueError, match="host material is substituted"):
        verified_production_authority_inputs(substituted)
    key = Ed25519PrivateKey.generate()
    enrollment = DirectoryFixtureEnrollment(key.public_key(), lambda invocation: invocation.issue_receipt(key))
    installation = LiveInstallationSource(revision="a" * 40, source_tree_digest="b" * 64, wheel_sha256="c" * 64)
    selected_identity = _governed_execution_identity()
    bound = []
    visible = RuntimeScenarioInputs((), ())

    def session_factory(_world_index, _fixture, _visible):
        pytest.fail("dispatch test never opens a scenario")

    def collect_evidence() -> GovernedProviderEvidence:
        pytest.fail("dispatch test never evaluates a scenario")

    def grant(seed, replicate, root, index, entry, inputs):
        bound.append((seed, replicate, root, index, entry, inputs))
        return object()

    def bind_native(open_access, *, execution_identity, production_authority):
        assert execution_identity is selected_identity
        assert production_authority is authority
        with pytest.raises(ValueError, match="lacks the selected governed host authority"):
            open_access(0, None, visible)
        return GovernedMemoryEvolutionReplicate(session_factory, collect_evidence)

    def run(application, argv):
        assert application.dependencies.memory_evolution_session_factory is session_factory
        assert application.dependencies.directory_fixture_enrollment is enrollment
        assert application.dependencies.live_installation_source is installation
        assert application.dependencies.governed_execution_identity is selected_identity
        assert application.dependencies.collect_governed_provider_evidence is collect_evidence
        assert application.dependencies.memory_evolution_provider_factory is None
        policy = DEFAULT_LIVE_CERTIFICATION_POLICY
        assert argv[argv.index("--sim-scenario-count") + 1] == str(policy.scenarios_per_replicate)
        assert argv[argv.index("--sim-profile") + 1] == policy.profile
        assert "--allow-live" in argv and "--defer-live-gate" in argv and "--dry-run" not in argv
        return 0

    monkeypatch.setattr(BenchmarkApplication, "run", run)
    monkeypatch.setattr(GovernedMemoryEvolutionReplicate, "bind_native", staticmethod(bind_native))
    root = tmp_path / "store"
    partial = LiveCertificationRuntimeInputs(authority, frozenset({"source_trust_conflict"}), enrollment, grant)
    assert main(_replicate_args(root), live_runtime=partial) == 1
    assert "missing families" in capsys.readouterr().err
    assert not bound
    complete = LiveCertificationRuntimeInputs(
        authority, frozenset(DEFAULT_LIVE_CERTIFICATION_POLICY.required_families), enrollment, grant,
    )
    assert main(_replicate_args(root), live_runtime=complete) == 1
    assert "verified source and wheel provenance" in capsys.readouterr().err
    assert main(_replicate_args(root), live_runtime=complete, live_installation_source=installation) == 1
    assert "measured production execution identity" in capsys.readouterr().err
    for invalid_selection in ({"extraction_model": "gpt-5.4-nano"}, {"extraction_model_release_sha256": "4" * 64}):
        assert main(
            _replicate_args(root), live_runtime=complete, live_installation_source=installation,
            governed_execution_identity=selected_identity.model_copy(update=invalid_selection),
        ) == 1
        assert "extraction model" in capsys.readouterr().err
        assert not bound and not root.exists()
    assert main(
        _replicate_args(root), live_runtime=complete, live_installation_source=installation,
        governed_execution_identity=selected_identity,
    ) == 0
    assert bound == [(19, 0, root.resolve(), 0, None, visible)]


def test_native_suite_validates_and_records_signed_fixture_before_opening_session(tmp_path):
    key = Ed25519PrivateKey.generate()
    foreign = Ed25519PrivateKey.generate()
    fixture_entries = []
    visible_inputs = []

    class Session:
        def ingest(self, position: int, observation: RuntimeObservation) -> RuntimeIntakeReceipt:
            assert not hasattr(observation, "exposed_claim_ids")
            assert visible_inputs[0].observations[position] == observation
            return RuntimeIntakeReceipt(source_ids=())

        def graph_snapshot(self):
            return MemoryGraphSnapshot(snapshot_id="native-routing-control")

        def read_checkpoint(self, request):
            assert visible_inputs[0].checkpoints[request.checkpoint_index] == request
            return RuntimeCheckpointRead(retrieval_decision=None)

        def work_state(self):
            return None

        def extraction_runs(self):
            return ()

    def factory(index, fixture, visible):
        fixture_entries.append(fixture)
        visible_inputs.append(visible)
        assert index == 0
        assert fixture.receipt is not None
        assert not hasattr(visible, "oracle")
        assert all(not hasattr(item, "expected_result") for item in visible.checkpoints)
        return Session()

    args = [
        "--suite", "memory_evolution_runtime_v1", "--mode", "rule", "--dry-run", "--storage-root", str(tmp_path),
        "--sim-scenario-count", "1", "--seed", "19",
    ]
    invalid = BenchmarkApplication(dependencies=BenchmarkRuntimeDependencies(
        memory_evolution_session_factory=factory,
        directory_fixture_enrollment=DirectoryFixtureEnrollment(key.public_key(), lambda item: item.issue_receipt(foreign)),
    ))
    with pytest.raises(ValueError, match="unauthenticated"):
        invalid.run(args)
    assert not fixture_entries and not visible_inputs and not (tmp_path / "benchmark_runs").exists()

    valid = BenchmarkApplication(dependencies=BenchmarkRuntimeDependencies(
        memory_evolution_session_factory=factory,
        directory_fixture_enrollment=DirectoryFixtureEnrollment(key.public_key(), lambda item: item.issue_receipt(key)),
    ))
    assert valid.run(args) == 0
    archive_path, = tmp_path.glob("benchmark_runs/**/directory_inputs.json")
    archive = json.loads(archive_path.read_text())
    report = json.loads((archive_path.parent / "report.json").read_text())
    assert archive["version"] == "governed-directory-v2"
    assert archive["entries"] == [fixture_entries[0].model_dump(mode="json")]
    assert report["fixture_hashes"]["directory_inputs"]

    archive["entries"][0]["receipt"]["signature"] = "0" * 128
    raw = json.dumps(archive).encode("utf-8")
    archive_path.write_bytes(raw)
    report["fixture_hashes"]["directory_inputs"] = sha256(raw).hexdigest()
    (archive_path.parent / "report.json").write_text(json.dumps(report), encoding="utf-8")
    finalize_memory_evolution_run(archive_path.parent)
    with pytest.raises(ArtifactValidationError, match="directory fixture archive failed verification"):
        validate_memory_evolution_run(archive_path.parent, suite="memory_evolution_runtime_v1")


def test_governed_artifact_rejects_dispatch_substitution_after_report_refinalization(tmp_path, monkeypatch):
    # Run the SDK boundary and report writer without depending on native scoring.
    monkeypatch.setattr(
        runner, "validate_runtime_live_safety",
        lambda **_: ("hybrid", LLMRuntimeConfig(provider="openai", model="gpt-4.1-mini")),
    )

    def successful_prefix(*, scenario, observations, **_unused):
        latest = observations[-1]
        return IngestionPrefixAuditRow(
            scenario_id=scenario.scenario_id, observation_index=len(observations) - 1,
            event_id=latest.event_id, timestamp=latest.timestamp, passed=True,
            expected_entity_count=0, expected_claim_count=0, expected_action_count=0, expected_relation_count=0,
            observed_entity_count=0, observed_claim_count=0, observed_action_count=0,
        )

    monkeypatch.setattr(runner, "audit_ingestion_prefix", successful_prefix)
    identity = _governed_execution_identity()
    writer = SemanticWriterCommitBinding(
        admission_id="governed-writer", admission_digest="a" * 64, writer_namespace="semantic_ingestion",
        expected_writer_epoch=3, runtime_mode="verified_semantic",
        writer_implementation_fingerprint=identity.writer_fingerprint,
        graph_schema_fingerprint="semantic-graph", activation_digest="b" * 64,
    )
    source_id, source_digest, fence_digest, terminal_digest = "observed-source", "c" * 64, "d" * 64, "e" * 64
    source = build_bootstrap_freeform_prepared_source(
        source_id=source_id, source_digest=source_digest, source_text="Atlas owner is Bob.",
    )
    # This fixture starts at the output of the native terminal reload. The test
    # covers both observed receipt collectors and persisted artifact validation.
    terminal = BootstrapGraphTerminalReloadV3.model_construct(
        final_write_identity=BootstrapGraphPlanAtomicWriteIdentityV3.model_construct(
            source_id=source_id, source_digest=source_digest, preparation_fingerprint=source.preparation_fingerprint,
            operation_fence_binding_digest=fence_digest,
        ),
        terminal_control=BootstrapGraphTerminalControlV3.model_construct(
            writer_commit_binding_digest=writer.binding_digest,
        ),
        canonical_source_result=BootstrapGraphCanonicalSourceResultV3.model_construct(
            canonical_source_result=CanonicalSourceTerminalOutcomeRecord.model_construct(
                source_id=source_id, source_digest=source_digest, record_digest=terminal_digest, final_status="evidence_only",
            ),
        ),
        operation_fence_binding_digest=fence_digest,
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle()).for_extraction_model(
        _EXTRACTION_MODEL, release_sha256=_EXTRACTION_RELEASE_SHA256,
    )
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=source)
    proposal_request = material.runtime_authority.proposal_requests[0].model_copy(
        update={"provider_egress_decision_digest": "a" * 64},
    )
    quotes = CurrentBootstrapV3QuoteAuthority()
    extraction = ProjectAssertionDispatchRecorder()
    sdk_models: list[str] = []

    class ControlledResponses:
        def create(self, **kwargs: object) -> object:
            model = kwargs["model"]
            assert isinstance(model, str)
            sdk_models.append(model)
            return SimpleNamespace(model=model, output_text='{"abstained":true,"candidates":[]}')

    class ControlledSdk:
        responses = ControlledResponses()

    transport = BootstrapV3OpenAIProjectAssertionsTransport(
        model=_EXTRACTION_MODEL,
        adapter=ProjectAssertionProviderProposalAdapter(
            semantic_contract_digest=policy.catalog_digest, resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        ),
        egress_authorized=lambda request: request is proposal_request,
        credential_resolver=lambda: "controlled-test-credential",
        client=OpenAIResponsesApiClient(sdk_factory=lambda **_: ControlledSdk()),
        dispatches=extraction,
    )
    queries: list[ObservedQueryInvocation] = []

    class Session:
        def ingest(self, position, _observation):
            if position == 0:
                proposal = transport(proposal_request)
                assert proposal is not None and proposal[0].abstained
                return RuntimeIntakeReceipt(
                    source_ids=(source_id,), verified_extraction_terminals=(terminal,), provider_dispatches=extraction.attempts(),
                )
            return RuntimeIntakeReceipt(source_ids=())

        def graph_snapshot(self):
            return MemoryGraphSnapshot(snapshot_id="dispatch-artifact-control")

        def read_checkpoint(self, request):
            invocation = f"{len(queries) + 1:032x}"
            attempts = (StructuredQueryDispatch(
                invocation_id=invocation, ordinal=1, request_digest="a" * 64, requested_model="gpt-4.1-mini",
                actual_model="gpt-4.1-mini", outcome="response_received", provider_status=ProviderAttemptStatus.SUCCEEDED,
            ),)
            queries.append(ObservedQueryInvocation(checkpoint_index=len(queries), invocation_id=invocation, attempts=attempts))
            return RuntimeCheckpointRead(
                retrieval_decision=None, provider_invocation_id=invocation, provider_dispatches=attempts,
            )

        def work_state(self):
            return None

        def extraction_runs(self):
            return ()

    def evidence() -> GovernedProviderEvidence:
        return collect_measured_provider_evidence((ObservedScenarioProviderEvidence(
            scenario_index=0, extraction_attempts=extraction.attempts(), terminals=(terminal,), queries=tuple(queries),
        ),))

    key = Ed25519PrivateKey.generate()
    execution = GovernedExecutionEvidence(identity=identity, writers=(GovernedWriterObservation(
        scenario_index=0, execution_identity_digest=identity.digest(), verified_terminal_digests=(terminal_digest,),
        writer=writer,
    ),))
    installation = LiveInstallationSource(
        revision="b" * 40, wheel_sha256="c" * 64,
        source_tree_digest=build_installable_package_fingerprint(package_root=Path(runner.__file__).parents[3]),
    )
    application = BenchmarkApplication(dependencies=BenchmarkRuntimeDependencies(
        memory_evolution_session_factory=lambda *_: Session(),
        directory_fixture_enrollment=DirectoryFixtureEnrollment(key.public_key(), lambda invocation: invocation.issue_receipt(key)),
        live_installation_source=installation,
        collect_governed_provider_evidence=evidence,
        governed_execution_identity=identity,
        collect_governed_execution_evidence=lambda: execution,
    ))
    assert application.run([
        "--suite", "memory_evolution_runtime_v1", "--mode", "hybrid", "--allow-live", "--defer-live-gate",
        "--storage-root", str(tmp_path), "--sim-scenario-count", "1", "--seed", "19",
    ]) == 0
    evidence_path, = tmp_path.glob("benchmark_runs/**/governed_provider_evidence.json")
    report = validate_memory_evolution_run(evidence_path.parent, suite="memory_evolution_runtime_v1")
    assert sdk_models == [_EXTRACTION_MODEL]
    assert len(queries) > 0 and report.llm_calls == report.provider_successes == 1 + len(queries)
    def load_with_pin(expected_digest: str):
        return load_live_reports(
            tmp_path / "benchmark_runs", suite=report.suite, mode=report.mode, profile=report.profile,
            installation_source=installation, expected_query_model="gpt-4.1-mini",
            expected_execution_identity_digest=expected_digest,
        )

    assert load_with_pin(identity.digest()) == [report]
    with pytest.raises(ValueError, match="does not match the expected production execution identity"):
        load_with_pin("f" * 64)
    execution_path = evidence_path.parent / "governed_execution_evidence.json"
    original_execution = execution_path.read_text(encoding="utf-8")
    receipts_path = evidence_path.parent / "governed_runtime_receipts.json"
    original_receipts = receipts_path.read_text(encoding="utf-8")
    original_evidence = evidence_path.read_text(encoding="utf-8")
    changed_evidence = json.loads(original_evidence)
    changed_receipts = json.loads(original_receipts)
    extraction_row = next(row for row in changed_evidence["dispatches"] if row["lane"] == "extraction")
    replacement_model = f"{_EXTRACTION_MODEL}-2026-12-01"
    extraction_row["actual_model"] = replacement_model

    def reseal_dispatch() -> None:
        digest = provider_dispatch_sequence_digest((ExtractionDispatchEvidence.model_validate(extraction_row).signature(),))
        for inventory in (changed_evidence, changed_receipts):
            inventory["extraction_terminals"][0]["dispatch_digest"] = digest
        evidence_path.write_text(json.dumps(changed_evidence), encoding="utf-8")
        receipts_path.write_text(json.dumps(changed_receipts), encoding="utf-8")
        finalize_memory_evolution_run(evidence_path.parent)

    reseal_dispatch()
    with pytest.raises(ArtifactValidationError, match="dispatch evidence disagrees with the provider report"):
        validate_memory_evolution_run(evidence_path.parent, suite="memory_evolution_runtime_v1")

    # Coherently replacing the report's own selection and receipts still fails
    # the independently pinned execution identity at the official gate.
    extraction_row["requested_model"] = replacement_model
    changed_identity = identity.model_copy(update={
        "extraction_model": replacement_model, "extraction_model_release_sha256": "4" * 64,
    })
    changed_execution = GovernedExecutionEvidence(
        identity=changed_identity,
        writers=(execution.writers[0].model_copy(update={"execution_identity_digest": changed_identity.digest()}),),
    )
    execution_path.write_text(changed_execution.model_dump_json(), encoding="utf-8")
    reseal_dispatch()
    with pytest.raises(ValueError, match="does not match the expected production execution identity"):
        load_with_pin(identity.digest())

    evidence_path.write_text(original_evidence, encoding="utf-8")
    receipts_path.write_text(original_receipts, encoding="utf-8")
    unverified_execution = json.loads(original_execution)
    unverified_execution["writers"][0]["writer"]["runtime_mode"] = "evidence_only"
    execution_path.write_text(json.dumps(unverified_execution), encoding="utf-8")
    finalize_memory_evolution_run(evidence_path.parent)
    with pytest.raises(ArtifactValidationError, match="requires an activated verified_semantic writer"):
        validate_memory_evolution_run(evidence_path.parent, suite="memory_evolution_runtime_v1")
    misplaced_writer = json.loads(original_execution)
    misplaced_writer["writers"][0]["writer"].update({
        "activation_digest": "9" * 64, "admission_digest": "8" * 64, "graph_schema_fingerprint": "foreign-graph",
    })
    execution_path.write_text(json.dumps(misplaced_writer), encoding="utf-8")
    finalize_memory_evolution_run(evidence_path.parent)
    with pytest.raises(ArtifactValidationError, match="governed dispatch evidence does not cover the report") as error:
        validate_memory_evolution_run(evidence_path.parent, suite="memory_evolution_runtime_v1")
    assert "governed terminal receipt does not match the verified writer binding" in str(error.value.__cause__)
    execution_path.write_text(original_execution, encoding="utf-8")
    checkpoint_path = evidence_path.parent / "runtime_checkpoint_results.jsonl"
    original = checkpoint_path.read_text(encoding="utf-8")
    first, rest = original.split("\n", 1)
    first_checkpoint = json.loads(first)
    first_checkpoint["query_or_task"] = "substituted checkpoint query"
    checkpoint_path.write_text(json.dumps(first_checkpoint) + "\n" + rest, encoding="utf-8")
    finalize_memory_evolution_run(evidence_path.parent)
    with pytest.raises(ArtifactValidationError, match="differs from its runtime artifact"):
        validate_memory_evolution_run(evidence_path.parent, suite="memory_evolution_runtime_v1")
    checkpoint_path.write_text(original, encoding="utf-8")
    raw = json.loads(evidence_path.read_bytes())
    query_row = next(row for row in raw["dispatches"] if row["lane"] == "query")
    query_row["invocation_id"] = raw["query_invocations"][0]["invocation_id"] = "never-issued"
    evidence_path.write_text(json.dumps(raw), encoding="utf-8")
    finalize_memory_evolution_run(evidence_path.parent)
    with pytest.raises(ArtifactValidationError, match="governed dispatch evidence does not cover the report"):
        validate_memory_evolution_run(evidence_path.parent, suite="memory_evolution_runtime_v1")

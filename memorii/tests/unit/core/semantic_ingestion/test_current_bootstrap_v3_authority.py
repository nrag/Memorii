from __future__ import annotations

from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest

from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.semantic_ingestion.capability import SemanticDeploymentAuthorizationUse
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    CurrentBootstrapV3AuthorityError,
    CurrentReleaseBootstrapV3HostMaterialBuilder,
    LocalLevel2BootstrapV3Authorization,
    LocalLevel2MonitoredCapabilityActivation,
    VerifiedBootstrapV3ResourcePolicy,
    build_project_assertions_arbitration_policy,
)
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphProfileSelectionV2,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet

_NOW = datetime(2026, 9, 23, tzinfo=UTC)


def _authorization(
    *, issued_at: datetime = _NOW, expires_at: datetime = _NOW + timedelta(hours=1), **updates: object
):
    profile = BootstrapProfileReleaseVerifier.verify(
        payloads=BootstrapProfileReleaseBuilder.build().payloads
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    body: dict[str, object] = {
        "schema_id": "memorii.semantic_ingestion.local_level2_bootstrap_v3_authorization",
        "schema_version": 1,
        "authority_kind": "local_level2_operator",
        "execution_class": "local_level2",
        "installation_id": "installation-1",
        "hermes_home_digest": "a" * 64,
        "bootstrap_profile_verification_digest": profile.verification_digest,
        "bootstrap_manifest_digest": profile.artifacts.profile_manifest.profile_digest,
        "component_root_digest": profile.artifacts.profile_manifest.component_root_digest,
        "project_assertions_catalog_digest": policy.catalog_digest,
        "project_assertions_prompt_digest": policy.prompt_schema_digest,
        "project_assertions_output_schema_digest": policy.prompt_schema_digest,
        "project_assertions_provider_binding_digest": policy.provider_binding_digest,
        "project_assertions_egress_policy_digest": policy.egress_policy_digest,
        "issued_at": issued_at,
        "expires_at": expires_at,
    }
    body.update(updates)
    return LocalLevel2BootstrapV3Authorization.create(**body)


def test_current_bootstrap_builder_verifies_one_installed_release() -> None:
    envelope = CurrentReleaseBootstrapV3HostMaterialBuilder.build(
        authorization=_authorization(), now=_NOW
    )

    assert envelope.execution_class == "local_level2"
    assert envelope.bootstrap_profile.coordinate.profile_id == "memorii.bootstrap_local_english_rule"
    assert envelope.resource_policy.catalog_digest


def test_current_bootstrap_builder_denies_installed_resource_substitution() -> None:
    authorization = _authorization(project_assertions_catalog_digest="b" * 64)

    with pytest.raises(CurrentBootstrapV3AuthorityError, match="substituted"):
        CurrentReleaseBootstrapV3HostMaterialBuilder.build(authorization=authorization, now=_NOW)


def test_current_bootstrap_builder_denies_expired_authorization() -> None:
    authorization = _authorization(issued_at=_NOW - timedelta(hours=2), expires_at=_NOW - timedelta(hours=1))

    with pytest.raises(CurrentBootstrapV3AuthorityError, match="unavailable"):
        CurrentReleaseBootstrapV3HostMaterialBuilder.build(authorization=authorization, now=_NOW)


def test_hermes_deployment_verifier_rechecks_explicit_current_authority() -> None:
    current = True
    envelope = CurrentReleaseBootstrapV3HostMaterialBuilder.build(
        authorization=_authorization(),
        now=_NOW,
        native_authority_is_current=lambda: current,
    )
    verifier = envelope.deployment_authorization_verifier
    use = SemanticDeploymentAuthorizationUse.create(
        profile=envelope.bootstrap_profile, use_point="pre_commit",
    )

    assert verifier.verify(authorization_bytes=envelope.authorization_bytes, use=use, server_time=_NOW)
    current = False
    assert verifier.verify(authorization_bytes=envelope.authorization_bytes, use=use, server_time=_NOW) is None
    current = True
    assert verifier.verify(authorization_bytes=envelope.authorization_bytes + b" ", use=use, server_time=_NOW) is None
    assert verifier.verify(
        authorization_bytes=envelope.authorization_bytes, use=use, server_time=_NOW + timedelta(hours=1),
    ) is None


def test_hermes_writer_handoff_rechecks_explicit_current_authority() -> None:
    now = datetime.now(UTC)
    current = True

    def reject_normalization_during_handoff() -> bool:
        raise AssertionError("Bootstrap release must not query delegation state under its write lock")

    capability, _ = CurrentReleaseBootstrapV3HostMaterialBuilder.build_capability(
        authorization=_authorization(issued_at=now, expires_at=now + timedelta(hours=1)),
        now=now,
        authenticated_ingress_resolver=object(),
        authorization_is_current=lambda: current,
        normalization_authorization_is_current=reject_normalization_during_handoff,
    )
    verifier = capability.envelope.current_release_verifier
    release_evidence = capability.material.release_evidence

    def assert_handoff_current() -> None:
        verifier.assert_current(authorization=object(), release_evidence=release_evidence, assertion_phase="writer_handoff")

    assert_handoff_current()
    current = False
    with pytest.raises(CurrentBootstrapV3AuthorityError, match="authorization is unavailable"):
        assert_handoff_current()


def test_project_assertion_policy_covers_exactly_the_three_current_predicates() -> None:
    bundle = build_project_assertions_arbitration_policy(at=_NOW)

    assert tuple(rule.predicate_id for rule in bundle.trust_policy.rules) == (
        "project_deadline", "project_owner", "project_status"
    )
    assert tuple(rule.predicate_id for rule in bundle.temporal_policy.rules) == (
        "project_deadline", "project_owner", "project_status"
    )


def test_local_level2_capability_initializes_monitored_status_from_installation() -> None:
    now = datetime.now(UTC)
    capability, _ = CurrentReleaseBootstrapV3HostMaterialBuilder.build_capability(
        authorization=_authorization(issued_at=now, expires_at=now + timedelta(hours=1)),
        now=now,
        authenticated_ingress_resolver=object(),
    )
    memory_plane = MemoryPlaneService()

    runtime = capability.build_semantic_ingestion_runtime(
        memory_plane=memory_plane, now_provider=lambda: now,
        bootstrap_profile=capability.envelope.bootstrap_profile,
    )

    assert runtime is not None
    assert runtime.source_normalization_host_bundle is not None
    assert runtime.atomic_store._bootstrap_recovery_operation_lease_duration == timedelta(minutes=30)
    status_records = memory_plane.list_records(
        source_kind="semantic_ingestion_capability_status"
    )
    assert len(status_records) == 1
    assert status_records[0].content["status"]["status"] == "active"


def test_open_profile_monitor_enrolls_the_selected_lanes_and_rechecks_selection(tmp_path) -> None:
    def asset(name: str) -> OpenGraphAsset:
        payload = name.encode()
        (tmp_path / name).write_bytes(payload)
        return OpenGraphAsset(relative_path=name, sha256=sha256(payload).hexdigest())

    structure = OpenGraphStructurePolicy(
        subject_dependencies=("nsubj",), object_dependencies=("obj",),
        argument_dependencies=("det",), terminal_punctuation=(".",),
    )
    common = dict(language="fr", library_version="1", adapter_version="1", distribution_wheel_sha256="a" * 64)
    pair = OpenGraphLanguagePair(
        language="fr",
        stanza=OpenGraphStanzaPack(analyzer_id="stanza-fr", processors=("tokenize", "pos", "lemma", "depparse", "ner"), assets=(asset("stanza"),), **common),
        spacy=OpenGraphSpacyPack(analyzer_id="spacy-fr", processors=("parser",), assets=(asset("spacy"),), model_path=".", **common),
        stanza_structure=structure, spacy_structure=structure,
    )
    selection = OpenGraphProfileSelectionV2.issue(
        installation_id="b" * 64, bootstrap_sidecar_digest="c" * 64, model="configured",
        model_release_sha256="d" * 64, language_model=asset("detector"), language_runtime_version="1",
        minimum_probability_ppm=500_000, minimum_margin_ppm=100_000, language_pairs=(pair,),
    )
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3LaneSet(
        resource_policy=policy, selection=selection, installation_id="b" * 64,
        bootstrap_sidecar_digest="c" * 64, asset_root=tmp_path, detector_fingerprint="e" * 64,
    )
    now = datetime.now(UTC)
    authorization = _authorization(issued_at=now, expires_at=now + timedelta(hours=1))
    capability, _ = CurrentReleaseBootstrapV3HostMaterialBuilder.build_capability(
        authorization=authorization, now=now, authenticated_ingress_resolver=object(),
    )
    plane = MemoryPlaneService()
    runtime = capability.build_semantic_ingestion_runtime(
        memory_plane=plane, now_provider=lambda: now, bootstrap_profile=capability.envelope.bootstrap_profile,
    )
    assert runtime is not None and runtime.writer_admission is not None and runtime.atomic_store is not None
    legacy_status, = plane.list_records(source_kind="semantic_ingestion_capability_status")
    legacy_fingerprint = legacy_status.content["status"]["capability_fingerprint"]
    assert legacy_fingerprint != lanes.proposal_capability_fingerprint

    selected = True
    activation = LocalLevel2MonitoredCapabilityActivation(
        authorization=authorization, resource_policy=policy, source_literal_lanes=lanes,
        selection_is_current=lambda: selected,
    )
    activation.initialize_capability_status(writers=runtime.writer_admission, now_provider=lambda: now)
    selected_status = runtime.atomic_store.current_capability_status(lanes.proposal_capability_fingerprint)
    assert selected_status is not None
    assert selected_status[0].status == "active"
    checkpoints = plane.list_records(source_kind="semantic_ingestion_capability_authorization_checkpoint")
    selected_checkpoint, = (
        record.content["checkpoint"] for record in checkpoints
        if record.content["checkpoint"]["capability_fingerprint"] == lanes.proposal_capability_fingerprint
    )
    assert selected_checkpoint["target_artifact_digest"] == selection.component_fingerprint
    assert runtime.atomic_store.current_capability_status(legacy_fingerprint) is not None
    selected = False
    with pytest.raises(CurrentBootstrapV3AuthorityError):
        activation.initialize_capability_status(writers=runtime.writer_admission, now_provider=lambda: now)

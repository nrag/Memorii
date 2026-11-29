import os
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import memorii
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from memorii.core.memory_evolution import observation_recovery
from memorii.core.memory_evolution.graph_effect_contracts import (
    CanonicalSourceTerminalOutcomeCore,
    CanonicalSourceTerminalOutcomeRecord,
)
from memorii.core.memory_evolution.ingestion_contracts import SemanticWriterCommitBinding, encode_typed_value
from memorii.core.memory_evolution.observation_ledger_contracts import (
    ObservationLedgerEntry,
    ObservationLedgerHead,
    ObservationSourceResultLocator,
)
from memorii.core.memory_evolution.observation_persistence import build_source_finalization_observation_delta
from memorii.core.memory_evolution.observation_recovery import (
    GovernanceObservationEntry,
    GovernanceObservationResult,
    GovernanceSemanticCommitments,
    GovernanceSuppressionAbsent,
    GovernanceSuppressionApplied,
    NativeObservationRecoveryEntry,
    ObservationRecoveryBoundary,
    ObservationRecoveryHead,
    ObservationRecoveryTarget,
    ObservationRecoveryTargetManifest,
    SignedObservationRecoveryTarget,
    decode_governance_observation,
    decode_observation_recovery_record,
    encode_governance_observation,
    encode_observation_recovery_record,
    installed_observation_recovery_package_digest,
    observation_recovery_successor_revision,
    verify_observation_recovery_target,
)
from pydantic import ValidationError
from tests.fixtures.semantic_ingestion.clean_room_request_fixture import build_clean_room_proposal_catalogs


def _digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


_HEAD_BYTES = b"historical profile 3 head artifact"


@pytest.fixture
def boundary() -> ObservationRecoveryBoundary:
    return ObservationRecoveryBoundary(
        installation_id="installation", repository_id="partition",
        archive_manifest_digest=_digest("archive"), archive_publication_digest=_digest("publication"),
        archive_generation_id="old generation", archive_materialization_digest=_digest("materialization"),
        historical_receipt_digest=_digest("receipt"), sealed_custody_head_digest=_digest("seal"),
        prior_encoded_head_digest=sha256(_HEAD_BYTES).hexdigest(),
        prior_head=ObservationLedgerHead(
            schema_version=1, repository_id="observation repository", activation_digest=_digest("old activation"),
            sequence=3, observation_revision="historical revision", last_delta_id="historical delta",
            last_delta_digest=_digest("historical delta"), last_entry_digest=_digest("last entry"),
            head_digest=_digest("historical head"),
        ),
        prior_registry_publication_digest=_digest("old registry"),
        prior_observation_schema_fingerprint=_digest("old schema"),
        prior_ledger_codec_fingerprint=_digest("old codec"),
        archived_writer_admission_digest=_digest("old writer"), archived_writer_epoch=2,
        archived_runtime_mode="verified_semantic", retained_writer_witness_digest=_digest("writer witness"),
        retained_writer_admission_digest=_digest("retained writer"), retained_writer_epoch=6,
        retained_runtime_mode="evidence_only", successor_writer_epoch=7, successor_runtime_mode="evidence_only",
        successor_checkpoint_lifecycle_digest=_digest("checkpoint lifecycle"),
        target=ObservationRecoveryTarget(
            writer_implementation_fingerprint="successor writer", graph_schema_fingerprint="graph",
            registry_publication_digest=_digest("new registry"),
            observation_schema_fingerprint=_digest("new schema"),
            ledger_codec_fingerprint=_digest("new codec"),
        ),
    )


@pytest.fixture
def writer(boundary: ObservationRecoveryBoundary) -> SemanticWriterCommitBinding:
    return SemanticWriterCommitBinding(
        admission_id="admission", admission_digest=_digest("successor admission"),
        writer_namespace="semantic_ingestion", expected_writer_epoch=boundary.successor_writer_epoch,
        runtime_mode=boundary.successor_runtime_mode,
        writer_implementation_fingerprint=boundary.target.writer_implementation_fingerprint,
        graph_schema_fingerprint=boundary.target.graph_schema_fingerprint,
        activation_digest=boundary.activation_digest(),
    )


def _state(revision: str) -> GovernanceSemanticCommitments:
    return GovernanceSemanticCommitments(
        graph_revision=revision, graph_state_digest=_digest(f"{revision} graph"),
        event_batch_digest=_digest(f"{revision} event"), reference_ledger_digest=_digest(f"{revision} reference"),
        temporal_projection_digest=_digest(f"{revision} temporal"), trust_projection_digest=_digest(f"{revision} trust"),
        conflict_replay_digest=_digest(f"{revision} conflict"), checkpoint_digest=_digest(f"{revision} checkpoint"),
        replay_authority_digest=_digest(f"{revision} replay"),
    )


@pytest.fixture
def result(boundary: ObservationRecoveryBoundary) -> GovernanceObservationResult:
    return GovernanceObservationResult(
        activation_digest=boundary.activation_digest(), sequence=boundary.prior_head.sequence + 1,
        suppression_id=_digest("suppression"), plan_digest=_digest("plan"), closure_digest=_digest("closure"),
        control_effect_digest=_digest("control"), before=_state("before"), after=_state("after"),
        effect=GovernanceSuppressionApplied(event_batch_digest=_digest("after event"), tombstone_set_digest=_digest("tombstones")),
    )


def test_governance_recovery_extends_authenticated_prefix_and_round_trips_separate_artifacts(
    boundary: ObservationRecoveryBoundary, writer: SemanticWriterCommitBinding, result: GovernanceObservationResult,
) -> None:
    boundary.require_prior_head(encoded_head=_HEAD_BYTES, decoded_head=boundary.prior_head)
    entry = GovernanceObservationEntry.create(boundary=boundary, writer=writer, result=result)
    assert entry.sequence == 4
    assert entry.previous_entry_digest == boundary.prior_head.last_entry_digest
    reopened = decode_governance_observation(encode_governance_observation(entry), artifact=GovernanceObservationEntry)
    restored_result = decode_governance_observation(encode_governance_observation(result), artifact=GovernanceObservationResult)
    assert reopened == entry and reopened.digest() == entry.digest()
    assert reopened.record_id() != restored_result.record_id()
    reopened.require_result(restored_result)
    head = ObservationRecoveryHead.create(reopened)
    timestamp = datetime(2026, 11, 28, tzinfo=UTC)
    head_row = encode_observation_recovery_record(head, timestamp=timestamp)
    decoded_head = decode_observation_recovery_record(head_row, artifact=ObservationRecoveryHead)
    decoded_head.require_entry(reopened)
    assert decoded_head.sequence == reopened.sequence
    assert decoded_head.last_result_digest == restored_result.digest()
    with pytest.raises(ValueError, match="canonical row"):
        decode_observation_recovery_record(
            head_row.model_copy(update={"text": "changed"}), artifact=ObservationRecoveryHead,
        )
    with pytest.raises(ValueError, match="governance entry"):
        decoded_head.model_copy(update={"last_entry_digest": _digest("other")}).require_entry(reopened)
    with pytest.raises(ValueError, match="immutable locator"):
        reopened.require_result(restored_result.model_copy(update={"closure_digest": _digest("substitution")}))


def test_governance_recovery_rejects_stale_writer_and_profile_reuse(
    boundary: ObservationRecoveryBoundary, writer: SemanticWriterCommitBinding, result: GovernanceObservationResult,
) -> None:
    with pytest.raises(ValidationError, match="advance both"):
        ObservationRecoveryBoundary.model_validate(boundary.model_copy(update={"successor_writer_epoch": 6}))
    with pytest.raises(ValidationError, match="cannot relax"):
        ObservationRecoveryBoundary.model_validate(boundary.model_copy(update={"successor_runtime_mode": "verified_semantic"}))
    old_registry = boundary.target.model_copy(update={"registry_publication_digest": boundary.prior_registry_publication_digest})
    with pytest.raises(ValidationError, match="registered successor"):
        ObservationRecoveryBoundary.model_validate(boundary.model_copy(update={"target": old_registry}))
    with pytest.raises(ValidationError, match="writer does not match"):
        GovernanceObservationEntry.create(
            boundary=boundary, writer=writer.model_copy(update={"activation_digest": _digest("other seal")}), result=result,
        )
    with pytest.raises(ValueError, match="verified archive"):
        boundary.require_prior_head(encoded_head=b"other archive", decoded_head=boundary.prior_head)
    with pytest.raises(ValueError, match="verified archive"):
        boundary.require_prior_head(
            encoded_head=_HEAD_BYTES, decoded_head=boundary.prior_head.model_copy(update={"sequence": 4}),
        )


def test_native_observation_advances_the_governance_head_without_reusing_the_legacy_entry_digest(
    boundary: ObservationRecoveryBoundary, writer: SemanticWriterCommitBinding, result: GovernanceObservationResult,
) -> None:
    governance = GovernanceObservationEntry.create(boundary=boundary, writer=writer, result=result)
    previous = ObservationRecoveryHead.create(governance)
    material = build_clean_room_proposal_catalogs(
        source_id="source:after-recovery", source_digest=_digest("after-recovery source"),
        source_text="Ada works.", require_text_digest=False,
    )
    outcome = CanonicalSourceTerminalOutcomeRecord.create(
        core=CanonicalSourceTerminalOutcomeCore.create(
            ingestion_record_kind="source_terminal_outcome",
            source_id=material.source_id, source_digest=material.source_digest,
            delivery_principal_binding_digest=_digest("principal"), delivery_key_digest=_digest("delivery"),
            segment_governance_carriers=material.governance_carrier_artifact.segment_governance,
            message_admission_carriers=material.governance_carrier_artifact.message_admissions,
            governance_carrier_artifact=material.governance_carrier_artifact,
            required_outcome_scopes=material.governance_carrier_artifact.required_outcome_scopes,
            operation_fence_id="fence:after-recovery", operation_ids=("operation:after-recovery",),
            final_status="evidence_only", group_result_digests=(),
        ),
        preparation_fingerprint=material.preparation_fingerprint,
    )
    payload_digest = _digest("native source payload")
    delta = build_source_finalization_observation_delta(
        source_outcome=outcome, observation_delta_id="delta:after-recovery",
        observation_revision_before=previous.observation_revision,
        observation_revision_after=observation_recovery_successor_revision(
            previous, target=boundary.target, payload_digest=payload_digest,
        ),
        observation_schema_fingerprint=boundary.target.observation_schema_fingerprint,
    )
    entry = ObservationLedgerEntry(
        schema_version=1, repository_id=previous.repository_id, activation_digest=previous.activation_digest,
        sequence=previous.sequence + 1, previous_entry_digest=previous.last_entry_digest,
        semantic_payload_digest=payload_digest, delta=delta,
        result_locator=ObservationSourceResultLocator(
            schema_version=1, kind="source_terminal", immutable_record_id="member:after-recovery",
            source_id=outcome.source_id, source_digest=outcome.source_digest, source_operation_id="operation:after-recovery",
            operation_fence_id=outcome.operation_fence_id, namespace_id="namespace:after-recovery",
            artifact_generation=1, member_id="canonical-source-result", publication_request_digest=_digest("native request"),
        ),
        result_digest=_digest("native source result"), entry_digest=_digest("legacy body digest"),
    )
    native = NativeObservationRecoveryEntry.create(entry, target=boundary.target)
    row = encode_observation_recovery_record(native, timestamp=datetime(2026, 11, 28, tzinfo=UTC))
    restored = decode_observation_recovery_record(row, artifact=NativeObservationRecoveryEntry)
    successor = ObservationRecoveryHead.advance(native=restored, previous=previous)
    assert restored == native
    assert successor.sequence == governance.sequence + 1
    assert successor.last_entry_digest == native.digest() != entry.entry_digest
    assert successor.last_delta_digest == delta.delta_digest
    assert successor.last_result_record_id == entry.result_locator.immutable_record_id
    assert successor.record_id() == previous.record_id()
    with pytest.raises(ValueError, match="exact prior head"):
        ObservationRecoveryHead.advance(
            native=restored, previous=previous.model_copy(update={"last_entry_digest": _digest("stale head")}),
        )
    with pytest.raises(ValueError, match="canonical row"):
        decode_observation_recovery_record(row.model_copy(update={"memory_id": "wrong"}), artifact=NativeObservationRecoveryEntry)


def test_governance_recovery_rejects_reordered_entries_and_noncanonical_artifacts(
    boundary: ObservationRecoveryBoundary, writer: SemanticWriterCommitBinding, result: GovernanceObservationResult,
) -> None:
    entry = GovernanceObservationEntry.create(boundary=boundary, writer=writer, result=result)
    with pytest.raises(ValidationError, match="global ordering"):
        GovernanceObservationEntry.model_validate(entry.model_copy(update={"previous_entry_digest": _digest("other entry")}))
    with pytest.raises(ValueError):
        decode_governance_observation(encode_governance_observation(entry) + b" ", artifact=GovernanceObservationEntry)
    with pytest.raises(ValidationError, match="versions must be integers"):
        decode_governance_observation(
            encode_typed_value({
                "profile_version": 4,
                "schema_id": "GovernanceObservationResult",
                "body": {**result.model_dump(mode="python"), "schema_version": True},
            }),
            artifact=GovernanceObservationResult,
        )


def test_governance_absence_proof_cannot_claim_graph_changes(result: GovernanceObservationResult) -> None:
    absent = GovernanceSuppressionAbsent(absence_proof_digest=_digest("absence inventory"))
    with pytest.raises(ValidationError, match="cannot change"):
        GovernanceObservationResult.model_validate(result.model_copy(update={"effect": absent}))
    unchanged = GovernanceObservationResult.model_validate(result.model_copy(update={"effect": absent, "after": result.before}))
    assert unchanged.digest() != result.digest()
    resigned = result.before.model_copy(update={
        "checkpoint_digest": _digest("fresh checkpoint"), "replay_authority_digest": _digest("fresh replay"),
    })
    assert GovernanceObservationResult.model_validate(
        result.model_copy(update={"effect": absent, "after": resigned}),
    ).after == resigned
    with pytest.raises(ValidationError, match="checkpoint and replay together"):
        GovernanceObservationResult.model_validate(result.model_copy(update={
            "effect": absent,
            "after": resigned.model_copy(update={"replay_authority_digest": result.before.replay_authority_digest}),
        }))
    with pytest.raises(ValidationError, match="new event"):
        GovernanceObservationResult.model_validate(result.model_copy(update={"after": result.before}))


@pytest.fixture
def measured_package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    package = tmp_path / "memorii"
    (package / "core" / "memory_evolution").mkdir(parents=True)
    (package / "__init__.py").write_bytes(b"# package\n")
    codec = package / "core" / "memory_evolution" / "observation_recovery.py"
    codec.write_bytes(b"# profile4\n")
    monkeypatch.setattr(memorii, "__file__", str(package / "__init__.py"))
    monkeypatch.setattr(observation_recovery, "__file__", str(codec))
    return codec


def _signed_target() -> tuple[SignedObservationRecoveryTarget, bytes]:
    key = Ed25519PrivateKey.generate()
    public_key = key.public_key().public_bytes_raw()
    manifest = ObservationRecoveryTargetManifest(
        installation_id="installation", repository_id="partition",
        prior_registry_publication_digest=_digest("prior publication"), graph_schema_fingerprint="graph",
        installed_package_digest=installed_observation_recovery_package_digest(),
        trusted_key_fingerprint=sha256(public_key).hexdigest(),
    )
    return SignedObservationRecoveryTarget(
        manifest=manifest, signature_hex=key.sign(manifest.signature_preimage()).hex(),
    ), public_key


def _verify_target(
    signed: SignedObservationRecoveryTarget, public_key: bytes, *, selected_digest: str, repository: str = "partition",
) -> ObservationRecoveryTarget:
    return verify_observation_recovery_target(
        signed, trusted_public_key=public_key, expected_target_digest=selected_digest,
        installation_id="installation", repository_id=repository,
        prior_registry_publication_digest=_digest("prior publication"), graph_schema_fingerprint="graph",
    )


def test_target_requires_independent_key_digest_scope_and_signature(measured_package: Path) -> None:
    signed, public_key = _signed_target()
    selected_digest = signed.digest()
    target = _verify_target(signed, public_key, selected_digest=selected_digest)
    assert target == signed.manifest.target()
    assert target.registry_publication_digest != signed.manifest.prior_registry_publication_digest
    with pytest.raises(ValueError, match="selected target"):
        _verify_target(signed, public_key, selected_digest=_digest("different target"))
    with pytest.raises(ValueError, match="archive scope"):
        _verify_target(signed, public_key, selected_digest=selected_digest, repository="other partition")
    with pytest.raises(ValueError, match="deployment key"):
        _verify_target(signed, b"X" * 32, selected_digest=selected_digest)
    corrupt = signed.model_copy(update={"signature_hex": "0" * 128})
    with pytest.raises(ValueError, match="signature is invalid"):
        _verify_target(corrupt, public_key, selected_digest=corrupt.digest())


def test_target_rechecks_same_size_codec_substitution_and_refuses_symlinks(measured_package: Path) -> None:
    signed, public_key = _signed_target()
    _verify_target(signed, public_key, selected_digest=signed.digest())
    before = measured_package.stat()
    measured_package.write_bytes(b"# profile3\n")
    os.utime(measured_package, ns=(before.st_atime_ns, before.st_mtime_ns))
    with pytest.raises(ValueError, match="installed package"):
        _verify_target(signed, public_key, selected_digest=signed.digest())
    (measured_package.parent / "codec-alias").symlink_to(measured_package)
    with pytest.raises(ValueError, match="unsafe file"):
        installed_observation_recovery_package_digest()


def test_target_refuses_missing_codec_source(measured_package: Path) -> None:
    measured_package.unlink()
    with pytest.raises(ValueError, match="lacks its codec source"):
        installed_observation_recovery_package_digest()

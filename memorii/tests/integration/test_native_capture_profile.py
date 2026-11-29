"""Owner capture attestations on signed native observations."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import pytest
from memorii.core.harness_state.managed_enrollment import HostEnrollmentReceipt, ManagedHostEnrollment
from memorii.core.harness_state.native_sources import resolve_native_source_binding
from memorii.core.harness_state.sidecar import RuntimeSidecar
from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
)
from memorii.core.memory_evolution.record_projection import source_observation_from_record
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.persistence.runtime_contracts import RuntimeCommandReceipt
from memorii.core.provider.ingestion import ProviderIngestionCoordinator
from memorii.core.semantic_ingestion.source_preparation import BootstrapTextPreparationProducer, TextPreparationRequest
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.tools.runtime_operator import main as operator


@pytest.mark.parametrize("host", ("pi", "openclaw"))
def test_native_capture_profile_is_verified_and_sealed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], host: Literal["pi", "openclaw"],
) -> None:
    installation = tmp_path / "installation"
    owner = ["--installation-root", str(installation), "--owner-principal", "owner:test"]
    capability_file = tmp_path / "owner-capability"
    assert operator([*owner, "init", "--capability-output", str(capability_file)]) == 0
    capsys.readouterr()
    owner.extend(("--capability-file", str(capability_file)))

    def enrollment_args(source: NativeSourceScope, destination: Path, *arguments: str) -> list[str]:
        return [
            *owner, "runtime-grant", "enroll-native", "--operation-id", destination.name,
            "--principal", "enrolled-user", "--native-source", source.model_dump_json(),
            "--expires-at", expiry, "--credential-output", str(destination), *arguments,
        ]

    expiry = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    profile = NativeCaptureProfile(agent_id="agent:bound", language="en")
    earlier_source = NativeSourceScope(kind=host, session_id="earlier")
    earlier_file = tmp_path / "earlier-credential"
    earlier_args = enrollment_args(
        earlier_source, earlier_file, "--goal", "Track project ownership",
        "--native-capture-profile", profile.model_dump_json(),
    )
    assert operator(earlier_args) == 0
    earlier_enrollment = HostEnrollmentReceipt.model_validate_json(capsys.readouterr().out)
    assert operator(earlier_args) == 0
    assert HostEnrollmentReceipt.model_validate_json(capsys.readouterr().out) == earlier_enrollment

    different_profile = NativeCaptureProfile(agent_id="agent:other", language="en")
    assert operator([*earlier_args[:-1], different_profile.model_dump_json()]) == 3
    capsys.readouterr()
    assert operator(enrollment_args(
        earlier_source, tmp_path / "rotation-credential", "--task-id", earlier_enrollment.task_id,
        "--replaces-grant-id", earlier_enrollment.command_grant_id,
        "--native-capture-profile", different_profile.model_dump_json(),
    )) == 3
    capsys.readouterr()

    fresh_source = NativeSourceScope(kind=host, session_id="fresh")
    fresh_file = tmp_path / "fresh-credential"
    assert operator(enrollment_args(fresh_source, fresh_file, "--task-id", earlier_enrollment.task_id)) == 0
    capsys.readouterr()

    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    verified = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
    prepare = BootstrapTextPreparationProducer(profile=verified)

    with StorageAdministrationService(installation) as administration:
        enrollment = ManagedHostEnrollment(administration)
        spool = open_managed_spool(administration)
        sidecar = RuntimeSidecar.for_managed_installation(
            administration, credentials=enrollment.credentials, enrollment=enrollment, spool=spool,
        )

        def capture_body(source: NativeSourceScope) -> dict[str, object]:
            return {
                "task_id": earlier_enrollment.task_id, "source": source.model_dump(mode="json"),
                "delivery_id": "project-ownership", "text": "Atlas owner is Bob.",
            }

        def capture(secret: str, body: dict[str, object]) -> tuple[int, bytes]:
            return sidecar.handle_native_source_request(
                bearer_token=secret, origin=None, host=None, body=json.dumps(body).encode(), capture=True,
            )

        earlier_secret = earlier_file.read_text()
        fresh_secret = fresh_file.read_text()
        assert capture(fresh_secret, capture_body(earlier_source))[0] == 403
        assert capture(
            earlier_secret, {**capture_body(earlier_source), "native_capture_profile": profile.model_dump()},
        )[0] == 400

        for secret, source, expected_profile in (
            (earlier_secret, earlier_source, profile),
            (fresh_secret, fresh_source, None),
        ):
            status, raw_receipt = capture(secret, capture_body(source))
            assert status == 200
            receipt = RuntimeCommandReceipt.model_validate_json(raw_receipt)
            assert receipt.operation_origin is not None and receipt.source_admission is not None
            retry_status, retry = capture(secret, capture_body(source))
            assert retry_status == 200 and RuntimeCommandReceipt.model_validate_json(retry) == receipt
            entry = spool.find(receipt.operation_origin)
            assert entry is not None and entry.state == "committed"
            with administration.verified_operation_context() as (_, publication):
                ingress, _, _ = resolve_native_source_binding(
                    administration, entry.delivery.command, receipt.operation_origin, publication,
                )
            plane = MemoryPlaneService(record_store=administration.memory_plane_store())
            record = plane.get_record(receipt.source_admission.source_id)
            assert record is not None
            digest = receipt.source_admission.provider_source_digest
            assert ProviderIngestionCoordinator.retained_authenticated_ingress_from_record(
                source=record, source_digest=digest,
            ) == ingress
            egress = ingress.semantic_egress_governance
            assert egress is not None and (egress.provider, egress.model, egress.region) == ("local", "none", "local")
            request = TextPreparationRequest(
                observation=source_observation_from_record(record),
                policy=verified.artifacts.profile_manifest.preparation_policy,
            )
            if expected_profile is None:
                assert record.agent_id is ingress.authenticated_agent_id is ingress.language_declaration is None
                with pytest.raises(ValueError, match="missing_language_declaration"):
                    prepare(request)
            else:
                assert record.agent_id == ingress.authenticated_agent_id == expected_profile.agent_id
                assert ingress.language_declaration == expected_profile.language
                prepared = prepare(request)
                assert prepared.source_id == record.memory_id and prepared.source_digest == digest
                assert prepared.sentence_spans and prepared.token_spans

"""Exercise native source capture on a sealed semantic replacement."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager, redirect_stdout
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from io import StringIO
from pathlib import Path
from typing import Literal
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_memory_authority import NativeMemoryDeployment, NativeMemoryDeploymentRequest
from memorii.core.harness_state.native_memory_recall import (
    NativeCommittedFact,
    NativeMemoryRecall,
    NativeMemoryRecallRequest,
)
from memorii.core.harness_state.native_sources import (
    NativeSourceCaptureRequest,
    NativeSourceRecall,
    NativeSourceRecallRequest,
)
from memorii.core.harness_state.sidecar import RuntimeSidecar, SidecarError, serve_loopback
from memorii.core.harness_state.write_authority import (
    NativeCaptureProfile,
    NativeLocalProjectProducerProfile,
    NativeSourceScope,
)
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
from memorii.core.persistence.runtime_contracts import RuntimeCommandReceipt
from memorii.core.persistence.runtime_repository import RuntimeStateRepository
from memorii.core.semantic_ingestion.catalog_authority import (
    StructuredGrantState,
    ThreePredicateSeedCatalogAuthorityRepository,
    structured_grant_state_record_id,
)
from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
from memorii.core.storage_administration.native_enrollment_recovery import enroll_replacement_native
from memorii.core.storage_administration.native_memory_recovery import (
    configure_recovered_native_memory,
    issue_native_memory_recall_with_recovery,
)
from memorii.core.storage_administration.native_processing_source_recovery import (
    issue_recovered_native_processing_source_grant,
)
from memorii.core.storage_administration.operator import (
    ModeChangeRequest,
    StorageAdministrationOperator,
    mint_owner_capability,
)
from memorii.core.storage_administration.operator_governance import ForgetTargetSelector, GovernanceOperator
from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
from memorii.core.storage_administration.recovery_authority import (
    IndependentRecoveryCustody,
    PendingRecoveryHead,
    RecoveryAuthorityError,
    RetainedRecoveryTrust,
    SealedRecoveryHead,
)
from memorii.core.storage_administration.replacement_restore import HistoricalReplayConfiguration
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.core.storage_administration.structured_grant_recovery import revoke_structured_grant_with_recovery
from memorii.core.storage_administration.suppression_journal import read_suppression_records
from memorii.core.storage_administration.suppression_recovery import (
    apply_suppression_with_recovery,
    enforce_nonsemantic_suppression_with_recovery,
)
from memorii.stores.sqlite.private_storage import read_private_file, write_private_file
from memorii.tools.runtime_operator import main as operator_main

_CAPTURE = "/v1/runtime/source/capture"
_RECALL = "/v1/runtime/source/recall"
_MEMORY_RECALL = "/v1/runtime/memory/recall"


@dataclass(frozen=True)
class RecoveredNativeRecallWitness:
    query: str
    facts: tuple[NativeCommittedFact, ...]
    archived_source: NativeSourceScope
    archived_bearer: Path


def _post(url: str, route: str, secret: str, payload: str) -> tuple[int, bytes]:
    endpoint = urlsplit(url)
    assert endpoint.hostname == "127.0.0.1" and endpoint.port is not None
    connection = HTTPConnection(endpoint.hostname, endpoint.port, timeout=20)
    try:
        connection.request("POST", route, body=payload.encode(), headers={
            "Authorization": f"Bearer {secret}", "Content-Type": "application/json",
        })
        response = connection.getresponse()
        return response.status, response.read(1 << 20)
    finally:
        connection.close()


def rehearse_recovered_native_capture(
    destination: Path, *, tmp_path: Path, custody: IndependentRecoveryCustody, public_key: bytes,
    recovery_key: bytes, historical_replay: HistoricalReplayConfiguration, owner_principal: str, task_id: str,
    before_revocation: Callable[[], None] | None = None, verify_derived_recall: bool = False,
    derived_witness: RecoveredNativeRecallWitness | None = None,
    verify_processing_source_grant: bool = False,
) -> None:
    """Capture both enrolled sources, reopen, suppress one and revoke its reader."""

    verify_derived_recall = verify_derived_recall or derived_witness is not None

    def owner(administration: StorageAdministrationService) -> ReadGrantRecoveryOwner:
        return ReadGrantRecoveryOwner(
            administration, custody=custody, public_key=public_key, recovery_key=recovery_key,
        )

    @contextmanager
    def listener() -> Iterator[str]:
        with StorageAdministrationService(destination, use_registered_writers=True) as administration:
            live = LiveRecoveryAuthority.acquire(
                owner(administration), capability=mint_owner_capability(administration, owner_principal),
                historical_replay=historical_replay,
            )
            enrollment = ManagedHostEnrollment(administration)
            sidecar = RuntimeSidecar.for_managed_installation(
                administration, credentials=enrollment.credentials, spool=open_managed_spool(administration),
                enrollment=enrollment, live_recovery=live,
            )
            url, server = serve_loopback(sidecar)
            try:
                yield url
            finally:
                server.shutdown()
                server.server_close()

    def change_mode(
        administration: StorageAdministrationService, target_mode: Literal["active", "read_only"], operation_id: str,
    ) -> None:
        revision = StorageAdministrationOperator(administration).status().control_revision
        assert revision is not None
        change_mode_with_recovery(
            owner(administration), ModeChangeRequest(
                target_mode=target_mode, expected_control_revision=revision,
                reason="Rehearse active native capture on the sealed semantic generation",
            ),
            operation_id=operation_id, capability=mint_owner_capability(administration, owner_principal),
        )

    pi = NativeSourceScope(kind="pi", session_id="recovered-pi")
    claw = NativeSourceScope(kind="openclaw", session_id="recovered-openclaw")
    scopes = (pi, claw)
    with StorageAdministrationService(destination, use_registered_writers=True) as administration:
        task = RuntimeStateRepository(administration.partition()).get_task(task_id)
        assert task is not None
        capability = mint_owner_capability(administration, owner_principal)
        profile = NativeCaptureProfile(agent_id="agent:local", language="en") if verify_derived_recall else None
        if verify_processing_source_grant:
            assert profile is not None
            profile = NativeCaptureProfile(
                agent_id=profile.agent_id, language=profile.language,
                local_producer=NativeLocalProjectProducerProfile(
                    mode="local_project_assertions_v1",
                    catalog_digest=ThreePredicateSeedCatalogAuthorityRepository().resolve_base().catalog_digest,
                ),
            )
        if profile is not None:
            request = NativeMemoryDeploymentRequest(
                task_id=task_id, principal=task.principal, agent_id=profile.agent_id,
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )

            def provision():
                return configure_recovered_native_memory(
                    owner(administration), request, operation_id="configure-recovered-native-memory",
                    capability=capability, historical_replay=historical_replay,
                )

            with (
                patch.object(administration, "_commit_publication", side_effect=OSError("interrupted native grant publication")),
                pytest.raises(OSError, match="interrupted native grant publication"),
            ):
                provision()
            assert isinstance(custody.current().payload, PendingRecoveryHead)
            with (
                patch.object(custody, "_seal_locked", side_effect=OSError("interrupted native deployment seal")),
                pytest.raises(OSError, match="interrupted native deployment seal"),
            ):
                provision()
            assert isinstance(custody.current().payload, PendingRecoveryHead)
            seal = custody._seal_locked

            def seal_then_lose_reply(head, *, effects):
                seal(head, effects=effects)
                raise OSError("lost native deployment seal response")

            with (
                patch.object(custody, "_seal_locked", side_effect=seal_then_lose_reply),
                pytest.raises(OSError, match="lost native deployment seal response"),
            ):
                provision()
            deployment_seal = custody.current_sealed()

        enrollments = []
        for scope in scopes:
            handoff = tmp_path / f"recovered-native-{scope.kind}-bearer"
            receipt = enroll_replacement_native(
                owner(administration), HostEnrollmentRequest(
                    operation_id=f"recovered-native-{scope.kind}", task_id=task_id, principal=task.principal,
                    source=scope, expires_at=datetime.now(UTC) + timedelta(hours=1), native_capture_profile=profile,
                ),
                capability=capability, credential_file=handoff,
            )
            enrollments.append((scope, receipt, read_private_file(handoff, limit=256).decode("ascii")))
        if profile is not None:
            assert custody.current_sealed() != deployment_seal
            deployment = provision()
            current = custody.current_sealed().payload
            assert isinstance(current, SealedRecoveryHead)
            trust = RetainedRecoveryTrust(
                custody_id=current.anchor.custody_id,
                installation_id=deployment.installation_id, repository_id=deployment.repository_id,
                signer_key_id=administration._signer_key_id, public_key_hex=public_key.hex(),
            )
            trust_file = tmp_path / "native-recovery-trust.json"
            key_file = tmp_path / "native-recovery.key"
            request_file = tmp_path / "native-deployment.json"
            capability_file = tmp_path / "native-recovery-owner.cap"
            write_private_file(trust_file, trust.model_dump_json().encode(), exclusive=True)
            write_private_file(key_file, recovery_key, exclusive=True)
            write_private_file(request_file, request.model_dump_json().encode(), exclusive=True)
            write_private_file(capability_file, capability.capability_digest.encode("ascii"), exclusive=True)
            output = StringIO()
            with redirect_stdout(output):
                result = operator_main([
                    "--installation-root", str(destination), "--owner-principal", owner_principal,
                    "--capability-file", str(capability_file), "recovery", "configure-recovered-native-memory",
                    "--custody-root", str(custody.directory), "--trust-file", str(trust_file),
                    "--control-recovery-key-file", str(key_file), "--deployment-file", str(request_file),
                    "--operation-id", "configure-recovered-native-memory",
                ], historical_replay=historical_replay)
            assert result == 0 and NativeMemoryDeployment.model_validate_json(output.getvalue()) == deployment
        if verify_processing_source_grant:
            recovery = owner(administration)
            pi_command_id = enrollments[0][1].command_grant_id
            claw_command_id = enrollments[1][1].command_grant_id

            def provision_source(command_grant_id: str = pi_command_id):
                return issue_recovered_native_processing_source_grant(
                    recovery, command_grant_id, operation_id="issue-recovered-processing-source",
                    capability=capability, historical_replay=historical_replay,
                )

            original_seal = custody.current_sealed()
            with (
                patch.object(administration, "_commit_publication", side_effect=OSError("interrupted source grant publication")),
                pytest.raises(OSError, match="interrupted source grant publication"),
            ):
                provision_source()
            assert isinstance(custody.current().payload, PendingRecoveryHead)
            with pytest.raises(RecoveryAuthorityError, match="another native processing command"):
                provision_source(claw_command_id)
            with (
                patch.object(custody, "_seal_locked", side_effect=OSError("interrupted source grant seal")),
                pytest.raises(OSError, match="interrupted source grant seal"),
            ):
                provision_source()
            assert isinstance(custody.current().payload, PendingRecoveryHead)
            source_grant = provision_source()
            assert custody.current_sealed() != original_seal
            assert provision_source() == source_grant
            source_id = structured_grant_state_record_id("source", source_grant.grant_id)
            source_row = administration.memory_plane_store().get_record(source_id)
            assert source_row is not None
            assert StructuredGrantState.model_validate(source_row.content["state"]) == StructuredGrantState(
                schema_version=1, grant_kind="source", grant=source_grant, active=True,
            )
            revoke_structured_grant_with_recovery(
                recovery, grant_kind="source", grant_id=source_grant.grant_id,
                operation_id="revoke-recovered-processing-source", capability=capability,
            )
            assert provision_source() == source_grant
            source_row = administration.memory_plane_store().get_record(source_id)
            assert source_row is not None
            assert not StructuredGrantState.model_validate(source_row.content["state"]).active
            with pytest.raises(PreplanningStoreError, match="terminally revoked"):
                issue_recovered_native_processing_source_grant(
                    recovery, pi_command_id, operation_id="reissue-revoked-processing-source",
                    capability=capability, historical_replay=historical_replay,
                )
        change_mode(administration, "active", "enable-recovered-native-actors")

    def derived_recall(url: str, scope: NativeSourceScope, secret: str) -> tuple[int, bytes]:
        return _post(url, _MEMORY_RECALL, secret, NativeMemoryRecallRequest(
            task_id=task_id, source=scope,
            query=derived_witness.query if derived_witness is not None else "Who is the owner of the Atlas project?",
        ).model_dump_json())

    def require_derived_recall(url: str, scope: NativeSourceScope, secret: str) -> None:
        status, body = derived_recall(url, scope, secret)
        assert status == 200, body
        facts = NativeMemoryRecall.model_validate_json(body).facts
        if derived_witness is not None:
            assert facts == derived_witness.facts

    if verify_derived_recall:
        with listener() as url:
            for scope, _, secret in enrollments:
                assert derived_recall(url, scope, secret)[0] == 403
        with StorageAdministrationService(destination, use_registered_writers=True) as administration:
            recovery = owner(administration)
            capability = mint_owner_capability(administration, owner_principal)
            derived_grants = [issue_native_memory_recall_with_recovery(
                recovery, enrolled.command_grant_id, operation_id=f"issue-native-recall-{scope.kind}", capability=capability,
            ) for scope, enrolled, _ in enrollments]
        with listener() as url:
            for scope, _, secret in enrollments:
                require_derived_recall(url, scope, secret)
                other_scope = claw if scope == pi else pi
                assert derived_recall(url, other_scope, secret)[0] == 403
            if derived_witness is not None:
                archived_secret = read_private_file(derived_witness.archived_bearer, limit=256).decode("ascii")
                archived_request = NativeSourceRecallRequest(
                    task_id=task_id, source=derived_witness.archived_source,
                ).model_dump_json()
                for status, body in (
                    derived_recall(url, derived_witness.archived_source, archived_secret),
                    _post(url, _RECALL, archived_secret, archived_request),
                ):
                    assert status == 401
                    assert SidecarError.model_validate_json(body) == SidecarError(code="unauthenticated", retryable=False)
                for _, _, fresh_secret in enrollments:
                    assert _post(url, _RECALL, fresh_secret, archived_request)[0] == 403
        with StorageAdministrationService(destination, use_registered_writers=True) as administration:
            owner(administration).revoke(
                derived_grants[0].grant_id, operation_id="revoke-recovered-native-derived-pi",
                capability=mint_owner_capability(administration, owner_principal), allow_active=True,
            )
        with listener() as url:
            assert derived_recall(url, pi, enrollments[0][2])[0] == 403
            require_derived_recall(url, claw, enrollments[1][2])

    sealed = custody.current_sealed()
    captured = []
    with (
        listener() as url,
        patch.object(
            SqliteMemoryPlaneStore, "read_write_snapshot",
            side_effect=AssertionError("native capture must use bounded lookups after startup"),
        ),
        patch.object(
            SemanticIngestionAtomicStore, "semantic_replay_state",
            side_effect=AssertionError("native capture must not replay the semantic graph"),
        ),
    ):
        for scope, _, secret in enrollments:
            capture = NativeSourceCaptureRequest(
                task_id=task_id, source=scope, delivery_id=f"native-semantic-{scope.kind}-turn",
                text=f"synthetic {scope.kind} replacement observation",
            )
            status, body = _post(url, _CAPTURE, secret, capture.model_dump_json())
            assert status == 200, body
            receipt = RuntimeCommandReceipt.model_validate_json(body)
            assert receipt.status == "committed" and receipt.source_admission is not None
            status, retry = _post(url, _CAPTURE, secret, capture.model_dump_json())
            assert status == 200 and RuntimeCommandReceipt.model_validate_json(retry) == receipt
            captured.append((capture, receipt.source_admission.source_id))
    assert custody.current_sealed() == sealed

    with StorageAdministrationService(destination, use_registered_writers=True) as administration:
        proof = owner(administration).verify_ordinary_publications(
            capability=mint_owner_capability(administration, owner_principal),
        )
        assert proof.publication_digest == administration.acquire_verified_snapshot().tuple_digest

    def recall(url: str, scope: NativeSourceScope, secret: str) -> tuple[int, bytes]:
        return _post(url, _RECALL, secret, NativeSourceRecallRequest(task_id=task_id, source=scope).model_dump_json())

    with listener() as url:
        for (scope, _, secret), (capture, source_id) in zip(enrollments, captured, strict=True):
            status, body = recall(url, scope, secret)
            assert status == 200, body
            message, = NativeSourceRecall.model_validate_json(body).messages
            assert (message.source_id, message.text) == (source_id, capture.text)
            other_scope = claw if scope == pi else pi
            assert recall(url, other_scope, secret)[0] == 403

    if before_revocation is not None:
        before_revocation()

    (pi_capture, pi_source_id), (claw_capture, _) = captured
    (_, pi_grant, pi_secret), (_, _, claw_secret) = enrollments
    with StorageAdministrationService(destination, use_registered_writers=True) as administration:
        recovery = owner(administration)
        capability = mint_owner_capability(administration, owner_principal)
        change_mode(administration, "read_only", "maintenance-recovered-native-suppression")
        plan = GovernanceOperator(StorageAdministrationOperator(administration)).plan_forget(
            capability=capability, scope_note="Suppress an exact enrolled native source",
            selectors=(ForgetTargetSelector(selector_kind="record", selector_id=pi_source_id),),
        )
        before = {record.suppression_id for record in read_suppression_records(destination / "control")}
        apply_suppression_with_recovery(recovery, plan, operation_id="suppress-native-pi", capability=capability)
        suppression, = {
            record.suppression_id for record in read_suppression_records(destination / "control")
        } - before
        enforce_nonsemantic_suppression_with_recovery(
            recovery, suppression, operation_id="enforce-native-pi-suppression", capability=capability,
        )
        change_mode(administration, "active", "resume-recovered-native-after-suppression")
    with listener() as url:
        status, body = recall(url, pi, pi_secret)
        assert status == 200 and NativeSourceRecall.model_validate_json(body).messages == ()
        assert pi_capture.text.encode() not in body
        status, body = recall(url, claw, claw_secret)
        assert status == 200 and claw_capture.text.encode() in body

    with StorageAdministrationService(destination, use_registered_writers=True) as administration:
        owner(administration).revoke(
            pi_grant.read_grant_id, operation_id="revoke-active-native-pi",
            capability=mint_owner_capability(administration, owner_principal), allow_active=True,
        )
    with listener() as url:
        assert recall(url, pi, pi_secret)[0] == 403
        assert recall(url, claw, claw_secret)[0] == 200
        if verify_derived_recall:
            assert derived_recall(url, pi, pi_secret)[0] == 403
            require_derived_recall(url, claw, claw_secret)

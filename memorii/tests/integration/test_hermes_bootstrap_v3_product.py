"""Level 2 product proof for the installed Hermes Bootstrap V3 path."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from datetime import UTC, datetime, timedelta, timezone
from hashlib import file_digest
from importlib.metadata import entry_points
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from memorii.core.memory_evolution.admission import source_admission_source_digest
from memorii.core.memory_evolution.record_projection import (
    runtime_context_records_from_committed_claims,
)
from memorii.core.semantic_ingestion.hermes_completed_turn_admission import (
    HermesCompletedTurnAdmissionRequest,
    HermesCompletedTurnAdmissionService,
    HermesCompletedTurnMessage,
)
from memorii.core.semantic_ingestion.hermes_completed_turn_runtime import (
    _canonical_messages_digest,
)
from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    inspect_local_memory,
)
from memorii.integrations.hermes_local_authority import (
    main as memorii_hermes_main,
)
from tests.unit.integrations.test_hermes_memory_provider_bridge import bridge_module  # noqa: F401 - pytest fixture


def _context(home: Path, *, session_id: str, agent_identity: object | None = "profile:primary") -> SimpleNamespace:
    return SimpleNamespace(
        storage_root=home / "memorii",
        hermes_home=home,
        session_id=session_id,
        user_id="user:ada",
        agent_identity=agent_identity,
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )


def _response(_: object, **kwargs: object) -> str:
    source = str(kwargs.get("source_segment"))
    if "Mars Venus 001 project status is active." in source:
        return (
            '{"abstained":false,"candidates":[{'
            '"predicate_id":"project_status",'
            '"assertion_quote":"Mars Venus 001 project status is active.",'
            '"subject_quote":"Mars Venus 001",'
            '"predicate_anchor_quote":"status",'
            '"value_quote":"active"}]}'
        )
    return (
        '{"abstained":false,"candidates":[{'
        '"predicate_id":"project_owner",'
        '"assertion_quote":"Mars Venus 001 project owner is Ada.",'
        '"subject_quote":"Mars Venus 001",'
        '"predicate_anchor_quote":"owner",'
        '"value_quote":"Ada"}]}'
    )


@pytest.mark.parametrize("provider_outcome", ["retryable", "rejected", "indeterminate", "accepted"])
def test_installed_luna_stanza_governed_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider_outcome: str,
) -> None:
    from memorii.core.semantic_ingestion.contracts import BootstrapProposalFactV3, ClaimAssertion
    from memorii.core.semantic_ingestion.luna_project_assertion_transport import LunaResponsesSdkError
    from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
        RECOVERY_DISPATCH_PROGRESS_FIELD,
        validate_luna_recovery_publication,
    )
    from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
    from memorii.integrations.hermes_local_authority import authorize_local_luna_stanza

    asset_path = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    if asset_path is None:
        pytest.skip("MEMORII_TEST_STANZA_ASSETS supplies the offline model inventory")
    citation = "The owner of the Saffron Quay project is Tessa Park"
    assertion = citation + "."
    selected_model = "gpt-5.4-nano" if provider_outcome == "accepted" else "gpt-6-luna"
    source_only = provider_outcome in {"rejected", "indeterminate"}
    calls = []

    def create(**kwargs: object) -> object:
        calls.append(kwargs)
        if provider_outcome == "retryable":
            raise LunaResponsesSdkError("controlled retry", status_code=503)
        if provider_outcome == "rejected":
            raise LunaResponsesSdkError("controlled denial", status_code=401)
        if provider_outcome == "indeterminate":
            raise LunaResponsesSdkError("controlled interruption", connection_error=True)
        return SimpleNamespace(
            status="completed", model=selected_model, output_text=json.dumps({
                "abstained": False, "candidates": [{
                    "predicate_id": "project_owner", "assertion_quote": citation, "subject_quote": "Saffron Quay",
                    "predicate_anchor_quote": "owner", "value_quote": "Tessa Park",
                }],
            }),
        )

    def sdk(**kwargs: object) -> object:
        assert kwargs["max_retries"] == 0
        assert kwargs["base_url"] == "https://api.openai.com/v1"
        return SimpleNamespace(responses=SimpleNamespace(create=create))

    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-key")
    sdk_module = ModuleType("openai")
    sdk_module.OpenAI = sdk
    sdk_module.OpenAIError = LunaResponsesSdkError
    monkeypatch.setitem(sys.modules, "openai", sdk_module)
    authorize_local_level2(hermes_home=tmp_path)
    source_assets = Path(asset_path)
    asset_root = tmp_path / "memorii" / "luna-stanza-assets"
    files = []
    for source in sorted([source_assets / "resources.json", *source_assets.glob("en/*/*.pt")]):
        relative = source.relative_to(source_assets)
        destination = asset_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        with source.open("rb") as stream:
            files.append({"path": relative.as_posix(), "sha256": file_digest(stream, "sha256").hexdigest()})
    profile = authorize_local_luna_stanza(
        hermes_home=tmp_path, model=selected_model, model_release_sha256="a" * 64,
        stanza_assets=LunaStanzaAssetInventory.model_validate({"files": files}),
    )
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    context = _context(tmp_path, session_id="session:recovery")
    binding = factory.load()(context, enable_ontology_observer=False)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(
            user_content=assertion, assistant_content="Understood.",
            messages=[
                {"role": "user", "content": assertion, "timestamp": "2026-09-24T20:00:00Z"},
                {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"},
            ],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id,
            received_at=datetime.now(UTC),
        )
        runtime.wait_for_idle(timeout=45)
        assert len(calls) == (3 if provider_outcome == "retryable" else 1)
        assert {call["model"] for call in calls} == {selected_model}
        plane = binding.service._memory_plane
        recovery_indexes = [
            record.content for record in plane.list_records()
            if record.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"
        ]
        index, = (index for index in recovery_indexes if index["state"] == "found")
        assert "provider_attempt_count" not in index
        recovery_key = index["recovery_key_digest"]
        replay = binding.service._semantic_atomic_store.reload_bootstrap_recovery_replay_v3(
            recovery_key_digest=recovery_key,
        )
        assert replay is not None
        payload = replay.source_normalization_request.proposal_run.proposal_payload
        progress = validate_luna_recovery_publication(index[RECOVERY_DISPATCH_PROGRESS_FIELD], payload)
        assert progress is not None and progress.profile_digest == profile.profile_digest
        origin = progress.proposal
        assert origin is not None
        if provider_outcome == "retryable":
            assert progress.dispatches == ("retryable_failure",) * 3
            assert origin.origin == "stanza" and origin.analyzer_manifest_digest == profile.stanza_manifest_digest
            assert [attempt.transport_status for attempt in payload.proposal_attempts] == ["failed"] * 3 + ["succeeded"]
        elif source_only:
            assert progress.dispatches == (("rejected",) if provider_outcome == "rejected" else ("reserved",))
            assert origin.origin == "source_only" and origin.analyzer_manifest_digest is None
            assert [attempt.transport_status for attempt in payload.proposal_attempts] == ["rejected", "succeeded"]
            assert not binding.service._semantic_atomic_store.semantic_replay_state().materialized_records
        else:
            assert progress.dispatches == ("accepted",)
            assert origin.origin == "luna" and origin.analyzer_manifest_digest is None
            assert [attempt.transport_status for attempt in payload.proposal_attempts] == ["succeeded"]
        if not source_only:
            proposal, = payload.normalized_proposals
            member, = proposal.operation_members
            assert isinstance(member, BootstrapProposalFactV3)
            assert member.predicate_id == "project_owner" and member.assertion.quote == citation
            span = member.assertion.span.projection_span
            assert (span.start, span.end) == (0, len(citation))
            claim, = (
                item.record for item in binding.service._semantic_atomic_store.semantic_replay_state().materialized_records
                if item.record_kind == "claim_assertion"
            )
            assert isinstance(claim, ClaimAssertion) and claim.claim_identity is not None
            assert claim.claim_identity.assertion_key_at_recording.slot.predicate_id == "project_owner"
    finally:
        runtime.close(timeout=5)
    reopened = factory.load()(context, enable_ontology_observer=False)
    assert reopened.completed_turn_runtime is not None
    try:
        retrieved = reopened.completed_turn_runtime.prefetch(
            query="Who owns Saffron Quay?", session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC),
        )
        if source_only:
            assert assertion not in retrieved
        else:
            assert assertion in retrieved
        assert len(calls) == (3 if provider_outcome == "retryable" else 1)
    finally:
        reopened.completed_turn_runtime.close(timeout=5)


def test_installed_hermes_outcome_lookup_joins_the_governed_terminal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.core.memory_evolution.admission import (
        SemanticIngestionOutcomeLookupRequest,
        SemanticIngestionOutcomeLookupResponse,
    )
    from memorii.core.memory_evolution.ingestion_contracts import DeliveryIdentity
    from memorii.core.provider.models import ProviderOperation
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesApiClient
    from memorii.core.storage_administration.revoked_identity_view import RevokedIdentities, RevokedIdentityView
    from memorii.domain.enums import SourceModality
    from memorii.integrations.authenticated_source import AuthenticatedSourceAdapter, AuthenticatedSourceSubmission
    from memorii.integrations.hermes_provider import HermesMemoryProvider

    assertion = "Mars Venus 001 project owner is Ada."
    calls: list[str] = []

    def complete(client: object, **kwargs: object) -> str:
        calls.append(str(kwargs["source_segment"]))
        return _response(client, **kwargs)

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(OpenAIResponsesApiClient, "complete", complete)
    authorize_local_level2(hermes_home=tmp_path)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(_context(tmp_path, session_id="session:owner"), enable_ontology_observer=False)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        service = binding.service
        provider = HermesMemoryProvider(service=service)
        plane = service._memory_plane
        atomic = service._semantic_atomic_store
        now = datetime.now(UTC)

        def issue_ingress(session_id: str):
            return binding.issue_ingress(SimpleNamespace(
                hook="sync_turn", session_id=session_id, user_id=binding.absent_author_id,
                received_at=now, agent_identity="profile:primary",
            ))

        owner_ingress = issue_ingress("session:owner")
        publish_terminal = atomic.persist_bootstrap_graph_terminal_v3
        pending_responses = []
        pending_snapshots = []

        def inspect_pending(*, request):
            pending_responses.append(provider.lookup_semantic_ingestion_outcome(
                SemanticIngestionOutcomeLookupRequest(
                    delivery_identity=request.operation_fence_binding.delivery_identity,
                ),
                authenticated_host_ingress=owner_ingress,
            ))
            pending_snapshots.append(plane.read_snapshot())
            return publish_terminal(request=request)

        with monkeypatch.context() as patch:
            patch.setattr(atomic, "persist_bootstrap_graph_terminal_v3", inspect_pending)
            result = AuthenticatedSourceAdapter(service).submit(
                AuthenticatedSourceSubmission(
                    operation=ProviderOperation.CHAT_USER_TURN,
                    content=assertion,
                    operation_id="test:owner-assertion",
                    role="user",
                    session_id="session:owner",
                    user_id=binding.absent_author_id,
                    task_id=runtime._project_task_id,
                    timestamp=now,
                    source_modality=SourceModality.ASSERTION,
                ),
                authenticated_host_ingress=owner_ingress,
            )
        pending, = pending_responses
        assert pending.available and pending.outcome is not None
        assert pending.outcome.kind == "selected_pipeline_pending"
        source_id, = result.transcript_ids
        source = plane.get_record(source_id)
        assert source is not None
        request = SemanticIngestionOutcomeLookupRequest(
            delivery_identity=DeliveryIdentity.model_validate(source.content["source_admission"]["delivery_identity"]),
        )
        revision, records = plane.read_snapshot()
        before_reads = plane.read_write_snapshot()
        manifest, = (
            record for record in records
            if record.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_terminal_manifest"
        )
        locator, = (
            record for record in records
            if record.source_kind == "semantic_ingestion_bootstrap_graph_v3_terminal_locator"
            and record.memory_id.endswith(manifest.content["locator_digest"])
        )
        durable_digest = locator.content["reload"]["canonical_source_result"]["result_digest"]
        terminal = provider.lookup_semantic_ingestion_outcome(request, authenticated_host_ingress=owner_ingress)
        assert terminal.available and terminal.outcome is not None
        assert terminal.outcome.kind == "committed_terminal"
        assert terminal.outcome.source_admission == pending.outcome.source_admission
        assert terminal.outcome.source_admission.source_id == source_id
        assert terminal.outcome.source_admission.source_digest == source_admission_source_digest(source)
        assert terminal.outcome.terminal_result_digest == durable_digest
        unavailable = SemanticIngestionOutcomeLookupResponse()
        foreign_ingress = issue_ingress("session:foreign")
        with monkeypatch.context() as patch:
            def reject_snapshot(_callback):
                pytest.fail("foreign ingress opened the outcome snapshot")

            patch.setattr(plane, "read_snapshot_linearized", reject_snapshot)
            assert provider.lookup_semantic_ingestion_outcome(request, authenticated_host_ingress=foreign_ingress) == unavailable

        with monkeypatch.context() as patch:
            revoked = RevokedIdentityView(RevokedIdentities(sources={source_id}))
            patch.setattr(service, "_catalog_read_suppression_view", lambda _records: revoked)

            def reject_terminal(**_kwargs):
                pytest.fail("suppressed source opened the terminal")

            patch.setattr(atomic, "reload_admitted_source_terminal_v3", reject_terminal)
            assert provider.lookup_semantic_ingestion_outcome(request, authenticated_host_ingress=owner_ingress) == unavailable

        with monkeypatch.context() as patch:
            incomplete = tuple(record for record in records if record.memory_id != manifest.memory_id)
            patch.setattr(plane, "read_snapshot_linearized", lambda callback: callback(revision, incomplete))
            assert provider.lookup_semantic_ingestion_outcome(request, authenticated_host_ingress=owner_ingress) == unavailable

        with monkeypatch.context() as patch:
            unsealed = tuple(
                record for record in records if record.source_kind != "semantic_ingestion_source_retention_attestation"
            )
            patch.setattr(plane, "read_snapshot_linearized", lambda callback: callback(revision, unsealed))
            assert provider.lookup_semantic_ingestion_outcome(request, authenticated_host_ingress=owner_ingress) == unavailable

        assert source.task_id is not None
        revoked_task = RevokedIdentityView(RevokedIdentities(tasks={source.task_id}))
        substituted = tuple(
            record.model_copy(update={"task_id": None}) if record.memory_id == source_id else record
            for record in records
        )
        with monkeypatch.context() as patch:
            patch.setattr(service, "_catalog_read_suppression_view", lambda _records: revoked_task)
            assert provider.lookup_semantic_ingestion_outcome(request, authenticated_host_ingress=owner_ingress) == unavailable
            patch.setattr(plane, "read_snapshot_linearized", lambda callback: callback(revision, substituted))
            assert provider.lookup_semantic_ingestion_outcome(request, authenticated_host_ingress=owner_ingress) == unavailable

        terminal_kinds = {
            "semantic_ingestion_bootstrap_graph_v3_terminal_control",
            "semantic_ingestion_bootstrap_graph_v3_terminal_identity",
            "semantic_ingestion_bootstrap_graph_v3_terminal_locator",
            "semantic_ingestion_bootstrap_graph_v3_member",
        }
        base_records = tuple(
            record for record in records
            if record.source_kind not in terminal_kinds | {
                "semantic_ingestion_bootstrap_graph_v3_manifest",
                "semantic_ingestion_prepared_source",
                "semantic_ingestion_preplanning_control",
            }
        )
        for terminal_kind in sorted(terminal_kinds):
            incomplete = base_records + (
                next(record for record in records if record.source_kind == terminal_kind),
            )
            with monkeypatch.context() as patch:
                patch.setattr(
                    plane, "read_snapshot_linearized",
                    lambda callback, selected=incomplete: callback(revision, selected),
                )
                assert provider.lookup_semantic_ingestion_outcome(
                    request, authenticated_host_ingress=owner_ingress,
                ) == unavailable, terminal_kind
        terminal_member, = (
            record for record in records
            if record.source_kind == "semantic_ingestion_bootstrap_graph_v3_member"
            and record.content["member"]["kind"] == "bootstrap_graph_canonical_source_result"
        )
        (pending_revision, pending_records), = pending_snapshots
        with monkeypatch.context() as patch:
            patch.setattr(
                plane, "read_snapshot_linearized",
                lambda callback: callback(pending_revision, (*pending_records, terminal_member)),
            )
            assert provider.lookup_semantic_ingestion_outcome(request, authenticated_host_ingress=owner_ingress) == unavailable

        assert provider.lookup_semantic_ingestion_outcome(request, authenticated_host_ingress=owner_ingress) == terminal
        assert plane.read_write_snapshot() == before_reads
        assert calls == [assertion]
    finally:
        runtime.close()


def test_recovered_hermes_completed_turn_uses_the_sealed_writer(tmp_path, monkeypatch, bridge_module) -> None:  # noqa: F811
    from hashlib import sha256

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from memorii.core.memory_evolution.observation_recovery import (
        RECOVERY_NATIVE_ENTRY_SOURCE_KIND,
        NativeObservationRecoveryEntry,
        ObservationRecoveryTargetManifest,
        SignedObservationRecoveryTarget,
        decode_observation_recovery_record,
        installed_observation_recovery_package_digest,
    )
    from memorii.core.memory_plane.models import CanonicalMemoryRecord
    from memorii.core.persistence.key_owner import LocalSigningKeyOwner
    from memorii.core.semantic_ingestion.hermes_completed_turn_runtime import HermesCompletedTurnRuntime
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesApiClient
    from memorii.core.storage_administration.historical_semantic_receipt import (
        HistoricalSemanticReceiptIssuer,
        decode_historical_semantic_receipt,
    )
    from memorii.core.storage_administration.managed_spool_selection import register_managed_spool
    from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
    from memorii.core.storage_administration.operator import (
        ModeChangeRequest,
        StorageAdministrationOperator,
        mint_owner_capability,
    )
    from memorii.core.storage_administration.operator_backup import BackupRestoreOperator, copy_private_restore_media
    from memorii.core.storage_administration.operator_governance import ForgetTargetSelector, GovernanceOperator
    from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
    from memorii.core.storage_administration.recovery_authority import RetainedRecoveryTrust
    from memorii.core.storage_administration.replacement_restore import (
        PriorHostIsolationAttestation,
        ReplacementRestorePlan,
    )
    from memorii.core.storage_administration.service import StorageAdministrationService
    from memorii.domain.enums import CommitStatus, MemoryDomain
    from memorii.integrations.hermes_local_authority import authorize_local_structured_tool
    from memorii.integrations.hermes_recovery import (
        HermesRecoveryDeployment,
        configure_hermes_recovery,
        load_historical_hermes_replay,
    )
    from memorii.stores.sqlite import raw_memory_payloads
    from memorii.stores.sqlite.private_storage import write_private_file
    from tests.integration.test_managed_replacement_restore import _CONTROL_KEY, _DATA_KEY, _OWNER, _set_mode

    def operator_command(*args: str | Path, failed: bool = False) -> dict[str, object]:
        environment = {name: value for name, value in os.environ.items() if name != "OPENAI_API_KEY"}
        command = Path(sys.executable).with_name("memorii-operator")
        result = subprocess.run(
            [str(command), "--installation-root", str(restored), *map(str, args)],
            capture_output=True, text=True, check=False, timeout=180, env=environment,
        )
        if failed:
            assert result.returncode in (2, 3) and not result.stdout.strip(), result.stderr
            return {}
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    def completed_turn(binding, *, content: str, session_id: str) -> None:
        runtime = binding.completed_turn_runtime
        assert isinstance(runtime, HermesCompletedTurnRuntime)
        now = datetime.now(UTC)
        runtime.sync_completed_turn(
            user_content=content, assistant_content="Understood.",
            messages=[
                {"role": "user", "content": content, "timestamp": now.isoformat()},
                {"role": "assistant", "content": "Understood.", "timestamp": now.isoformat()},
            ],
            session_id=session_id, authenticated_author_id=binding.absent_author_id, received_at=now,
        )
        runtime.wait_for_idle()

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(OpenAIResponsesApiClient, "complete", _response)
    home, archive = (tmp_path / name for name in ("hermes", "archive"))
    home.mkdir(mode=0o700)
    custody_root, keys = (tmp_path / name for name in ("custody", "keys"))
    custody_root.mkdir(mode=0o700)
    keys.mkdir(mode=0o700)
    source_context = _context(home, session_id="session:recovered")
    restored = source_context.storage_root
    host_media = tmp_path / "hermes-authority"
    host_media.mkdir(mode=0o700)
    with StorageAdministrationService(source_context.storage_root) as source:
        source.initialize()
        register_managed_spool(source, capability=mint_owner_capability(source, _OWNER), initializing=True)
    issued_at = datetime.now(UTC) - timedelta(days=1)
    authorize_local_level2(hermes_home=home, now=issued_at)
    authorize_local_structured_tool(hermes_home=home)
    first = build_local_level2_runtime_binding(source_context, enable_ontology_observer=False)
    provider = first.service
    atomic = provider._semantic_atomic_store
    writer = provider._semantic_writer_admission.current()
    try:
        completed_turn(first, content="Mars Venus 001 project owner is Ada.", session_id="session:recovered")
        assert "Mars Venus 001 project owner is Ada." in first.completed_turn_runtime.prefetch(
            query="Mars Venus 001 project owner", session_id="session:recovered",
            authenticated_author_id=first.absent_author_id, now=datetime.now(UTC),
        )
        graph = atomic.semantic_replay_authority().graph_state
        claim, = (row.record_id for row in graph.materialized_records if row.record_kind == "claim_assertion")
    finally:
        first.completed_turn_runtime.close()
        provider._memory_plane._records._administration.close()

    retained_names = ("installation-id", "local-level2.json", "local-operator-context.json")
    for name in retained_names:
        copy_private_restore_media(source_context.storage_root / name, host_media / name)
    profile_file = host_media / "local-level2.json"
    wrong_profile_file = host_media / "different-profile.json"
    authorize_local_level2(hermes_home=home, now=issued_at + timedelta(seconds=1))
    copy_private_restore_media(restored / "local-level2.json", wrong_profile_file)
    write_private_file(restored / "local-level2.json", profile_file.read_bytes())
    historical = load_historical_hermes_replay(
        installation_root=source_context.storage_root, profile_file=profile_file,
    )
    with StorageAdministrationService(source_context.storage_root) as source:
        _set_mode(source, "read_only")
        capability = mint_owner_capability(source, _OWNER)
        operator = StorageAdministrationOperator(source)
        backup = BackupRestoreOperator(operator)
        backup.create_backup(capability=capability, archive_root=archive, reason="Hermes rehearsal", recovery_key=_DATA_KEY)
        governance = GovernanceOperator(operator)
        forget = governance.plan_forget(
            capability=capability, selectors=(ForgetTargetSelector(selector_kind="claim", selector_id=claim),),
            scope_note="forget archived Hermes owner claim",
        )
        suppression_id = governance.apply_forget(plan=forget, capability=capability).suppression_id
        signer = source._signer_key_id
        trust_key = source._signing.public_key_bytes(signer)
        copy_private_restore_media(source.installation_root / "control" / "keys" / f"{signer}.key", keys / f"{signer}.key")
        trust = RetainedRecoveryTrust(
            custody_id="hermes-rehearsal", installation_id=source._control_state().installation_id,
            repository_id=source._repository_id(), signer_key_id=signer, public_key_hex=trust_key.hex(),
        )
        custody = trust.open_custody(custody_root)
        trust_file, control_key_file = (tmp_path / name for name in ("trust.json", "control.key"))
        write_private_file(trust_file, trust.model_dump_json().encode(), exclusive=True)
        write_private_file(control_key_file, _CONTROL_KEY, exclusive=True)
        receipt_signer = LocalSigningKeyOwner(tmp_path / "receipt-key")
        receipt_signer.create_key("historical-hermes")
        issuer = HistoricalSemanticReceiptIssuer(
            installation_id=trust.installation_id, repository_id=trust.repository_id, custody_id=trust.custody_id,
            enrollment_revision=1, signer_key_id="historical-hermes", public_key_hex=receipt_signer.public_key_bytes("historical-hermes").hex(),
        )
        ReadGrantRecoveryOwner(source, custody=custody, public_key=trust_key, recovery_key=_CONTROL_KEY).register(
            capability=capability, receipt_issuer=issuer,
        )
        backup_plan = backup.plan_restore(capability=capability, archive_root=archive, data_loss_acknowledged=True)
        replay_image = tmp_path / "verification"
        backup.apply_restore(capability=capability, plan=backup_plan, staging_root=replay_image, recovery_key=_DATA_KEY)
        owner_file, archive_plan_file, receipt_file = (
            tmp_path / name for name in ("hermes-owner", "archive-plan", "historical-receipt")
        )
        write_private_file(owner_file, capability.capability_digest.encode("ascii"), exclusive=True)
        write_private_file(archive_plan_file, backup_plan.model_dump_json().encode(), exclusive=True)
    media = ("--custody-root", custody_root, "--trust-file", trust_file, "--control-recovery-key-file", control_key_file)
    issue_receipt = (
        "--owner-principal", _OWNER, "--capability-file", owner_file, "backup", "issue-historical-receipt",
        *media, "--plan-file", archive_plan_file, "--staging-root", replay_image,
        "--receipt-signer-directory", tmp_path / "receipt-key", "--output-file", receipt_file,
    )
    replay_option = "--historical-hermes-profile-file"
    operator_command(*issue_receipt, replay_option, wrong_profile_file, failed=True)
    assert not receipt_file.exists()
    operator_command(
        *issue_receipt, replay_option, profile_file, "--historical-native-deployment-file", wrong_profile_file, failed=True,
    )
    assert not receipt_file.exists()
    issued = operator_command(*issue_receipt, replay_option, profile_file)
    receipt = decode_historical_semantic_receipt(receipt_file.read_bytes())
    assert issued == {"status": "issued", "receipt_digest": receipt.digest()}
    assert receipt.checkpoint_membership is not None
    source_context.storage_root.rename(tmp_path / "isolated-prior-root")

    target_signer = Ed25519PrivateKey.generate()
    target_key = target_signer.public_key().public_bytes_raw()
    manifest = ObservationRecoveryTargetManifest(
        installation_id=trust.installation_id, repository_id=trust.repository_id,
        prior_registry_publication_digest=historical.activation_target.publication.publication_manifest.publication_digest,
        graph_schema_fingerprint=writer.accepted_graph_schema_fingerprint,
        installed_package_digest=installed_observation_recovery_package_digest(), trusted_key_fingerprint=sha256(target_key).hexdigest(),
    )
    target = SignedObservationRecoveryTarget(manifest=manifest, signature_hex=target_signer.sign(manifest.signature_preimage()).hex())
    isolation = PriorHostIsolationAttestation(
        installation_id=trust.installation_id, repository_id=trust.repository_id, method="verified_isolation", evidence_digest="f" * 64,
    )
    target_file, target_key_file, isolation_file, data_key_file, plan_file = (
        tmp_path / name for name in ("target", "target-key", "isolation", "data-key", "replacement-plan")
    )
    write_private_file(target_file, target.model_dump_json().encode(), exclusive=True)
    write_private_file(target_key_file, target_key, exclusive=True)
    write_private_file(isolation_file, isolation.model_dump_json().encode(), exclusive=True)
    write_private_file(data_key_file, _DATA_KEY, exclusive=True)
    replacement = (
        *media, "--archive-root", archive, "--isolation-evidence-file", isolation_file,
        "--historical-receipt-file", receipt_file, "--semantic-target-file", target_file,
        "--semantic-target-public-key-file", target_key_file,
    )
    preview = operator_command(
        "backup", "replacement-plan", *replacement, replay_option, profile_file,
        "--data-loss-acknowledged", "--semantic-suppression-id", suppression_id,
    )
    plan = ReplacementRestorePlan.model_validate(preview["plan"])
    write_private_file(plan_file, plan.model_dump_json().encode(), exclusive=True)
    stage = (
        "backup", "replacement-stage", *replacement, "--plan-file", plan_file, "--plan-digest", plan.digest(),
        "--retained-signing-keys", keys, "--data-recovery-key-file", data_key_file,
    )
    operator_command(*stage, replay_option, wrong_profile_file, failed=True)
    assert not restored.exists()
    operator_command(*stage, replay_option, profile_file)
    operator_command("backup", "replacement-seal", *media, replay_option, profile_file)
    assert operator_command("backup", "replacement-activate", *media, replay_option, profile_file) == {
        "status": "ready", "mode": "read_only",
    }
    for name in retained_names:
        copy_private_restore_media(host_media / name, restored / name)
    with StorageAdministrationService(restored) as service:
        capability = mint_owner_capability(service, _OWNER)
        change_mode_with_recovery(
            ReadGrantRecoveryOwner(service, custody=custody, public_key=trust_key, recovery_key=_CONTROL_KEY),
            ModeChangeRequest(target_mode="active", expected_control_revision=service._control_state().control_revision, reason="Hermes recovery"),
            operation_id="enable-hermes-rehearsal", capability=capability,
        )

    deployment = HermesRecoveryDeployment(restored, custody_root, trust_file, control_key_file, capability, historical)
    sealed = custody.current_sealed()

    drain_owner_file = tmp_path / "drain-owner"
    write_private_file(drain_owner_file, capability.capability_digest.encode("ascii"), exclusive=True)
    drain_arguments = [
        str(Path(sys.executable).with_name("memorii-consume")), "--installation-root", str(restored),
        "--managed", "--drain", "--owner-principal", _OWNER, "--capability-file", str(drain_owner_file),
        *map(str, media),
    ]
    environment = {name: value for name, value in os.environ.items() if name != "OPENAI_API_KEY"}
    for replay, succeeds in (((), False), ((replay_option, str(wrong_profile_file)), False),
                             ((replay_option, str(profile_file)), True)):
        result = subprocess.run(
            [*drain_arguments, *replay], capture_output=True, text=True, check=False, timeout=180, env=environment,
        )
        if succeeds:
            assert result.returncode == 0, result.stderr
            assert json.loads(result.stdout) == {"committed": 0, "refused": 0}
        else:
            assert result.returncode == 3 and not result.stdout.strip(), result.stderr
        assert custody.current_sealed() == sealed

    def open_bridge():
        bridge = bridge_module.MemoriiHermesMemoryProvider()
        bridge.initialize(
            "session:recovered", hermes_home=home, user_id="user:ada", agent_identity="profile:primary",
            platform="cli", agent_context="primary", agent_workspace="hermes",
        )
        return bridge

    monkeypatch.setenv("MEMORII_HERMES_CATALOG_READ", "1")
    with configure_hermes_recovery(deployment):
        second = open_bridge()
        try:
            lookup = {"kind": "predicate_id", "predicate_id": "project_owned_by"}
            browse = second.browse_catalog({})
            inspection = second.inspect_catalog_relation(lookup)
            assert browse.status == "listed" and inspection.status == "matched"
            with StorageAdministrationService(restored) as separate_writer:
                separate_writer.publish_memory_plane_batch((CanonicalMemoryRecord(
                    memory_id="unrelated:catalog:independent", domain=MemoryDomain.TRANSCRIPT,
                    status=CommitStatus.COMMITTED, text="separate writer",
                ),))

            def forbid_full_acquisition(*_args, **_kwargs):
                pytest.fail("recovered catalog metadata read opened a full-verification body")

            with monkeypatch.context() as scoped:
                scoped.setattr(raw_memory_payloads, "_open_raw_body", forbid_full_acquisition)
                assert second.browse_catalog({}) == browse
                assert second.inspect_catalog_relation(lookup) == inspection
            content = "Mars Venus 001 project status is active."
            now = datetime.now(UTC).isoformat()
            messages = [
                {"role": "user", "content": content, "timestamp": now},
                {"role": "assistant", "content": "Understood.", "timestamp": now},
            ]
            second.on_turn_start(1, content)
            second.sync_turn(content, "Understood.", session_id="session:recovered", messages=messages)
            second.on_session_end(messages)
        finally:
            second.shutdown()
        with StorageAdministrationService(restored) as service:
            native_entries = tuple(
                decode_observation_recovery_record(row, artifact=NativeObservationRecoveryEntry)
                for row in service.memory_plane_store().list_records(source_kind=RECOVERY_NATIVE_ENTRY_SOURCE_KIND)
            )
            assert sorted(entry.entry.delta.kind for entry in native_entries) == ["source_finalization", "terminal_group"]
        third = open_bridge()
        try:
            assert "Mars Venus 001 project status is active." in third.prefetch("Mars Venus 001 project status")
            assert "Mars Venus 001 project owner is Ada." not in third.prefetch("Mars Venus 001 project owner")
            authorization = restored / "local-level2.json"
            withdrawn = authorization.rename(authorization.with_suffix(".withdrawn"))
            try:
                assert third.prefetch("Mars Venus 001 project status") == ""
                assert third.browse_catalog({}).model_dump(mode="json") == {"status": "unavailable"}
                assert third.inspect_catalog_relation(lookup).model_dump(mode="json") == {"status": "unavailable"}
            finally:
                withdrawn.rename(authorization)
        finally:
            third.shutdown()
    assert custody.current_sealed() == sealed


def test_installed_hermes_abstained_turn_is_terminal_and_does_not_block_reopen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
        OpenAIResponsesApiClient,
    )

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    calls: list[str] = []

    def response(_: object, **kwargs: object) -> str:
        source = str(kwargs.get("source_segment"))
        calls.append(source)
        if "project name is Mars Venus 001" in source:
            return '{"abstained":true,"candidates":[]}'
        return _response(_, **kwargs)

    monkeypatch.setattr(OpenAIResponsesApiClient, "complete", response)
    authorize_local_level2(hermes_home=tmp_path)
    first = build_local_level2_runtime_binding(_context(tmp_path, session_id="session:abstained"))
    runtime = first.completed_turn_runtime
    assert runtime is not None
    runtime.wait_for_idle()
    runtime.sync_completed_turn(
        user_content="For this session the project name is Mars Venus 001.",
        assistant_content="Understood.",
        messages=[
            {"role": "user", "content": "For this session the project name is Mars Venus 001.", "timestamp": "2026-09-24T20:00:00Z"},
            {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"},
        ],
        session_id="session:abstained",
        authenticated_author_id=first.absent_author_id,
        received_at=datetime.now(UTC),
    )
    runtime.wait_for_idle()
    assert len(calls) == 1
    inspection = inspect_local_memory(hermes_home=tmp_path)
    assert inspection["captured_source_count"] >= 2
    assert inspection["observation_ledger_entry_count"] == 1
    assert inspection["operation_terminal_counts_by_outcome"] == {"evidence_only": 1}
    assert inspection["graph_revision_delta_count"] == 0
    assert inspection["retrieval_visible_record_count"] == 0
    assert inspection["runtime_context_projection_count"] == 0
    assert not any(
        record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
        for record in first.service._memory_plane.list_records()
    )

    reopened = build_local_level2_runtime_binding(_context(tmp_path, session_id="session:reopened"))
    assert reopened.completed_turn_runtime is not None
    reopened.completed_turn_runtime.wait_for_idle()
    reopened.completed_turn_runtime.sync_completed_turn(
        user_content="Mars Venus 001 project owner is Ada.",
        assistant_content="I will remember that.",
        messages=[
            {"role": "user", "content": "Mars Venus 001 project owner is Ada.", "timestamp": "2026-09-24T20:01:00Z"},
            {"role": "assistant", "content": "I will remember that.", "timestamp": "2026-09-24T20:01:01Z"},
        ],
        session_id="session:reopened",
        authenticated_author_id=reopened.absent_author_id,
        received_at=datetime.now(UTC),
    )
    reopened.completed_turn_runtime.wait_for_idle()
    assert "Mars Venus 001 project owner is Ada." in reopened.completed_turn_runtime.prefetch(
        query="Who owns Mars Venus 001?",
        session_id="session:reopened",
        authenticated_author_id=reopened.absent_author_id,
        now=datetime.now(UTC),
    )
    assert len(calls) == 2

    # The installed factory owns a real worker. Closing it must terminate that
    # worker and reject a later completed-turn callback before it can write.
    reopened_runtime = reopened.completed_turn_runtime
    reopened_runtime.close(timeout=5.0)
    assert not reopened_runtime._worker.is_alive()
    write_revision = inspect_local_memory(hermes_home=tmp_path)["write_revision"]
    with pytest.raises(RuntimeError, match="closed"):
        reopened_runtime.sync_completed_turn(
            user_content="Mars Venus 001 project owner is Ada.",
            assistant_content="I will remember that.",
            messages=[
                {"role": "user", "content": "Mars Venus 001 project owner is Ada.", "timestamp": "2026-09-24T20:02:00Z"},
                {"role": "assistant", "content": "I will remember that.", "timestamp": "2026-09-24T20:02:01Z"},
            ],
            session_id="session:reopened",
            authenticated_author_id=reopened.absent_author_id,
            received_at=datetime.now(UTC),
        )
    assert inspect_local_memory(hermes_home=tmp_path)["write_revision"] == write_revision
    runtime.close(timeout=5.0)


def test_installed_hermes_rejected_candidates_do_not_commit_or_block_a_later_valid_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
        OpenAIResponsesApiClient,
    )

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    responses = iter(
        (
            '{"abstained":false,"candidates":[{'
            '"predicate_id":"unknown_relation",'
            '"assertion_quote":"Atlas coordinator is Ada.",'
            '"subject_quote":"Atlas",'
            '"predicate_anchor_quote":"coordinator",'
            '"value_quote":"Ada"}]}',
            '{"abstained":false,"candidates":[{'
            '"predicate_id":"project_owner",'
            '"assertion_quote":"A sentence absent from the source.",'
            '"subject_quote":"Atlas",'
            '"predicate_anchor_quote":"owner",'
            '"value_quote":"Ada"}]}',
            '{"abstained":false,"candidates":[{'
            '"predicate_id":"project_owner",'
            '"assertion_quote":"Atlas owner is Ada",'
            '"subject_quote":"Atlas",'
            '"predicate_anchor_quote":"owner",'
            '"value_quote":"Ada"}]}',
            '{"abstained":false,"candidates":[',
            '{"abstained":false,"candidates":[{'
            '"predicate_id":"project_owner",'
            '"assertion_quote":"Atlas owner is Ada.",'
            '"subject_quote":"Atlas",'
            '"predicate_anchor_quote":"owner",'
            '"value_quote":"Ada"},{'
            '"predicate_id":"project_owner",'
            '"assertion_quote":"Atlas owner is Ada.",'
            '"subject_quote":"Atlas",'
            '"predicate_anchor_quote":"owner",'
            '"value_quote":"Ada"}]}',
            _response(None, source_segment="Mars Venus 001 project owner is Ada."),
        )
    )
    calls = 0

    def response(_client: object, **_kwargs: object) -> str:
        nonlocal calls
        calls += 1
        return next(responses)

    monkeypatch.setattr(OpenAIResponsesApiClient, "complete", response)
    authorize_local_level2(hermes_home=tmp_path)
    binding = build_local_level2_runtime_binding(_context(tmp_path, session_id="session:validation"))
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    runtime.wait_for_idle()

    invalid_turns = (
        "Atlas coordinator is Ada.",
        "Atlas owner is Ada.",
        "Atlas owner is Ada and Atlas owner is Ada",
        "Atlas owner is Ada.",
        "Atlas owner is Ada.",
    )
    for index, user_content in enumerate(invalid_turns):
        runtime.sync_completed_turn(
            user_content=user_content,
            assistant_content="I will remember that.",
            messages=[
                {
                    "role": "user",
                    "content": user_content,
                    "timestamp": f"2026-09-24T20:0{index}:00Z",
                },
                {
                    "role": "assistant",
                    "content": "I will remember that.",
                    "timestamp": f"2026-09-24T20:0{index}:01Z",
                },
            ],
            session_id=f"session:invalid:{index}",
            authenticated_author_id=binding.absent_author_id,
            received_at=datetime.now(UTC),
        )
        runtime.wait_for_idle()
        assert not any(
            record.visibility.value == "runtime_context"
            for record in binding.service._memory_plane.list_records()
        )

    runtime.sync_completed_turn(
        user_content="Mars Venus 001 project owner is Ada.",
        assistant_content="I will remember that.",
        messages=[
            {
                "role": "user",
                "content": "Mars Venus 001 project owner is Ada.",
                "timestamp": "2026-09-24T20:10:00Z",
            },
            {
                "role": "assistant",
                "content": "I will remember that.",
                "timestamp": "2026-09-24T20:10:01Z",
            },
        ],
        session_id="session:valid",
        authenticated_author_id=binding.absent_author_id,
        received_at=datetime.now(UTC),
    )
    runtime.wait_for_idle()

    inspection = inspect_local_memory(hermes_home=tmp_path)
    assert calls == 6
    assert inspection["operation_terminal_counts_by_outcome"] == {
        "evidence_only": 5,
        "fully_committed": 1,
    }
    assert inspection["retrieval_visible_record_count"] == 1
    assert "Mars Venus 001 project owner is Ada." in runtime.prefetch(
        query="Who owns Mars Venus 001?",
        session_id="session:recall",
        authenticated_author_id=binding.absent_author_id,
        now=datetime.now(UTC),
    )


def test_installed_hermes_completed_turn_commits_and_recalls_after_reopen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
        OpenAIResponsesApiClient,
    )

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    calls: list[str] = []
    entered = threading.Event()
    release_first = threading.Event()
    retry_entered = threading.Event()
    release_retry = threading.Event()

    def response(client: object, **kwargs: object) -> str | None:
        calls.append(str(kwargs.get("source_segment")))
        if len(calls) == 1:
            entered.set()
            assert release_first.wait(5)
            return None
        if len(calls) == 2:
            retry_entered.set()
            assert release_retry.wait(5)
        return _response(client, **kwargs)

    monkeypatch.setattr(OpenAIResponsesApiClient, "complete", response)
    authorize_local_level2(hermes_home=tmp_path)
    first = build_local_level2_runtime_binding(_context(tmp_path, session_id="session:one"))
    operator_id = first.absent_author_id
    runtime = first.completed_turn_runtime
    assert runtime is not None
    completed_at = datetime.now(UTC)
    runtime.sync_completed_turn(
        user_content="Mars Venus 001 project owner is Ada.",
        assistant_content="I will remember that.",
        messages=[
            {"role": "user", "content": "Mars Venus 001 project owner is Ada.", "timestamp": "2026-09-24T21:00:00Z"},
            {"role": "assistant", "content": "I will remember that.", "timestamp": "2026-09-24T21:00:01Z"},
        ],
        session_id="session:one",
        authenticated_author_id=operator_id,
        received_at=completed_at,
    )
    assert entered.wait(5)
    records_while_blocked = first.service._memory_plane.list_records()
    assert any(record.source_kind == "semantic_ingestion_source" for record in records_while_blocked)
    assert all(
        record.content["source_admission"].get("retained_source_authority_evidence")
        for record in records_while_blocked
        if record.source_kind == "semantic_ingestion_source"
    )
    for record in records_while_blocked:
        if record.source_kind != "semantic_ingestion_source":
            continue
        digest = source_admission_source_digest(record)
        assert (
            first.service._provider_ingestion._retained_source_evidence(
                source_id=record.memory_id,
                source_digest=digest,
            )
            is not None
        )
        assert (
            first.service._provider_ingestion._retained_source_evidence(
                source_id=record.memory_id,
                source_digest="0" * 64,
            )
            is None
        )
    assert not any(
        record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
        for record in records_while_blocked
    )
    release_first.set()
    assert retry_entered.wait(5)
    assert len(calls) == 2
    assert not any(
        record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
        for record in first.service._memory_plane.list_records()
    )
    release_retry.set()
    runtime.wait_for_idle()
    records = first.service._memory_plane.list_records()
    assert any(record.source_kind == "semantic_ingestion_source" for record in records)
    assert any(record.source_kind == "semantic_ingestion_observation_ledger_entry" for record in records)
    assert any(record.visibility.value == "runtime_context" for record in records)
    source = next(record for record in records if record.source_kind == "semantic_ingestion_source")
    source_digest = source_admission_source_digest(source)
    replay_state = first.service._semantic_atomic_store.semantic_replay_state()
    claims = tuple(item.record for item in replay_state.materialized_records if item.record_kind == "claim_assertion")
    transaction_group_id = next(item.transaction_group_id for item in replay_state.materialized_records)
    projected = runtime_context_records_from_committed_claims(
        source_record=source,
        expected_source_id=source.memory_id,
        expected_source_digest=source_digest,
        transaction_group_id=transaction_group_id,
        claims=claims,
    )
    assert projected == runtime_context_records_from_committed_claims(
        source_record=source,
        expected_source_id=source.memory_id,
        expected_source_digest=source_digest,
        transaction_group_id=transaction_group_id,
        claims=claims,
    )
    assert {record.memory_id for record in projected}.issubset({record.memory_id for record in records})
    with pytest.raises(ValueError, match="source fence is substituted"):
        runtime_context_records_from_committed_claims(
            source_record=source.model_copy(update={"text": "substituted"}),
            expected_source_id=source.memory_id,
            expected_source_digest=source_digest,
            transaction_group_id=transaction_group_id,
            claims=claims,
        )
    runtime.sync_completed_turn(
        user_content="Mars Venus 001 project owner is Ada.",
        assistant_content="I will remember that.",
        messages=[
            {"role": "user", "content": "Mars Venus 001 project owner is Ada.", "timestamp": "2026-09-24T21:00:00Z"},
            {"role": "assistant", "content": "I will remember that.", "timestamp": "2026-09-24T21:00:01Z"},
        ],
        session_id="session:one",
        authenticated_author_id=operator_id,
        received_at=completed_at,
    )
    runtime.wait_for_idle()
    assert len(calls) == 2
    assert {
        record.memory_id
        for record in first.service._memory_plane.list_records()
        if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
    } == {record.memory_id for record in projected}
    first_turn_messages = [
        {"role": "user", "content": "Mars Venus 001 project owner is Ada.", "timestamp": "2026-09-24T21:00:00Z"},
        {"role": "assistant", "content": "I will remember that.", "timestamp": "2026-09-24T21:00:01Z"},
    ]
    second_turn_messages = [
        *first_turn_messages,
        {"role": "user", "content": "Mars Venus 001 project status is active.", "timestamp": "2026-09-24T21:01:00Z"},
        {"role": "assistant", "content": "I will remember the status.", "timestamp": "2026-09-24T21:01:01Z"},
    ]
    runtime.sync_completed_turn(
        user_content="Mars Venus 001 project status is active.",
        assistant_content="I will remember the status.",
        messages=second_turn_messages,
        session_id="session:one",
        authenticated_author_id=operator_id,
        received_at=datetime.now(UTC),
    )
    runtime.wait_for_idle()
    records_after_two = first.service._memory_plane.list_records()
    projections = tuple(
        record
        for record in records_after_two
        if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
    )
    assert len(projections) == 2
    assert all(record.session_id is None for record in projections)
    assert len({record.task_id for record in projections}) == 1
    assert {record.agent_id for record in projections} == {runtime._authenticated_agent_id}
    assert {record.content["source_id"] for record in projections} <= {
        record.memory_id for record in records_after_two if record.source_kind == "semantic_ingestion_source"
    }
    assert all(record.content.get("source_authority_evidence") for record in projections)
    owner_recall = runtime.prefetch(
        query="Who owns Mars Venus 001?",
        session_id="session:two",
        authenticated_author_id=operator_id,
        now=datetime.now(UTC),
    )
    status_recall = runtime.prefetch(
        query="What is the status of Mars Venus 001?",
        session_id="session:two",
        authenticated_author_id=operator_id,
        now=datetime.now(UTC),
    )
    assert "Mars Venus 001 project owner is Ada." in owner_recall
    assert "Mars Venus 001 project status is active." in status_recall
    grant_now = datetime.now(UTC)
    owner_asserted_at = datetime.fromisoformat(first_turn_messages[0]["timestamp"])
    before_assertion = owner_asserted_at - timedelta(seconds=1)
    after_assertion = owner_asserted_at + timedelta(seconds=1)
    extraction_calls = tuple(calls)
    assert not runtime.prefetch(
        query="Who owns Mars Venus 001?",
        session_id="session:two",
        authenticated_author_id=operator_id,
        now=grant_now,
        reference_time=before_assertion,
    )
    assert "Mars Venus 001 project owner is Ada." in runtime.prefetch(
        query="Who owns Mars Venus 001?",
        session_id="session:two",
        authenticated_author_id=operator_id,
        now=grant_now,
        reference_time=after_assertion.astimezone(timezone(timedelta(hours=-8))),
    )
    assert not runtime.prefetch(
        query="Who owns Mars Venus 001?",
        session_id="session:two",
        authenticated_author_id="user:other",
        now=grant_now,
        reference_time=after_assertion,
    )
    assert not runtime.prefetch(
        query="Who owns Mars Venus 001?",
        session_id="session:two",
        authenticated_author_id=operator_id,
        now=grant_now - timedelta(minutes=2),
        reference_time=after_assertion,
    )
    for invalid_now, invalid_reference_time in (
        (grant_now.replace(tzinfo=None), after_assertion),
        (grant_now, after_assertion.replace(tzinfo=None)),
    ):
        assert not runtime.prefetch(
            query="Who owns Mars Venus 001?",
            session_id="session:two",
            authenticated_author_id=operator_id,
            now=invalid_now,
            reference_time=invalid_reference_time,
        )
    assert tuple(calls) == extraction_calls
    before_denials = tuple(record.memory_id for record in first.service._memory_plane.list_records())
    with pytest.raises(ValueError, match="does not end"):
        runtime.sync_completed_turn(
            user_content="Mars Venus 001 project status is active.",
            assistant_content="changed acknowledgement",
            messages=second_turn_messages,
            session_id="session:one",
            authenticated_author_id=operator_id,
            received_at=datetime.now(UTC),
        )
    with pytest.raises(ValueError, match="does not end"):
        runtime.sync_completed_turn(
            user_content="Mars Venus 001 project status is active.",
            assistant_content="I will remember the status.",
            messages=[second_turn_messages[-1], second_turn_messages[-2]],
            session_id="session:one",
            authenticated_author_id=operator_id,
            received_at=datetime.now(UTC),
        )
    assert tuple(record.memory_id for record in first.service._memory_plane.list_records()) == before_denials
    reopened = build_local_level2_runtime_binding(_context(tmp_path, session_id="session:three"))
    reopened_runtime = reopened.completed_turn_runtime
    assert reopened_runtime is not None
    reopened_recall = reopened_runtime.prefetch(
        query="Who owns Mars Venus 001?",
        session_id="session:three",
        authenticated_author_id=operator_id,
        now=datetime.now(UTC),
    )
    assert "Mars Venus 001 project owner is Ada." in reopened_recall
    assert "Mars Venus 001 project status is active." in reopened_runtime.prefetch(
        query="What is the status of Mars Venus 001?",
        session_id="session:three",
        authenticated_author_id=operator_id,
        now=datetime.now(UTC),
    )
    other_agent = build_local_level2_runtime_binding(
        _context(
            tmp_path,
            session_id="session:other-agent",
            agent_identity="agent:other",
        )
    )
    assert other_agent.completed_turn_runtime is not None
    assert (
        other_agent.completed_turn_runtime.prefetch(
            query="Who owns Mars Venus 001?",
            session_id="session:other-agent",
            authenticated_author_id=operator_id,
            now=datetime.now(UTC),
        )
        == ""
    )
    assert memorii_hermes_main(["status", "--hermes-home", str(tmp_path)]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["available"] is True
    assert status["authority"] == "local_level2"
    assert status["profile"] == "memorii.project_assertions@1"
    assert memorii_hermes_main(["inspect", "--hermes-home", str(tmp_path)]) == 0
    inspection = json.loads(capsys.readouterr().out)
    assert inspection["captured_source_count"] >= 4
    assert inspection["graph_record_count"] >= 2
    assert inspection["observation_ledger_entry_count"] >= 2
    assert inspection["runtime_context_projection_count"] == 2
    assert inspection["retrieval_visible_record_count"] >= 2
    isolated_home = tmp_path / "isolated"
    authorize_local_level2(hermes_home=isolated_home)
    isolated = build_local_level2_runtime_binding(_context(isolated_home, session_id="session:isolated"))
    assert isolated.completed_turn_runtime is not None
    assert (
        isolated.completed_turn_runtime.prefetch(
            query="Who owns Mars Venus 001?",
            session_id="session:isolated",
            authenticated_author_id=isolated.absent_author_id,
            now=datetime.now(UTC),
        )
        == ""
    )
    bad_home = tmp_path / "bad"
    authorize_local_level2(hermes_home=bad_home)
    sidecar = bad_home / "memorii" / "local-level2.json"
    sidecar.write_text(
        sidecar.read_text().replace(
            '"local_level2_enabled":true',
            '"local_level2_enabled":false',
        )
    )
    with pytest.raises(ValueError, match="invalid"):
        build_local_level2_runtime_binding(_context(bad_home, session_id="session:bad"))
    assert not (bad_home / "memorii" / "memory-plane" / "memory_records.jsonl").exists()
    assert len(calls) == 3
    assert "Mars Venus 001 project owner is Ada." in calls[0]
    assert calls[1] == calls[0]
    assert "Mars Venus 001 project status is active." in calls[2]
    with pytest.raises(ValueError, match="incomplete"):
        runtime.sync_completed_turn(
            user_content="Mars Venus 001 project owner is Ada.",
            assistant_content="I will remember that.",
            messages=[{"role": "user", "content": "Mars Venus 001 project owner is Ada."}],
            session_id="session:one",
            authenticated_author_id=operator_id,
            received_at=datetime.now(UTC),
        )


def test_active_runtime_revocation_during_egress_prevents_semantic_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
        OpenAIResponsesApiClient,
    )

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    entered = threading.Event()
    release = threading.Event()
    calls = 0

    def response(client: object, **kwargs: object) -> str:
        nonlocal calls
        calls += 1
        entered.set()
        assert release.wait(5)
        return _response(client, **kwargs)

    monkeypatch.setattr(OpenAIResponsesApiClient, "complete", response)
    authorize_local_level2(hermes_home=tmp_path)
    binding = build_local_level2_runtime_binding(_context(tmp_path, session_id="session:revoked"))
    operator_id = binding.absent_author_id
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    runtime.sync_completed_turn(
        user_content="Mars Venus 001 project owner is Ada.",
        assistant_content="I will remember that.",
        messages=[
            {"role": "user", "content": "Mars Venus 001 project owner is Ada.", "timestamp": "2026-09-24T22:00:00Z"},
            {"role": "assistant", "content": "I will remember that.", "timestamp": "2026-09-24T22:00:01Z"},
        ],
        session_id="session:revoked",
        authenticated_author_id=operator_id,
        received_at=datetime.now(UTC),
    )
    assert entered.wait(5)
    sidecar = tmp_path / "memorii" / "local-level2.json"
    sidecar.write_text(sidecar.read_text().replace('"local_level2_enabled":true', '"local_level2_enabled":false'))
    release.set()
    with pytest.raises(RuntimeError, match="semantic worker failed"):
        runtime.wait_for_idle()
    records = binding.service._memory_plane.list_records()
    assert calls == 1
    assert not any(
        record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion" for record in records
    )
    assert not any(record.source_kind == "semantic_ingestion_observation_ledger_entry" for record in records)
    with pytest.raises(ValueError, match="authority is unavailable"):
        runtime.prefetch(
            query="Who owns Mars Venus 001?",
            session_id="session:after-revocation",
            authenticated_author_id=operator_id,
            now=datetime.now(UTC),
        )


def test_startup_recovers_atomic_admission_before_handoff(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
        OpenAIResponsesApiClient,
    )

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    calls = 0

    def response(client: object, **kwargs: object) -> str:
        nonlocal calls
        calls += 1
        return _response(client, **kwargs)

    monkeypatch.setattr(OpenAIResponsesApiClient, "complete", response)
    authorize_local_level2(hermes_home=tmp_path)
    first = build_local_level2_runtime_binding(_context(tmp_path, session_id="session:interrupted"))
    assert first.completed_turn_runtime is not None
    first.completed_turn_runtime.wait_for_idle()
    operator_id = first.absent_author_id
    agent_id = first.completed_turn_runtime._authenticated_agent_id
    completed_at = datetime(2026, 9, 24, 23, 0, 1, tzinfo=UTC)
    messages = (
        HermesCompletedTurnMessage(role="user", content="Mars Venus 001 project owner is Ada."),
        HermesCompletedTurnMessage(role="assistant", content="I will remember that."),
    )
    persisted_messages = [
        {"role": "user", "content": messages[0].content, "timestamp": "2026-09-24T23:00:00Z"},
        {"role": "assistant", "content": messages[1].content, "timestamp": "2026-09-24T23:00:01Z"},
    ]
    host_ingress = first.issue_ingress(
        SimpleNamespace(
            session_id="session:interrupted",
            user_id=operator_id,
            agent_id=agent_id,
            received_at=completed_at,
        )
    )
    ingress = first.service._preflight_ingress(host_ingress)
    assert ingress is not None
    writer_binding = first.service._semantic_writer_admission.commit_binding(
        first.service._semantic_writer_admission.current()
    )
    admitted = HermesCompletedTurnAdmissionService(
        atomic_store=first.service._semantic_atomic_store,
        writer_binding=writer_binding,
    ).admit(
        HermesCompletedTurnAdmissionRequest(
            installation_id=first.completed_turn_runtime._installation_id,
            session_id="session:interrupted",
            authenticated_author_id=operator_id,
            authenticated_agent_id=agent_id,
            project_task_namespace=first.completed_turn_runtime._project_task_id,
            turn_ordinal=1,
            canonical_transcript_digest=_canonical_messages_digest(
                tuple(persisted_messages)
            ),
            completed_messages=messages,
            completed_at=completed_at,
            ingress=ingress,
        )
    )
    assert (
        first.service._semantic_atomic_store.load_bootstrap_writer_handoff_marker_v3(
            operation_fence_binding=admitted.normalization_inputs.operation_fence
        )
        is None
    )
    before = first.service._memory_plane.list_records()
    assert not any(
        record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion" for record in before
    )
    assert not any(record.source_kind == "semantic_ingestion_observation_ledger_entry" for record in before)

    reopened = build_local_level2_runtime_binding(_context(tmp_path, session_id="session:recovered"))
    assert reopened.completed_turn_runtime is not None
    reopened.completed_turn_runtime.wait_for_idle()
    after = reopened.service._memory_plane.list_records()
    assert calls == 1
    assert (
        sum(record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion" for record in after)
        == 1
    )
    ledger_entries = tuple(
        record for record in after if record.source_kind == "semantic_ingestion_observation_ledger_entry"
    )
    assert len(ledger_entries) == 2
    assert "Mars Venus 001 project owner is Ada." in reopened.completed_turn_runtime.prefetch(
        query="Who owns Mars Venus 001?",
        session_id="session:recovered",
        authenticated_author_id=reopened.absent_author_id,
        now=datetime.now(UTC),
    )
    before_replay = tuple(record.memory_id for record in after)
    reopened.completed_turn_runtime.sync_completed_turn(
        user_content=messages[0].content,
        assistant_content=messages[1].content,
        messages=persisted_messages,
        session_id="session:interrupted",
        authenticated_author_id=reopened.absent_author_id,
        received_at=completed_at,
    )
    reopened.completed_turn_runtime.wait_for_idle()
    assert calls == 1
    assert tuple(record.memory_id for record in reopened.service._memory_plane.list_records()) == before_replay

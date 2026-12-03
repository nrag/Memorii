"""Focused contracts for the installed local Level 2 operator CLI."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import memorii.integrations.hermes_local_authority as local_authority
import pytest
from memorii.core.memory_evolution.atomic_store import StructuredSubmissionGrantRevokedError
from memorii.core.memory_evolution.models import EntityType
from memorii.core.memory_evolution.observation_activation_configuration import (
    VerifiedLocalLevel2ObservationActivationTarget,
)
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.store import MemoryPlaneRevisionConflictError
from memorii.core.semantic_ingestion.default_catalog_corpus import load_default_catalog_acceptance_corpus
from memorii.core.user_context.preferences import (
    PreferenceReadRequest,
    preference_candidate_sentence,
    preference_close_sentence,
    preference_confirmation_sentence,
    preference_delegation_sentence,
)
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility
from memorii.integrations.hermes_local_authority import (
    LocalLevel2AuthorityError,
    authorize_local_level2,
    authorize_local_structured_tool,
    load_local_level2_authority,
    load_local_structured_tool_authority,
    local_level2_status,
    main,
)
from memorii.integrations.hermes_recovery import load_historical_hermes_replay
from memorii.stores.sqlite.private_storage import write_private_file
from tests.fixtures.semantic_ingestion.default_catalog_proposals import build_default_catalog_proposal


def _commit_preference_topic(
    binding, *, relation_id: str, topic_type: EntityType, keep_runtime: bool = False,
) -> tuple[str, str]:
    """Commit and return one canonical topic through the installed semantic writer."""
    row = next(
        row for row in load_default_catalog_acceptance_corpus().rows
        if row.relation_id == relation_id
    )
    fixture = build_default_catalog_proposal(row)
    runtime = binding.completed_turn_runtime
    runtime.capture_user_turn(
        session_id="session:topic",
        turn_ordinal=1,
        message=fixture.source,
        authenticated_author_id=binding.absent_author_id,
        received_at=datetime.now(UTC),
    )
    assert "memorii_submit_fact" in {
        schema["function"]["name"] for schema in runtime.get_tool_schemas()
    }
    assert runtime.handle_tool_call(
        tool_name="memorii_submit_fact",
        arguments=fixture.tool_arguments(),
    )["status"] == "committed"
    expected_type = topic_type.value.replace("_", "")
    if fixture.subject.proposed_type is not None and fixture.subject.proposed_type.casefold() == expected_type:
        topic_quote = fixture.subject_quote
        topic_position = "subject"
    else:
        assert (
            fixture.object is not None
            and fixture.object.proposed_type is not None
            and fixture.object.proposed_type.casefold() == expected_type
        )
        topic_quote = fixture.object_quote
        topic_position = "object"
    projections = [
        record
        for record in binding.service._memory_plane.list_records()
        if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
        and record.content["claim_identity"]["assertion_key_at_recording"]["slot"]["predicate_id"]
        == relation_id
    ]
    assert len(projections) == 1
    identity = projections[0].content["claim_identity"]
    if topic_position == "subject":
        topic_id = identity["subject_assertion_ref"]["logical_entity_id_at_assertion"]
    else:
        topic_id = identity["object_assertion_ref"]["logical_entity_id_at_assertion"]
    assert isinstance(topic_id, str)
    if keep_runtime:
        completed_at = datetime.now(UTC)
        assert runtime.complete_captured_turn(
            user_content=fixture.source, assistant_content="Recorded.", session_id="session:topic",
            messages=[
                {"role": "user", "content": fixture.source, "timestamp": completed_at.isoformat()},
                {"role": "assistant", "content": "Recorded.", "timestamp": completed_at.isoformat()},
            ],
            authenticated_author_id=binding.absent_author_id, received_at=completed_at,
        )
    else:
        runtime.close()
    return topic_quote, topic_id


def test_installed_preference_uses_existing_canonical_typed_topic(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesApiClient
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        OpenAIResponsesApiClient,
        "complete",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("Preference tools must not call model transport")
        ),
    )
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    context = SimpleNamespace(
        storage_root=tmp_path / "memorii",
        hermes_home=tmp_path,
        session_id="session:typed-preference",
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )
    topic_binding = build_local_level2_runtime_binding(context)
    topic_quote, topic_id = _commit_preference_topic(
        topic_binding,
        relation_id="product_provided_by",
        topic_type=EntityType.PRODUCT_SERVICE,
    )

    assertion = preference_candidate_sentence(
        topic_quote=topic_quote,
        preference_key="drink",
        value="tea",
    )
    candidate_binding = build_local_level2_runtime_binding(context)
    runtime = candidate_binding.completed_turn_runtime
    runtime.capture_user_turn(
        session_id="session:typed-preference",
        turn_ordinal=2,
        message=assertion,
        authenticated_author_id=candidate_binding.absent_author_id,
        received_at=datetime.now(UTC),
    )
    base_arguments = {
        "topic_quote": topic_quote,
        "preference_key": "drink",
        "value": "tea",
        "source_quote": assertion,
        "source_quote_start": 0,
    }
    before = tuple(candidate_binding.service._memory_plane.list_records(domains=[MemoryDomain.USER]))
    assert runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments={
            **base_arguments,
            "topic_type": "ProductService",
            "canonical_topic_id": "unknown-topic",
        },
    ) == {"status": "abstained"}
    assert runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments={
            **base_arguments,
            "topic_type": "Asset",
            "canonical_topic_id": topic_id,
        },
    ) == {"status": "abstained"}
    assert tuple(candidate_binding.service._memory_plane.list_records(domains=[MemoryDomain.USER])) == before
    candidate = runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments={
            **base_arguments,
            "topic_type": "ProductService",
            "canonical_topic_id": topic_id,
        },
    )
    assert candidate["status"] == "candidate"
    runtime.close()

    confirmation = preference_confirmation_sentence(
        topic_id=topic_id,
        preference_key="drink",
        value="tea",
        source_digest=candidate["source_digest"],
    )
    confirmed_binding = build_local_level2_runtime_binding(context)
    runtime = confirmed_binding.completed_turn_runtime
    runtime.capture_user_turn(
        session_id="session:typed-preference",
        turn_ordinal=3,
        message=confirmation,
        authenticated_author_id=confirmed_binding.absent_author_id,
        received_at=datetime.now(UTC),
    )
    assert runtime.handle_tool_call(
        tool_name="memorii_confirm_preference",
        arguments={
            "preference_id": candidate["preference_id"],
            "preference_key": "drink",
            "value": "tea",
            "source_digest": candidate["source_digest"],
            "approval_quote": confirmation,
            "approval_quote_start": 0,
        },
    )["status"] == "confirmed"
    current = runtime.handle_tool_call(
        tool_name="memorii_read_preference",
        arguments={"view": "current", "canonical_topic_id": topic_id},
    )
    assert [(item["canonical_topic_id"], item["state"]) for item in current["preferences"]] == [
        (topic_id, "confirmed")
    ]
    runtime.close()


def test_authorize_issues_an_installed_bundle_bound_sidecar(tmp_path: Path) -> None:
    result = authorize_local_level2(hermes_home=tmp_path)

    assert result.available is True
    assert result.profile == "memorii.project_assertions@1"
    assert (tmp_path / "memorii" / "installation-id").is_file()
    assert (tmp_path / "memorii" / "local-level2.json").is_file()


@pytest.mark.parametrize("microsecond", [0, 1])
def test_retained_hermes_profile_resolves_only_historical_replay(tmp_path: Path, microsecond: int) -> None:
    home = tmp_path / "hermes"
    root = home / "memorii"
    issued_at = datetime.now(UTC).replace(microsecond=microsecond) - timedelta(days=8)
    authorize_local_level2(hermes_home=home, now=issued_at)
    original = root / "local-level2.json"
    media = tmp_path / "retained-profile.json"
    with pytest.raises(LocalLevel2AuthorityError, match="expired"):
        load_local_level2_authority(hermes_home=home)
    write_private_file(media, original.read_bytes(), exclusive=True)
    original.unlink()
    assert not local_level2_status(hermes_home=home).available
    historical = load_historical_hermes_replay(installation_root=root, profile_file=media)
    assert isinstance(historical.activation_target, VerifiedLocalLevel2ObservationActivationTarget)
    assert historical.activation_target.configuration.now_provider() == issued_at
    assert not local_level2_status(hermes_home=home).available
    with pytest.raises(LocalLevel2AuthorityError, match="Hermes-home binding"):
        load_historical_hermes_replay(installation_root=tmp_path / "other" / "memorii", profile_file=media)

    symlink = tmp_path / "linked-profile.json"
    symlink.symlink_to(media)
    with pytest.raises(LocalLevel2AuthorityError, match="authority is unavailable"):
        load_historical_hermes_replay(installation_root=root, profile_file=symlink)

    write_private_file(media, media.read_bytes() + b"x" * 8193)
    with pytest.raises(LocalLevel2AuthorityError, match="byte limit"):
        load_historical_hermes_replay(installation_root=root, profile_file=media)


def test_cli_acknowledgement_issues_a_sidecar_from_verified_installed_material(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["authorize-local-level2", "--hermes-home", str(tmp_path), "--acknowledge-openai-egress"]) == 0

    result = json.loads(capsys.readouterr().out)
    assert result["available"] is True
    assert result["profile"] == "memorii.project_assertions@1"
    assert (tmp_path / "memorii" / "local-level2.json").is_file()


def test_cli_requires_explicit_egress_acknowledgement(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as error:
        main(["authorize-local-level2", "--hermes-home", str(tmp_path)])

    assert error.value.code == 2
    assert not (tmp_path / "memorii").exists()


def test_structured_tool_artifact_is_closed_and_requires_the_verified_bootstrap_sidecar(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(LocalLevel2AuthorityError):
        authorize_local_structured_tool(hermes_home=tmp_path)

    authorize_local_level2(hermes_home=tmp_path)
    assert (
        main(
            [
                "authorize-local-structured-tool",
                "--hermes-home",
                str(tmp_path),
                "--acknowledge-local-memory",
            ]
        )
        == 0
    )
    artifact = json.loads(capsys.readouterr().out)
    assert set(artifact) == local_authority._STRUCTURED_TOOL_FIELDS
    assert artifact["operator_acknowledgement"] == "local_structured_fact_no_egress"
    assert (tmp_path / "memorii" / "local-structured-tool.json").read_bytes().endswith(b"\n")
    assert load_local_structured_tool_authority(hermes_home=tmp_path) == artifact


def test_cli_revokes_factory_derived_grant_before_provisioning(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from memorii.core.memory_plane import JsonlMemoryPlaneStore, MemoryPlaneService
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    binding = build_local_level2_runtime_binding(
        SimpleNamespace(
            storage_root=tmp_path / "memorii",
            hermes_home=tmp_path,
            session_id="session:one",
            user_id="raw:user:one",
            agent_identity="profile:primary",
            platform="cli",
            agent_context="primary",
            agent_workspace="hermes",
            parent_session_id=None,
        )
    )
    binding.completed_turn_runtime.close()
    authorize_local_structured_tool(hermes_home=tmp_path)

    assert (
        main(
            [
                "revoke-local-structured-grant",
                "--hermes-home",
                str(tmp_path),
                "--grant-kind",
                "fact",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == {"grant_kind": "fact", "status": "revoked"}
    states = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(tmp_path / "memorii" / "memory-plane")).list_records(
        source_kind="semantic_ingestion_structured_grant_state"
    )
    assert len(states) == 3
    fact_state = next(
        state for state in states
        if state.content["state"]["grant_kind"] == "fact"
    )
    assert fact_state.content["state"]["active"] is False
    with pytest.raises(StructuredSubmissionGrantRevokedError, match="revoked"):
        build_local_level2_runtime_binding(
            SimpleNamespace(
                storage_root=tmp_path / "memorii",
                hermes_home=tmp_path,
                session_id="session:two",
                user_id="raw:user:one",
                agent_identity="profile:primary",
                platform="cli",
                agent_context="primary",
                agent_workspace="hermes",
                parent_session_id=None,
            )
        )


def test_installed_no_key_preference_tools_persist_through_reopen(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.core.provider.service import ProviderMemoryService
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesApiClient
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        OpenAIResponsesApiClient,
        "complete",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("Preference tools must not call model transport")
        ),
    )
    monkeypatch.setattr(
        ProviderMemoryService,
        "current_semantic_entity_matches",
        lambda _self, **kwargs: (
            kwargs["canonical_entity_id"] == "entity:tea"
            and kwargs["asserted_type"] == "product_service"
            and kwargs["normalized_alias_key"] == "tea"
        ),
    )
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    context = SimpleNamespace(
        storage_root=tmp_path / "memorii",
        hermes_home=tmp_path,
        session_id="session:preference",
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )
    topic_quote = "tea"
    topic_id = "entity:tea"
    sentence = preference_candidate_sentence(
        topic_quote=topic_quote,
        preference_key="drink",
        value="tea",
    )
    summary = f'Assistant said, "{sentence}"'
    summary_binding = build_local_level2_runtime_binding(context)
    runtime = summary_binding.completed_turn_runtime
    runtime.capture_user_turn(
        session_id="session:preference",
        turn_ordinal=1,
        message=summary,
        authenticated_author_id=summary_binding.absent_author_id,
        received_at=datetime.now(UTC),
    )
    summary_before = tuple(summary_binding.service._memory_plane.list_records(domains=[MemoryDomain.USER]))
    assert runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments={
            "topic_type": "ProductService",
            "topic_quote": topic_quote,
            "canonical_topic_id": topic_id,
            "preference_key": "drink",
            "value": "tea",
            "source_quote": summary,
            "source_quote_start": 0,
        },
    ) == {"status": "rejected"}
    assert tuple(summary_binding.service._memory_plane.list_records(domains=[MemoryDomain.USER])) == summary_before
    runtime.close()

    first = build_local_level2_runtime_binding(context)
    runtime = first.completed_turn_runtime
    assert runtime is not None
    runtime.capture_user_turn(
        session_id="session:preference",
        turn_ordinal=2,
        message=sentence,
        authenticated_author_id=first.absent_author_id,
        received_at=datetime.now(UTC),
    )
    assert {schema["function"]["name"] for schema in runtime.get_tool_schemas()} >= {
        "memorii_create_preference_candidate",
        "memorii_confirm_preference",
        "memorii_close_preference",
        "memorii_read_preference",
    }
    assert "memorii_register_preference_topic" not in {
        schema["function"]["name"] for schema in runtime.get_tool_schemas()
    }
    before_user_records = tuple(
        first.service._memory_plane.list_records(domains=[MemoryDomain.USER])
    )
    assert runtime.handle_tool_call(
        tool_name="memorii_submit_fact",
        arguments={"schema_version": 1, "preference": {"value": "tea"}},
    ) == {"status": "rejected"}
    assert tuple(first.service._memory_plane.list_records(domains=[MemoryDomain.USER])) == before_user_records
    assert runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments={
            "topic_type": "ProductService",
            "topic_quote": topic_quote,
            "canonical_topic_id": "unknown-topic",
            "preference_key": "drink",
            "value": "tea",
            "source_quote": sentence,
            "source_quote_start": 0,
        },
    ) == {"status": "abstained"}
    assert tuple(first.service._memory_plane.list_records(domains=[MemoryDomain.USER])) == before_user_records
    runtime.close()
    candidate_binding = build_local_level2_runtime_binding(context)
    runtime = candidate_binding.completed_turn_runtime
    runtime.capture_user_turn(
        session_id="session:preference",
        turn_ordinal=3,
        message=sentence,
        authenticated_author_id=candidate_binding.absent_author_id,
        received_at=datetime.now(UTC),
    )
    first_source = runtime._active_turn.ledger
    before_candidate_records = tuple(
        candidate_binding.service._memory_plane.list_records(domains=[MemoryDomain.USER])
    )
    invalid_topic = runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments={
            "topic_type": "Asset",
            "topic_quote": topic_quote,
            "canonical_topic_id": topic_id,
            "preference_key": "drink",
            "value": "tea",
            "source_quote": sentence,
            "source_quote_start": 0,
        },
    )
    assert invalid_topic == {"status": "abstained"}
    assert tuple(candidate_binding.service._memory_plane.list_records(domains=[MemoryDomain.USER])) == before_candidate_records
    candidate_arguments = {
        "topic_type": "ProductService",
        "topic_quote": topic_quote,
        "canonical_topic_id": topic_id,
        "preference_key": "drink",
        "value": "tea",
        "source_quote": sentence,
        "source_quote_start": 0,
    }
    original_write = runtime._preference_service._write
    injected = [False]

    def conflict_once(*args, **kwargs):
        if not injected[0]:
            injected[0] = True
            raise MemoryPlaneRevisionConflictError("injected preference CAS conflict")
        return original_write(*args, **kwargs)

    runtime._preference_service._write = conflict_once
    assert runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments=candidate_arguments,
    ) == {"status": "unavailable"}
    assert tuple(candidate_binding.service._memory_plane.list_records(domains=[MemoryDomain.USER])) == before_candidate_records
    candidate = runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments=candidate_arguments,
    )
    assert candidate["status"] == "candidate"
    assert runtime.handle_tool_call(
        tool_name="memorii_confirm_preference",
        arguments={
            "preference_id": candidate["preference_id"],
            "preference_key": candidate["preference_key"],
            "value": candidate["value"],
            "source_digest": candidate["source_digest"],
            "approval_quote": sentence,
            "approval_quote_start": 0,
        },
    ) == {"status": "rejected"}
    assert (
        runtime.handle_tool_call(
            tool_name="memorii_create_preference_candidate",
            arguments={
                "topic_type": "ProductService",
                "topic_quote": topic_quote,
                "canonical_topic_id": topic_id,
                "preference_key": "drink",
                "value": "tea",
                "source_quote": sentence,
                "source_quote_start": 0,
            },
        )["preference_id"]
        == candidate["preference_id"]
    )
    runtime.close()
    second = build_local_level2_runtime_binding(context)
    runtime = second.completed_turn_runtime
    assert runtime is not None
    approval_sentence = preference_confirmation_sentence(
        topic_id=topic_id,
        preference_key="drink",
        value="tea",
        source_digest=candidate["source_digest"],
    )
    runtime.capture_user_turn(
        session_id="session:preference",
        turn_ordinal=5,
        message=approval_sentence,
        authenticated_author_id=second.absent_author_id,
        received_at=datetime.now(UTC),
    )
    approval_source = runtime._active_turn.ledger
    confirmation = {
        "preference_id": candidate["preference_id"],
        "preference_key": candidate["preference_key"],
        "value": candidate["value"],
        "source_digest": candidate["source_digest"],
        "approval_quote": approval_sentence,
        "approval_quote_start": 0,
    }
    assert (
        runtime.handle_tool_call(tool_name="memorii_confirm_preference", arguments=confirmation)["status"]
        == "confirmed"
    )
    runtime.close()
    third = build_local_level2_runtime_binding(context)
    runtime = third.completed_turn_runtime
    assert runtime is not None
    correction_sentence = preference_candidate_sentence(
        topic_quote=topic_quote,
        preference_key="drink",
        value="coffee",
    )
    runtime.capture_user_turn(
        session_id="session:preference",
        turn_ordinal=6,
        message=correction_sentence,
        authenticated_author_id=third.absent_author_id,
        received_at=datetime.now(UTC),
    )
    correction_source = runtime._active_turn.ledger
    correction = runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments={
            "topic_type": "ProductService",
            "topic_quote": topic_quote,
            "canonical_topic_id": topic_id,
            "preference_key": "drink",
            "value": "coffee",
            "source_quote": correction_sentence,
            "source_quote_start": 0,
        },
    )
    assert correction["status"] == "candidate"
    runtime.close()
    fourth = build_local_level2_runtime_binding(context)
    runtime = fourth.completed_turn_runtime
    assert runtime is not None
    correction_approval = preference_confirmation_sentence(
        topic_id=topic_id,
        preference_key="drink",
        value="coffee",
        source_digest=correction["source_digest"],
    )
    runtime.capture_user_turn(
        session_id="session:preference",
        turn_ordinal=7,
        message=correction_approval,
        authenticated_author_id=fourth.absent_author_id,
        received_at=datetime.now(UTC),
    )
    correction_approval_source = runtime._active_turn.ledger
    assert (
        runtime.handle_tool_call(
            tool_name="memorii_confirm_preference",
            arguments={
                "preference_id": correction["preference_id"],
                "preference_key": "drink",
                "value": "coffee",
                "source_digest": correction["source_digest"],
                "approval_quote": correction_approval,
                "approval_quote_start": 0,
            },
        )["status"]
        == "confirmed"
    )
    assert (
        runtime.handle_tool_call(tool_name="memorii_read_preference", arguments={"view": "current"})["preferences"][0][
            "value"
        ]
        == "coffee"
    )
    runtime.close()
    fifth = build_local_level2_runtime_binding(context)
    runtime = fifth.completed_turn_runtime
    assert runtime is not None
    revocation_sentence = preference_close_sentence(
        state="retracted",
        topic_id=topic_id,
        preference_key="drink",
        value="coffee",
        source_digest=correction["source_digest"],
    )
    runtime.capture_user_turn(
        session_id="session:preference",
        turn_ordinal=8,
        message=revocation_sentence,
        authenticated_author_id=fifth.absent_author_id,
        received_at=datetime.now(UTC),
    )
    revocation_source = runtime._active_turn.ledger
    assert (
        runtime.handle_tool_call(
            tool_name="memorii_close_preference",
            arguments={
                "preference_id": correction["preference_id"],
                "preference_key": "drink",
                "value": "coffee",
                "source_digest": correction["source_digest"],
                "state": "retracted",
                "revocation_quote": revocation_sentence,
                "revocation_quote_start": 0,
            },
        )["status"]
        == "closed"
    )
    assert (
        runtime.handle_tool_call(tool_name="memorii_read_preference", arguments={"view": "current"})["preferences"]
        == []
    )
    runtime.close()
    reopened = build_local_level2_runtime_binding(context)
    reopened_runtime = reopened.completed_turn_runtime
    assert reopened_runtime is not None
    reopened_runtime.capture_user_turn(
        session_id="session:preference",
        turn_ordinal=9,
        message=sentence,
        authenticated_author_id=reopened.absent_author_id,
        received_at=datetime.now(UTC),
    )
    history = reopened_runtime.handle_tool_call(
        tool_name="memorii_read_preference", arguments={"view": "history"}
    )
    assert history["status"] == "ok"
    assert {item["state"] for item in history["preferences"]} == {"superseded", "retracted"}
    events = reopened_runtime._preference_service.read_events(
        PreferenceReadRequest(holder_user_id=reopened.absent_author_id, agent_id=reopened_runtime._authenticated_agent_id)
    )
    assert {
        (
            event.preference_id,
            event.event_type,
            event.evidence_source_id,
            event.evidence_source_digest,
            event.evidence_start,
            event.evidence_end,
        )
        for event in events
    } == {
        (candidate["preference_id"], "candidate_observed", first_source.source_id, first_source.source_digest, 0, len(sentence)),
        (candidate["preference_id"], "confirmed", approval_source.source_id, approval_source.source_digest, 0, len(approval_sentence)),
        (candidate["preference_id"], "superseded", correction_approval_source.source_id, correction_approval_source.source_digest, 0, len(correction_approval)),
        (correction["preference_id"], "candidate_observed", correction_source.source_id, correction_source.source_digest, 0, len(correction_sentence)),
        (correction["preference_id"], "confirmed", correction_approval_source.source_id, correction_approval_source.source_digest, 0, len(correction_approval)),
        (correction["preference_id"], "retracted", revocation_source.source_id, revocation_source.source_digest, 0, len(revocation_sentence)),
    }
    sidecar = tmp_path / "memorii" / "local-level2.json"
    invalid_authority = json.loads(sidecar.read_text(encoding="utf-8"))
    invalid_authority["unexpected"] = True
    sidecar.write_text(json.dumps(invalid_authority), encoding="utf-8")
    assert not any(
        "preference" in schema["function"]["name"]
        for schema in reopened_runtime.get_tool_schemas()
    )
    assert reopened_runtime.handle_tool_call(
        tool_name="memorii_read_preference", arguments={"view": "history"}
    ) == {"status": "denied"}
    reopened_runtime.close()


def test_primary_can_grant_and_revoke_one_persisted_preference_delegate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.integrations.hermes_factory import _canonical_agent_id, build_local_level2_runtime_binding

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    primary_context = SimpleNamespace(
        storage_root=tmp_path / "memorii",
        hermes_home=tmp_path,
        session_id="session:primary",
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )
    delegated_agent_id = _canonical_agent_id("profile:delegate")
    topic_binding = build_local_level2_runtime_binding(primary_context)
    topic_quote, topic_id = _commit_preference_topic(
        topic_binding,
        relation_id="product_provided_by",
        topic_type=EntityType.PRODUCT_SERVICE,
    )
    preference_sentence = preference_candidate_sentence(
        topic_quote=topic_quote,
        preference_key="drink",
        value="tea",
    )
    primary = build_local_level2_runtime_binding(primary_context)
    primary_runtime = primary.completed_turn_runtime
    primary_runtime.capture_user_turn(
        session_id="session:primary",
        turn_ordinal=2,
        message=preference_sentence,
        authenticated_author_id=primary.absent_author_id,
        received_at=datetime.now(UTC),
    )
    candidate = primary_runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments={
            "topic_type": "ProductService",
            "topic_quote": topic_quote,
            "canonical_topic_id": topic_id,
            "preference_key": "drink",
            "value": "tea",
            "source_quote": preference_sentence,
            "source_quote_start": 0,
        },
    )
    assert candidate["status"] == "candidate"
    primary_runtime.close()

    confirmation = preference_confirmation_sentence(
        topic_id=topic_id,
        preference_key="drink",
        value="tea",
        source_digest=candidate["source_digest"],
    )
    primary = build_local_level2_runtime_binding(primary_context)
    primary_runtime = primary.completed_turn_runtime
    primary_runtime.capture_user_turn(
        session_id="session:primary",
        turn_ordinal=3,
        message=confirmation,
        authenticated_author_id=primary.absent_author_id,
        received_at=datetime.now(UTC),
    )
    assert primary_runtime.handle_tool_call(
        tool_name="memorii_confirm_preference",
        arguments={
            "preference_id": candidate["preference_id"],
            "preference_key": "drink",
            "value": "tea",
            "source_digest": candidate["source_digest"],
            "approval_quote": confirmation,
            "approval_quote_start": 0,
        },
    )["status"] == "confirmed"
    primary_runtime.close()

    grant_quote = preference_delegation_sentence(
        delegated_agent_id=delegated_agent_id,
        state="active",
    )
    primary = build_local_level2_runtime_binding(primary_context)
    primary_runtime = primary.completed_turn_runtime
    never_granted_context = SimpleNamespace(
        **{
            **vars(primary_context),
            "agent_identity": "profile:never-granted",
            "agent_context": "delegated",
            "agent_workspace": "never-granted",
            "parent_session_id": "session:primary",
        }
    )
    with pytest.raises(LocalLevel2AuthorityError, match="delegation is unavailable"):
        build_local_level2_runtime_binding(never_granted_context)
    primary_runtime.capture_user_turn(
        session_id="session:primary",
        turn_ordinal=4,
        message=grant_quote,
        authenticated_author_id=primary.absent_author_id,
        received_at=datetime.now(UTC),
    )
    assert primary_runtime.handle_tool_call(
        tool_name="memorii_set_preference_delegation",
        arguments={
            "delegated_agent_id": delegated_agent_id,
            "state": "active",
            "approval_quote": grant_quote,
            "approval_quote_start": 0,
        },
    )["status"] == "active"
    primary_runtime.close()

    delegated_context = SimpleNamespace(
        **{
            **vars(primary_context),
            "session_id": "session:delegate",
            "agent_identity": "profile:delegate",
            "agent_context": "delegated",
            "agent_workspace": "delegate-workspace",
            "parent_session_id": "session:primary",
        }
    )
    delegated = build_local_level2_runtime_binding(delegated_context)
    delegated_runtime = delegated.completed_turn_runtime
    delegated_runtime.capture_user_turn(
        session_id="session:delegate",
        turn_ordinal=1,
        message="Read my preferences.",
        authenticated_author_id=delegated.absent_author_id,
        received_at=datetime.now(UTC),
    )
    names = {schema["function"]["name"] for schema in delegated_runtime.get_tool_schemas()}
    assert "memorii_read_preference" in names
    assert "memorii_submit_fact" not in names
    delegated_read = delegated_runtime.handle_tool_call(
        tool_name="memorii_read_preference",
        arguments={"view": "current"},
    )
    assert delegated_read["status"] == "ok"
    assert len(delegated_read["preferences"]) == 1
    delegated_preference = delegated_read["preferences"][0]
    assert delegated_preference["preference_id"] == candidate["preference_id"]
    assert delegated_preference["canonical_topic_id"] == topic_id
    assert delegated_preference["preference_key"] == "drink"
    assert delegated_preference["value"] == "tea"
    assert delegated_preference["state"] == "confirmed"
    delegated_runtime.close()
    delegated = build_local_level2_runtime_binding(delegated_context)
    delegated_runtime = delegated.completed_turn_runtime
    other_agent_id = _canonical_agent_id("profile:other")
    redelegation_quote = preference_delegation_sentence(
        delegated_agent_id=other_agent_id,
        state="active",
    )
    delegated_runtime.capture_user_turn(
        session_id="session:delegate",
        turn_ordinal=2,
        message=redelegation_quote,
        authenticated_author_id=delegated.absent_author_id,
        received_at=datetime.now(UTC),
    )
    assert delegated_runtime.handle_tool_call(
        tool_name="memorii_set_preference_delegation",
        arguments={
            "delegated_agent_id": other_agent_id,
            "state": "active",
            "approval_quote": redelegation_quote,
            "approval_quote_start": 0,
        },
    ) == {"status": "denied"}

    primary = build_local_level2_runtime_binding(primary_context)
    primary_runtime = primary.completed_turn_runtime
    revoke_quote = preference_delegation_sentence(
        delegated_agent_id=delegated_agent_id,
        state="revoked",
    )
    primary_runtime.capture_user_turn(
        session_id="session:primary",
        turn_ordinal=5,
        message=revoke_quote,
        authenticated_author_id=primary.absent_author_id,
        received_at=datetime.now(UTC),
    )
    assert primary_runtime.handle_tool_call(
        tool_name="memorii_set_preference_delegation",
        arguments={
            "delegated_agent_id": delegated_agent_id,
            "state": "revoked",
            "approval_quote": revoke_quote,
            "approval_quote_start": 0,
        },
    )["status"] == "revoked"
    primary_runtime.close()
    assert delegated_runtime.handle_tool_call(
        tool_name="memorii_read_preference",
        arguments={"view": "current"},
    ) == {"status": "denied"}
    delegated_runtime.close()
    with pytest.raises(LocalLevel2AuthorityError, match="delegation is unavailable"):
        build_local_level2_runtime_binding(delegated_context)
    with pytest.raises(LocalLevel2AuthorityError, match="another Hermes user context"):
        build_local_level2_runtime_binding(
            SimpleNamespace(**{**vars(primary_context), "user_id": "raw:user:two"})
        )


def test_installed_preference_valid_until_expires_durably_on_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.core.provider.service import ProviderMemoryService
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        ProviderMemoryService,
        "current_semantic_entity_matches",
        lambda _self, **kwargs: (
            kwargs["canonical_entity_id"] == "entity:home"
            and kwargs["asserted_type"] == "place"
            and kwargs["normalized_alias_key"] == "home"
        ),
    )
    authorize_local_level2(hermes_home=tmp_path)
    context = SimpleNamespace(
        storage_root=tmp_path / "memorii",
        hermes_home=tmp_path,
        session_id="session:expiry",
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )
    topic_quote = "home"
    topic_id = "entity:home"

    valid_until = datetime.now(UTC) - timedelta(minutes=1)
    assertion = preference_candidate_sentence(
        topic_quote=topic_quote,
        preference_key="temperature",
        value="warm",
        valid_until=valid_until,
    )
    candidate_binding = build_local_level2_runtime_binding(context)
    runtime = candidate_binding.completed_turn_runtime
    runtime.capture_user_turn(
        session_id="session:expiry",
        turn_ordinal=2,
        message=assertion,
        authenticated_author_id=candidate_binding.absent_author_id,
        received_at=datetime.now(UTC),
    )
    before = tuple(candidate_binding.service._memory_plane.list_records(domains=[MemoryDomain.USER]))
    malformed = runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments={
            "topic_type": "Place",
            "topic_quote": topic_quote,
            "canonical_topic_id": topic_id,
            "preference_key": "temperature",
            "value": "warm",
            "source_quote": assertion,
            "source_quote_start": 0,
            "valid_until": "2026-09-27T12:00:00",
        },
    )
    assert malformed == {"status": "rejected"}
    assert tuple(candidate_binding.service._memory_plane.list_records(domains=[MemoryDomain.USER])) == before
    candidate = runtime.handle_tool_call(
        tool_name="memorii_create_preference_candidate",
        arguments={
            "topic_type": "Place",
            "topic_quote": topic_quote,
            "canonical_topic_id": topic_id,
            "preference_key": "temperature",
            "value": "warm",
            "source_quote": assertion,
            "source_quote_start": 0,
            "valid_until": valid_until.isoformat(),
        },
    )
    runtime.close()

    confirmation = preference_confirmation_sentence(
        topic_id=topic_id,
        preference_key="temperature",
        value="warm",
        source_digest=candidate["source_digest"],
    )
    confirm_binding = build_local_level2_runtime_binding(context)
    runtime = confirm_binding.completed_turn_runtime
    runtime.capture_user_turn(
        session_id="session:expiry",
        turn_ordinal=3,
        message=confirmation,
        authenticated_author_id=confirm_binding.absent_author_id,
        received_at=datetime.now(UTC),
    )
    assert runtime.handle_tool_call(
        tool_name="memorii_confirm_preference",
        arguments={
            "preference_id": candidate["preference_id"],
            "preference_key": "temperature",
            "value": "warm",
            "source_digest": candidate["source_digest"],
            "approval_quote": confirmation,
            "approval_quote_start": 0,
        },
    )["status"] == "confirmed"
    assert runtime.handle_tool_call(
        tool_name="memorii_read_preference", arguments={"view": "current"}
    ) == {"status": "ok", "preferences": []}
    history = runtime.handle_tool_call(
        tool_name="memorii_read_preference", arguments={"view": "history"}
    )
    assert [item["state"] for item in history["preferences"]] == ["expired"]
    runtime.close()

    reopened = build_local_level2_runtime_binding(context)
    runtime = reopened.completed_turn_runtime
    runtime.capture_user_turn(
        session_id="session:expiry",
        turn_ordinal=4,
        message="Read preference history.",
        authenticated_author_id=reopened.absent_author_id,
        received_at=datetime.now(UTC),
    )
    history = runtime.handle_tool_call(
        tool_name="memorii_read_preference", arguments={"view": "history"}
    )
    assert [item["state"] for item in history["preferences"]] == ["expired"]
    events = runtime._preference_service.read_events(
        PreferenceReadRequest(holder_user_id=reopened.absent_author_id, agent_id=runtime._authenticated_agent_id)
    )
    assert [event.event_type for event in events].count("expired") == 1
    runtime.close()


def test_structured_tool_artifact_rejects_unknown_field_and_sidecar_refresh(tmp_path: Path) -> None:
    # Issued "now" relative to the real clock: the authority has a bounded
    # validity window, so a fixed date becomes an expired authorization
    # once the window passes — the load below then fails with the expiry
    # reason instead of the field-validation reason under test.
    issued = datetime.now(UTC)
    authorize_local_level2(hermes_home=tmp_path, now=issued)
    authorize_local_structured_tool(hermes_home=tmp_path, now=issued)
    path = tmp_path / "memorii" / "local-structured-tool.json"
    artifact = json.loads(path.read_text(encoding="utf-8"))
    artifact["unexpected"] = True
    path.write_text(json.dumps(artifact, sort_keys=True, separators=(",", ":")) + "\n", encoding="ascii")
    with pytest.raises(LocalLevel2AuthorityError, match="fields are invalid"):
        load_local_structured_tool_authority(hermes_home=tmp_path)

    authorize_local_structured_tool(hermes_home=tmp_path, now=issued)
    authorize_local_level2(hermes_home=tmp_path, now=issued + timedelta(seconds=1))
    with pytest.raises(LocalLevel2AuthorityError, match="bootstrap binding"):
        load_local_structured_tool_authority(hermes_home=tmp_path)


def test_inspection_summary_distinguishes_sources_graph_ledger_and_recall(tmp_path: Path) -> None:
    records = (
        CanonicalMemoryRecord(
            memory_id="source:1",
            domain=MemoryDomain.TRANSCRIPT,
            text="source",
            status=CommitStatus.COMMITTED,
            source_kind="semantic_ingestion_source",
            visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        ),
        CanonicalMemoryRecord(
            memory_id="graph:1",
            domain=MemoryDomain.SEMANTIC,
            text="graph",
            content={"member": {"kind": "claim_assertion"}},
            status=CommitStatus.COMMITTED,
            source_kind="semantic_ingestion_bootstrap_graph_v3_member",
            visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        ),
        CanonicalMemoryRecord(
            memory_id="ledger:1",
            domain=MemoryDomain.SEMANTIC,
            text="ledger",
            status=CommitStatus.COMMITTED,
            source_kind="semantic_ingestion_observation_ledger_entry",
            visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
        ),
        CanonicalMemoryRecord(
            memory_id="recall:1",
            domain=MemoryDomain.SEMANTIC,
            text="Mars Venus 001",
            content={"runtime_context_projection_kind": "bootstrap_v3_claim_assertion"},
            status=CommitStatus.COMMITTED,
            source_kind="semantic_projection",
            visibility=MemoryRecordVisibility.RUNTIME_CONTEXT,
        ),
    )

    summary = local_authority._inspection_summary(
        storage_root=tmp_path / "memorii" / "memory-plane", write_revision=8, records=records
    )

    assert summary["captured_source_count"] == 1
    assert summary["graph_record_count"] == 1
    assert summary["graph_record_counts_by_kind"] == {"claim_assertion": 1}
    assert summary["observation_ledger_entry_count"] == 1
    assert summary["retrieval_visible_record_count"] == 1
    assert summary["runtime_context_projection_count"] == 1


def test_status_maps_sidecar_filesystem_error_to_unavailable(tmp_path: Path) -> None:
    authority_root = tmp_path / "memorii"
    authority_root.mkdir()
    (authority_root / "installation-id").write_text("0" * 64 + "\n", encoding="ascii")
    (authority_root / "local-level2.json").mkdir()

    status = local_level2_status(hermes_home=tmp_path)

    assert status.available is False
    assert status.reason == "local Level 2 authority storage is unavailable"


def test_load_preserves_filesystem_cause_for_callers(tmp_path: Path) -> None:
    authority_root = tmp_path / "memorii"
    authority_root.mkdir()
    (authority_root / "installation-id").write_text("0" * 64 + "\n", encoding="ascii")
    (authority_root / "local-level2.json").mkdir()

    with pytest.raises(LocalLevel2AuthorityError, match="storage is unavailable") as error:
        load_local_level2_authority(hermes_home=tmp_path)

    assert isinstance(error.value.__cause__, OSError)


def test_first_install_stages_before_atomic_no_replace_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installation_path = tmp_path / "memorii" / "installation-id"

    def fail_link(_: Path, __: Path) -> None:
        raise OSError("injected link failure")

    monkeypatch.setattr(local_authority.os, "link", fail_link)
    with pytest.raises(OSError, match="injected link failure"):
        local_authority._atomic_write(installation_path, b"0" * 64 + b"\n", exclusive=True)

    assert not installation_path.exists()
    assert list(installation_path.parent.iterdir()) == []


def test_authorize_maps_write_side_storage_error_to_unavailable_with_cause(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile_digests = {field: "a" * 64 for field in local_authority._PROFILE_DIGEST_FIELDS}

    def write_denied(_: Path, __: bytes, *, exclusive: bool = False) -> None:
        raise PermissionError("injected write denial")

    monkeypatch.setattr(local_authority, "_registered_profile_digests", lambda: profile_digests)
    monkeypatch.setattr(local_authority, "_atomic_write", write_denied)

    with pytest.raises(LocalLevel2AuthorityError, match="storage is unavailable") as error:
        authorize_local_level2(hermes_home=tmp_path)

    assert isinstance(error.value.__cause__, PermissionError)
    assert not (tmp_path / "memorii" / "local-level2.json").exists()


def test_load_rejects_profile_drift_before_a_factory_can_use_the_sidecar(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    authorize_local_level2(hermes_home=tmp_path)
    monkeypatch.setattr(
        local_authority,
        "_registered_profile_digests",
        lambda: {field: "b" * 64 for field in local_authority._PROFILE_DIGEST_FIELDS},
    )

    with pytest.raises(LocalLevel2AuthorityError, match=r"authorization .* is invalid"):
        load_local_level2_authority(hermes_home=tmp_path)


@pytest.mark.parametrize(
    ("host", "invalidate_with"),
    [
        ("pi", "fact_grant_revocation"), ("openclaw", "source_suppression"),
        ("pi", "registered_custody"), ("openclaw", "registered_operator"),
    ],
)
def test_native_topic_pin_uses_exact_current_product_service(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, host: str, invalidate_with: str,
) -> None:
    from contextlib import ExitStack

    from memorii.core.persistence.factory import PublishedMemoryPlaneStore
    from memorii.core.persistence.runtime_api import RuntimeCommandError
    from memorii.core.semantic_ingestion.catalog_authority import (
        CatalogOwnerVisibilityGrant,
        FactScopeGrant,
        StructuredClaimCatalogBinding,
        StructuredFactReadAuthority,
        StructuredGrantState,
    )
    from memorii.core.semantic_ingestion.preference_topic import PreferenceTopicSelection, pin_native_preference_topic
    from memorii.core.storage_administration.managed_spool_selection import register_managed_spool
    from memorii.core.storage_administration.operator import mint_owner_capability
    from memorii.core.storage_administration.service import StorageAdministrationService
    from memorii.core.storage_administration.suppression_journal import (
        SuppressionCoordinate,
        SuppressionRecord,
        write_suppression_record,
    )
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    root = tmp_path / "memorii"
    with StorageAdministrationService(root) as administration, ExitStack() as lifetime:
        administration.initialize()
        register_managed_spool(administration, capability=mint_owner_capability(administration, "owner:test"), initializing=True)
        authorize_local_level2(hermes_home=tmp_path)
        authorize_local_structured_tool(hermes_home=tmp_path)
        context = SimpleNamespace(
            storage_root=root, hermes_home=tmp_path, session_id="session:typed-preference",
            user_id="raw:user:one", agent_identity="profile:primary", platform="cli",
            agent_context="primary", agent_workspace="hermes", parent_session_id=None,
        )
        binding = build_local_level2_runtime_binding(context)
        runtime = binding.completed_turn_runtime
        assert runtime is not None
        published = binding.service._memory_plane._record_store()
        assert isinstance(published, PublishedMemoryPlaneStore)
        lifetime.callback(published._administration.close)
        lifetime.callback(runtime.close)
        relation_id = "product_provided_by"
        quote, entity_id = _commit_preference_topic(
            binding, relation_id=relation_id, topic_type=EntityType.PRODUCT_SERVICE, keep_runtime=True,
        )
        records = administration.memory_plane_store().list_records()
        projection, = (
            row for row in records if row.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
        )
        primary, = (row for row in records if row.source_kind == "semantic_ingestion_bootstrap_graph_v3_group_commit_primary")
        catalog, = (
            StructuredClaimCatalogBinding.model_validate(row.content["binding"])
            for row in records if row.source_kind == "semantic_ingestion_structured_claim_catalog_binding"
        )
        states = [
            StructuredGrantState.model_validate(row.content["state"]) for row in records
            if row.source_kind == "semantic_ingestion_structured_grant_state"
        ]
        fact_grant, = (
            state.grant for state in states if isinstance(state.grant, FactScopeGrant)
            and state.grant.fact_scope == catalog.fact_scope and state.grant.authenticated == catalog.authenticated
        )
        catalog_grant, = (
            state.grant for state in states if isinstance(state.grant, CatalogOwnerVisibilityGrant)
            and state.grant.catalog_scope == catalog.catalog_scope and state.grant.authenticated == catalog.authenticated
        )
        authority = StructuredFactReadAuthority(
            authenticated=catalog.authenticated, fact_grant=fact_grant, catalog_visibility_grant=catalog_grant,
        )
        assert projection.user_id is not None and catalog.fact_scope == f"user:{projection.user_id}"
        selection = PreferenceTopicSelection(
            holder_user_id=projection.user_id, canonical_entity_id=entity_id, asserted_type="product_service",
            normalized_alias_key=" ".join(quote.casefold().split()), projection_id=projection.memory_id,
            primary_id=primary.memory_id,
        )
        pinned = pin_native_preference_topic(administration, selection=selection, authority=authority)
        matches = {
            "canonical_entity_id": entity_id, "asserted_type": "product_service",
            "normalized_alias_key": selection.normalized_alias_key, "expected_fact_scope": catalog.fact_scope,
        }
        with administration.verified_operation_context():
            assert pinned(**matches)
            assert not pinned(**(matches | {"expected_fact_scope": "user:different-holder"}))
            assert not pinned(**(matches | {"normalized_alias_key": "different alias"}))
            assert not pinned(**(matches | {"asserted_type": "asset"}))
        with pytest.raises(RuntimeCommandError, match="pinned preference topic evidence"):
            pin_native_preference_topic(
                administration, selection=selection.model_copy(update={"holder_user_id": "different-holder"}),
                authority=authority,
            )
        if invalidate_with in ("registered_custody", "registered_operator"):
            lifetime.close()
            _exercise_native_topic_from_operator_file(
                administration, tmp_path, host, selection=selection, authority=authority,
                registered=invalidate_with == "registered_custody",
                registered_operator=invalidate_with == "registered_operator",
            )
            return
        _exercise_native_topic_from_operator_file(administration, tmp_path, host, selection=selection, authority=authority)

        fixture = build_default_catalog_proposal(next(
            row for row in load_default_catalog_acceptance_corpus().rows if row.relation_id == "asset_owned_by"
        ))
        text = fixture.source if invalidate_with == "fact_grant_revocation" else "Keep the tone concise."
        runtime.capture_user_turn(
            session_id="session:topic", turn_ordinal=2, message=text,
            authenticated_author_id=binding.absent_author_id, received_at=datetime.now(UTC),
        )
        # A durable raw write keeps the exact semantic proof current.
        with monkeypatch.context() as forbidden:
            def fail_scan(*_args, **_kwargs):
                pytest.fail("a topic match scanned the memory plane")
            forbidden.setattr(type(administration.memory_plane_store()), "list_records", fail_scan)
            with administration.verified_operation_context():
                assert pinned(**matches)
        if invalidate_with == "fact_grant_revocation":
            assert "memorii_submit_fact" in {schema["function"]["name"] for schema in runtime.get_tool_schemas()}
            assert runtime.handle_tool_call(tool_name="memorii_submit_fact", arguments=fixture.tool_arguments())["status"] == "committed"
            with (
                administration.verified_operation_context(),
                pytest.raises(RuntimeCommandError, match="pinned preference topic evidence"),
            ):
                pinned(**matches)
            pinned = pin_native_preference_topic(administration, selection=selection, authority=authority)
            with administration.verified_operation_context():
                assert pinned(**matches)
            assert binding.revoke_structured_submission_grant is not None
            binding.revoke_structured_submission_grant("fact")
            with (
                administration.verified_operation_context(),
                pytest.raises(RuntimeCommandError, match="pinned preference topic evidence"),
            ):
                pinned(**matches)
        else:
            write_suppression_record(root / "control", SuppressionRecord(
                suppression_id="a" * 64, plan_digest="b" * 64, closure_digest="c" * 64, scope_note="test",
                suppressed=(SuppressionCoordinate(coordinate_kind="source", coordinate_id=projection.content["source_id"]),),
                applied_at_unix=int(datetime.now(UTC).timestamp()),
            ))
            with (
                administration.verified_operation_context(),
                pytest.raises(RuntimeCommandError, match="pinned preference topic evidence"),
            ):
                pinned(**matches)
        with pytest.raises(RuntimeCommandError, match="pinned preference topic evidence"):
            pin_native_preference_topic(administration, selection=selection, authority=authority)


def _exercise_native_topic_from_operator_file(
    administration, tmp_path: Path, host: str, *, selection, authority,
    registered: bool = False, registered_operator: bool = False,
) -> None:
    from http.client import HTTPConnection
    from http.server import ThreadingHTTPServer
    from threading import Thread

    from memorii.core.harness_state.grant_registry import GrantRegistryError
    from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
    from memorii.core.harness_state.native_memory_preferences import (
        NativePreferenceCandidateRequest,
        NativePreferenceConfirmationRequest,
        NativePreferenceReadRequest,
        NativePreferenceService,
    )
    from memorii.core.harness_state.native_preference_authority import (
        NativePreferenceAuthority,
        NativePreferenceGrantRequest,
    )
    from memorii.core.harness_state.native_sources import NativeSourceCaptureRequest, NativeSourceService
    from memorii.core.harness_state.sidecar import RuntimeSidecar, build_sidecar_handler
    from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
    from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
    from memorii.core.storage_administration.operator import mint_owner_capability
    from memorii.core.storage_administration.service import StorageAdministrationService
    from memorii.core.user_context import PreferenceHolderAuthority
    from memorii.tools.runtime_operator import _open_native_preference_topic

    owner = mint_owner_capability(administration, "owner:test")
    enrollments = ManagedHostEnrollment(administration)
    permissions = NativePreferenceAuthority(administration)
    expiry = datetime.now(UTC) + timedelta(minutes=30)
    holder = PreferenceHolderAuthority(holder_user_id=selection.holder_user_id, primary_agent_id="agent:local-native")
    profile = NativeCaptureProfile(agent_id=holder.primary_agent_id, language="en")
    original = NativeSourceScope.model_validate({"kind": host, "session_id": "native-original"})
    fresh = NativeSourceScope.model_validate({"kind": host, "session_id": "native-fresh"})
    sender_path, recipient_path = tmp_path / "sender-credential", tmp_path / "recipient-credential"
    sender = enrollments.enroll(
        HostEnrollmentRequest(
            operation_id="native-original", principal=holder.holder_user_id, source=original,
            goal="Retain explicitly confirmed preferences", expires_at=expiry, native_capture_profile=profile,
        ), capability=owner, credential_file=sender_path,
    )
    recipient = enrollments.enroll(
        HostEnrollmentRequest(
            operation_id="native-fresh", principal=holder.holder_user_id, source=fresh,
            task_id=sender.task_id, expires_at=expiry, native_capture_profile=profile,
        ), capability=owner, credential_file=recipient_path,
    )
    write_grant_request = NativePreferenceGrantRequest(
        command_grant_id=sender.command_grant_id, holder=holder,
        permissions=("preference_candidate", "preference_confirm"),
    )
    read_grant_request = NativePreferenceGrantRequest(
        command_grant_id=recipient.command_grant_id, holder=holder, permissions=("preference_read",),
    )
    config_path = tmp_path / "native-topic.json"
    config_path.write_text(json.dumps({
        "selection": selection.model_dump(mode="json"), "authority": authority.model_dump(mode="json"),
    }))
    config_path.chmod(0o600)
    if registered_operator:
        _exercise_registered_preference_operator(
            administration, tmp_path, config_path, selection, owner, original, fresh,
            sender.task_id, sender_path, recipient_path, write_grant_request, read_grant_request,
        )
        return
    permissions.issue(write_grant_request, capability=owner)
    topic = _open_native_preference_topic(administration, config_path)
    preference = NativePreferenceService(administration, resolve_permission=permissions.resolve_in_fence, resolve_topic=topic)
    spool = open_managed_spool(administration)
    source = NativeSourceService(administration, enrollments.credentials, spool, None, enrollment=enrollments)
    sender_secret, recipient_secret = sender_path.read_text(), recipient_path.read_text()
    credential = enrollments.credentials.credential_for(sender_secret)
    assert credential is not None

    def capture(delivery_id: str, text: str):
        receipt = source.capture(sender_secret, NativeSourceCaptureRequest(
            task_id=sender.task_id, source=original, delivery_id=delivery_id, text=text,
        ))
        assert receipt.operation_origin is not None
        entry = spool.find(receipt.operation_origin)
        assert entry is not None and entry.state == "committed"
        return entry

    candidate_request = NativePreferenceCandidateRequest(
        task_id=sender.task_id, source=original, canonical_topic_id=selection.canonical_entity_id,
        topic_type="ProductService", topic_quote=selection.normalized_alias_key,
        preference_key="drink", value="tea", evidence_start=0,
    )
    assertion = preference_candidate_sentence(
        topic_quote=candidate_request.topic_quote, preference_key="drink", value="tea",
    )
    candidate = preference.create_candidate(credential, capture("assertion", assertion), candidate_request)
    assert candidate is not None and candidate.state == "candidate"
    approval = preference_confirmation_sentence(
        topic_id=candidate.canonical_topic_id, preference_key="drink", value="tea", source_digest=candidate.source_digest,
    )
    confirmed = preference.confirm(
        credential, capture("confirmation", approval),
        NativePreferenceConfirmationRequest(
            task_id=sender.task_id, source=original, preference_id=candidate.preference_id,
            preference_key="drink", value="tea", assertion_source_digest=candidate.source_digest, evidence_start=0,
        ),
    )
    assert confirmed is not None and confirmed.state == "confirmed"
    request = NativePreferenceReadRequest(
        task_id=recipient.task_id, source=fresh, canonical_topic_id=selection.canonical_entity_id, preference_key="drink",
    )
    if registered:
        _exercise_registered_preference_socket(
            administration, tmp_path, config_path, read_grant_request, request, recipient_secret, owner,
        )
        return
    grant = permissions.issue(read_grant_request, capability=owner)

    with StorageAdministrationService(administration.installation_root) as reopened:
        serving_enrollments = ManagedHostEnrollment(reopened)
        sidecar = RuntimeSidecar.for_managed_installation(
            reopened, credentials=serving_enrollments.credentials, enrollment=serving_enrollments,
            spool=open_managed_spool(reopened), preference_topics=_open_native_preference_topic(reopened, config_path),
        )

        def assemble() -> tuple[int, bytes]:
            return sidecar.handle_native_memory_request(
                bearer_token=recipient_secret, origin=None, body=request.model_dump_json().encode(),
                host="127.0.0.1", preference=True,
            )

        status, payload, permit = sidecar.prepare_socket_response(request, secret=recipient_secret, assemble=assemble, mutates=False)
        assert status == 200 and permit is not None
        with ThreadingHTTPServer(("127.0.0.1", 0), build_sidecar_handler(sidecar)) as server:
            def recall() -> tuple[int, bytes]:
                connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    connection.request(
                        "POST", "/v1/runtime/memory/preference/recall", request.model_dump_json(),
                        {"Authorization": f"Bearer {recipient_secret}", "Content-Type": "application/json"},
                    )
                    response = connection.getresponse()
                    return response.status, response.read()
                finally:
                    connection.close()

            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                assert recall() == (200, payload)
                recalled = json.loads(payload)["preference"]
                assert recalled["value"] == "tea" and recalled["canonical_topic_id"] == selection.canonical_entity_id
                assert assertion.encode() not in payload and approval.encode() not in payload
                permissions.revoke(grant.grant_id, capability=owner)
                with pytest.raises(GrantRegistryError, match="stale_grant"), sidecar.socket_release(permit, recipient_secret):
                    pytest.fail("revoked native preference bytes retained a live release permit")
                denied, body = recall()
                assert denied == 403 and b"tea" not in body
            finally:
                server.shutdown()
                worker.join()


def _exercise_registered_preference_socket(
    administration, tmp_path: Path, topic_file: Path, grant_request, request, secret: str, capability,
) -> None:
    from contextlib import contextmanager
    from http.client import HTTPConnection
    from urllib.parse import urlsplit

    from memorii.core.harness_state.managed_enrollment import ManagedHostEnrollment
    from memorii.core.harness_state.sidecar import RuntimeSidecar, serve_loopback
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
    from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
    from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
    from memorii.core.storage_administration.native_memory_recovery import issue_native_preference_recall_with_recovery
    from memorii.core.storage_administration.operator import ModeChangeRequest, StorageAdministrationOperator
    from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
    from memorii.core.storage_administration.recovery_authority import (
        IndependentRecoveryCustody,
        RecoveryAuthorityError,
    )
    from memorii.core.storage_administration.service import StorageAdministrationService
    from memorii.tools.runtime_operator import _open_native_preference_topic

    StorageAdministrationOperator(administration).change_mode(ModeChangeRequest(
        target_mode="read_only", expected_control_revision=administration._control_state().control_revision,
        reason="Register confirmed native preference recall custody",
    ), capability=capability)
    key = administration._signing.public_key_bytes(administration._signer_key_id)
    directory = tmp_path / "preference-custody"
    directory.mkdir(mode=0o700)
    custody = IndependentRecoveryCustody(
        directory, custody_id="preference-test", installation_id=administration._control_state().installation_id,
        repository_id=administration._repository_id(), trusted_public_keys={administration._signer_key_id: key},
    )

    def owner(service):
        return ReadGrantRecoveryOwner(service, custody=custody, public_key=key, recovery_key=b"p" * 32)

    owner(administration).register(capability=capability)
    change_mode_with_recovery(owner(administration), ModeChangeRequest(
        target_mode="active", expected_control_revision=administration._control_state().control_revision,
        reason="Activate confirmed native preference recall",
    ), operation_id="enable-preference-custody", capability=capability)

    @contextmanager
    def listen():
        with StorageAdministrationService(administration.installation_root) as service:
            live = LiveRecoveryAuthority.acquire(owner(service), capability=capability)
            enrollment = ManagedHostEnrollment(service)
            topic = _open_native_preference_topic(service, topic_file, live_recovery=live)
            sidecar = RuntimeSidecar.for_managed_installation(
                service, credentials=enrollment.credentials, enrollment=enrollment,
                spool=open_managed_spool(service), preference_topics=topic, live_recovery=live,
            )
            url, server = serve_loopback(sidecar)
            try:
                yield urlsplit(url).port
            finally:
                server.shutdown()
                server.server_close()

    def recall(port, scoped=request):
        connection = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            connection.request(
                "POST", "/v1/runtime/memory/preference/recall", scoped.model_dump_json(),
                {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"},
            )
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    with listen() as port:
        assert recall(port)[0] == 403
    with pytest.raises(RecoveryAuthorityError, match="recall only"):
        issue_native_preference_recall_with_recovery(
            owner(administration), grant_request.model_copy(update={"permissions": ("preference_confirm",)}),
            operation_id="denied-preference-confirm", capability=capability,
        )
    grant = issue_native_preference_recall_with_recovery(
        owner(administration), grant_request, operation_id="issue-preference-reader", capability=capability,
    )
    assert grant == issue_native_preference_recall_with_recovery(
        owner(administration), grant_request, operation_id="issue-preference-reader", capability=capability,
    )
    with listen() as port:
        status, payload = recall(port)
        assert status == 200 and payload["preference"]["value"] == "tea"
        cross_chat = request.model_copy(update={"source": request.source.model_copy(update={"session_id": "unrelated"})})
        assert recall(port, cross_chat)[0] == 403
        owner(administration).revoke(grant.grant_id, operation_id="revoke-preference-recall", capability=capability, allow_active=True)
        assert recall(port)[0] == 503
    with listen() as port:
        assert recall(port)[0] == 403


def _exercise_registered_preference_operator(
    administration, tmp_path: Path, topic_file: Path, selection, capability, original, fresh, task_id: str,
    sender_path: Path, recipient_path: Path, write_grant_request, read_grant_request,
) -> None:
    from contextlib import redirect_stdout
    from io import StringIO

    from memorii.core.harness_state.managed_enrollment import ManagedHostEnrollment
    from memorii.core.harness_state.native_memory_preferences import (
        NativePreferenceCandidateRequest,
        NativePreferenceConfirmationRequest,
        NativePreferenceReadRequest,
    )
    from memorii.core.harness_state.native_sources import NativeSourceCaptureRequest, NativeSourceService
    from memorii.core.harness_state.sidecar import RuntimeSidecar
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
    from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
    from memorii.core.storage_administration.read_grant_recovery import open_live_recovery_owner
    from memorii.stores.sqlite.private_storage import write_private_file
    from memorii.tools.runtime_operator import _open_native_preference_topic
    from memorii.tools.runtime_operator import main as operator

    custody, signing = (tmp_path / name for name in ("operator-custody", "operator-signing"))
    for directory in (custody, signing):
        directory.mkdir(mode=0o700)
    capability_file, trust, key = (tmp_path / name for name in ("operator-capability", "operator-trust", "operator-key"))
    write_private_file(capability_file, capability.capability_digest.encode())
    write_private_file(key, b"p" * 32)
    base = [
        "--installation-root", str(administration.installation_root), "--owner-principal", capability.owner_principal,
        "--capability-file", str(capability_file),
    ]
    media = ["--custody-root", str(custody), "--trust-file", str(trust), "--control-recovery-key-file", str(key)]

    def invoke(*command: str, expected: int = 0):
        output = StringIO()
        with redirect_stdout(output):
            assert operator([*base, *command]) == expected
        return json.loads(output.getvalue()) if expected == 0 else None

    mode = invoke("status")["control_revision"]
    invoke("mode", "--target", "read_only", "--expected-revision", str(mode), "--reason", "Register preference custody")
    invoke(
        "recovery", "register", "--custody-root", str(custody), "--custody-id", "native-preference-test",
        "--trust-output", str(trust), "--retained-signing-keys", str(signing), "--control-recovery-key-file", str(key),
    )
    mode = invoke("status")["control_revision"]
    invoke(
        "recovery", "change-mode", *media, "--operation-id", "activate-native-preference", "--target-mode", "active",
        "--expected-control-revision", str(mode), "--reason", "Activate enrolled preference holders",
    )
    owner = open_live_recovery_owner(administration, custody_path=custody, trust_path=trust, key_file=key)

    def acquire():
        return LiveRecoveryAuthority.acquire(owner, capability=capability)

    def capture(live, delivery_id: str, text: str):
        enrollment = ManagedHostEnrollment(administration)
        spool = open_managed_spool(administration)
        source = NativeSourceService(administration, enrollment.credentials, spool, None, enrollment=enrollment, live_recovery=live)
        with live.lease():
            receipt = source.capture(sender_path.read_text(), NativeSourceCaptureRequest(
                task_id=task_id, source=original, delivery_id=delivery_id, text=text,
            ))
        assert receipt.operation_origin is not None and receipt.source_admission is not None
        entry = spool.find(receipt.operation_origin)
        assert entry is not None and entry.state == "committed"
        file = tmp_path / f"{delivery_id}.json"
        write_private_file(file, entry.model_dump_json().encode())
        return file, receipt.source_admission.provider_source_digest

    candidate_request = NativePreferenceCandidateRequest(
        task_id=task_id, source=original, canonical_topic_id=selection.canonical_entity_id, topic_type="ProductService",
        topic_quote=selection.normalized_alias_key, preference_key="drink", value="tea", evidence_start=0,
    )
    request = tmp_path / "operator-candidate.json"
    write_private_file(request, candidate_request.model_dump_json().encode())
    assertion = preference_candidate_sentence(
        topic_quote=candidate_request.topic_quote, preference_key="drink", value="tea",
    )
    assertion_file, assertion_digest = capture(acquire(), "operator-assertion", assertion)
    topic_args = ["--native-preference-topic-file", str(topic_file)]
    candidate_args = [
        "runtime-memory", "submit-preference", "--entry-file", str(assertion_file), "--request-file", str(request), *topic_args,
    ]
    invoke(*candidate_args, *media, expected=3)
    writer_file = tmp_path / "operator-write-request.json"
    write_private_file(writer_file, write_grant_request.model_dump_json().encode())
    grant = invoke(
        "recovery", "issue-native-preference-writer", *media, "--grant-request-file", str(writer_file),
        "--operation-id", "seal-preference-writer",
    )
    assert grant["permissions"] == ["preference_candidate", "preference_confirm"]
    invoke(*candidate_args, expected=3)
    candidate = invoke(*candidate_args, *media)
    assert candidate["state"] == "candidate"

    approval = preference_confirmation_sentence(
        topic_id=selection.canonical_entity_id, preference_key="drink", value="tea", source_digest=assertion_digest,
    )
    approval_file, _ = capture(acquire(), "operator-approval", approval)
    confirmation = NativePreferenceConfirmationRequest(
        task_id=task_id, source=original, preference_id=candidate["preference_id"], preference_key="drink",
        value="tea", assertion_source_digest=assertion_digest, evidence_start=0,
    )
    confirmation_file = tmp_path / "operator-confirm.json"
    write_private_file(confirmation_file, confirmation.model_dump_json().encode())
    confirmation_args = ["runtime-memory", "confirm-preference", "--request-file", str(confirmation_file), *topic_args, *media]
    invoke(*confirmation_args, "--entry-file", str(assertion_file), expected=3)
    confirmed = invoke(*confirmation_args, "--entry-file", str(approval_file))
    assert confirmed == {"preference_id": candidate["preference_id"], "state": "confirmed"}
    assert invoke(*confirmation_args, "--entry-file", str(approval_file)) == confirmed

    reader_file = tmp_path / "operator-read-request.json"
    write_private_file(reader_file, read_grant_request.model_dump_json().encode())
    invoke(
        "recovery", "issue-native-preference-recall", *media, "--grant-request-file", str(reader_file),
        "--operation-id", "seal-preference-reader",
    )
    live = acquire()
    enrollment = ManagedHostEnrollment(administration)
    sidecar = RuntimeSidecar.for_managed_installation(
        administration, credentials=enrollment.credentials, enrollment=enrollment, spool=open_managed_spool(administration),
        preference_topics=_open_native_preference_topic(administration, topic_file, live_recovery=live), live_recovery=live,
    )
    read = NativePreferenceReadRequest(
        task_id=task_id, source=fresh, canonical_topic_id=selection.canonical_entity_id, preference_key="drink",
    )
    status, payload = sidecar.handle_native_memory_request(
        bearer_token=recipient_path.read_text(), origin=None, body=read.model_dump_json().encode(),
        host="127.0.0.1", preference=True,
    )
    assert status == 200 and json.loads(payload)["preference"]["value"] == "tea"
    assert assertion.encode() not in payload and approval.encode() not in payload

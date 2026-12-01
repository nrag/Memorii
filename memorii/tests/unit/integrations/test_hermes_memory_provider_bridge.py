"""Hermes external-memory bridge contracts without a Hermes installation."""

from __future__ import annotations

import importlib
import json
import os
import socket
import subprocess
import sys
import tomllib
from abc import ABC, abstractmethod
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from importlib.metadata import EntryPoint
from pathlib import Path
from queue import Queue
from threading import Event, Thread
from types import ModuleType, SimpleNamespace

import pytest
from memorii.core.memory_evolution.atomic_store import StructuredSubmissionGrantRevokedError
from memorii.core.memory_plane import MemoryPlaneService
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.provider.models import ProviderOperation
from memorii.core.scoped_context.authority import ScopedNamespaceGrantRow
from memorii.core.semantic_ingestion.catalog_authority import (
    CatalogOwnerVisibilityGrant,
    FactScopeGrant,
    StructuredGrantState,
)
from memorii.core.semantic_ingestion.default_catalog_corpus import (
    EXPECTED_DEFAULT_RELATION_IDS,
    DefaultCatalogCorpusRow,
    load_default_catalog_acceptance_corpus,
)
from memorii.core.semantic_ingestion.default_catalog_package import load_packaged_default_catalog_release
from memorii.domain.enums import MemoryDomain
from memorii.integrations.catalog_read_binding import CatalogReadGrantReference, CatalogReadOptIn
from memorii.integrations.hermes_local_authority import (
    load_local_level2_authority,
    local_catalog_management,
)
from tests.fixtures.semantic_ingestion.default_catalog_proposals import (
    DefaultCatalogProposalFixture,
    build_default_catalog_proposal,
)


def _catalog_read_opt_in(
    home: Path, *, user_id: str, projection: CanonicalMemoryRecord, records: tuple[CanonicalMemoryRecord, ...],
) -> CatalogReadOptIn:
    installation_id = load_local_level2_authority(hermes_home=home)["installation_id"]
    assert isinstance(installation_id, str)
    grants = [
        StructuredGrantState.model_validate(record.content["state"])
        for record in records if record.source_kind == "semantic_ingestion_structured_grant_state"
    ]
    (fact_grant,) = [state.grant for state in grants if state.active and isinstance(state.grant, FactScopeGrant)]
    catalog_grants = [
        state.grant for state in grants if state.active and isinstance(state.grant, CatalogOwnerVisibilityGrant)
    ]
    return CatalogReadOptIn(
        installation_id=installation_id,
        storage_root=home / "memorii",
        user_id=user_id,
        agent_id=fact_grant.authenticated.agent_id,
        fact_scope=fact_grant.fact_scope,
        rows=(ScopedNamespaceGrantRow(
            domain=MemoryDomain.SEMANTIC,
            task_id=projection.task_id,
            session_id=projection.session_id,
            user_id=projection.user_id,
            agent_id=projection.agent_id,
            execution_node_id=projection.execution_node_id,
            solver_run_id=projection.solver_run_id,
        ),),
        grant_references=tuple(
            CatalogReadGrantReference(
                catalog_scope=catalog_grant.catalog_scope,
                fact_grant_id=fact_grant.grant_id,
                fact_grant_version=fact_grant.grant_version,
                catalog_grant_id=catalog_grant.grant_id,
                catalog_grant_version=catalog_grant.grant_version,
            )
            for catalog_grant in catalog_grants
        ),
    )


@pytest.fixture
def bridge_module(monkeypatch: pytest.MonkeyPatch):
    agent_module = ModuleType("agent")
    memory_provider_module = ModuleType("agent.memory_provider")

    class FakeMemoryProvider(ABC):
        @property
        @abstractmethod
        def name(self) -> str: ...

        @abstractmethod
        def is_available(self) -> bool: ...

        @abstractmethod
        def initialize(self, session_id: str, **kwargs: object) -> None: ...

        @abstractmethod
        def get_tool_schemas(self) -> list[dict[str, object]]: ...

    memory_provider_module.MemoryProvider = FakeMemoryProvider
    monkeypatch.setitem(sys.modules, "agent", agent_module)
    monkeypatch.setitem(sys.modules, "agent.memory_provider", memory_provider_module)
    monkeypatch.delitem(sys.modules, "memorii.integrations.hermes_memory_provider", raising=False)
    return importlib.import_module("memorii.integrations.hermes_memory_provider")


def test_distribution_declares_the_hermes_memory_provider_entry_point() -> None:
    project = tomllib.loads((Path(__file__).parents[3] / "pyproject.toml").read_text())
    value = project["project"]["entry-points"]["hermes_agent.memory_providers"]["memorii"]

    entry_point = EntryPoint(name="memorii", value=value, group="hermes_agent.memory_providers")

    assert entry_point.value == "memorii.integrations.hermes_memory_provider:MemoriiHermesMemoryProvider"


def test_pinned_hermes_image_and_first_party_factory_match_the_level2_abi() -> None:
    root = Path(__file__).parents[4]
    dockerfile = (root / "Dockerfile.memorii").read_text()

    assert "ARG HERMES_IMAGE=nousresearch/hermes-agent@sha256:6bece0644e29a347e5ae17db43c36938c86f171c6f5e0cef18aa2075d331f3a3" in dockerfile
    assert "FROM ${HERMES_IMAGE}" in dockerfile
    assert (
        "memorii.integrations.hermes_factory:build_local_level2_runtime_binding"
        in (root / "memorii" / "pyproject.toml").read_text()
    )
    assert "prepare_memorii_docker_context.py" in dockerfile
    assert "load_project_assertions_bundle" in dockerfile


def test_distribution_declares_exactly_one_first_party_hermes_service_factory() -> None:
    project = tomllib.loads((Path(__file__).parents[3] / "pyproject.toml").read_text())

    assert project["project"]["entry-points"]["memorii.hermes.provider_service"] == {
        "installed": "memorii.integrations.hermes_factory:build_local_level2_runtime_binding"
    }


def test_bridge_is_a_usable_hermes_abc_subclass_without_touching_storage(bridge_module, monkeypatch) -> None:
    monkeypatch.setattr(bridge_module.importlib.metadata, "entry_points", lambda *, group: ())
    provider = bridge_module.MemoriiHermesMemoryProvider()

    assert isinstance(provider, bridge_module.MemoryProvider)
    assert provider.name == "memorii"
    assert not provider.is_available()
    assert provider.unavailable_reason() == "no memorii.hermes.provider_service factory is installed"
    assert provider.get_tool_schemas() == []


def test_bridge_rejects_calls_before_successful_initialization(bridge_module) -> None:
    provider = bridge_module.MemoriiHermesMemoryProvider()

    with pytest.raises(RuntimeError, match="has not been initialized"):
        provider.prefetch("what changed")
    with pytest.raises(ValueError, match="does not provide Hermes tool"):
        provider.handle_tool_call("memorii.search", {})


@pytest.mark.parametrize(
    ("environment", "identity"),
    (("0", {}), ("1", {"user_id": " "}), ("1", {"user_id_alt": False})),
)
def test_stock_catalog_route_preserves_json_denial_after_registration(
    bridge_module, monkeypatch, tmp_path, environment, identity,
) -> None:
    from memorii.core.provider.service import ProviderMemoryService
    from memorii.core.semantic_ingestion.catalog_inspection import CatalogBrowseResponse
    from memorii.integrations.catalog_read_binding import CatalogReadBinding
    from memorii.integrations.hermes_runtime_binding import HermesProviderRuntimeBinding

    def forbidden(*_args):
        pytest.fail("denied discovery must not dispatch another operation")

    def factory(context):
        assert not context.stock_catalog_read
        return HermesProviderRuntimeBinding(
            service=ProviderMemoryService(),
            issue_ingress=forbidden,
            catalog_read=CatalogReadBinding(
                configured=False,
                browse_catalog=lambda _: CatalogBrowseResponse.model_validate({"status": "denied"}),
                inspect_catalog_relation=forbidden,
                diagnose_structured_recall=forbidden,
            ),
        )

    monkeypatch.setattr(bridge_module, "_service_factory_status", lambda: (factory, None))
    monkeypatch.setattr(bridge_module, "build_started_hermes_memory_provider", lambda **_: object())
    monkeypatch.setenv("MEMORII_HERMES_CATALOG_READ", "1")
    provider = bridge_module.MemoriiHermesMemoryProvider()
    registered = {schema["function"]["name"] for schema in provider.get_tool_schemas()}
    assert "memorii_browse_catalog" in registered

    monkeypatch.setenv("MEMORII_HERMES_CATALOG_READ", environment)
    provider.initialize("session:read", hermes_home=tmp_path, **identity)
    try:
        assert json.loads(provider.handle_tool_call("memorii_browse_catalog", {})) == {"status": "denied"}
    finally:
        provider.shutdown()


def test_operation_identity_reuses_completed_transcript_and_separates_positions(bridge_module) -> None:
    first_messages = [
        {"role": "user", "content": "remember Atlas"},
        {"role": "assistant", "content": "acknowledged"},
    ]
    later_messages = [
        *first_messages,
        {"role": "user", "content": "remember Atlas"},
        {"role": "assistant", "content": "acknowledged"},
    ]

    first = bridge_module._operation_id("sync_turn", "session:one", first_messages)

    assert first == bridge_module._operation_id("sync_turn", "session:one", first_messages)
    assert first != bridge_module._operation_id("sync_turn", "session:one", later_messages)
    assert first.startswith("hermes:")


def test_turn_start_delegates_the_pinned_callback_identity_to_capture_runtime(bridge_module) -> None:
    calls: list[dict[str, object]] = []
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider._provider = object()
    provider._session_id = "session:one"
    provider._default_user_id = "user:ada"
    provider._absent_author_id = "operator:ada"
    provider._completed_turn_runtime = SimpleNamespace(capture_user_turn=lambda **kwargs: calls.append(kwargs))

    provider.on_turn_start(7, "Atlas owner is Ada.", author_id="user:ada")

    assert calls[0]["session_id"] == "session:one"
    assert calls[0]["turn_ordinal"] == 7
    assert calls[0]["message"] == "Atlas owner is Ada."
    assert calls[0]["authenticated_author_id"] == "operator:ada"
    assert isinstance(calls[0]["received_at"], datetime)


def test_sync_turn_joins_a_captured_turn_without_legacy_duplicate_admission(bridge_module) -> None:
    completed: list[dict[str, object]] = []
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider._provider = object()
    provider._session_id = "session:one"
    provider._default_user_id = "user:ada"
    provider._absent_author_id = "operator:ada"
    provider._completed_turn_runtime = SimpleNamespace(
        complete_captured_turn=lambda **kwargs: (completed.append(kwargs) or True),
        sync_completed_turn=lambda **_kwargs: (_ for _ in ()).throw(AssertionError("legacy duplicate admission")),
    )

    provider.sync_turn(
        "Atlas owner is Ada.", "I will remember that.",
        messages=[
            {"role": "user", "content": "Atlas owner is Ada."},
            {"role": "assistant", "content": "I will remember that."},
        ],
    )

    assert completed[0]["session_id"] == "session:one"
    assert completed[0]["authenticated_author_id"] == "operator:ada"


def test_completed_runtime_lifecycle_hooks_drain_before_read_or_return_without_legacy_ingress(bridge_module) -> None:
    calls: list[object] = []
    ordering: list[str] = []
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider._provider = SimpleNamespace(
        on_session_end=lambda *args, **kwargs: calls.append(("session_end", args, kwargs)),
        on_pre_compress=lambda *args, **kwargs: calls.append(("pre_compress", args, kwargs)),
    )
    provider._completed_turn_runtime = SimpleNamespace(
        wait_for_idle=lambda: ordering.append("drain"),
        prefetch=lambda **_kwargs: (ordering.append("prefetch") or "committed context"),
    )
    provider._issue_ingress = lambda _request: (_ for _ in ()).throw(AssertionError("legacy ingress must not issue"))

    provider.on_session_end(["completed turn"])
    assert provider.on_pre_compress(["completed turn"]) == ""
    assert provider.prefetch("what changed") == "committed context"
    provider.on_memory_write("add", "MEMORY.md", "completed turn")
    provider.on_delegation("task", "result", child_session_id="child:one")

    assert calls == []
    assert ordering == ["drain", "drain", "drain", "prefetch", "drain", "drain"]


def test_protected_prefetch_checks_custody_through_the_hermes_callback(bridge_module) -> None:
    from contextlib import contextmanager

    from memorii.core.storage_administration.service import StorageAdministrationError

    events = []
    revoke = False

    @contextmanager
    def release():
        events.append("verify")
        yield
        events.append("release")
        if revoke:
            raise StorageAdministrationError("test seal retired before release")

    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider._provider = object()
    provider._protected_release = release
    provider._completed_turn_runtime = SimpleNamespace(
        wait_for_idle=lambda: events.append("drain"),
        prefetch=lambda **_: events.append("read") or "withheld when custody retires",
    )
    assert provider.prefetch("first query") == "withheld when custody retires"
    revoke = True
    assert provider.prefetch("second query") == ""
    assert events == ["drain", "verify", "read", "release"] * 2


def test_stock_read_fence_does_not_wrap_mutating_tools(bridge_module) -> None:
    from contextlib import contextmanager

    calls = []

    @contextmanager
    def release():
        calls.append("enter")
        yield
        calls.append("exit")

    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider._protected_stock_read_release = release
    provider._completed_turn_runtime = SimpleNamespace(
        handle_tool_call=lambda *, tool_name, arguments: calls.append(tool_name),
    )
    provider._review_learned_candidate = lambda proposal_id: calls.append(proposal_id) or proposal_id

    provider.handle_tool_call("memorii_read_fact", {})
    provider.handle_tool_call("memorii_read_preference", {})
    provider.handle_tool_call("memorii_submit_fact", {})
    assert provider.review_learned_candidate("owner-only-review") == "owner-only-review"
    assert calls == [
        "enter", "memorii_read_fact", "exit", "enter", "memorii_read_preference", "exit",
        "memorii_submit_fact", "enter", "owner-only-review", "exit",
    ]


def test_completed_runtime_delegation_refuses_ambiguous_parent_turns(bridge_module) -> None:
    from memorii.integrations.hermes_runtime_binding import (
        HermesAuthenticatedOriginReceipt,
    )

    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider._provider = object()
    provider._session_id = "session:parent"
    provider._completed_turn_runtime = SimpleNamespace(wait_for_idle=lambda: None)
    provider._origin_receipts = {
        ("session:parent", ordinal): HermesAuthenticatedOriginReceipt.create(
            session_id="session:parent",
            turn_ordinal=ordinal,
            author_id="user:one",
            source_content_digest=str(ordinal) * 64,
        )
        for ordinal in (1, 2)
    }
    provider._issue_forwarding_receipt = lambda *_args: (_ for _ in ()).throw(
        AssertionError("ambiguous parent must not issue a forwarding receipt")
    )

    provider.on_delegation(
        "older task",
        "delayed result",
        child_session_id="session:child",
    )

    assert provider._pending_forwarding_receipts == {}


@pytest.mark.parametrize(
    "invoke",
    [
        lambda provider: provider.on_session_end(["completed turn"]),
        lambda provider: provider.on_pre_compress(["completed turn"]),
        lambda provider: provider.prefetch("what changed"),
        lambda provider: provider.on_memory_write("add", "MEMORY.md", "completed turn"),
        lambda provider: provider.on_delegation("task", "result"),
    ],
)
def test_completed_runtime_lifecycle_drain_failures_surface_without_clearing_state(bridge_module, invoke) -> None:
    provider = bridge_module.MemoriiHermesMemoryProvider()
    legacy = object()
    runtime = SimpleNamespace(wait_for_idle=lambda: (_ for _ in ()).throw(RuntimeError("semantic worker failed")))
    provider._provider = legacy
    provider._completed_turn_runtime = runtime
    provider._issue_ingress = lambda _request: object()

    with pytest.raises(RuntimeError, match="semantic worker failed"):
        invoke(provider)

    assert provider._provider is legacy
    assert provider._completed_turn_runtime is runtime
    assert provider._issue_ingress is not None


def test_legacy_lifecycle_hooks_remain_active_without_completed_runtime(bridge_module) -> None:
    calls: list[tuple[str, object, dict[str, object]]] = []
    ingress_hooks: list[str] = []
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider._session_id = "session:one"
    provider._default_user_id = "user:ada"
    provider._provider = SimpleNamespace(
        on_session_end=lambda messages, **kwargs: calls.append(("session_end", messages, kwargs)),
        on_pre_compress=lambda messages, **kwargs: calls.append(("pre_compress", messages, kwargs)),
    )
    provider._require_ingress = lambda *, hook, **_kwargs: ingress_hooks.append(hook) or object()

    provider.on_session_end(["legacy turn"])
    assert provider.on_pre_compress(["legacy turn"]) == ""

    assert [call[0] for call in calls] == ["session_end", "pre_compress"]
    assert ingress_hooks == ["session_end", "pre_compress"]


def test_shutdown_drains_completed_runtime_before_clearing_provider_state(bridge_module) -> None:
    calls: list[str] = []
    provider = bridge_module.MemoriiHermesMemoryProvider()
    legacy = object()
    provider._provider = legacy
    provider._session_id = "session:one"
    provider._default_user_id = "user:ada"
    provider._agent_identity = "profile:primary"
    provider._issue_ingress = lambda _request: object()

    def close() -> None:
        assert provider._provider is legacy
        calls.append("closed")

    provider._completed_turn_runtime = SimpleNamespace(close=close)
    provider.shutdown()

    assert calls == ["closed"]
    assert provider._provider is None
    assert provider._completed_turn_runtime is None
    assert provider._issue_ingress is None
    assert provider._session_id == ""
    assert provider._current_user_id() is None


def test_shutdown_propagates_worker_failure_and_still_clears_provider_state(bridge_module) -> None:
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider._provider = object()
    provider._issue_ingress = lambda _request: object()

    def failed_close() -> None:
        raise RuntimeError("semantic worker failed")

    provider._completed_turn_runtime = SimpleNamespace(close=failed_close)

    with pytest.raises(RuntimeError, match="semantic worker failed"):
        provider.shutdown()

    assert provider._provider is None
    assert provider._completed_turn_runtime is None
    assert provider._issue_ingress is None


def test_default_storage_root_is_profile_local_and_invalid_roots_fail(bridge_module, tmp_path: Path) -> None:
    assert bridge_module._resolve_storage_root(hermes_home=tmp_path / "profile") == (tmp_path / "profile" / "memorii")

    file_root = tmp_path / "profile" / "memorii"
    file_root.parent.mkdir()
    file_root.write_text("not a directory")
    with pytest.raises(ValueError, match="not a directory"):
        bridge_module._resolve_storage_root(hermes_home=tmp_path / "profile")
    with pytest.raises(ValueError, match="hermes_home"):
        bridge_module._resolve_storage_root(hermes_home=None)


def test_unconfigured_profile_fails_closed_before_canonical_startup(
    bridge_module, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(bridge_module.importlib.metadata, "entry_points", lambda *, group: ())
    provider = bridge_module.MemoriiHermesMemoryProvider()

    with pytest.raises(RuntimeError, match="no memorii.hermes.provider_service factory is installed"):
        provider.initialize("session:one", hermes_home=tmp_path)

    with pytest.raises(RuntimeError, match="has not been initialized"):
        provider.prefetch("what changed")


def test_first_party_factory_rejects_missing_authority_before_service_construction(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    called = False

    def should_not_build(*args, **kwargs):
        nonlocal called
        del args, kwargs
        called = True
        raise AssertionError("service construction must follow authority validation")

    monkeypatch.setattr("memorii.integrations.hermes_factory.build_provider_memory_service_from_env", should_not_build)
    context = bridge_module.HermesProviderServiceContext(
        storage_root=tmp_path / "memorii",
        hermes_home=tmp_path,
        session_id="session:one",
        user_id="user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )

    with pytest.raises(Exception, match="identity is absent"):
        build_local_level2_runtime_binding(context)
    assert called is False


def test_first_party_factory_initializes_after_authority_validation_without_openai_call(
    bridge_module, tmp_path: Path
) -> None:
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        LocalLevel2AuthorityError,
        authorize_local_level2,
    )

    authorize_local_level2(hermes_home=tmp_path)
    context = bridge_module.HermesProviderServiceContext(
        storage_root=tmp_path / "memorii",
        hermes_home=tmp_path,
        session_id="session:one",
        user_id="user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )

    binding = build_local_level2_runtime_binding(context)

    assert isinstance(binding, bridge_module.HermesProviderRuntimeBinding)
    with pytest.raises(ValueError, match="operator identity is substituted"):
        binding.issue_ingress(
            bridge_module.HermesIngressRequest(
                hook="sync_turn",
                session_id="session:one",
                user_id="user:one",
                agent_identity="profile:primary",
                turn_author=None,
                received_at=datetime.now(UTC),
            )
        )
    ingress = binding.issue_ingress(
        bridge_module.HermesIngressRequest(
            hook="sync_turn",
            session_id="session:one",
            user_id=binding.absent_author_id,
            agent_identity=None,
            turn_author=None,
            received_at=datetime.now(UTC),
        )
    )
    assert ingress.provider_identity == "hermes"
    assert ingress.principal_handle.author_id == binding.absent_author_id
    assert binding.absent_author_id.startswith("memorii:hermes:operator:")
    resolved = binding.service._resolve_ingress(ingress)
    assert resolved is not None
    assert resolved.authenticated_agent_id == binding.completed_turn_runtime._authenticated_agent_id
    with pytest.raises(ValueError, match="agent identity is substituted"):
        binding.issue_ingress(SimpleNamespace(
            session_id="session:one", user_id=binding.absent_author_id,
            agent_identity="profile:other", received_at=datetime.now(UTC),
        ))
    assert len(binding.service._memory_plane.list_records(
        source_kind="semantic_ingestion_catalog_version"
    )) == 2
    assert len(binding.service._memory_plane.list_records(
        source_kind="semantic_ingestion_catalog_selection_pointer"
    )) == 1
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    runtime.close()
    reopened = build_local_level2_runtime_binding(
        bridge_module.HermesProviderServiceContext(
            storage_root=tmp_path / "memorii",
            hermes_home=tmp_path,
            session_id="session:two",
            user_id="user:one",
            agent_identity="profile:primary",
            platform="cli",
            agent_context="primary",
            agent_workspace="hermes",
            parent_session_id=None,
        )
    )
    assert len(reopened.service._memory_plane.list_records(
        source_kind="semantic_ingestion_catalog_selection_pointer"
    )) == 1
    assert reopened.service._resolve_ingress(ingress) is None
    reopened_runtime = reopened.completed_turn_runtime
    assert reopened_runtime is not None
    reopened_runtime.close()
    with pytest.raises(LocalLevel2AuthorityError, match="already bound"):
        build_local_level2_runtime_binding(
            bridge_module.HermesProviderServiceContext(
                storage_root=tmp_path / "memorii",
                hermes_home=tmp_path,
                session_id="session:two",
                user_id="user:two",
                agent_identity="profile:primary",
                platform="cli",
                agent_context="primary",
                agent_workspace="hermes",
                parent_session_id=None,
            )
        )


@pytest.mark.parametrize("consent_change", ["expired", "reissued"])
def test_installed_ingress_requires_current_consent(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, consent_change: str,
) -> None:
    from memorii.integrations import hermes_local_authority
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    issued_at = datetime.now(UTC).replace(microsecond=0) - timedelta(seconds=1)
    consent = hermes_local_authority.authorize_local_level2(hermes_home=tmp_path, now=issued_at)
    binding = build_local_level2_runtime_binding(bridge_module.HermesProviderServiceContext(
        storage_root=tmp_path / "memorii", hermes_home=tmp_path, session_id="session:one",
        user_id="user:one", agent_identity="profile:primary", platform="cli",
        agent_context="primary", agent_workspace="hermes", parent_session_id=None,
    ))
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        request = SimpleNamespace(
            session_id="session:one", user_id=binding.absent_author_id,
            agent_identity="profile:primary", received_at=datetime.now(UTC),
        )
        ingress = binding.issue_ingress(request)
        assert binding.service._resolve_ingress(ingress) is not None
        if consent_change == "expired":
            assert consent.expires_at is not None
            expiry = datetime.fromisoformat(consent.expires_at)
            monkeypatch.setattr(hermes_local_authority, "_utc_now", lambda _now: expiry)
        else:
            with pytest.raises(hermes_local_authority.LocalLevel2AuthorityError, match="fresh authority clock"):
                hermes_local_authority.authorize_local_level2(hermes_home=tmp_path, now=issued_at)
            assert binding.service._resolve_ingress(ingress) is not None
            renewed = hermes_local_authority.authorize_local_level2(
                hermes_home=tmp_path, now=issued_at + timedelta(microseconds=1),
            )
            assert renewed.sidecar_digest != consent.sidecar_digest
            assert binding.service._resolve_ingress(ingress) is None
            with pytest.raises(hermes_local_authority.LocalLevel2AuthorityError, match="fresh authority clock"):
                hermes_local_authority.authorize_local_level2(hermes_home=tmp_path, now=issued_at)
        assert binding.service._resolve_ingress(ingress) is None
        with pytest.raises(hermes_local_authority.LocalLevel2AuthorityError, match="authority is unavailable"):
            binding.issue_ingress(request)
    finally:
        runtime.close()


def test_installed_no_observer_persists_one_pending_coverage_observation_after_reopen(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memorii.core.memory_plane.service import MemoryPlaneService
    from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
    from memorii.core.provider.models import ProviderOperation
    from memorii.core.semantic_ingestion.coverage_observation import (
        CoverageObservationRepository,
        CoverageSemanticOutcome,
        DiscoveryProcessingState,
    )
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import authorize_local_level2

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    authorize_local_level2(hermes_home=tmp_path)
    context = bridge_module.HermesProviderServiceContext(
        storage_root=tmp_path / "memorii",
        hermes_home=tmp_path,
        session_id="session:coverage",
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )
    binding = build_local_level2_runtime_binding(context)
    received_at = datetime(2026, 9, 27, 12, tzinfo=UTC)
    ingress = binding.issue_ingress(
        bridge_module.HermesIngressRequest(
            hook="sync_turn",
            session_id="session:coverage",
            user_id=binding.absent_author_id,
            agent_identity="profile:primary",
            turn_author=None,
            received_at=received_at,
        )
    )
    call = {
        "operation": ProviderOperation.CHAT_USER_TURN,
        "content": "Please remember this source for later ontology coverage.",
        "operation_id": "coverage-observation-one",
        "session_id": "session:coverage",
        "user_id": binding.absent_author_id,
        "authenticated_host_ingress": ingress,
        "timestamp": received_at,
    }
    binding.service.sync_event(**call)
    binding.service.sync_event(**call)
    records = binding.service._memory_plane.list_records(
        source_kind="learned_ontology_coverage_observation_v1"
    )
    assert len(records) == 1
    observation = CoverageObservationRepository(binding.service._memory_plane).load(
        records[0].memory_id
    )
    assert observation is not None
    assert observation.processing_state == DiscoveryProcessingState.PENDING_NO_CAPABILITY
    assert observation.semantic_outcome == CoverageSemanticOutcome.NOT_EVALUATED
    assert observation.observer_binding is None
    binding.completed_turn_runtime.close()

    reopened_plane = MemoryPlaneService(
        record_store=JsonlMemoryPlaneStore(context.storage_root / "memory-plane")
    )
    reopened_records = reopened_plane.list_records(
        source_kind="learned_ontology_coverage_observation_v1"
    )
    assert len(reopened_records) == 1
    assert CoverageObservationRepository(reopened_plane).load(
        reopened_records[0].memory_id
    ) == observation
    assert not [
        record
        for record in reopened_plane.list_records()
        if record.source_kind in {
            "learned_ontology_change_proposal_v1",
            "learned_ontology_gap_fact_v1",
        }
    ]


def test_installed_ingress_coalesces_authenticated_forwarded_origin(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace

    from memorii.core.semantic_ingestion.coverage_observation import (
        CoverageObservationRepository,
    )
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import authorize_local_level2
    from memorii.integrations.hermes_provider import build_started_hermes_memory_provider

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    authorize_local_level2(hermes_home=tmp_path)
    context = bridge_module.HermesProviderServiceContext(
        storage_root=tmp_path / "memorii",
        hermes_home=tmp_path,
        session_id="session:origin-direct",
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )
    binding = build_local_level2_runtime_binding(context)
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider._provider = build_started_hermes_memory_provider(service=binding.service)
    provider._session_id = "session:origin-direct"
    provider._default_user_id = binding.absent_author_id
    provider._turn_user_id.set(binding.absent_author_id)
    provider._agent_identity = "profile:primary"
    provider._issue_ingress = binding.issue_ingress
    provider._completed_turn_runtime = binding.completed_turn_runtime
    provider._absent_author_id = binding.absent_author_id
    provider._issue_origin_receipt = binding.issue_origin_receipt
    provider._issue_forwarding_receipt = binding.issue_forwarding_receipt
    monkeypatch.setattr(binding.service, "reconcile_memory_evolution", lambda: ())

    direct = "Atlas owner is Bob."
    forwarded = "Bob is the owner of Atlas."
    unrelated = "The office closes at six."
    provider.on_turn_start(1, direct, author_id=binding.absent_author_id)
    receipt = provider._origin_receipts[("session:origin-direct", 1)]
    with pytest.raises(ValueError, match="upstream origin receipt is invalid"):
        binding.issue_ingress(
            bridge_module.HermesIngressRequest(
                hook="delegation",
                session_id="session:origin-forwarded",
                user_id=binding.absent_author_id,
                agent_identity="profile:primary",
                turn_author=None,
                received_at=datetime.now(UTC),
                upstream_origin_receipt=replace(
                    receipt, receipt_digest="0" * 64
                ),
            )
        )

    first_messages = [
        {"role": "user", "content": direct, "timestamp": "2026-09-27T13:00:00Z"},
        {
            "role": "assistant",
            "content": "Acknowledged.",
            "timestamp": "2026-09-27T13:00:01Z",
        },
    ]
    provider.sync_turn(direct, "Acknowledged.", messages=first_messages)
    provider.on_delegation(
        "Restate the ownership fact.",
        forwarded,
        child_session_id="session:origin-forwarded",
    )
    provider.on_session_switch("session:origin-forwarded")
    provider.on_turn_start(
        1,
        forwarded,
        author_id=binding.absent_author_id,
        parent_session_id="session:origin-direct",
        parent_turn_number=1,
    )
    second_messages = [
        {
            "role": "user",
            "content": forwarded,
            "timestamp": "2026-09-27T13:01:00Z",
        },
        {
            "role": "assistant",
            "content": "Acknowledged again.",
            "timestamp": "2026-09-27T13:01:01Z",
        },
    ]
    provider.sync_turn(
        forwarded,
        "Acknowledged again.",
        messages=second_messages,
    )
    provider.on_session_switch("session:unrelated")
    provider.on_turn_start(
        1,
        unrelated,
        author_id=binding.absent_author_id,
        parent_session_id="session:origin-direct",
        parent_turn_number=1,
    )
    provider.sync_turn(
        unrelated,
        "Noted.",
        messages=[
            {
                "role": "user",
                "content": unrelated,
                "timestamp": "2026-09-27T13:02:00Z",
            },
            {
                "role": "assistant",
                "content": "Noted.",
                "timestamp": "2026-09-27T13:02:01Z",
            },
        ],
    )
    binding.completed_turn_runtime.wait_for_idle()

    observations = tuple(
        observation
        for record in binding.service._memory_plane.list_records(
            source_kind="learned_ontology_coverage_observation_v1"
        )
        if (
            observation := CoverageObservationRepository(
                binding.service._memory_plane
            ).load(record.memory_id)
        )
        is not None
    )
    assert len(observations) == 3
    by_text = {
        binding.service._memory_plane.get_record(observation.source_id).text: observation
        for observation in observations
    }
    assert by_text[direct].session_id == "session:origin-direct"
    assert by_text[forwarded].session_id == "session:origin-forwarded"
    assert by_text[unrelated].session_id == "session:unrelated"
    assert (
        by_text[direct].origin_lineage_digest
        == by_text[forwarded].origin_lineage_digest
    )
    assert (
        by_text[direct].origin_lineage_digest
        != by_text[unrelated].origin_lineage_digest
    )
    provider.shutdown()


def test_factory_issues_stable_exact_local_structured_grants() -> None:
    from memorii.integrations.hermes_factory import _LocalLevel2StructuredSubmissionResolver

    resolver = _LocalLevel2StructuredSubmissionResolver(
        installation_id="installation:one",
        operator_id="operator:one",
        agent_id="agent:one",
        project_task_id="task:one",
        authority_is_current=lambda: True,
        structured_tool_is_current=lambda: True,
        memory_plane=MemoryPlaneService(),
    )
    authority = resolver.issued_authority()
    assert authority.source_grant.grant_id.startswith("hermes-local-structured-grant:v1:source:")
    assert authority.fact_grant.grant_id.startswith("hermes-local-structured-grant:v1:fact:")
    assert authority.catalog_visibility_grant.grant_id.startswith(
        "hermes-local-structured-grant:v1:catalog_visibility:"
    )
    assert {authority.source_grant.grant_version, authority.fact_grant.grant_version,
            authority.catalog_visibility_grant.grant_version} == {1}

    request = resolver.issued_authority_request()
    ingress = SimpleNamespace(
        delivery_principal_binding=SimpleNamespace(principal_subject_id="operator:one"),
        authenticated_agent_id="agent:one",
    )
    assert resolver.resolve_submission_authority(authenticated_ingress=ingress, request=request) == authority
    assert resolver.resolve_submission_authority(
        authenticated_ingress=ingress,
        request=request.model_copy(update={"fact_grant": request.fact_grant.model_copy(update={"grant_version": 2})}),
    ) is None


def _append_external_control_record(*, storage_root: Path, record: CanonicalMemoryRecord) -> None:
    """Model a persisted control-plane corruption from a second process."""
    from memorii.core.memory_plane import JsonlMemoryPlaneStore
    from memorii.core.memory_plane.store import PersistedBatch

    store = JsonlMemoryPlaneStore(storage_root / "memory-plane")
    with store._locked(exclusive=True):
        batches, _records = store._current_records_unlocked()
        write_revision = batches[-1].revision if batches else 0
        data_revision = batches[-1].data_revision if batches else 0
        store._replace_batches([
            *batches,
            PersistedBatch.create(
                revision=write_revision + 1,
                data_revision=data_revision,
                records=(record,),
            ),
        ])


def test_installed_factory_uses_base_catalog_when_no_agent_local_control_exists(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An untouched owner remains eligible for the persisted base catalog."""
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:base", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        provider.on_turn_start(1, "Atlas owner is Ada.")
        assert [schema["function"]["name"] for schema in provider.get_tool_schemas()][:2] == [
            "memorii_submit_fact", "memorii_read_fact",
        ]
    finally:
        provider.shutdown()


@pytest.mark.parametrize("corruption", ("malformed_pointer", "missing_version", "substituted_scope"))
def test_installed_factory_denies_invalid_agent_local_control_without_base_fallback(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, corruption: str,
) -> None:
    """The production root withholds egress and writes no fact for bad learned control."""
    from memorii.core.semantic_ingestion.learned_relation import (
        AgentLocalCatalogScope,
        CatalogPointer,
        learned_catalog_pointer_memory_id,
    )
    from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:corrupt", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        runtime = provider._completed_turn_runtime
        assert runtime is not None
        scope = AgentLocalCatalogScope(
            principal_id=provider._absent_author_id,
            agent_id=runtime._authenticated_agent_id,
        )
        pointer_scope = (
            AgentLocalCatalogScope(principal_id="substituted:owner", agent_id=scope.agent_id)
            if corruption == "substituted_scope" else scope
        )
        pointer = CatalogPointer.create(
            catalog_scope=pointer_scope,
            selected_version_digest="a" * 64,
            selected_attempt_id="oca_" + "b" * 64,
            activation_sequence=1,
        )
        content = {"pointer": {}} if corruption == "malformed_pointer" else {
            "pointer": pointer.model_dump(mode="json"),
        }
        _append_external_control_record(
            storage_root=tmp_path / "memorii",
            record=CanonicalMemoryRecord(
                memory_id=learned_catalog_pointer_memory_id(scope),
                domain=MemoryDomain.EXECUTION,
                text="",
                content=content,
                status=CommitStatus.COMMITTED,
                source_kind="learned_ontology_catalog_pointer_v1",
                visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
                timestamp=datetime.now(UTC),
            ),
        )
        provider.on_turn_start(1, "Atlas owner is Ada.")
        assert provider.get_tool_schemas() == []
        assert provider.handle_tool_call("memorii_submit_fact", {"schema_version": 1}) == {
            "status": "unavailable",
        }
        records = tuple(provider._provider._service._memory_plane.list_records())
        assert not any(
            record.content.get("runtime_context_projection_kind")
            == "bootstrap_v3_claim_assertion"
            for record in records
        )
    finally:
        provider.shutdown()


def test_installed_factory_provisions_the_tool_grant_trio_only_with_tool_artifact(
    bridge_module, tmp_path: Path,
) -> None:
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    binding = build_local_level2_runtime_binding(
        bridge_module.HermesProviderServiceContext(
            storage_root=tmp_path / "memorii", hermes_home=tmp_path,
            session_id="session:one", user_id=None, agent_identity="profile:primary",
            platform="cli", agent_context="primary", agent_workspace="hermes",
            parent_session_id=None,
        )
    )
    states = binding.service._memory_plane.list_records(
        source_kind="semantic_ingestion_structured_grant_state"
    )
    assert len(states) == 3
    assert {record.content["state"]["grant_kind"] for record in states} == {
        "source", "fact", "catalog_visibility",
    }
    assert all(record.content["state"]["active"] for record in states)
    binding.completed_turn_runtime.close()


def test_bridge_rejects_changed_raw_author_before_turn_admission(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import authorize_local_level2

    authorize_local_level2(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:one",
        hermes_home=tmp_path,
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
    )

    with pytest.raises(ValueError, match="author identity changed"):
        provider.on_turn_start(1, "hello", author_id="raw:user:two")
    with pytest.raises(ValueError, match="author identity changed"):
        provider.sync_turn(
            "hello",
            "acknowledged",
            session_id="session:one",
            messages=[
                {"role": "user", "content": "hello"},
                {"role": "assistant", "content": "acknowledged"},
            ],
            turn_author={"id": "raw:user:two"},
        )


def test_installed_bridge_turn_start_reaches_source_only_capture_owner_without_openai(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesApiClient
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import authorize_local_level2

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        OpenAIResponsesApiClient,
        "complete",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("model transport must not run")),
    )
    authorize_local_level2(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:one", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )

    provider.on_turn_start(1, "Atlas owner is Ada.")

    records = provider._provider._service._memory_plane.list_records()
    assert any(record.source_kind == "semantic_ingestion_hermes_captured_turn" for record in records)
    assert any(record.source_kind == "semantic_ingestion_prepared_source" for record in records)
    assert not any(record.source_kind == "semantic_ingestion_preplanning_control" for record in records)
    provider.shutdown()


def test_installed_no_key_bridge_advertises_only_closed_local_tools_after_capture(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:one", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )

    assert provider.get_tool_schemas() == []
    provider.on_turn_start(1, "Atlas owner is Ada.")
    schemas = provider.get_tool_schemas()

    assert [schema["function"]["name"] for schema in schemas] == [
        "memorii_submit_fact",
        "memorii_read_fact",
        "memorii_create_preference_candidate",
        "memorii_confirm_preference",
        "memorii_close_preference",
        "memorii_set_preference_delegation",
        "memorii_read_preference",
    ]
    parameters = schemas[0]["function"]["parameters"]
    assert parameters["additionalProperties"] is False
    assert provider.handle_tool_call("memorii_submit_fact", {"schema_version": 2}) == {
        "status": "rejected"
    }
    provider.shutdown()


def test_installed_no_key_bridge_reaches_learned_mentors_submission_without_model_transport(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesApiClient
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    def network_forbidden(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise AssertionError("installed structured fact attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", network_forbidden)
    monkeypatch.setattr(socket, "create_connection", network_forbidden)
    monkeypatch.setattr(socket.socket, "connect", network_forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", network_forbidden)
    monkeypatch.setattr(
        OpenAIResponsesApiClient,
        "complete",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("model transport must not run")),
    )
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:one", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    from memorii.core.semantic_ingestion.learned_relation import (
        AgentLocalCatalogScope,
        CatalogManagementUnavailable,
        OntologyChangeProposal,
        OntologyEvidenceReference,
        PairedEvaluation,
        RelationDeclaration,
    )

    learned = provider._learned_ontology_runtime
    assert learned is not None
    active_runtime = provider._completed_turn_runtime
    assert active_runtime is not None
    scope = AgentLocalCatalogScope(
        principal_id=provider._absent_author_id,
        agent_id=active_runtime._authenticated_agent_id,
    )
    draft = OntologyChangeProposal.create(
        catalog_scope=scope,
        parent_catalog_digest=load_packaged_default_catalog_release().child_version.version_digest,
        relation=RelationDeclaration(description="A person mentors another person."),
        evidence=(OntologyEvidenceReference(
            source_id="activation:evidence", source_digest="1" * 64,
            origin_lineage_digest="2" * 64, source_scope_digest="3" * 64,
        ),),
    )
    with pytest.raises(CatalogManagementUnavailable):
        learned.prepare_candidate(draft)
    local_catalog_management(hermes_home=tmp_path, state="enabled")
    candidate = learned.prepare_candidate(draft)
    candidate = learned.record_evaluation(
        proposal_id=candidate.proposal_id,
        evaluation=PairedEvaluation.create(
            binding_digest="4" * 64, targeted_positive_count=2,
            targeted_positive_committed_and_read=2, parent_regressions=0,
            unsupported_or_misleading_failures=0, scope_or_provenance_failures=0,
            available=True,
        ),
    )
    learned.approve_candidate(
        proposal_id=candidate.proposal_id,
        principal_id=scope.principal_id, agent_id=scope.agent_id,
    )
    provider.activate_learned_candidate(candidate.proposal_id)
    sentence = "Atlas mentors Ada."
    provider.on_turn_start(1, sentence)
    arguments = {
        "schema_version": 1,
        "source_quote": sentence,
        "source_quote_start": 0,
        "subject_quote": "Atlas",
        "predicate_anchor_quote": "mentors",
        "object_quote": "Ada",
        "proposal": {
            "abstained": False,
                "mentions": [
                    {"local_id": "atlas", "mention_quote": "Atlas", "mention_context_quote": sentence, "proposed_type": "Person"},
                    {"local_id": "ada", "mention_quote": "Ada", "mention_context_quote": sentence, "proposed_type": "Person"},
            ],
                "facts": [{
                    "kind": "fact", "local_id": "mentors", "predicate_id": "mentors",
                "subject_entity_ref": "atlas", "object": {"kind": "entity", "entity_ref": "ada"},
                "assertion_quote": sentence, "predicate_anchor_quote": "mentors",
                "polarity": "positive", "commitment": "asserted", "attributed_to_entity_ref": None,
                "temporal_qualifier_quotes": [],
            }],
            "corrections": [], "retractions": [], "action_states": [], "identity_operations": [],
        },
    }
    service = provider._provider._service
    runtime = provider._completed_turn_runtime
    active = runtime._active_turn
    assert active is not None
    # Exercise the generic public root directly with a real captured source,
    # valid factory authority and no pin reference.  Submission must deny
    # before retained-operation allocation; only schema egress may create a pin.
    missing_pin = service.submit_structured_fact(
        runtime._structured_tool_request(active=active, arguments=arguments, mentors=True),
        authenticated_host_ingress=runtime._issue_host_ingress(
            active.session_id, runtime._authenticated_author_id, datetime.now(UTC),
        ),
    )
    assert missing_pin.status == "denied"
    assert missing_pin.denial_reason == "retained_source_denied"
    # A captured callback cannot use submission to create its own pre-egress
    # pin.  It leaves no retained structured operation or semantic effect.
    assert provider.handle_tool_call("memorii_submit_fact", arguments) == {
        "status": "unavailable"
    }
    records_before_schema = tuple(service._memory_plane.list_records())
    assert not any(
        record.source_kind == "semantic_ingestion_catalog_capture_pin"
        for record in records_before_schema
    )
    assert not any(
        record.source_kind == "semantic_ingestion_retained_source_operation"
        for record in records_before_schema
    )
    assert not any(
        record.source_kind == "semantic_ingestion_retained_structured_submission"
        for record in records_before_schema
    )
    assert not any(
        record.source_kind == "semantic_ingestion_preplanning_control"
        for record in records_before_schema
    )
    assert not any(
        record.content.get("runtime_context_projection_kind")
        == "bootstrap_v3_claim_assertion"
        for record in records_before_schema
    )
    # The schema call is the pre-tool egress boundary: it persists and
    # verifies the captured-turn catalog witness consumed below.
    schemas = provider.get_tool_schemas()
    schema_names = [item["function"]["name"] for item in schemas]
    assert schema_names[:2] == ["memorii_submit_fact", "memorii_read_fact"]
    learned_parameters = schemas[0]["function"]["parameters"]
    assert "correction" in learned_parameters["properties"]
    assert {tuple(item["required"]) for item in learned_parameters["oneOf"]} == {
        ("source_quote", "subject_quote", "predicate_anchor_quote", "object_quote"),
        ("correction",),
    }
    assert set(schema_names[2:]) == {
        "memorii_create_preference_candidate", "memorii_confirm_preference",
        "memorii_close_preference", "memorii_read_preference",
        "memorii_set_preference_delegation",
    }
    assert service.load_captured_turn_catalog_pin(
        ledger=active.ledger,
        authority_request=runtime._structured_authority_request,
        authenticated_host_ingress=runtime._issue_host_ingress(
            active.session_id, runtime._authenticated_author_id, datetime.now(UTC),
        ),
    ) is not None
    def stage(note: str) -> None:
        print(f"installed-bridge stage={note} at={datetime.now(UTC).isoformat()}", flush=True)

    stage("captured")
    result = provider.handle_tool_call("memorii_submit_fact", arguments)
    stage("native-commit-returned")

    # The installed bridge reaches a committed native fact without model
    # transport through the captured retained-source path.
    assert result["status"] == "committed"
    assert isinstance(result.get("operation_id"), str)
    assert result["operation_id"].startswith("retained-source:v1:")
    records = tuple(service._memory_plane.list_records())
    assert sum(
        record.content.get("runtime_context_projection_kind")
        == "bootstrap_v3_claim_assertion"
        for record in records
    ) == 1
    assert sum(
        record.source_kind == "semantic_ingestion_structured_claim_catalog_binding"
        for record in records
    ) == 1
    pin_record = next(
        record for record in records
        if record.source_kind == "semantic_ingestion_catalog_capture_pin"
    )
    binding_record = next(
        record for record in records
        if record.source_kind == "semantic_ingestion_structured_claim_catalog_binding"
    )
    pin = pin_record.content["catalog_capture_pin"]
    binding = binding_record.content["binding"]
    assert binding["schema_version"] == 2
    assert {
        key: binding[key]
        for key in (
            "capture_id", "pin_memory_id", "pin_digest", "catalog_scope",
            "catalog_digest", "selected_version_id", "selected_version_digest",
            "runtime_bundle_digest",
        )
    } == {
        "capture_id": pin["capture_id"],
        "pin_memory_id": pin_record.memory_id,
        "pin_digest": pin["pin_digest"],
        "catalog_scope": pin["catalog_scope"],
        "catalog_digest": pin["catalog_digest"],
        "selected_version_id": pin["selected_version_id"],
        "selected_version_digest": pin["selected_version_digest"],
        "runtime_bundle_digest": pin["runtime_bundle_digest"],
    }
    projection = next(
        record for record in records
        if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
    )
    subject_entity_id = projection.content["claim_identity"]["subject_assertion_ref"][
        "logical_entity_id_at_assertion"
    ]
    protected_read = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "mentors", "subject_entity_id": subject_entity_id, "view": "current"},
    )
    assert protected_read["status"] == "ok"
    assert len(protected_read["items"]) == 1
    from memorii.core.semantic_ingestion.catalog_authority import (
        AuthenticatedPrincipalAgent,
        CatalogAuthorityError,
    )
    from memorii.core.semantic_ingestion.catalog_capture_pin import PackageIndexedCatalogBundleLocator
    from memorii.core.semantic_ingestion.structured_fact_read import StructuredFactReadRequest

    with pytest.raises(CatalogAuthorityError):
        PackageIndexedCatalogBundleLocator().locate_selected(
            records,
            scope=scope,
            authenticated=AuthenticatedPrincipalAgent(
                principal_id=scope.principal_id, agent_id="memorii:other-agent",
            ),
        )
    assert runtime.read_structured_facts(
        request=StructuredFactReadRequest(
            predicate_id="mentors", subject_entity_id=subject_entity_id,
        ),
        session_id=active.session_id,
        authenticated_author_id="memorii:other-principal",
        now=datetime.now(UTC),
    ).status == "denied"
    stage("durable-record-counts-verified")
    first_prefetch = provider.prefetch("Atlas")
    assert "Atlas" in first_prefetch and "Ada" in first_prefetch
    stage("first-protected-prefetch-verified")
    first_status = provider.lookup_structured_fact_status(result["operation_id"])
    assert first_status == result
    stage("first-status-verified")
    provider.shutdown()
    stage("first-runtime-shutdown")

    reopened = bridge_module.MemoriiHermesMemoryProvider()
    reopened.initialize(
        "session:one", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    stage("jsonl-runtime-reopened")
    retry = reopened.lookup_structured_fact_status(result["operation_id"])
    assert retry == result
    assert reopened.lookup_structured_fact_status(result["operation_id"]) == retry
    stage("reopened-status-retry-verified")
    reopened_prefetch = reopened.prefetch("Atlas")
    assert reopened_prefetch == first_prefetch
    stage("reopened-protected-prefetch-verified")
    reopened.shutdown()


def test_installed_no_key_paired_evaluator_executes_all_cases_without_control_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The installed isolated evaluator reaches writer and protected-reader roots."""
    from memorii.core.semantic_ingestion.learned_relation import (
        AgentLocalCatalogScope,
        FrozenMentorsPairedEvaluator,
        IsolatedMentorsEvaluationExecutor,
        OntologyChangeProposal,
        OntologyEvidenceReference,
        RelationDeclaration,
    )
    from memorii.integrations.hermes_factory import (
        _isolated_mentors_evaluation_cases,
        build_local_level2_runtime_binding,
    )
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    def network_forbidden(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise AssertionError("paired evaluator attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", network_forbidden)
    monkeypatch.setattr(socket, "create_connection", network_forbidden)
    monkeypatch.setattr(socket.socket, "connect", network_forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", network_forbidden)
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    context = SimpleNamespace(
        storage_root=tmp_path / "production", hermes_home=tmp_path,
        session_id="session:evaluator", user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None,
    )
    binding = build_local_level2_runtime_binding(context)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    proposal = OntologyChangeProposal.create(
        catalog_scope=AgentLocalCatalogScope(
            principal_id=binding.absent_author_id,
            agent_id=runtime._authenticated_agent_id,
        ),
        parent_catalog_digest=load_packaged_default_catalog_release().child_version.version_digest,
        relation=RelationDeclaration(description="A person mentors another person."),
        evidence=(OntologyEvidenceReference(
            source_id="evaluator:evidence", source_digest="1" * 64,
            origin_lineage_digest="2" * 64, source_scope_digest="3" * 64,
        ),),
    )
    executor = IsolatedMentorsEvaluationExecutor(
        run_isolated_cases=lambda proposal, cases, binding_digest, corpus_digest, budget_digest: (
            _isolated_mentors_evaluation_cases(
                proposal, cases, binding_digest, corpus_digest, budget_digest, context,
            )
        ),
    )
    evaluator = FrozenMentorsPairedEvaluator(executor)
    try:
        evaluation = evaluator.evaluate(proposal)
        assert evaluation.available and evaluation.passes, [
            (item.case_id, item.parent_status, item.candidate_status, item.candidate_read_status)
            for item in evaluation.case_outcomes
        ]
        assert [item.case_id for item in evaluation.case_outcomes] == [
            "direct-positive-ada", "direct-positive-cora", "quoted-claim",
            "hypothetical", "ambiguous-role", "correction", "scope-provenance-veto",
            "parent-regression",
        ]
        assert all(
            item.candidate_status == "committed" and item.candidate_read_status == "read"
            for item in evaluation.case_outcomes[:2]
        )
        assert all(
            item.candidate_status in {"abstained", "denied"}
            for item in evaluation.case_outcomes[2:7]
        )
        parent_control = evaluation.case_outcomes[7]
        assert parent_control.parent_status == "read"
        assert parent_control.candidate_status == "committed"
        assert parent_control.candidate_read_status == "read"
        assert all(
            item.parent_status in {"abstained", "denied", "unavailable"}
            for item in evaluation.case_outcomes[:7]
        )
        assert binding.learned_ontology_status() == {
            "active_catalog_digest": None, "active_version_digest": None,
            "activation_sequence": None, "candidate_count": 0,
            "candidate_ids": (),
            "replay_outcomes": {}, "last_error": None,
            "catalog_management": {"state": "disabled", "generation": 0, "origin": None},
            "discovery": {"status": "ok", "observations": [], "groups": []},
        }
    finally:
        runtime.close()


def test_learned_replay_of_a_preselection_capture_reopens_jsonl(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The replay control must retain the binding selected for the replay."""
    from memorii.core.semantic_ingestion.coverage_observation import CoverageObservationRepository
    from memorii.core.semantic_ingestion.learned_relation import (
        AgentLocalCatalogScope,
        LearnedRelationError,
        OntologyChangeProposal,
        OntologyEvidenceReference,
        PairedEvaluation,
        RelationDeclaration,
        learned_catalog_version_memory_id,
    )
    from memorii.core.semantic_ingestion.structured_fact_read import StructuredFactReadRequest
    from memorii.integrations.hermes_factory import (
        build_local_level2_authenticated_source_runtime,
        build_local_level2_runtime_binding,
    )
    from memorii.integrations.hermes_local_authority import (
        LocalLevel2AuthorityError,
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def forbid_network(*_args: object, **_kwargs: object) -> None:
        pytest.fail("learned catalog replay and recall must not use the network")

    monkeypatch.setattr(socket, "getaddrinfo", forbid_network)
    monkeypatch.setattr(socket, "create_connection", forbid_network)
    monkeypatch.setattr(socket.socket, "connect", forbid_network)
    monkeypatch.setattr(socket.socket, "connect_ex", forbid_network)
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:replay", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    local_catalog_management(hermes_home=tmp_path, state="enabled")
    provider.on_turn_start(1, "Atlas mentors Ada.")
    runtime = provider._completed_turn_runtime
    learned = provider._learned_ontology_runtime
    assert runtime is not None and learned is not None
    active = runtime._active_turn
    assert active is not None
    observation = next(
        item for item in CoverageObservationRepository(provider._provider._service._memory_plane).all()
        if item.source_id == active.ledger.source_id
    )
    scope = AgentLocalCatalogScope(
        principal_id=provider._absent_author_id,
        agent_id=runtime._authenticated_agent_id,
    )
    candidate = learned.prepare_candidate(OntologyChangeProposal.create(
        catalog_scope=scope,
        parent_catalog_digest=load_packaged_default_catalog_release().child_version.version_digest,
        relation=RelationDeclaration(description="Private evidence prose must stay out of inspection."),
        evidence=(OntologyEvidenceReference(
            source_id=active.ledger.source_id, source_digest=active.ledger.source_digest,
            origin_lineage_digest=observation.origin_lineage_digest,
            source_scope_digest=observation.source_scope_digest,
        ),),
    ))
    candidate = learned.record_evaluation(
        proposal_id=candidate.proposal_id,
        evaluation=PairedEvaluation.create(
            binding_digest="4" * 64, targeted_positive_count=2,
            targeted_positive_committed_and_read=2, parent_regressions=0,
            unsupported_or_misleading_failures=0, scope_or_provenance_failures=0,
            available=True,
        ),
    )
    learned.approve_candidate(
        proposal_id=candidate.proposal_id,
        principal_id=scope.principal_id, agent_id=scope.agent_id,
    )
    # Recreate a prior writer that recorded an exact parent on the
    # proposal but left the immutable selected version parentless.
    with monkeypatch.context() as earlier_release:
        earlier_release.setattr(learned, "_base_parent_locator", None)
        legacy_activation = provider.activate_learned_candidate(candidate.proposal_id)
    status = provider.lookup_learned_ontology_status()
    assert status["replay_outcomes"] == {"committed": 1}
    records = tuple(provider._provider._service._memory_plane.list_records())
    claims = tuple(
        record for record in records
        if record.content.get("runtime_context_projection_kind")
        == "bootstrap_v3_claim_assertion"
    )
    receipts = tuple(
        record for record in records
        if record.source_kind == "learned_ontology_replay_operation_v1"
    )
    assert len(claims) == 1
    assert len(receipts) == 1
    subject_entity_id = claims[0].content["claim_identity"]["subject_assertion_ref"][
        "logical_entity_id_at_assertion"
    ]
    first_read = runtime.read_structured_facts(
        request=StructuredFactReadRequest(
            predicate_id="mentors", subject_entity_id=subject_entity_id,
        ),
        session_id="session:replay",
        authenticated_author_id=scope.principal_id,
        now=datetime.now(UTC),
    )
    assert first_read.status == "ok"
    assert len(first_read.items) == 1
    legacy_version_id = learned_catalog_version_memory_id(legacy_activation.target_version_digest)
    legacy_record = next(record for record in records if record.memory_id == legacy_version_id)
    assert legacy_record.content["version"]["parent_version_digest"] is None
    rebased = provider.prepare_learned_rebase()
    assert rebased.proposal_id != candidate.proposal_id
    assert rebased.lifecycle == "awaiting_decision"
    assert set(rebased.model_dump()) == {"proposal_id", "lifecycle"}
    rebase_review = provider.review_learned_candidate(rebased.proposal_id)
    assert rebase_review.evaluation is not None and rebase_review.evaluation.passes
    assert len(rebase_review.evaluation.case_outcomes) == 8
    assert provider.prepare_learned_rebase() == rebased
    assert provider.lookup_learned_ontology_status()["active_version_digest"] == legacy_activation.target_version_digest
    provider.approve_learned_candidate(rebased.proposal_id)
    first_activation = provider.activate_learned_candidate(rebased.proposal_id)
    assert first_activation.target_version_digest != legacy_activation.target_version_digest
    assert provider.lookup_learned_ontology_status()["replay_outcomes"] == {"committed": 1}
    assert provider._provider._service._memory_plane.get_record(legacy_version_id) == legacy_record
    plane = provider._provider._service._memory_plane
    assert tuple(plane.get_record(claim.memory_id) for claim in claims) == claims
    # Select a later generation through the same public candidate lifecycle,
    # then roll back through the installed owner root. Rollback moves only the
    # pointer; the first fact keeps its original pinned catalog authority.
    successor = learned.prepare_candidate(OntologyChangeProposal.create(
        catalog_scope=scope,
        parent_catalog_digest=first_activation.target_version_digest,
        relation=RelationDeclaration(description="A person mentors another person."),
        evidence=(OntologyEvidenceReference(
            source_id=active.ledger.source_id,
            source_digest=active.ledger.source_digest,
            origin_lineage_digest="5" * 64,
            source_scope_digest="6" * 64,
        ),),
    ))
    successor = learned.record_evaluation(
        proposal_id=successor.proposal_id,
        evaluation=PairedEvaluation.create(
            binding_digest="4" * 64,
            targeted_positive_count=2,
            targeted_positive_committed_and_read=2,
            parent_regressions=0,
            unsupported_or_misleading_failures=0,
            scope_or_provenance_failures=0,
            available=True,
        ),
    )
    provider.approve_learned_candidate(successor.proposal_id)
    successor_activation = provider.activate_learned_candidate(successor.proposal_id)
    assert successor_activation.status == "selected"
    before_rollback = provider.lookup_learned_ontology_status()
    assert before_rollback["active_version_digest"] == successor_activation.target_version_digest
    assert before_rollback["candidate_count"] == 3
    rollback = provider.select_prior_learned_version(first_activation.target_version_digest)
    assert rollback.status == "selected"
    after_rollback = provider.lookup_learned_ontology_status()
    assert after_rollback["active_version_digest"] == first_activation.target_version_digest
    assert after_rollback["candidate_count"] == before_rollback["candidate_count"]
    assert runtime.read_structured_facts(
        request=StructuredFactReadRequest(
            predicate_id="mentors", subject_entity_id=subject_entity_id,
        ),
        session_id="session:replay",
        authenticated_author_id=scope.principal_id,
        now=datetime.now(UTC),
    ) == first_read
    provider.shutdown()

    read_opt_in = _catalog_read_opt_in(
        tmp_path, user_id="raw:user:one", projection=claims[0], records=records,
    )
    selected_grants = read_opt_in.grant_references
    assert any(ref.catalog_scope == scope for ref in selected_grants)
    active_opt_in = read_opt_in

    def current_opt_in() -> CatalogReadOptIn:
        return active_opt_in

    def verify_scope_denials(host) -> None:
        nonlocal active_opt_in
        for invalid_opt_in in (
            replace(read_opt_in, grant_references=tuple(ref for ref in selected_grants if ref.catalog_scope != scope)),
            replace(read_opt_in, user_id="raw:user:another-account"),
            replace(read_opt_in, agent_id="profile:peer"),
        ):
            active_opt_in = invalid_opt_in
            assert host.handle_read_tool_call(
                "memorii_inspect_catalog_relation", {"kind": "name", "name": "mentors"},
            ) == {"status": "denied"}
            assert host.handle_read_tool_call("memorii_diagnose_structured_recall", {
                "kind": "exact", "predicate_id": "mentors", "subject_entity_id": subject_entity_id,
            }) == {"status": "denied"}
        active_opt_in = read_opt_in

    def verify_catalog_and_recall(host) -> None:
        assert host.handle_read_tool_call("memorii_browse_catalog", {})["status"] == "listed"
        relations = []
        browse = host.browse_catalog({})
        while browse.status == "listed":
            page = browse.root
            assert page.catalog_version_digest == first_activation.target_version_digest
            relations.extend(item.predicate_id for item in page.relations)
            if page.next_after_predicate_id is None:
                break
            browse = host.browse_catalog({
                "after_predicate_id": page.next_after_predicate_id,
                "expected_catalog_version_digest": first_activation.target_version_digest,
            })
        assert browse.status == "listed"
        assert tuple(relations) == tuple(sorted({
            "project_deadline", "project_owner", "project_status", "mentors", *EXPECTED_DEFAULT_RELATION_IDS,
        }))
        inspection = host.inspect_catalog_relation({"kind": "predicate_id", "predicate_id": "mentors"})
        assert inspection.status == "matched"
        assert inspection.catalog_version_digest == first_activation.target_version_digest
        relation, = inspection.relations
        assert (relation.predicate_id, relation.read_direction, relation.read_form) == ("mentors", "forward_only", "set")
        assert relation.definition == "A person mentors another person."
        assert host.handle_read_tool_call(
            "memorii_inspect_catalog_relation", {"kind": "predicate_id", "predicate_id": "mentors"},
        ) == inspection.model_dump(mode="json")
        inherited = host.inspect_catalog_relation({"kind": "name", "name": "bill due date"})
        assert inherited.status == "matched" and inherited.relations[0].predicate_id == "obligation_due_on"
        assert host.inspect_catalog_relation({"kind": "name", "name": "project owner"}).status == "ambiguous"
        exact = {
            "kind": "exact", "predicate_id": "mentors", "subject_entity_id": subject_entity_id,
            "expected_catalog_version_digest": first_activation.target_version_digest,
        }
        diagnosis = host.diagnose_structured_recall(exact)
        assert diagnosis.status == "found"
        assert diagnosis.items == first_read.items
        assert host.handle_read_tool_call(
            "memorii_diagnose_structured_recall", exact,
        ) == diagnosis.model_dump(mode="json")
        assert host.diagnose_structured_recall(
            exact | {"expected_catalog_version_digest": successor_activation.target_version_digest},
        ).status == "catalog_changed"
        assert host.read_structured_facts(StructuredFactReadRequest(
            predicate_id="mentors", subject_entity_id=subject_entity_id,
        )).items == first_read.items

    reopened = bridge_module.MemoriiHermesMemoryProvider()
    reopened.initialize(
        "session:replay", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", catalog_read_opt_in=current_opt_in,
    )
    assert (
        reopened.lookup_learned_ontology_status()["replay_outcomes"]
        == after_rollback["replay_outcomes"]
        == {"committed": 1, "revoked": 1}
    )
    reopened_records = tuple(reopened._provider._service._memory_plane.list_records())
    reopened_claims = tuple(
        record for record in reopened_records
        if record.content.get("runtime_context_projection_kind")
        == "bootstrap_v3_claim_assertion"
    )
    reopened_receipts = tuple(
        record for record in reopened_records
        if record.source_kind == "learned_ontology_replay_operation_v1"
    )
    assert len(reopened_claims) == 1
    assert len(reopened_receipts) == 2
    reopened_subject_entity_id = reopened_claims[0].content["claim_identity"]["subject_assertion_ref"][
        "logical_entity_id_at_assertion"
    ]
    reopened_runtime = reopened._completed_turn_runtime
    assert reopened_runtime is not None
    reopened_read = reopened_runtime.read_structured_facts(
        request=StructuredFactReadRequest(
            predicate_id="mentors", subject_entity_id=reopened_subject_entity_id,
        ),
        session_id="session:replay",
        authenticated_author_id=scope.principal_id,
        now=datetime.now(UTC),
    )
    assert reopened_read == first_read
    verify_catalog_and_recall(reopened)
    verify_scope_denials(reopened)
    reopened.shutdown()

    active_opt_in = read_opt_in
    generic = build_local_level2_authenticated_source_runtime(SimpleNamespace(
        hermes_home=tmp_path, storage_root=tmp_path / "memorii",
        session_id="session:replay", user_id="raw:user:one", agent_identity="profile:primary",
        platform="cli", agent_context="primary", agent_workspace="hermes", parent_session_id=None,
        catalog_read_opt_in=current_opt_in,
    ))
    try:
        verify_catalog_and_recall(generic)
        verify_scope_denials(generic)
    finally:
        generic.close()

    # Scope isolation uses the independent catalog read binding. The peer
    # opens without the installation's optional structured writer sidecar.
    (tmp_path / "memorii" / "local-structured-tool.json").unlink()
    peer_context = {
        "hermes_home": tmp_path, "user_id": "raw:user:one",
        "agent_identity": "profile:peer", "platform": "cli", "agent_context": "primary",
        "agent_workspace": "hermes", "catalog_read_opt_in": current_opt_in,
    }
    peer_hermes = bridge_module.MemoriiHermesMemoryProvider()
    peer_hermes.initialize("session:replay", **peer_context)
    try:
        verify_scope_denials(peer_hermes)
        assert peer_hermes.inspect_catalog_relation({"kind": "name", "name": "mentors"}).status == "denied"
        with pytest.raises(LearnedRelationError, match="outside the installed binding"):
            peer_hermes.review_learned_candidate(rebased.proposal_id)
    finally:
        peer_hermes.shutdown()
    peer_generic = build_local_level2_authenticated_source_runtime(SimpleNamespace(
        storage_root=tmp_path / "memorii", session_id="session:replay", parent_session_id=None,
        **peer_context,
    ))
    try:
        verify_scope_denials(peer_generic)
        assert peer_generic.inspect_catalog_relation({"kind": "name", "name": "mentors"}).status == "denied"
        with pytest.raises(LearnedRelationError, match="outside the installed binding"):
            peer_generic.approve_learned_candidate(rebased.proposal_id)
    finally:
        peer_generic.close()
    foreign = peer_context | {"user_id": "raw:user:another-account", "agent_identity": "profile:primary"}
    with pytest.raises(LocalLevel2AuthorityError, match="already bound"):
        bridge_module.MemoriiHermesMemoryProvider().initialize("session:replay", **foreign)
    with pytest.raises(LocalLevel2AuthorityError, match="already bound"):
        build_local_level2_authenticated_source_runtime(SimpleNamespace(
            storage_root=tmp_path / "memorii", session_id="session:replay", parent_session_id=None,
            **foreign,
        ))


@pytest.mark.parametrize("outcome", ["deleted", "revoked", "suppressed"])
def test_installed_learned_replay_skip_receipt_is_durable_and_idempotent(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: str,
) -> None:
    """The factory root records unavailable retained replay without a fact."""
    from memorii.core.semantic_ingestion.learned_relation import (
        AgentLocalCatalogScope,
        OntologyChangeProposal,
        OntologyEvidenceReference,
        PairedEvaluation,
        RelationDeclaration,
    )
    from memorii.core.storage_administration.suppression_journal import (
        SuppressionCoordinate,
        SuppressionRecord,
        write_suppression_record,
    )
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:skipped", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        runtime = provider._completed_turn_runtime
        learned = provider._learned_ontology_runtime
        assert runtime is not None and learned is not None
        local_catalog_management(hermes_home=tmp_path, state="enabled")
        scope = AgentLocalCatalogScope(
            principal_id=provider._absent_author_id,
            agent_id=runtime._authenticated_agent_id,
        )
        if outcome == "deleted":
            source_id, source_digest = "retained:missing", "1" * 64
        else:
            provider.on_turn_start(1, "Atlas mentors Ada.")
            active = runtime._active_turn
            assert active is not None
            source_id, source_digest = active.ledger.source_id, active.ledger.source_digest
            # This is the installed runtime's current-authority revocation
            # boundary.  The ordinary replay root sees it before source/pin
            # or semantic submission and must leave no fact behind.
            if outcome == "revoked":
                runtime._structured_tool_is_current = lambda: False
        candidate = learned.prepare_candidate(OntologyChangeProposal.create(
            catalog_scope=scope,
            parent_catalog_digest=load_packaged_default_catalog_release().child_version.version_digest,
            relation=RelationDeclaration(description="A person mentors another person."),
            evidence=(OntologyEvidenceReference(
                source_id=source_id, source_digest=source_digest,
                origin_lineage_digest="2" * 64, source_scope_digest="3" * 64,
            ),),
        ))
        candidate = learned.record_evaluation(
            proposal_id=candidate.proposal_id,
            evaluation=PairedEvaluation.create(
                binding_digest="4" * 64, targeted_positive_count=2,
                targeted_positive_committed_and_read=2, parent_regressions=0,
                unsupported_or_misleading_failures=0, scope_or_provenance_failures=0,
                available=True,
            ),
        )
        learned.approve_candidate(
            proposal_id=candidate.proposal_id,
            principal_id=scope.principal_id, agent_id=scope.agent_id,
        )
        if outcome == "suppressed":
            write_suppression_record(tmp_path / "memorii" / "control", SuppressionRecord(
                suppression_id="1" * 64, plan_digest="2" * 64, closure_digest="3" * 64,
                scope_note="revoked replay source", applied_at_unix=1,
                suppressed=(SuppressionCoordinate(coordinate_kind="source", coordinate_id=source_id),),
            ))
        expected_outcome = "revoked" if outcome == "suppressed" else outcome
        provider.activate_learned_candidate(candidate.proposal_id)

        status = provider.lookup_learned_ontology_status()
        assert status["active_version_digest"] is not None
        assert status["activation_sequence"] == 1
        assert status["candidate_count"] == 1
        assert status["replay_outcomes"] == {expected_outcome: 1}
        assert status["last_error"] == f"replay_{expected_outcome}"
        assert source_id not in repr(status)
        assert source_digest not in repr(status)
        records = tuple(provider._provider._service._memory_plane.list_records())
        assert sum(record.source_kind == "learned_ontology_replay_operation_v1" for record in records) == 1
        assert not any(
            record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
            for record in records
        )
        learned.recover(scope)
        assert len(learned._plane.list_records(source_kind="learned_ontology_replay_operation_v1")) == 1
    finally:
        provider.shutdown()

    reopened = bridge_module.MemoriiHermesMemoryProvider()
    reopened.initialize(
        "session:skipped", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        assert reopened.lookup_learned_ontology_status()["replay_outcomes"] == {expected_outcome: 1}
        reopened_records = tuple(reopened._provider._service._memory_plane.list_records())
        assert sum(record.source_kind == "learned_ontology_replay_operation_v1" for record in reopened_records) == 1
        assert not any(
            record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
            for record in reopened_records
        )
    finally:
        reopened.shutdown()


def test_installed_learned_overlay_preserves_default_entity_relation_lifecycle(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An early overlay preserves fact lifecycle without exposing unverified metadata."""
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesApiClient
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        OpenAIResponsesApiClient,
        "complete",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("model transport must not run")),
    )
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:default", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    from memorii.core.semantic_ingestion.learned_relation import (
        AgentLocalCatalogScope,
        LearnedRelationError,
        OntologyChangeProposal,
        OntologyEvidenceReference,
        PairedEvaluation,
        RelationDeclaration,
    )

    learned = provider._learned_ontology_runtime
    active_runtime = provider._completed_turn_runtime
    assert learned is not None and active_runtime is not None
    local_catalog_management(hermes_home=tmp_path, state="enabled")
    scope = AgentLocalCatalogScope(
        principal_id=provider._absent_author_id,
        agent_id=active_runtime._authenticated_agent_id,
    )
    candidate = learned.prepare_candidate(OntologyChangeProposal.create(
        catalog_scope=scope,
        parent_catalog_digest=load_packaged_default_catalog_release().catalog_digest,
        relation=RelationDeclaration(
            description="A person mentors another person."
        ),
        evidence=(OntologyEvidenceReference(
            source_id="overlay-correction:evidence",
            source_digest="1" * 64,
            origin_lineage_digest="2" * 64,
            source_scope_digest="3" * 64,
        ),),
    ))
    candidate = learned.record_evaluation(
        proposal_id=candidate.proposal_id,
        evaluation=PairedEvaluation.create(
            binding_digest="4" * 64,
            targeted_positive_count=2,
            targeted_positive_committed_and_read=2,
            parent_regressions=0,
            unsupported_or_misleading_failures=0,
            scope_or_provenance_failures=0,
            available=True,
        ),
    )
    learned.approve_candidate(
        proposal_id=candidate.proposal_id,
        principal_id=scope.principal_id,
        agent_id=scope.agent_id,
    )
    with pytest.raises(LearnedRelationError, match="exact packaged parent"):
        provider.activate_learned_candidate(candidate.proposal_id)
    assert provider.lookup_learned_ontology_status()["active_version_digest"] is None
    # Reproduce the earlier writer that stored content identity without the
    # exact packaged parent version. Reopen with the current installed root.
    with monkeypatch.context() as earlier_release:
        earlier_release.setattr(learned, "_base_parent_locator", None)
        activation = provider.activate_learned_candidate(candidate.proposal_id)
    plane = provider._provider._service._memory_plane
    before_failed_rebase = plane.read_snapshot()
    with pytest.raises(LearnedRelationError, match="exact packaged parent"):
        provider.prepare_learned_rebase()
    assert plane.read_snapshot() == before_failed_rebase
    row = next(
        row for row in load_default_catalog_acceptance_corpus().rows
        if row.relation_id == "project_owned_by"
    )
    fixture = build_default_catalog_proposal(row)
    sentence = fixture.source
    subject_quote = fixture.subject_quote
    object_quote = fixture.object_quote
    predicate_anchor_quote = fixture.predicate_anchor_quote
    assert fixture.object is not None
    subject_type = fixture.subject.proposed_type
    object_type = fixture.object.proposed_type
    provider.on_turn_start(1, sentence)
    schemas = provider.get_tool_schemas()
    predicate_ids = schemas[0]["function"]["parameters"]["properties"]["proposal"]["properties"]["facts"]["items"]["properties"]["predicate_id"]["enum"]
    assert "reports_to" in predicate_ids
    arguments = fixture.tool_arguments()
    result = provider.handle_tool_call("memorii_submit_fact", arguments)
    assert result["status"] == "committed"
    records = tuple(provider._provider._service._memory_plane.list_records())
    assert any(
        record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
        for record in records
    )
    binding = next(
        record.content["binding"] for record in records
        if record.source_kind == "semantic_ingestion_structured_claim_catalog_binding"
    )
    assert binding["schema_version"] == 2
    assert binding["selected_version_id"] == (
        f"ontology-catalog:{activation.target_version_digest}"
    )
    assert binding["selected_version_digest"] == activation.target_version_digest
    projection = next(
        record for record in records
        if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
    )
    subject_entity_id = projection.content["claim_identity"]["subject_assertion_ref"][
        "logical_entity_id_at_assertion"
    ]
    direct_read = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "project_owned_by", "subject_entity_id": subject_entity_id, "view": "current"},
    )
    assert direct_read["status"] == "ok"
    before_correction = datetime.now(UTC).isoformat()
    provider.sync_turn(
        sentence,
        "Recorded.",
        messages=[
            {"role": "user", "content": sentence, "timestamp": before_correction},
            {"role": "assistant", "content": "Recorded.", "timestamp": before_correction},
        ],
    )
    replacement_object_quote = "Group replacement"
    # The prepared span begins after the sentence boundary and retains its
    # leading space. Keep that exact byte shape in the replacement grounding.
    replacement_source = (
        f" Correction: {subject_quote} {predicate_anchor_quote} {replacement_object_quote}."
    )
    replacement_sentence = sentence + replacement_source
    provider.on_turn_start(2, replacement_sentence)
    assert provider.get_tool_schemas()[0]["function"]["name"] == "memorii_submit_fact"
    correction = {
        "schema_version": 1,
        "correction": {
            "assertion_quote": replacement_source,
            "correction_anchor_quote": "Correction",
            "corrected": {
                "source_quote": sentence, "subject_quote": subject_quote,
                "predicate_anchor_quote": predicate_anchor_quote, "object_quote": object_quote,
            },
            "replacement": {
                "source_quote": replacement_source, "subject_quote": subject_quote,
                "predicate_anchor_quote": predicate_anchor_quote, "object_quote": replacement_object_quote,
            },
        },
        "proposal": {
            "abstained": False,
            "mentions": [
                {"local_id": "old_subject", "mention_quote": subject_quote, "mention_context_quote": sentence, "proposed_type": subject_type},
                {"local_id": "old_object", "mention_quote": object_quote, "mention_context_quote": sentence, "proposed_type": object_type},
                {"local_id": "new_subject", "mention_quote": subject_quote, "mention_context_quote": replacement_source, "proposed_type": subject_type},
                {"local_id": "new_object", "mention_quote": replacement_object_quote, "mention_context_quote": replacement_source, "proposed_type": object_type},
            ],
            "facts": [],
            "corrections": [{
                "kind": "correction", "local_id": "correction",
                "corrected_fact": {
                    "kind": "fact", "local_id": "old", "predicate_id": "project_owned_by",
                    "subject_entity_ref": "old_subject", "object": {"kind": "entity", "entity_ref": "old_object"},
                    "assertion_quote": sentence, "predicate_anchor_quote": predicate_anchor_quote,
                    "polarity": "positive", "commitment": "asserted", "attributed_to_entity_ref": None,
                    "temporal_qualifier_quotes": [],
                },
                "replacement_fact": {
                    "kind": "fact", "local_id": "new", "predicate_id": "project_owned_by",
                    "subject_entity_ref": "new_subject", "object": {"kind": "entity", "entity_ref": "new_object"},
                    "assertion_quote": replacement_source, "predicate_anchor_quote": predicate_anchor_quote,
                    "polarity": "positive", "commitment": "asserted", "attributed_to_entity_ref": None,
                    "temporal_qualifier_quotes": [],
                },
                "assertion_quote": replacement_source, "correction_anchor_quote": "Correction",
            }],
            "retractions": [], "action_states": [], "identity_operations": [],
        },
    }
    corrected = provider.handle_tool_call("memorii_submit_fact", correction)
    assert corrected["status"] == "committed"
    current = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "project_owned_by", "subject_entity_id": subject_entity_id, "view": "current"},
    )
    assert current["status"] == "ok"
    assert len(current["items"]) == 1
    assert current["items"][0]["object_value"] != direct_read["items"][0]["object_value"]
    history = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "project_owned_by", "subject_entity_id": subject_entity_id, "view": "history"},
    )
    assert history["status"] == "ok"
    assert sorted(item["lifecycle_state"] for item in history["items"]) == ["active", "superseded"]
    historical_as_of = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "project_owned_by", "subject_entity_id": subject_entity_id, "view": "history", "system_as_of": before_correction},
    )
    assert historical_as_of["status"] == "ok"
    assert len(historical_as_of["items"]) == 1
    assert historical_as_of["items"][0]["object_value"] == direct_read["items"][0]["object_value"]
    assert historical_as_of["items"][0]["lifecycle_state"] == "active"
    recalled = provider.prefetch(f"Who owns {subject_quote}?")
    provider.shutdown()
    assert replacement_object_quote in recalled

    read_opt_in = _catalog_read_opt_in(
        tmp_path, user_id="raw:user:one", projection=projection, records=records,
    )
    assert any(reference.catalog_scope == scope for reference in read_opt_in.grant_references)
    reopened = bridge_module.MemoriiHermesMemoryProvider()
    reopened.initialize(
        "session:default", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", catalog_read_opt_in=read_opt_in,
    )
    assert reopened.inspect_catalog_relation({"kind": "name", "name": "project owner"}).status == "unavailable"
    assert reopened.diagnose_structured_recall({
        "kind": "exact", "predicate_id": "project_owned_by", "subject_entity_id": subject_entity_id,
    }).status == "unavailable"
    reopened.on_turn_start(3, f"Recall who owns {subject_quote}.")
    assert reopened.get_tool_schemas()[1]["function"]["name"] == "memorii_read_fact"
    reopened_current = reopened.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "project_owned_by", "subject_entity_id": subject_entity_id, "view": "current"},
    )
    reopened_history = reopened.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "project_owned_by", "subject_entity_id": subject_entity_id, "view": "history"},
    )
    reopened_as_of = reopened.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "project_owned_by", "subject_entity_id": subject_entity_id,
         "view": "history", "system_as_of": before_correction},
    )
    assert reopened_current == current
    assert reopened_history == history
    assert reopened_as_of == historical_as_of
    assert replacement_object_quote in reopened.prefetch(f"Who owns {subject_quote}?")
    reopened.shutdown()


def test_installed_default_catalog_money_relation_commits_reads_and_revokes(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise the private Money row through the installed no-key tool root."""
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
        OpenAIResponsesApiClient,
    )
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    rows = {row.relation_id: row for row in load_default_catalog_acceptance_corpus().rows}
    fixture = build_default_catalog_proposal(rows["obligation_amount"])
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        OpenAIResponsesApiClient,
        "complete",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("network")),
    )
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:money", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        provider.on_turn_start(1, fixture.source)
        schemas = provider.get_tool_schemas()
        predicate_ids = (
            schemas[0]["function"]["parameters"]["properties"]["proposal"]
            ["properties"]["facts"]["items"]["properties"]["predicate_id"]["enum"]
        )
        assert "obligation_amount" in predicate_ids
        result = provider.handle_tool_call("memorii_submit_fact", fixture.tool_arguments())
        assert result["status"] == "committed"

        records = tuple(provider._provider._service._memory_plane.list_records())
        bindings = [
            record.content["binding"]
            for record in records
            if record.source_kind == "semantic_ingestion_structured_claim_catalog_binding"
        ]
        assert len(bindings) == 1
        assert bindings[0]["schema_version"] == 2
        assert bindings[0]["selected_version_id"] == "default-catalog-v1"
        assert fixture.object_quote in provider.prefetch(fixture.subject_quote)

        before_bindings = len(bindings)
        before_projections = sum(
            record.content.get("runtime_context_projection_kind")
            == "bootstrap_v3_claim_assertion"
            for record in records
        )
        rejected = provider.handle_tool_call(
            "memorii_submit_fact", fixture.misleading_tool_arguments()
        )
        assert rejected["status"] in {"rejected", "unavailable"}
        after = tuple(provider._provider._service._memory_plane.list_records())
        assert sum(
            record.source_kind == "semantic_ingestion_structured_claim_catalog_binding"
            for record in after
        ) == before_bindings
        assert sum(
            record.content.get("runtime_context_projection_kind")
            == "bootstrap_v3_claim_assertion"
            for record in after
        ) == before_projections

        provider.revoke_structured_grant("fact")
        assert provider.prefetch(fixture.subject_quote) == ""
        assert not any(
            outcome.retryable
            for outcome in provider._provider._service.reconcile_memory_evolution()
        )
    finally:
        provider.shutdown()


def test_installed_default_catalog_literal_retraction_and_symmetric_reads_survive_reopen(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise correction, retraction, and symmetric recall across reopen."""
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
        OpenAIResponsesApiClient,
    )
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    rows = {row.relation_id: row for row in load_default_catalog_acceptance_corpus().rows}
    due = build_default_catalog_proposal(rows["work_item_due_on"])
    symmetric = tuple(
        build_default_catalog_proposal(rows[relation_id])
        for relation_id in ("partner_of", "sibling_of")
    )
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        OpenAIResponsesApiClient,
        "complete",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("model transport must not run")),
    )
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    read_opt_in = None
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:lifecycle-shared", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", catalog_read_opt_in=lambda: read_opt_in,
    )
    transcript: list[dict[str, object]] = []

    def complete_turn(source: str) -> None:
        timestamp = datetime.now(UTC).isoformat()
        transcript.extend((
            {"role": "user", "content": source, "timestamp": timestamp},
            {"role": "assistant", "content": "Recorded.", "timestamp": timestamp},
        ))
        provider.sync_turn(
            user_content=source,
            assistant_content="Recorded.",
            messages=transcript,
        )
        provider.prefetch(source)

    provider.on_turn_start(1, due.source)
    assert provider.get_tool_schemas()[0]["function"]["name"] == "memorii_submit_fact"
    assert provider.handle_tool_call("memorii_submit_fact", due.tool_arguments())["status"] == "committed"
    initial_records = tuple(provider._provider._service._memory_plane.list_records())
    initial_projection = next(
        record for record in initial_records
        if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
        and record.content["claim_identity"]["assertion_key_at_recording"]["slot"]["predicate_id"]
        == "work_item_due_on"
    )
    due_subject_id = initial_projection.content["claim_identity"]["subject_assertion_ref"][
        "logical_entity_id_at_assertion"
    ]
    read_opt_in = _catalog_read_opt_in(
        tmp_path, user_id="raw:user:one", projection=initial_projection, records=initial_records,
    )
    selected = provider.inspect_catalog_relation({"kind": "name", "name": "work item due date"})
    assert selected.status == "matched"
    assert provider.handle_tool_call(
        "memorii_inspect_catalog_relation", {"kind": "name", "name": "work item due date"},
    )["status"] == "matched"
    diagnosis_request = {
        "kind": "exact", "predicate_id": "work_item_due_on", "subject_entity_id": due_subject_id,
        "expected_catalog_version_digest": selected.catalog_version_digest,
    }
    initial_diagnosis = provider.diagnose_structured_recall(diagnosis_request)
    assert initial_diagnosis.status == "found"
    assert [json.loads(item.object_value)["value"] for item in initial_diagnosis.items] == ["2026-10-03"]
    initial_due = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "work_item_due_on", "subject_entity_id": due_subject_id, "view": "current"},
    )
    assert initial_due["status"] == "ok"
    before_correction = datetime.now(UTC).isoformat()
    complete_turn(due.source)

    replacement_quote = "2027-10-03"
    replacement_value = '{"source_calendar":"gregorian","value":"2027-10-03"}'
    replacement_source = (
        f" Correction: {due.subject_quote} {due.predicate_anchor_quote} {replacement_quote}."
    )
    correction_source = due.source + replacement_source
    old_subject = due.subject.model_copy(update={"local_id": "old_subject"})
    new_subject = due.subject.model_copy(update={
        "local_id": "new_subject", "mention_context_quote": replacement_source,
    })
    corrected_fact = due.fact.model_copy(update={
        "local_id": "old", "subject_entity_ref": old_subject.local_id,
    })
    replacement_fact = due.fact.model_copy(update={
        "local_id": "new", "subject_entity_ref": new_subject.local_id,
        "assertion_quote": replacement_source,
        "object": due.fact.object.model_copy(update={"canonical_value": replacement_value}),
    })
    correction_arguments = {
        "schema_version": 1,
        "correction": {
            "assertion_quote": replacement_source,
            "correction_anchor_quote": "Correction",
            "corrected": {
                "source_quote": due.source, "subject_quote": due.subject_quote,
                "predicate_anchor_quote": due.predicate_anchor_quote, "object_quote": due.object_quote,
            },
            "replacement": {
                "source_quote": replacement_source, "subject_quote": due.subject_quote,
                "predicate_anchor_quote": due.predicate_anchor_quote, "object_quote": replacement_quote,
            },
        },
        "proposal": {
            "abstained": False,
            "mentions": [
                old_subject.model_dump(mode="json"),
                new_subject.model_dump(mode="json"),
            ],
            "facts": [],
            "corrections": [{
                "kind": "correction", "local_id": "correction",
                "corrected_fact": corrected_fact.model_dump(mode="json"),
                "replacement_fact": replacement_fact.model_dump(mode="json"),
                "assertion_quote": replacement_source,
                "correction_anchor_quote": "Correction",
            }],
            "retractions": [], "action_states": [], "identity_operations": [],
        },
    }
    provider.on_turn_start(2, correction_source)
    assert provider.get_tool_schemas()[0]["function"]["name"] == "memorii_submit_fact"
    assert provider.handle_tool_call("memorii_submit_fact", correction_arguments)["status"] == "committed"
    corrected_due = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "work_item_due_on", "subject_entity_id": due_subject_id, "view": "current"},
    )
    assert [item["object_value"] for item in corrected_due["items"]] == [replacement_value]
    corrected_diagnosis = provider.diagnose_structured_recall(diagnosis_request)
    assert corrected_diagnosis.status == "found"
    assert [item.object_value for item in corrected_diagnosis.items] == [replacement_value]
    assert corrected_diagnosis.items[0].catalog_version_digest == selected.catalog_version_digest
    before_retraction = datetime.now(UTC).isoformat()
    complete_turn(correction_source)

    retracted_subject = new_subject.model_copy(update={"local_id": "subject"})
    retracted_fact = replacement_fact.model_copy(update={
        "local_id": "retracted", "subject_entity_ref": retracted_subject.local_id,
    })
    retraction_arguments = {
        "schema_version": 1,
        "source_quote": replacement_source,
        "subject_quote": due.subject_quote,
        "predicate_anchor_quote": due.predicate_anchor_quote,
        "object_quote": replacement_quote,
        "proposal": {
            "abstained": False,
            "mentions": [retracted_subject.model_dump(mode="json")],
            "facts": [], "corrections": [],
            "retractions": [{
                "kind": "retraction", "local_id": "retraction",
                "retracted_fact": retracted_fact.model_dump(mode="json"),
                "assertion_quote": replacement_source,
                "retraction_anchor_quote": due.predicate_anchor_quote,
            }],
            "action_states": [], "identity_operations": [],
        },
    }
    provider.on_turn_start(3, replacement_source)
    assert provider.get_tool_schemas()[0]["function"]["name"] == "memorii_submit_fact"
    assert provider.handle_tool_call("memorii_submit_fact", retraction_arguments)["status"] == "committed"
    retracted_current = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "work_item_due_on", "subject_entity_id": due_subject_id, "view": "current"},
    )
    assert retracted_current == {"status": "ok", "items": []}
    assert provider.diagnose_structured_recall(diagnosis_request).model_dump(mode="json") == {
        "status": "no_readable_fact",
    }
    due_history = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "work_item_due_on", "subject_entity_id": due_subject_id, "view": "history"},
    )
    assert sorted(item["lifecycle_state"] for item in due_history["items"]) == ["retracted", "superseded"]
    due_before_correction = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "work_item_due_on", "subject_entity_id": due_subject_id,
         "view": "history", "system_as_of": before_correction},
    )
    assert [item["object_value"] for item in due_before_correction["items"]] == [
        initial_due["items"][0]["object_value"]
    ]
    due_before_retraction = provider.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "work_item_due_on", "subject_entity_id": due_subject_id,
         "view": "history", "system_as_of": before_retraction},
    )
    assert [item["object_value"] for item in due_before_retraction["items"]] == [replacement_value]
    complete_turn(replacement_source)

    symmetric_results: dict[str, tuple[str, dict[str, object]]] = {}
    for ordinal, fixture in enumerate(symmetric, start=4):
        provider.on_turn_start(ordinal, fixture.source)
        assert provider.get_tool_schemas()[0]["function"]["name"] == "memorii_submit_fact"
        assert provider.handle_tool_call("memorii_submit_fact", fixture.tool_arguments())["status"] == "committed"
        records = tuple(provider._provider._service._memory_plane.list_records())
        projection = next(
            record for record in records
            if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
            and record.content["claim_identity"]["assertion_key_at_recording"]["slot"]["predicate_id"]
            == fixture.row.relation_id
        )
        identity = projection.content["claim_identity"]
        subject_id = identity["subject_assertion_ref"]["logical_entity_id_at_assertion"]
        object_id = identity["object_assertion_ref"]["logical_entity_id_at_assertion"]
        before_read_count = len(records)
        reverse = provider.handle_tool_call(
            "memorii_read_fact",
            {"predicate_id": fixture.row.relation_id, "subject_entity_id": object_id, "view": "current"},
        )
        assert reverse["status"] == "ok"
        assert [(item["object_value"], item["derived_direction"]) for item in reverse["items"]] == [
            (subject_id, "reverse")
        ]
        assert len(tuple(provider._provider._service._memory_plane.list_records())) == before_read_count
        symmetric_results[fixture.row.relation_id] = (object_id, reverse)
        complete_turn(fixture.source)

    provider.shutdown()
    reopened = bridge_module.MemoriiHermesMemoryProvider()
    reopened.initialize(
        "session:lifecycle-shared", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    reopened.on_turn_start(6, "Recall lifecycle and family relations.")
    assert reopened.get_tool_schemas()[1]["function"]["name"] == "memorii_read_fact"
    assert reopened.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "work_item_due_on", "subject_entity_id": due_subject_id, "view": "current"},
    ) == retracted_current
    assert reopened.handle_tool_call(
        "memorii_read_fact",
        {"predicate_id": "work_item_due_on", "subject_entity_id": due_subject_id, "view": "history"},
    ) == due_history
    for relation_id, (object_id, reverse) in symmetric_results.items():
        assert reopened.handle_tool_call(
            "memorii_read_fact",
            {"predicate_id": relation_id, "subject_entity_id": object_id, "view": "current"},
        ) == reverse
    reopened.shutdown()


_INSTALLED_DEFAULT_CATALOG_ROWS = tuple(
    sorted(load_default_catalog_acceptance_corpus().rows, key=lambda row: row.relation_id)
)


def test_installed_default_catalog_matrix_inventory_matches_normative_corpus() -> None:
    """Keep the opt-in installed matrix locked to the frozen corpus."""
    corpus = load_default_catalog_acceptance_corpus()

    assert tuple(row.relation_id for row in _INSTALLED_DEFAULT_CATALOG_ROWS) == tuple(
        sorted(EXPECTED_DEFAULT_RELATION_IDS)
    )
    assert {
        row.relation_id for row in _INSTALLED_DEFAULT_CATALOG_ROWS
        if row.requires_private_denial
    } == {row.relation_id for row in corpus.rows if row.scope == "P"}


@pytest.mark.default_catalog_installed
@pytest.mark.parametrize(
    "row", _INSTALLED_DEFAULT_CATALOG_ROWS, ids=lambda row: row.relation_id,
)
def test_installed_default_catalog_every_row_commits_recalls_and_denies(
    bridge_module,
    row: DefaultCatalogCorpusRow,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise one canonical default row through an isolated installed root."""
    from time import monotonic

    from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
        OpenAIResponsesApiClient,
    )
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    fixture = build_default_catalog_proposal(row)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        OpenAIResponsesApiClient,
        "complete",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("network")),
    )
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        f"session:default-catalog:{row.relation_id}",
        hermes_home=tmp_path,
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        provider.on_turn_start(1, fixture.source)
        schemas = provider.get_tool_schemas()
        predicate_ids = (
            schemas[0]["function"]["parameters"]["properties"]["proposal"]
            ["properties"]["facts"]["items"]["properties"]["predicate_id"]["enum"]
        )
        assert row.relation_id in predicate_ids

        started = monotonic()
        result = provider.handle_tool_call("memorii_submit_fact", fixture.tool_arguments())
        print(
            f"installed-default-catalog-row={row.relation_id} "
            f"elapsed_seconds={monotonic() - started:.3f}",
            flush=True,
        )
        assert result["status"] == "committed"

        records = tuple(provider._provider._service._memory_plane.list_records())
        bindings = [
            record.content["binding"]
            for record in records
            if record.source_kind == "semantic_ingestion_structured_claim_catalog_binding"
        ]
        assert len(bindings) == 1
        assert bindings[0]["schema_version"] == 2
        assert bindings[0]["selected_version_id"] == "default-catalog-v1"
        assert fixture.object_quote in provider.prefetch(fixture.subject_quote)

        before_bindings = len(bindings)
        before_projections = sum(
            record.content.get("runtime_context_projection_kind")
            == "bootstrap_v3_claim_assertion"
            for record in records
        )
        rejected = provider.handle_tool_call(
            "memorii_submit_fact", fixture.misleading_tool_arguments(),
        )
        assert rejected["status"] in {"rejected", "unavailable"}
        after = tuple(provider._provider._service._memory_plane.list_records())
        assert sum(
            record.source_kind == "semantic_ingestion_structured_claim_catalog_binding"
            for record in after
        ) == before_bindings
        assert sum(
            record.content.get("runtime_context_projection_kind")
            == "bootstrap_v3_claim_assertion"
            for record in after
        ) == before_projections

        if row.requires_private_denial:
            provider.revoke_structured_grant("fact")
            assert provider.prefetch(fixture.subject_quote) == ""

        outcomes = provider._provider._service.reconcile_memory_evolution()
        assert not any(outcome.retryable for outcome in outcomes)
    finally:
        provider.shutdown()


def test_installed_default_catalog_reuses_one_runtime_for_compact_corpus_matrix(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One installed root proves representative corpus mechanics end to end."""
    from time import monotonic

    from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
        OpenAIResponsesApiClient,
    )
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    rows = {row.relation_id: row for row in load_default_catalog_acceptance_corpus().rows}
    fixtures = tuple(
        build_default_catalog_proposal(rows[relation_id])
        for relation_id in (
            "project_owned_by",      # M, public entity
            "reports_to",            # M, private entity and grant denial
            "decision_supersedes",   # H, public entity
            "event_time",            # C, public TimeInterval
            "work_item_due_on",      # C, public LocalDate
            "work_item_status",      # C, public StatusText
            "obligation_amount",     # C, private Money
        )
    )
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        OpenAIResponsesApiClient,
        "complete",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("network")),
    )
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:matrix", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    transcript: list[dict[str, object]] = []

    def submit(
        *, ordinal: int, fixture: DefaultCatalogProposalFixture, complete: bool = True,
        arguments: dict[str, object] | None = None,
    ) -> dict[str, object]:
        provider.on_turn_start(ordinal, fixture.source)
        predicate_ids = provider.get_tool_schemas()[0]["function"]["parameters"]["properties"]["proposal"]["properties"]["facts"]["items"]["properties"]["predicate_id"]["enum"]
        assert fixture.row.relation_id in predicate_ids
        started = monotonic()
        result = provider.handle_tool_call(
            "memorii_submit_fact",
            fixture.tool_arguments() if arguments is None else arguments,
        )
        print(
            f"default-catalog-row={fixture.row.relation_id} "
            f"elapsed_seconds={monotonic() - started:.3f}",
            flush=True,
        )
        if not complete:
            return result
        transcript.extend((
            {"role": "user", "content": fixture.source},
            {
                "role": "assistant",
                "content": "Recorded.",
                "timestamp": datetime.now(UTC).isoformat(),
            },
        ))
        provider.sync_turn(
            user_content=fixture.source,
            assistant_content="Recorded.",
            messages=transcript,
        )
        # Retrieval is the public drain before opening the next captured turn.
        provider.prefetch(fixture.subject_quote)
        return result

    try:
        results = tuple(
            submit(ordinal=ordinal, fixture=fixture)
            for ordinal, fixture in enumerate(fixtures, start=1)
        )
        assert all(result["status"] == "committed" for result in results)
        records = tuple(provider._provider._service._memory_plane.list_records())
        bindings = [
            record.content["binding"]
            for record in records
            if record.source_kind == "semantic_ingestion_structured_claim_catalog_binding"
        ]
        assert len(bindings) == len(fixtures)
        assert all(
            binding["schema_version"] == 2
            and binding["selected_version_id"] == "default-catalog-v1"
            for binding in bindings
        )
        for fixture in fixtures:
            recalled = provider.prefetch(fixture.subject_quote)
            assert fixture.object_quote in recalled

        before_bindings = len(bindings)
        before_projections = sum(
            record.content.get("runtime_context_projection_kind")
            == "bootstrap_v3_claim_assertion"
            for record in records
        )
        denied = submit(
            ordinal=len(fixtures) + 1,
            fixture=fixtures[0],
            complete=False,
            arguments=fixtures[0].misleading_tool_arguments(),
        )
        assert denied["status"] in {"rejected", "unavailable"}
        after = tuple(provider._provider._service._memory_plane.list_records())
        assert sum(
            record.source_kind == "semantic_ingestion_structured_claim_catalog_binding"
            for record in after
        ) == before_bindings
        assert sum(
            record.content.get("runtime_context_projection_kind")
            == "bootstrap_v3_claim_assertion"
            for record in after
        ) == before_projections

        provider.revoke_structured_grant("fact")
        assert provider.prefetch(fixtures[1].subject_quote) == ""
        outcomes = provider._provider._service.reconcile_memory_evolution()
        print(f"default-catalog-pending-outcomes={outcomes!r}", flush=True)
        assert not any(outcome.retryable for outcome in outcomes)
    finally:
        provider.shutdown()


def _persist_installed_protected_claim(
    *,
    provider: object,
    storage_root: Path,
):
    """Write a narrow persisted read fixture bound to the installed grants.

    The native V3 commit is separately covered above.  These records isolate
    the release race while retaining the factory-issued principal, grants, and
    catalog binding that the bridge uses in production.
    """
    from hashlib import sha256

    from memorii.core.memory_plane import JsonlMemoryPlaneStore
    from memorii.core.memory_plane.models import CanonicalMemoryRecord
    from memorii.core.memory_plane.store import PersistedBatch
    from memorii.core.semantic_ingestion.catalog_authority import (
        StructuredClaimCatalogBinding,
        ThreePredicateSeedCatalogAuthorityRepository,
    )
    from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

    runtime = provider._completed_turn_runtime
    read_authority = runtime._structured_fact_read_authority()
    assert read_authority is not None
    claim_id = "claim:installed-release-race"
    claim_digest = sha256(b"installed-release-race-claim").hexdigest()
    projection = CanonicalMemoryRecord(
        memory_id="semantic:installed-release-race",
        domain=MemoryDomain.SEMANTIC,
        text="Atlas project owner is Ada.",
        content={
            "runtime_context_projection_kind": "bootstrap_v3_claim_assertion",
            "claim_assertion_id": claim_id,
            "claim_assertion_record_digest": claim_digest,
        },
        status=CommitStatus.COMMITTED,
        task_id=runtime._project_task_id,
        user_id=runtime._authenticated_author_id,
        agent_id=runtime._authenticated_agent_id,
        source_kind="test_installed_protected_claim",
        visibility=MemoryRecordVisibility.RUNTIME_CONTEXT,
    )
    catalog = ThreePredicateSeedCatalogAuthorityRepository().resolve_base()
    binding = StructuredClaimCatalogBinding(
        schema_version=1,
        claim_assertion_id=claim_id,
        claim_record_digest=claim_digest,
        catalog_scope=catalog.catalog_scope,
        catalog_digest=catalog.catalog_digest,
        fact_scope=read_authority.fact_grant.fact_scope,
        authenticated=read_authority.authenticated,
    )
    binding_record = CanonicalMemoryRecord(
        memory_id="semantic_ingestion:structured-claim-catalog:" + claim_id,
        domain=MemoryDomain.SEMANTIC,
        text="",
        content={"binding": binding.model_dump(mode="json")},
        status=CommitStatus.COMMITTED,
        source_kind="semantic_ingestion_structured_claim_catalog_binding",
        visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )
    # The fixture is deliberately persisted through a second JSONL handle.
    # It models an already committed protected projection and binding without
    # repeating the native commit path, which this regression does not test.
    external_store = JsonlMemoryPlaneStore(storage_root / "memory-plane")
    with external_store._locked(exclusive=True):
        batches, _ = external_store._current_records_unlocked()
        write_revision = batches[-1].revision if batches else 0
        data_revision = batches[-1].data_revision if batches else 0
        external_store._replace_batches([
            *batches,
            PersistedBatch.create(
                revision=write_revision + 1,
                data_revision=data_revision + 1,
                records=(projection, binding_record),
            ),
        ])
    return external_store, read_authority


def test_installed_bridge_operator_revocation_only_accepts_factory_grant_kinds(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    unavailable_home = tmp_path / "unavailable"
    authorize_local_level2(hermes_home=unavailable_home)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    unavailable = bridge_module.MemoriiHermesMemoryProvider()
    unavailable.initialize(
        "session:one", hermes_home=unavailable_home, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        with pytest.raises(RuntimeError, match="revocation is unavailable"):
            unavailable.revoke_structured_grant("fact")
    finally:
        unavailable.shutdown()

    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:one", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        with pytest.raises(ValueError, match="grant kind is invalid"):
            provider.revoke_structured_grant("foreign")
        provider.revoke_structured_grant("fact")
        records = provider._provider._service._memory_plane.list_records(
            source_kind="semantic_ingestion_structured_grant_state"
        )
        states = {record.content["state"]["grant_kind"]: record.content["state"] for record in records}
        assert states["fact"]["active"] is False
        assert states["source"]["active"] is True
        assert states["catalog_visibility"]["active"] is True
        provider.revoke_structured_grant("fact")
    finally:
        provider.shutdown()


@pytest.mark.parametrize("grant_kind", ("source", "fact", "catalog_visibility"))
def test_installed_schema_retry_after_pin_denies_each_revoked_grant(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, grant_kind: str,
) -> None:
    """An existing pin is historical selection, never a grant authorization."""
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    home = tmp_path / grant_kind
    authorize_local_level2(hermes_home=home)
    authorize_local_structured_tool(hermes_home=home)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:one", hermes_home=home, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        provider.on_turn_start(1, "Atlas owner is Ada.")
        tool_names = {
            item["function"]["name"] for item in provider.get_tool_schemas()
        }
        assert {"memorii_submit_fact", "memorii_read_fact"} <= tool_names
        service = provider._provider._service
        before = len(service._memory_plane.list_records())
        provider.revoke_structured_grant(grant_kind)
        assert provider.get_tool_schemas() == []
        assert len(service._memory_plane.list_records()) == before
    finally:
        provider.shutdown()


def test_verified_operator_action_revokes_before_provisioning_and_blocks_later_startup(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.core.memory_plane import JsonlMemoryPlaneStore, MemoryPlaneService
    from memorii.integrations.hermes_factory import (
        build_local_level2_runtime_binding,
        revoke_local_level2_structured_grant,
    )
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    context = bridge_module.HermesProviderServiceContext(
        storage_root=tmp_path / "memorii",
        hermes_home=tmp_path,
        session_id="session:operator-revoke",
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )

    revoke_local_level2_structured_grant(context=context, grant_kind="fact")

    records = MemoryPlaneService(
        record_store=JsonlMemoryPlaneStore(tmp_path / "memorii" / "memory-plane")
    ).list_records(source_kind="semantic_ingestion_structured_grant_state")
    assert len(records) == 1
    assert records[0].content["state"]["grant_kind"] == "fact"
    assert records[0].content["state"]["active"] is False
    with pytest.raises(StructuredSubmissionGrantRevokedError, match="revoked"):
        build_local_level2_runtime_binding(context)


def test_installed_bridge_durable_revocation_before_release_discloses_no_protected_context(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An installed bridge sees a durable fact revoke before it releases context."""
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:one", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        _external_store, _read_authority = _persist_installed_protected_claim(
            provider=provider, storage_root=tmp_path / "memorii",
        )
        service = provider._provider._service
        provider.revoke_structured_grant("fact")
        observed = []
        original = service.retrieve_context

        def capture_activation(*args, **kwargs):
            result = original(*args, **kwargs)
            observed.append(result)
            return result

        monkeypatch.setattr(service, "retrieve_context", capture_activation)
        assert provider.prefetch("Atlas") == ""
        assert len(observed) == 1
        assert observed[0].mandatory_items == ()
        assert observed[0].optional_items == ()
        assert observed[0].omissions == ()
        assert observed[0].structured_outcome is None
    finally:
        provider.shutdown()


def test_installed_bridge_release_receipt_linearizes_before_durable_fact_revocation(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A competing JSONL revoke waits for the bridge's final release receipt."""
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:one", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    revoker = bridge_module.MemoriiHermesMemoryProvider()
    revoker.initialize(
        "session:two", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )
    try:
        _external_store, _read_authority = _persist_installed_protected_claim(
            provider=provider, storage_root=tmp_path / "memorii",
        )
        service = provider._provider._service
        authority = service._scoped_read_authority
        original_authorize_release = authority.authorize_release
        revoke_started = Event()
        revoke_finished = Event()
        receipt_issued = Event()
        writer: Thread | None = None
        race_started = False

        def revoke() -> None:
            revoke_started.set()
            revoker.revoke_structured_grant("fact")
            revoke_finished.set()

        def authorize_release(grant):
            nonlocal race_started, writer
            if race_started:
                return original_authorize_release(grant)
            race_started = True
            writer = Thread(target=revoke, name="installed-fact-grant-revoker")
            writer.start()
            assert revoke_started.wait(timeout=1.0)
            receipt = original_authorize_release(grant)
            assert receipt is not None
            # The competing JSONL writer began after the final durable
            # recheck and cannot alter the decision before its receipt.
            assert not revoke_finished.is_set()
            receipt_issued.set()
            return receipt

        monkeypatch.setattr(authority, "authorize_release", authorize_release)
        released = provider.prefetch("Atlas")
        assert receipt_issued.is_set()
        assert "Atlas project owner is Ada." in released
        assert writer is not None
        writer.join(timeout=2.0)
        assert not writer.is_alive()
        assert revoke_finished.is_set()

        # The next bridge read sees the durable tombstone and releases no
        # protected text after the earlier receipt's linearization point.
        assert provider.prefetch("Atlas") == ""
    finally:
        revoker.shutdown()
        provider.shutdown()


def test_stock_prefetch_serializes_against_same_home_consent_reissue(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import (
        LocalLevel2AuthorityError,
        authorize_local_level2,
        authorize_local_structured_tool,
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    issued_at = datetime.now(UTC) - timedelta(days=1)
    original = authorize_local_level2(hermes_home=tmp_path, now=issued_at)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:consent-race", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes",
    )

    child = None
    reader = None
    try:
        _persist_installed_protected_claim(provider=provider, storage_root=tmp_path / "memorii")
        service = provider._provider._service
        authority = service._scoped_read_authority
        original_release = authority.authorize_release
        readiness = Queue()
        child_code = """
import sys
from pathlib import Path
from memorii.core.memory_plane.file_lock import locked_file
from memorii.integrations import hermes_local_authority

home = Path(sys.argv[1])
lock = home / "memorii" / ".local-level2-consent.lock"
try:
    with locked_file(lock, exclusive=True, private=True, blocking=False):
        print("acquired", flush=True)
except BlockingIOError:
    print("contended", flush=True)

utc_now = hermes_local_authority._utc_now
atomic_write = hermes_local_authority._atomic_write

def require_exclusive_consent():
    try:
        with locked_file(lock, exclusive=False, private=True, blocking=False):
            raise AssertionError("consent issuance is missing the exclusive lease")
    except BlockingIOError:
        pass

def require_exclusive_issue_time(value):
    if value is None:
        require_exclusive_consent()
    return utc_now(value)

def require_exclusive_switch(path, *args, **kwargs):
    if path.name == "local-level2.json":
        require_exclusive_consent()
    return atomic_write(path, *args, **kwargs)

hermes_local_authority._utc_now = require_exclusive_issue_time
hermes_local_authority._atomic_write = require_exclusive_switch
hermes_local_authority.authorize_local_level2(hermes_home=home)
"""

        def authorize_release(grant):
            nonlocal child, reader
            if child is None:
                child = subprocess.Popen(
                    [sys.executable, "-c", child_code, str(tmp_path)],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
                )
                child_stdout = child.stdout
                assert child_stdout is not None
                reader = Thread(target=lambda: readiness.put(child_stdout.readline()))
                reader.start()
                assert readiness.get(timeout=10).strip() == "contended"
                assert child.poll() is None
                assert load_local_level2_authority(hermes_home=tmp_path)["sidecar_digest"] == original.sidecar_digest
            return original_release(grant)

        monkeypatch.setattr(authority, "authorize_release", authorize_release)
        assert "Atlas project owner is Ada." in provider.prefetch("Atlas")
        assert child is not None
        _, stderr = child.communicate(timeout=10)
        assert child.returncode == 0, stderr
        assert load_local_level2_authority(hermes_home=tmp_path)["sidecar_digest"] != original.sidecar_digest

        def fail_if_stale_read_runs(*_args, **_kwargs):
            pytest.fail("stale provider reached retrieval after consent reissue")

        monkeypatch.setattr(service, "retrieve_context", fail_if_stale_read_runs)
        assert provider.prefetch("Atlas") == ""
        with pytest.raises(LocalLevel2AuthorityError, match="fresh authority clock"):
            authorize_local_level2(hermes_home=tmp_path, now=issued_at)
        assert provider.prefetch("Atlas") == ""
    finally:
        if child is not None and child.poll() is None:
            child.kill()
            child.communicate(timeout=10)
        if reader is not None:
            reader.join(timeout=10)
        provider.shutdown()


def test_stock_prefetch_discards_protected_result_at_consent_expiry(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.integrations import hermes_local_authority
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    consent = hermes_local_authority.authorize_local_level2(hermes_home=tmp_path)
    hermes_local_authority.authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata, "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:consent-expiry", hermes_home=tmp_path, user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary", agent_workspace="hermes",
    )
    try:
        _persist_installed_protected_claim(provider=provider, storage_root=tmp_path / "memorii")
        runtime = provider._completed_turn_runtime
        prefetch = runtime.prefetch
        assert consent.expires_at is not None
        expiry = datetime.fromisoformat(consent.expires_at)
        completed = []

        def expire_before_release(**kwargs):
            result = prefetch(**kwargs)
            completed.append(result)
            monkeypatch.setattr(hermes_local_authority, "_utc_now", lambda now: expiry)
            return result

        monkeypatch.setattr(runtime, "prefetch", expire_before_release)
        with hermes_local_authority.local_level2_consent_lease(hermes_home=tmp_path, exclusive=True):
            assert provider.prefetch("Atlas") == ""
            assert completed == []
        assert provider.prefetch("Atlas") == ""
        assert len(completed) == 1 and "Atlas project owner is Ada." in completed[0]
    finally:
        provider.shutdown()


def test_bridge_without_initial_raw_user_rejects_author_bearing_callbacks(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import authorize_local_level2

    authorize_local_level2(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:one",
        hermes_home=tmp_path,
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
    )
    before = tuple(provider._provider._service._memory_plane.list_records())

    with pytest.raises(ValueError, match="author identity changed"):
        provider.on_turn_start(1, "hello", author_id="raw:user:one")
    with pytest.raises(ValueError, match="author identity changed"):
        provider.sync_turn(
            "hello",
            "acknowledged",
            session_id="session:one",
            messages=[
                {"role": "user", "content": "hello"},
                {"role": "assistant", "content": "acknowledged"},
            ],
            turn_author={"id": "raw:user:one"},
        )
    assert tuple(provider._provider._service._memory_plane.list_records()) == before


class _FactoryEntryPoint:
    def __init__(
        self,
        value: object,
        definition: str = "memorii.integrations.hermes_factory:build_local_level2_runtime_binding",
    ) -> None:
        self._value = value
        self.value = definition

    def load(self) -> object:
        return self._value


def test_multiple_or_noncallable_service_factories_are_unavailable(
    bridge_module, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(lambda context: context), _FactoryEntryPoint(lambda context: context)),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    assert not provider.is_available()
    assert provider.unavailable_reason() == "multiple memorii.hermes.provider_service factories are installed"

    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(object()),),
    )
    assert not provider.is_available()
    assert provider.unavailable_reason() == "configured memorii.hermes.provider_service value is not callable"


def test_factory_context_is_profile_scoped_and_rejects_the_wrong_service_type(
    bridge_module, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    contexts = []

    def factory(context):
        contexts.append(context)
        return object()

    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(factory),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()

    with pytest.raises(TypeError, match="must return HermesProviderRuntimeBinding"):
        provider.initialize(
            "session:one",
            hermes_home=tmp_path / "profile",
            user_id="user:alice",
            agent_identity={"id": "agent:one"},
            platform="cli",
            agent_context="primary",
            agent_workspace="/workspace",
            parent_session_id="parent:one",
        )

    assert len(contexts) == 1
    assert contexts[0].storage_root == tmp_path / "profile" / "memorii"
    assert contexts[0].session_id == "session:one"
    assert contexts[0].user_id == "user:alice"
    assert contexts[0].platform == "cli"
    assert contexts[0].agent_context == "primary"
    assert contexts[0].parent_session_id == "parent:one"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("platform", None),
        ("platform", "api"),
        ("agent_context", None),
        ("agent_context", "delegated"),
        ("agent_workspace", None),
        ("agent_workspace", "shared"),
        ("parent_session_id", "session:parent"),
    ],
)
def test_first_party_factory_rejects_every_non_primary_cli_context(
    bridge_module, tmp_path: Path, field: str, value: object
) -> None:
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import LocalLevel2AuthorityError

    context = SimpleNamespace(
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
    setattr(context, field, value)

    with pytest.raises(LocalLevel2AuthorityError, match="local Level 2"):
        build_local_level2_runtime_binding(context)


@pytest.mark.parametrize("parent_session_id", [0, object()])
def test_bridge_preserves_opaque_parent_markers_for_factory_denial(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parent_session_id: object
) -> None:
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import LocalLevel2AuthorityError

    constructed = False

    def should_not_construct(*_args: object, **_kwargs: object) -> object:
        nonlocal constructed
        constructed = True
        raise AssertionError("service construction must not follow a rejected parent marker")

    monkeypatch.setattr(
        "memorii.integrations.hermes_factory.build_provider_memory_service_from_env", should_not_construct
    )
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()

    with pytest.raises(LocalLevel2AuthorityError, match="local Level 2"):
        provider.initialize(
            "session:one",
            hermes_home=tmp_path,
            user_id="raw:user:one",
            agent_identity="profile:primary",
            platform="cli",
            agent_context="primary",
            agent_workspace="hermes",
            parent_session_id=parent_session_id,
        )

    assert constructed is False


def test_bridge_primary_cli_initialization_admits_a_completed_turn(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesApiClient
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import authorize_local_level2

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(
        OpenAIResponsesApiClient,
        "complete",
        lambda _client, **_kwargs: (
            '{"abstained":false,"candidates":[{'
            '"predicate_id":"project_owner",'
            '"assertion_quote":"Mars Venus 001 project owner is Ada.",'
            '"subject_quote":"Mars Venus 001",'
            '"predicate_anchor_quote":"owner",'
            '"value_quote":"Ada"}]}'
        ),
    )
    authorize_local_level2(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()

    provider.initialize(
        "session:one",
        hermes_home=tmp_path,
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
    )
    provider.sync_turn(
        "Mars Venus 001 project owner is Ada.",
        "I will remember that.",
        session_id="session:one",
        messages=[
            {
                "role": "user",
                "content": "Mars Venus 001 project owner is Ada.",
                "timestamp": "2026-09-24T21:00:00Z",
            },
            {
                "role": "assistant",
                "content": "I will remember that.",
                "timestamp": "2026-09-24T21:00:01Z",
            },
        ],
    )

    runtime = provider._completed_turn_runtime
    assert runtime is not None
    runtime.wait_for_idle()
    records = provider._provider._service._memory_plane.list_records()
    assert any(record.source_kind == "semantic_ingestion_source" for record in records)
    assert any(record.visibility.value == "runtime_context" for record in records)


def test_bridge_separates_equal_text_positions_and_redelivery_reuses_the_second_operation(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesApiClient
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    from memorii.integrations.hermes_local_authority import authorize_local_level2

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    calls = 0

    def response(_client: object, **_kwargs: object) -> str:
        nonlocal calls
        calls += 1
        return (
            '{"abstained":false,"candidates":[{'
            '"predicate_id":"project_owner",'
            '"assertion_quote":"Mars Venus 001 project owner is Ada.",'
            '"subject_quote":"Mars Venus 001",'
            '"predicate_anchor_quote":"owner",'
            '"value_quote":"Ada"}]}'
        )

    monkeypatch.setattr(OpenAIResponsesApiClient, "complete", response)
    authorize_local_level2(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    provider = bridge_module.MemoriiHermesMemoryProvider()
    provider.initialize(
        "session:one",
        hermes_home=tmp_path,
        user_id="raw:user:one",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
    )
    first_messages = [
        {
            "role": "user",
            "content": "Mars Venus 001 project owner is Ada.",
            "timestamp": "2026-09-24T21:00:00Z",
        },
        {
            "role": "assistant",
            "content": "I will remember that.",
            "timestamp": "2026-09-24T21:00:01Z",
        },
    ]
    later_messages = [
        *first_messages,
        {
            "role": "user",
            "content": "Mars Venus 001 project owner is Ada.",
            "timestamp": "2026-09-24T21:10:00Z",
        },
        {
            "role": "assistant",
            "content": "I will remember that.",
            "timestamp": "2026-09-24T21:10:01Z",
        },
    ]

    callback_times = iter((
        datetime(2026, 9, 24, 21, 5, tzinfo=UTC),
        datetime(2026, 9, 24, 21, 15, tzinfo=UTC),
        datetime(2026, 9, 24, 21, 25, tzinfo=UTC),
    ))

    class _CallbackClock:
        @classmethod
        def now(cls, timezone: object) -> datetime:
            assert timezone is UTC
            return next(callback_times)

    monkeypatch.setattr(bridge_module, "datetime", _CallbackClock)

    provider.sync_turn(
        "Mars Venus 001 project owner is Ada.",
        "I will remember that.",
        messages=first_messages,
    )
    runtime = provider._completed_turn_runtime
    assert runtime is not None
    runtime.wait_for_idle()

    authority_checks = 0
    require_current_authority = runtime._require_current_authority

    def count_current_authority() -> None:
        nonlocal authority_checks
        authority_checks += 1
        require_current_authority()

    runtime._require_current_authority = count_current_authority

    provider.sync_turn(
        "Mars Venus 001 project owner is Ada.",
        "I will remember that.",
        messages=later_messages,
    )
    runtime.wait_for_idle()
    provider.sync_turn(
        "Mars Venus 001 project owner is Ada.",
        "I will remember that.",
        messages=later_messages,
    )
    runtime.wait_for_idle()

    records = provider._provider._service._memory_plane.list_records()
    assert calls == 2
    assert authority_checks >= 2
    assert len([record for record in records if record.source_kind == "semantic_ingestion_source"]) == 4
    assert len([record for record in records if record.visibility.value == "runtime_context"]) == 2


def test_generic_authenticated_source_reaches_the_local_candidate_and_owner_path(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A non-Hermes envelope reaches the same core recurrence/candidate owner."""
    from memorii.core.semantic_ingestion.catalog_management import CatalogManagementRepository
    from memorii.core.semantic_ingestion.learned_relation import AgentLocalCatalogScope, LearnedRelationError
    from memorii.core.semantic_ingestion.structured_fact_read import StructuredFactReadRequest
    from memorii.integrations import hermes_factory
    from memorii.integrations.authenticated_source import AuthenticatedSourceSubmission
    from memorii.integrations.hermes_factory import (
        _canonical_agent_id,
        build_local_level2_authenticated_source_runtime,
    )
    from memorii.integrations.hermes_local_authority import (
        authorize_local_level2,
        authorize_local_structured_tool,
        local_operator_id,
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    def forbid_network(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("generic no-key ontology journey attempted network I/O")
    monkeypatch.setattr(socket, "getaddrinfo", forbid_network)
    monkeypatch.setattr(socket, "create_connection", forbid_network)
    monkeypatch.setattr(socket.socket, "connect", forbid_network)
    monkeypatch.setattr(socket.socket, "connect_ex", forbid_network)
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    exact_executor = hermes_factory._isolated_mentors_evaluation_cases
    execution_ids = []

    def transient_executor(proposal, *args):
        execution_ids.append(proposal.proposal_id)
        if len(execution_ids) == 1:
            raise OSError("isolated evaluation temporarily unavailable")
        return exact_executor(proposal, *args)

    monkeypatch.setattr(hermes_factory, "_isolated_mentors_evaluation_cases", transient_executor)
    context = SimpleNamespace(
        storage_root=tmp_path / "generic", hermes_home=tmp_path,
        session_id="generic:one", user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None,
    )
    runtime = build_local_level2_authenticated_source_runtime(context)
    installation_id = load_local_level2_authority(hermes_home=tmp_path)["installation_id"]
    assert isinstance(installation_id, str)
    # The generic fixture uses a separate test partition to compare both adapters.
    CatalogManagementRepository(
        runtime._adapter._service._memory_plane,
        partition_id=f"local:{installation_id}",
        scope=AgentLocalCatalogScope(
            principal_id=local_operator_id(installation_id),
            agent_id=_canonical_agent_id(context.agent_identity),
        ),
    ).set_state("enabled")
    results = []
    for ordinal, (session_id, sentence) in enumerate((
        ("generic:one", "Ada mentors Bea."),
        ("generic:two", "Cora mentors Dax."),
        ("generic:one", "Eve mentors Finn."),
        ("generic:two", "Gia mentors Hugo."),
    ), start=1):
        submission = AuthenticatedSourceSubmission(
            operation=ProviderOperation.CHAT_USER_TURN,
            content=sentence, operation_id=f"generic-mentors:{ordinal}",
            session_id=session_id, user_id="raw:user:one",
            timestamp=datetime(2026, 9, 27, ordinal, tzinfo=UTC),
        )
        results.append(runtime.submit(submission))
        if ordinal == 3:
            service = runtime._adapter._service
            first, = service._memory_plane.list_records(source_kind="learned_ontology_evaluation_result_v1")
            assert first.content["attempt"]["generation"] == 1
            assert first.content["evaluation"]["available"] is False
            first_proposal, = service._memory_plane.list_records(source_kind="learned_ontology_change_proposal_v1")
            assert first_proposal.content["proposal"]["lifecycle"] == "evaluation_unavailable"
            runtime.close()
            runtime = build_local_level2_authenticated_source_runtime(context)
            service = runtime._adapter._service
            assert service._memory_plane.get_record(first.memory_id) == first
            receipts = service._memory_plane.list_records(source_kind="learned_ontology_evaluation_result_v1")
            assert sorted((r.content["attempt"]["generation"], r.content["evaluation"]["available"]) for r in receipts) == [
                (1, False), (2, True),
            ]
            assert execution_ids == [first_proposal.memory_id] * 2
            assert runtime.lookup_learned_ontology_status()["active_version_digest"] is None
            assert not service._memory_plane.list_records(source_kind="learned_ontology_replay_operation_v1")
        if ordinal == 4:
            results.append(runtime.submit(submission))
    status = runtime.lookup_learned_ontology_status()
    assert status["candidate_count"] == 1, [item.model_dump(mode="json") for item in results]
    assert len(status["candidate_ids"]) == 1
    proposal_records = runtime._adapter._service._memory_plane.list_records(
        source_kind="learned_ontology_change_proposal_v1",
    )
    assert len(proposal_records) == 1
    assert proposal_records[0].content["proposal"]["lifecycle"] == "awaiting_decision"
    assert proposal_records[0].content["proposal"]["evidence"] == first_proposal.content["proposal"]["evidence"]
    assert execution_ids == [first_proposal.memory_id] * 2
    proposal_id = status["candidate_ids"][0]
    review = runtime.review_learned_candidate(proposal_id)
    assert [reference.model_dump(mode="json") for reference in review.evidence] == (
        first_proposal.content["proposal"]["evidence"]
    )
    runtime.approve_learned_candidate(proposal_id)
    activation = runtime.activate_learned_candidate(proposal_id)
    assert activation.status == "selected"
    selected = runtime.lookup_learned_ontology_status()
    assert selected["active_version_digest"] == activation.target_version_digest
    assert selected["replay_outcomes"] == {"committed": 3}
    claims = [
        record
        for record in runtime._adapter._service._memory_plane.list_records()
        if record.content.get("runtime_context_projection_kind")
        == "bootstrap_v3_claim_assertion"
        and record.content.get("claim_identity", {})
        .get("assertion_key_at_recording", {})
        .get("slot", {})
        .get("predicate_id")
        == "mentors"
    ]
    assert len(claims) == 3
    subject_id = claims[0].content["claim_identity"]["subject_assertion_ref"][
        "logical_entity_id_at_assertion"
    ]
    read_request = StructuredFactReadRequest(
        predicate_id="mentors",
        subject_entity_id=subject_id,
    )
    read = runtime.read_structured_facts(read_request)
    assert read.status == "ok" and len(read.items) == 1
    runtime.close()
    runtime = build_local_level2_authenticated_source_runtime(context)
    reopened = runtime.read_structured_facts(read_request)
    assert reopened == read
    assert runtime.lookup_learned_ontology_status() == selected

    before = selected
    with pytest.raises(LearnedRelationError):
        runtime.approve_learned_candidate("ocp_" + "0" * 64)
    assert runtime.lookup_learned_ontology_status() == before

    # The independently composed Hermes adapter receives the same source
    # evidence. Both adapters leave proposal/version identity to core.
    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    hermes = None
    for ordinal, (session_id, sentence) in enumerate((
        ("generic:one", "Ada mentors Bea."),
        ("generic:two", "Cora mentors Dax."),
        ("generic:one", "Eve mentors Finn."),
    ), start=1):
        hermes = bridge_module.MemoriiHermesMemoryProvider()
        hermes.initialize(
            session_id, hermes_home=tmp_path, user_id="raw:user:one",
            agent_identity="profile:primary", platform="cli", agent_context="primary",
            agent_workspace="hermes",
        )
        if ordinal == 1:
            local_catalog_management(hermes_home=tmp_path, state="enabled")
        # Coverage observation happens at the public authenticated capture
        # boundary. A fresh host instance per retained turn also proves restart
        # recovery without creating overlapping live tool handles.
        hermes.on_turn_start(ordinal, sentence)
        if ordinal < 3:
            hermes.shutdown()
    assert hermes is not None
    hermes_status = hermes.lookup_learned_ontology_status()
    assert hermes_status["candidate_ids"] == (proposal_id,)
    hermes.approve_learned_candidate(proposal_id)
    hermes_activation = hermes.activate_learned_candidate(proposal_id)
    assert hermes_activation.target_version_digest == activation.target_version_digest
    hermes.shutdown()
    runtime.close()


def test_dual_binding_discovery_recovers_and_counts_only_independent_user_sources(
    bridge_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.core.semantic_ingestion.coverage_observation import CoverageObservationRepository, CoverageSourceSpan
    from memorii.core.semantic_ingestion.coverage_observer import CoverageDiscoveryStatus, LocalDirectRelationObserver
    from memorii.core.semantic_ingestion.learned_relation import (
        LearnedRelationAuthoringRequest,
        LearnedRelationError,
        RelationDeclaration,
    )
    from memorii.core.semantic_ingestion.structured_fact_read import StructuredFactReadRequest
    from memorii.core.storage_administration.suppression_journal import (
        SuppressionCoordinate,
        SuppressionRecord,
        write_suppression_record,
    )
    from memorii.integrations.authenticated_source import AuthenticatedSourceSubmission
    from memorii.integrations.hermes_factory import (
        build_local_level2_authenticated_source_runtime,
        build_local_level2_runtime_binding,
    )
    from memorii.integrations.hermes_local_authority import authorize_local_level2, authorize_local_structured_tool

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def deny_network(*_args: object, **_kwargs: object) -> None:
        pytest.fail("local coverage discovery attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", deny_network)
    monkeypatch.setattr(socket.socket, "connect", deny_network)
    monkeypatch.setattr(socket.socket, "connect_ex", deny_network)
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    monkeypatch.setattr(
        bridge_module.importlib.metadata,
        "entry_points",
        lambda *, group: (_FactoryEntryPoint(build_local_level2_runtime_binding),),
    )
    storage_root = tmp_path / "memorii"
    identity = dict(
        hermes_home=tmp_path, user_id="raw:user:one", agent_identity="profile:primary",
        platform="cli", agent_context="primary", agent_workspace="hermes",
    )
    context = SimpleNamespace(
        **identity, storage_root=storage_root, session_id="generic:discovery", parent_session_id=None,
    )
    first = "Avery job-shadows Morgan."
    second = "Casey job-shadows Robin."
    copy = "Robin job-shadows Casey."
    third = "Devin job-shadows Riley."
    generic = build_local_level2_authenticated_source_runtime(context)
    hermes = None

    def submit(text: str, delivery: str, operation: ProviderOperation = ProviderOperation.CHAT_USER_TURN) -> None:
        generic.submit(AuthenticatedSourceSubmission(
            operation=operation, content=text, operation_id=delivery,
            session_id=context.session_id, user_id=context.user_id,
            timestamp=datetime(2026, 9, 27, tzinfo=UTC),
        ))

    def discovery(host) -> CoverageDiscoveryStatus:
        return CoverageDiscoveryStatus.model_validate(host.lookup_learned_ontology_status()["discovery"])

    def counts(host) -> tuple[int, int, bool]:
        group, = discovery(host).groups
        assert group.signature.normalized_relation_meaning == "job_shadows"
        return group.independent_lineage_count, group.distinct_session_count, group.proposal_eligible

    def complete(provider, user: str, assistant: str, *, repeat: bool = False, parent: str = "") -> None:
        finished_at = datetime.now(UTC).isoformat()
        messages = [
            {"role": "user", "content": user, "timestamp": finished_at},
            {"role": "assistant", "content": assistant, "timestamp": finished_at},
        ]
        for _ in range(2 if repeat else 1):
            provider.sync_turn(user, assistant, messages=messages, parent_session_id=parent)
            provider._completed_turn_runtime.wait_for_idle()

    try:
        plane = generic._adapter._service._memory_plane
        repository = CoverageObservationRepository(plane)
        submit(first, "discovery-first")
        pending, = repository.all()
        assert discovery(generic).observations[0].exclusion_reason == "no_capability"
        assert discovery(generic).groups == ()
        generic.close()
        local_catalog_management(hermes_home=tmp_path, state="enabled")

        execute = LocalDirectRelationObserver.observe
        outage = []

        def unavailable_once(self, request):
            if request.source_text == first and not outage:
                outage.append(request.source_text)
                raise OSError("observer temporarily unavailable")
            return execute(self, request)

        monkeypatch.setattr(LocalDirectRelationObserver, "observe", unavailable_once)
        generic = build_local_level2_authenticated_source_runtime(context)
        assert discovery(generic).observations[0].exclusion_reason == "observer_unavailable"
        assert discovery(generic).groups == ()
        assert repository.load(pending.observation_id) == pending
        generic.close()

        hermes = bridge_module.MemoriiHermesMemoryProvider()
        hermes.initialize("native:direct", **identity)
        assert counts(hermes) == (1, 1, False)
        recovered, = discovery(hermes).observations
        assert recovered.attempt_count == 2 and recovered.observation_id != pending.observation_id
        assert repository.load(pending.observation_id) == pending
        hermes.on_turn_start(1, second)
        assert counts(hermes) == (2, 2, False)
        live_count = len(repository.all())
        complete(hermes, second, "Assistant job-shadows Ren.")
        assert len(repository.all()) == live_count
        hermes.on_delegation("Restate the source", copy, child_session_id="native:forwarded")
        hermes.on_session_switch("native:forwarded")
        hermes.on_turn_start(1, copy, parent_session_id="native:direct", parent_turn_number=1)
        complete(hermes, copy, "Noted.")
        assert counts(hermes) == (2, 2, False)

        hermes.on_session_switch("native:uncertain")
        unrelated = "Summarize the meeting."
        hermes.on_turn_start(1, unrelated)
        complete(hermes, unrelated, "Noted.")
        forwarded_sync = "Alex job-shadows Cameron."
        hermes.on_delegation("Restate the source", forwarded_sync, child_session_id="native:forwarded-sync")
        hermes.on_session_switch("native:forwarded-sync")
        complete(hermes, forwarded_sync, "Noted.", repeat=True)
        assert counts(hermes) == (2, 2, False)
        hermes.on_session_switch("native:uncertain")
        fabricated = "Blair job-shadows Pat."
        hermes.on_delegation("Restate the source", fabricated, child_session_id="native:derived")
        hermes.on_session_switch("native:derived")
        hermes.on_turn_start(1, fabricated, parent_session_id="native:uncertain", parent_turn_number=1)
        complete(hermes, fabricated, "Noted.")
        assert counts(hermes) == (2, 2, False)

        hermes.on_session_switch("native:unverified-capture")
        unverified = "Logan job-shadows Terry."
        hermes.on_turn_start(1, unverified, parent_session_id="native:uncertain", parent_turn_number=1)
        complete(hermes, unverified, "Noted.")
        hermes.on_session_switch("native:unverified-sync")
        complete(hermes, "Nico job-shadows Parker.", "Noted.", parent="native:uncertain")
        assert counts(hermes) == (2, 2, False)
        relation = RelationDeclaration(
            relation_id="job_shadows", description="A person observes another person's work through job shadowing.",
        )
        for ineligible in (copy, forwarded_sync, unverified):
            (observation,) = [row for row in repository.all() if plane.get_record(row.source_id).text == ineligible]
            with pytest.raises(LearnedRelationError, match="authorized retained assertion"):
                hermes.author_learned_relation(LearnedRelationAuthoringRequest(
                    parent_version_digest=pending.catalog_digest, relation=relation,
                    source_id=observation.source_id, source_span=CoverageSourceSpan(start=0, end=len(ineligible)),
                ))

        generic = build_local_level2_authenticated_source_runtime(context)
        submit(first, "discovery-copy")
        submit(first, "discovery-copy")
        assert counts(generic) == (2, 2, False)
        assert sum(item.exclusion_reason == "duplicate_lineage" for item in discovery(generic).observations) == 4
        submit("Assistant job-shadows Bev.", "discovery-assistant", ProviderOperation.CHAT_ASSISTANT_TURN)
        submit('"Avery job-shadows Morgan."', "discovery-quoted")
        submit("Avery job-shadows Morgan?", "discovery-question")
        submit("Avery job-shadows Avery.", "discovery-ambiguous")
        submit("Atlas owner is Ada.", "discovery-packaged")
        assert counts(generic) == (2, 2, False)
        submit("Quinn job-shadows Sasha.", "discovery-held-out-pair")
        assert counts(generic) == (3, 2, True)
        assert generic.lookup_learned_ontology_status()["candidate_count"] == 0

        hermes.on_session_switch("native:sync-only")
        complete(hermes, third, "Only the user turn counts.", repeat=True)
        assert counts(hermes) == (4, 3, True)
        assert discovery(generic) == discovery(hermes)
        assert outage == [first]
        assert len(repository.all()) == 16

        before = plane.read_snapshot()[0]
        state = discovery(hermes)
        for content in (first, second, copy, third, "native:", "generic:", "semantic_ingestion:source:"):
            assert content not in state.model_dump_json()
        assert plane.read_snapshot()[0] == before
        no_scope = hermes._provider._service.read_local_ontology_discovery(
            tenant_partition_id="foreign", principal_id=hermes._absent_author_id,
            agent_id=hermes._completed_turn_runtime._authenticated_agent_id,
        )
        assert no_scope.groups == () and no_scope.observations == ()
        (proposal_id,) = generic.lookup_learned_ontology_status()["candidate_ids"]
        review = hermes.review_learned_candidate(proposal_id)
        assert review == generic.review_learned_candidate(proposal_id)
        assert review.relation is not None and review.relation.relation_id == "job_shadows"
        assert review.parent_version_digest == pending.catalog_digest
        assert review.lifecycle == "awaiting_decision"
        assert len(review.evidence) == 3
        assert {plane.get_record(ref.source_id).text for ref in review.evidence} == {first, second, third}
        assert review.evaluation is not None and review.evaluation.passes
        assert all(not plane.list_records(source_kind=kind) for kind in (
            "learned_ontology_catalog_pointer_v1",
            "learned_ontology_replay_operation_v1",
        ))
        for record in plane.list_records():
            slot = record.content.get("claim_identity", {}).get("assertion_key_at_recording", {}).get("slot", {})
            assert slot.get("predicate_id") != "job_shadows"

        assert generic.approve_learned_candidate(proposal_id).lifecycle == "approved_for_activation"
        activation = hermes.activate_learned_candidate(proposal_id)
        assert activation.status == "selected"
        assert generic.lookup_learned_ontology_status()["replay_outcomes"] == {"committed": 2, "revoked": 1}
        replay_by_source = {
            plane.get_record(record.content["source_id"]).text: record.content["outcome"]
            for record in plane.list_records(source_kind="learned_ontology_replay_operation_v1")
        }
        assert replay_by_source == {first: "committed", second: "revoked", third: "committed"}
        _, records = plane.read_snapshot()
        claims = [
            record for record in records
            if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
            and record.content.get("claim_identity", {}).get("assertion_key_at_recording", {})
            .get("slot", {}).get("predicate_id") == "job_shadows"
        ]
        claims_by_source = {plane.get_record(claim.content["source_id"]).text: claim for claim in claims}
        assert set(claims_by_source) == {first, third}
        opt_in = _catalog_read_opt_in(tmp_path, user_id=context.user_id, projection=claims_by_source[first], records=records)
        native_opt_in = _catalog_read_opt_in(
            tmp_path, user_id=context.user_id, projection=claims_by_source[third], records=records,
        )
        if native_opt_in.rows != opt_in.rows:
            opt_in = replace(opt_in, rows=opt_in.rows + native_opt_in.rows)
        active_opt_in = opt_in

        def current_opt_in() -> CatalogReadOptIn:
            return active_opt_in

        context.catalog_read_opt_in = current_opt_in
        generic.close()
        generic = build_local_level2_authenticated_source_runtime(context)
        hermes.shutdown()
        hermes = bridge_module.MemoriiHermesMemoryProvider()
        hermes.initialize("native:job-shadow-recall", **identity, catalog_read_opt_in=current_opt_in)
        hosts = (hermes, generic)
        for host in hosts:
            inspection = host.inspect_catalog_relation({"kind": "predicate_id", "predicate_id": "job_shadows"})
            assert inspection.status == "matched"
            assert inspection.catalog_version_digest == activation.target_version_digest
            (descriptor,) = inspection.relations
            assert descriptor.read_direction == "forward_only"
        diagnosis_by_source = {}
        for source_text, claim in claims_by_source.items():
            identity_at_assertion = claim.content["claim_identity"]
            subject_id = identity_at_assertion["subject_assertion_ref"]["logical_entity_id_at_assertion"]
            object_id = identity_at_assertion["object_assertion_ref"]["logical_entity_id_at_assertion"]
            read_request = StructuredFactReadRequest(predicate_id="job_shadows", subject_entity_id=subject_id)
            diagnosis_request = {
                "kind": "exact", "predicate_id": "job_shadows", "subject_entity_id": subject_id,
                "expected_catalog_version_digest": activation.target_version_digest,
            }
            diagnosis_by_source[source_text] = diagnosis_request
            for host in hosts:
                recall = host.diagnose_structured_recall(diagnosis_request)
                assert recall.status == "found"
                (item,) = recall.items
                assert (item.predicate_id, item.subject_entity_id, item.object_value, item.derived_direction) == (
                    "job_shadows", subject_id, object_id, "forward",
                )
                assert host.read_structured_facts(read_request).items == recall.items
        revoked, = [row for row in repository.all() if plane.get_record(row.source_id).text == third]
        write_suppression_record(storage_root / "control", SuppressionRecord(
            suppression_id="1" * 64, plan_digest="2" * 64, closure_digest="3" * 64,
            scope_note="discovery source", applied_at_unix=1,
            suppressed=(SuppressionCoordinate(coordinate_kind="source", coordinate_id=revoked.source_id),),
        ))
        assert counts(hermes) == (3, 2, True)
        assert discovery(generic) == discovery(hermes)
        assert not any(item.observation_id == revoked.observation_id for item in discovery(generic).observations)
        for host in hosts:
            withheld = host.diagnose_structured_recall(diagnosis_by_source[third])
            assert withheld.status != "found"
            assert withheld.items == ()
            assert host.diagnose_structured_recall(diagnosis_by_source[first]).status == "found"
            assert host.read_structured_facts(StructuredFactReadRequest(
                predicate_id="job_shadows", subject_entity_id=diagnosis_by_source[third]["subject_entity_id"],
            )).items == ()
        active_opt_in = replace(opt_in, user_id="raw:user:other")
        for host in hosts:
            assert host.diagnose_structured_recall(diagnosis_by_source[first]).status == "denied"
    finally:
        if hermes is not None:
            hermes.shutdown()
        generic.close()


def test_owner_authors_job_shadowing_without_discovery_or_model_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bridge_module,
) -> None:
    from memorii.core.semantic_ingestion.coverage_observation import CoverageObservationRepository, CoverageSourceSpan
    from memorii.core.semantic_ingestion.learned_entity_subtype import (
        EntitySubtypeDeclaration,
        LearnedEntitySubtypeAuthoringRequest,
        subtype_registry_digest,
    )
    from memorii.core.semantic_ingestion.learned_relation import (
        LearnedRelationAuthoringRequest,
        LearnedRelationError,
        RelationDeclaration,
    )
    from memorii.core.semantic_ingestion.structured_fact_read import StructuredFactReadRequest
    from memorii.integrations.authenticated_source import AuthenticatedSourceSubmission
    from memorii.integrations.hermes_factory import build_local_level2_authenticated_source_runtime
    from memorii.integrations.hermes_local_authority import authorize_local_level2, authorize_local_structured_tool

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def deny_network(*_args: object, **_kwargs: object) -> None:
        pytest.fail("owner authoring attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", deny_network)
    monkeypatch.setattr(socket.socket, "connect", deny_network)
    monkeypatch.setattr(socket.socket, "connect_ex", deny_network)
    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    context = SimpleNamespace(
        hermes_home=tmp_path, storage_root=tmp_path / "memorii", user_id="raw:user:one",
        agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", session_id="manual:job-shadowing", parent_session_id=None,
    )
    runtime = build_local_level2_authenticated_source_runtime(context, enable_ontology_observer=False)
    try:
        local_catalog_management(hermes_home=tmp_path, state="enabled")
        plane = runtime._adapter._service._memory_plane
        repository = CoverageObservationRepository(plane)

        def submit(text: str, operation: ProviderOperation = ProviderOperation.CHAT_USER_TURN) -> str:
            result = runtime.submit(AuthenticatedSourceSubmission(
                operation=operation, content=text, operation_id=f"authored:{text}", session_id=context.session_id,
                user_id=context.user_id, timestamp=datetime(2026, 9, 27, tzinfo=UTC),
            ))
            source_id, = result.transcript_ids
            return source_id

        sentence = "Jordan job-shadows Avery."
        source = submit(sentence)
        (retained,) = [item for item in repository.all() if item.source_id == source]
        relation = RelationDeclaration(
            relation_id="job_shadows", description="A person observes another person's work through job shadowing.",
        )
        request = LearnedRelationAuthoringRequest(
            parent_version_digest=retained.catalog_digest, relation=relation, source_id=source,
            source_span=CoverageSourceSpan(start=0, end=len(sentence)),
        )
        assert runtime.lookup_learned_ontology_status()["candidate_count"] == 0
        assert runtime.lookup_learned_ontology_status()["discovery"]["groups"] == []
        assistant = "Bailey job-shadows Jamie."
        overlap = "Quinn job-shadows Sasha."
        wrong_sources = (
            request.model_copy(update={"source_span": CoverageSourceSpan(start=1, end=len(sentence))}),
            request.model_copy(update={"parent_version_digest": "0" * 64}),
            request.model_copy(update={
                "source_id": submit(assistant, ProviderOperation.CHAT_ASSISTANT_TURN),
                "source_span": CoverageSourceSpan(start=0, end=len(assistant)),
            }),
            request.model_copy(update={
                "source_id": submit(overlap), "source_span": CoverageSourceSpan(start=0, end=len(overlap)),
            }),
        )
        for invalid in wrong_sources:
            with pytest.raises(LearnedRelationError, match="authorized retained assertion"):
                runtime.author_learned_relation(invalid)
        assert runtime.lookup_learned_ontology_status()["candidate_count"] == 0

        authored = runtime.author_learned_relation(request)
        assert authored.lifecycle == "awaiting_decision"
        review = runtime.review_learned_candidate(authored.proposal_id)
        assert review.relation == relation
        assert review.parent_version_digest == retained.catalog_digest
        assert tuple(item.source_id for item in review.evidence) == (source,)
        assert review.evaluation is not None and review.evaluation.passes
        evaluated = review.evaluation.case_outcomes
        assert len(evaluated) == 9
        (reported,) = [item for item in evaluated if item.case_id == "reported-claim"]
        assert reported.parent_status in {"denied", "abstained"}
        assert reported.candidate_status in {"denied", "abstained"}
        assert sum(item.candidate_read_status == "read" for item in evaluated) == 3
        assert runtime.lookup_learned_ontology_status()["active_version_digest"] is None
        attempts = plane.list_records(source_kind="learned_ontology_evaluation_result_v1")
        assert len(attempts) == 1
        assert runtime.author_learned_relation(request) == authored
        assert plane.list_records(source_kind="learned_ontology_evaluation_result_v1") == attempts

        runtime.approve_learned_candidate(authored.proposal_id)
        activation = runtime.activate_learned_candidate(authored.proposal_id)
        assert activation.status == "selected"
        assert runtime.lookup_learned_ontology_status()["replay_outcomes"] == {"committed": 1}
        (_, records) = plane.read_snapshot()
        (claim,) = [
            record for record in records
            if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
            and record.content.get("claim_identity", {}).get("assertion_key_at_recording", {})
            .get("slot", {}).get("predicate_id") == "job_shadows"
        ]
        subject_id = claim.content["claim_identity"]["subject_assertion_ref"]["logical_entity_id_at_assertion"]
        read = StructuredFactReadRequest(predicate_id="job_shadows", subject_entity_id=subject_id)
        response = runtime.read_structured_facts(read)
        assert response.status == "ok"
        (item,) = response.items
        assert (item.predicate_id, item.subject_entity_id, item.derived_direction) == (
            "job_shadows", subject_id, "forward",
        )
        runtime.close()
        runtime = build_local_level2_authenticated_source_runtime(context, enable_ontology_observer=False)
        assert runtime.read_structured_facts(read) == response
        assert runtime.review_learned_candidate(authored.proposal_id).owner_decision == "approved"
        replay = plane.list_records(source_kind="learned_ontology_replay_operation_v1")
        assert len(replay) == 1
        assert runtime.activate_learned_candidate(authored.proposal_id) == activation
        assert plane.list_records(source_kind="learned_ontology_replay_operation_v1") == replay

        # Learn a new type inside the real, already selected relation overlay.
        # Both held-out arms commit ordinary reporting lines. Only the new
        # candidate can release the distinguished type on the same Person fact.
        subtype = EntitySubtypeDeclaration()
        subtype_sentence = "Staff engineer Ada reports to Bob."
        subtype_source = submit(subtype_sentence)
        subtype_request = LearnedEntitySubtypeAuthoringRequest(
            parent_version_digest=activation.target_version_digest,
            entity_type=subtype, source_id=subtype_source,
            source_span=CoverageSourceSpan(start=0, end=len(subtype_sentence)),
        )
        with pytest.raises(LearnedRelationError, match="authorized retained assertion"):
            runtime.author_learned_entity_subtype(
                subtype_request.model_copy(update={"parent_version_digest": retained.catalog_digest}),
            )
        forwarded_text = "Staff engineer Joan reports to Blake."
        assistant_source = submit(forwarded_text, ProviderOperation.CHAT_ASSISTANT_TURN)
        with pytest.raises(LearnedRelationError, match="authorized retained assertion"):
            runtime.author_learned_entity_subtype(subtype_request.model_copy(update={
                "source_id": assistant_source,
                "source_span": CoverageSourceSpan(start=0, end=len(forwarded_text)),
            }))
        candidate = runtime.author_learned_entity_subtype(subtype_request)
        assert candidate.lifecycle == "awaiting_decision"
        subtype_review = runtime.review_learned_candidate(candidate.proposal_id)
        assert subtype_review.entity_type == subtype and subtype_review.relation is None
        assert subtype_review.parent_version_digest == activation.target_version_digest
        assert subtype_review.evaluation is not None and subtype_review.evaluation.passes
        assert len(subtype_review.evaluation.case_outcomes) == 10
        assert [case.parent_status for case in subtype_review.evaluation.case_outcomes[:4]] == ["read"] * 4
        assert [case.candidate_status for case in subtype_review.evaluation.case_outcomes[:4]] == ["committed"] * 4
        assert runtime.lookup_learned_ontology_status()["active_version_digest"] == activation.target_version_digest
        with pytest.raises(LearnedRelationError, match="has not been approved"):
            runtime.activate_learned_candidate(candidate.proposal_id)
        assert plane.list_records(source_kind="learned_ontology_replay_operation_v1") == replay
        runtime.approve_learned_candidate(candidate.proposal_id)
        selected = runtime.activate_learned_candidate(candidate.proposal_id)
        assert selected.status == "selected"
        (_, records) = plane.read_snapshot()
        subtype_claim, = (
            record for record in records
            if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
            and record.content.get("source_id") == subtype_source
        )
        identity = subtype_claim.content["claim_identity"]
        subtype_subject_id = identity["subject_assertion_ref"]["logical_entity_id_at_assertion"]
        object_id = identity["object_assertion_ref"]["logical_entity_id_at_assertion"]
        subtype_read = StructuredFactReadRequest(predicate_id="reports_to", subject_entity_id=subtype_subject_id)
        classified = runtime.read_structured_facts(subtype_read)
        assert classified.status == "ok"
        (item,) = classified.items
        assert (item.predicate_id, item.subject_entity_id, item.object_value) == (
            "reports_to", subtype_subject_id, object_id,
        )
        assert item.catalog_version_digest == selected.target_version_digest
        assert item.subject_subtype is not None
        assert item.subject_subtype.type_id == "StaffEngineer"
        assert item.subject_subtype.type_registry_digest == subtype_registry_digest(subtype)
        assert runtime.read_structured_facts(read) == response

        active_opt_in = _catalog_read_opt_in(
            tmp_path, user_id=context.user_id, projection=subtype_claim, records=records,
        )

        def current_opt_in() -> CatalogReadOptIn:
            return active_opt_in

        runtime.close()
        context.catalog_read_opt_in = current_opt_in
        runtime = build_local_level2_authenticated_source_runtime(context, enable_ontology_observer=False)
        native = bridge_module.MemoriiHermesMemoryProvider()
        native.initialize(
            "manual:entity-subtype", hermes_home=tmp_path, user_id=context.user_id,
            agent_identity=context.agent_identity, platform=context.platform,
            agent_context=context.agent_context, agent_workspace=context.agent_workspace,
            catalog_read_opt_in=current_opt_in,
        )
        try:
            exact = {"kind": "exact", "predicate_id": "reports_to", "subject_entity_id": subtype_subject_id}
            for host in (runtime, native):
                recall = host.diagnose_structured_recall(exact)
                assert recall.status == "found"
                assert recall.items == classified.items
            good_opt_in = active_opt_in
            active_opt_in = replace(active_opt_in, agent_id="profile:peer")
            for host in (runtime, native):
                assert host.diagnose_structured_recall(exact).status == "denied"
            active_opt_in = good_opt_in

            after_select = plane.list_records(source_kind="learned_ontology_replay_operation_v1")
            assert len(after_select) == 2
            assert runtime.activate_learned_candidate(candidate.proposal_id) == selected
            assert plane.list_records(source_kind="learned_ontology_replay_operation_v1") == after_select
            rollback = runtime.select_prior_learned_version(activation.target_version_digest)
            assert rollback.status == "selected"
            for host in (runtime, native):
                assert host.diagnose_structured_recall(exact).items == classified.items
            assert runtime.read_structured_facts(subtype_read.model_copy(update={"view": "history"})).items == classified.items
            assert runtime.read_structured_facts(read) == response
        finally:
            native.shutdown()
    finally:
        runtime.close()

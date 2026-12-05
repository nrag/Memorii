"""Installed Hermes recovery across independently budgeted source segments."""

from __future__ import annotations

import os
import shutil
import sys
from copy import deepcopy
from datetime import UTC, datetime
from importlib.metadata import entry_points
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from memorii.core.semantic_ingestion.luna_project_assertion_transport import LunaResponsesSdkError
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    RECOVERY_DISPATCH_PROGRESS_FIELD,
    LunaRecoveryDispatchBatch,
    validate_luna_recovery_publication,
)
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.integrations.hermes_local_authority import authorize_local_level2, authorize_local_luna_stanza


def test_independent_segment_fallback_budgets_and_source_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assets = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    if assets is None:
        pytest.skip("requires pinned Stanza assets")
    source = "The handoff happened. The owner of the Saffron Quay project is Tessa Park. The meeting ended."
    requests = []

    def create(**kwargs):
        requests.append(kwargs["input"][1]["content"][0]["text"])
        raise LunaResponsesSdkError("controlled retryable failure", status_code=503)

    sdk = ModuleType("openai")
    sdk.OpenAI = lambda **kwargs: SimpleNamespace(responses=SimpleNamespace(create=create))
    sdk.OpenAIError = LunaResponsesSdkError
    monkeypatch.setitem(sys.modules, "openai", sdk)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-key")
    authorize_local_level2(hermes_home=tmp_path)
    for item in LunaStanzaAssetInventory.pinned().files:
        target = tmp_path / "memorii" / "luna-stanza-assets" / item.path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(assets) / item.path, target)
    authorize_local_luna_stanza(hermes_home=tmp_path, model_release_sha256="a" * 64)
    context = SimpleNamespace(
        storage_root=tmp_path / "memorii", hermes_home=tmp_path, session_id="session:multi",
        user_id="user:test", agent_identity="profile:primary", platform="cli",
        agent_context="primary", agent_workspace="hermes", parent_session_id=None,
    )
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(context, enable_ontology_observer=False)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(
            user_content=source, assistant_content="Understood.",
            messages=[
                {"role": "user", "content": source, "timestamp": "2026-09-24T20:00:00Z"},
                {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"},
            ],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id,
            received_at=datetime.now(UTC),
        )
        runtime.wait_for_idle(timeout=120)
        assert len(requests) == 9
        assert all(value != source and value.strip() in source for value in requests)
        assert sorted({value.strip() for value in requests}) == sorted([
            "The handoff happened.", "The owner of the Saffron Quay project is Tessa Park.", "The meeting ended.",
        ])
        indexes = [r.content for r in binding.service._memory_plane.list_records(
            source_kind="semantic_ingestion_bootstrap_v3_recovery_index"
        ) if r.content.get("state") == "found"]
        index, = indexes
        replay = binding.service._semantic_atomic_store.reload_bootstrap_recovery_replay_v3(
            recovery_key_digest=index["recovery_key_digest"],
        )
        assert replay is not None
        payload = replay.source_normalization_request.proposal_run.proposal_payload
        journal = validate_luna_recovery_publication(index[RECOVERY_DISPATCH_PROGRESS_FIELD], payload)
        assert isinstance(journal, LunaRecoveryDispatchBatch)
        assert len(journal.segments) == 3
        assert all(progress.dispatches == ("retryable_failure",) * 3 for progress in journal.segments)
        assert [progress.proposal.origin for progress in journal.segments].count("stanza") == 1
        substituted = deepcopy(index[RECOVERY_DISPATCH_PROGRESS_FIELD])
        substituted["segments"][0]["dispatches"][0] = "rejected"
        with pytest.raises(ValueError):
            validate_luna_recovery_publication(substituted, payload)
        claims = [item for item in binding.service._semantic_atomic_store.semantic_replay_state().materialized_records
                  if item.record_kind == "claim_assertion"]
        assert len(claims) == 1
    finally:
        runtime.close(timeout=30)
    reopened = factory.load()(context, enable_ontology_observer=False)
    assert reopened.completed_turn_runtime is not None
    try:
        reopened.completed_turn_runtime.wait_for_idle(timeout=60)
        assert "Saffron Quay" in reopened.completed_turn_runtime.prefetch(
            query="Who owns Saffron Quay?", session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC),
        )
        assert len(requests) == 9
    finally:
        reopened.completed_turn_runtime.close(timeout=30)

"""Installed Luna facts require independent source-derived corroboration."""

from __future__ import annotations

import os
import shutil
import sys
from datetime import UTC, datetime
from importlib.metadata import entry_points
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from memorii.core.semantic_ingestion.luna_project_assertion_transport import LunaResponsesSdkError
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.integrations.hermes_local_authority import authorize_local_level2, authorize_local_luna_stanza


@pytest.mark.parametrize(
    ("source", "project", "owner", "anchor", "expected_claims"),
    [
        ("Ada does not own Atlas project.", "Atlas", "Ada", "own", 0),
        ("The owner of the Saffron Quay project is Tessa Park.", "Saffron Quay", "Tessa Park", "owner", 1),
        ("The owner of the Saffron Quay project is Tessa Park.", "Saffron Quay project", "Tessa Park", "owner", 1),
    ],
)
def test_installed_writer_requires_source_derived_role_and_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str, project: str, owner: str,
    anchor: str, expected_claims: int,
) -> None:
    assets = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    if not assets:
        pytest.skip("requires the verified English Stanza model inventory")
    import json

    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            status="completed", model="gpt-6-luna", output=[],
            output_text=json.dumps({"abstained": False, "candidates": [{
                "predicate_id": "project_owner", "assertion_quote": source.rstrip("."),
                "subject_quote": project, "predicate_anchor_quote": anchor, "value_quote": owner,
            }]}),
        )

    sdk = ModuleType("openai")
    sdk.OpenAI = lambda **_kwargs: SimpleNamespace(responses=SimpleNamespace(create=create))
    sdk.OpenAIError = LunaResponsesSdkError
    monkeypatch.setitem(sys.modules, "openai", sdk)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test")
    authorize_local_level2(hermes_home=tmp_path)
    asset_root = tmp_path / "memorii" / "luna-stanza-assets"
    for item in LunaStanzaAssetInventory.pinned().files:
        destination = asset_root / item.path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(assets) / item.path, destination)
    authorize_local_luna_stanza(hermes_home=tmp_path, model_release_sha256="a" * 64)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    context = SimpleNamespace(
        storage_root=tmp_path / "memorii", hermes_home=tmp_path, session_id="session:corroboration",
        user_id="user:ada", agent_identity="profile:primary", platform="cli",
        agent_context="primary", agent_workspace="hermes", parent_session_id=None,
    )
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
        runtime.wait_for_idle(timeout=90)
        claims = [
            item for item in binding.service._semantic_atomic_store.semantic_replay_state().materialized_records
            if item.record_kind == "claim_assertion"
        ]
        assert len(calls) == 1
        assert len(claims) == expected_claims
    finally:
        runtime.close(timeout=20)

import json
import os
import shutil
import sys
from datetime import UTC, datetime
from importlib.metadata import entry_points
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace

from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaResponsesSdkError,
)
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    authorize_local_luna_stanza,
)

text = "Ada does not own Atlas project."
calls = []


def create(**kw):
    calls.append(1)
    return SimpleNamespace(
        status="completed",
        model="gpt-6-luna",
        output=[],
        output_text=json.dumps(
            {
                "abstained": False,
                "candidates": [
                    {
                        "predicate_id": "project_owner",
                        "assertion_quote": text,
                        "subject_quote": "Atlas",
                        "predicate_anchor_quote": "own",
                        "value_quote": "Ada",
                    }
                ],
            }
        ),
    )


fake = ModuleType("openai")
fake.OpenAI = lambda **kwargs: SimpleNamespace(responses=SimpleNamespace(create=create))
fake.OpenAIError = LunaResponsesSdkError
sys.modules["openai"] = fake
os.environ["OPENAI_API_KEY"] = "controlled-test"
with TemporaryDirectory() as temp:
    home = Path(temp)
    authorize_local_level2(hermes_home=home)
    for item in LunaStanzaAssetInventory.pinned().files:
        target = home / "memorii" / "luna-stanza-assets" / item.path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path("/tmp/memorii-assets/stanza") / item.path, target)
    authorize_local_luna_stanza(hermes_home=home, model_release_sha256="a" * 64)
    context = SimpleNamespace(
        storage_root=home / "memorii",
        hermes_home=home,
        session_id="session:negative",
        user_id="user:test",
        agent_identity="profile:primary",
        platform="cli",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
    )
    (factory,) = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(context, enable_ontology_observer=False)
    runtime = binding.completed_turn_runtime
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(
            user_content=text,
            assistant_content="Understood.",
            messages=[
                {"role": "user", "content": text, "timestamp": "2026-09-24T20:00:00Z"},
                {
                    "role": "assistant",
                    "content": "Understood.",
                    "timestamp": "2026-09-24T20:00:01Z",
                },
            ],
            session_id=context.session_id,
            authenticated_author_id=binding.absent_author_id,
            received_at=datetime.now(UTC),
        )
        runtime.wait_for_idle(timeout=60)
        claims = [
            item.record
            for item in binding.service._semantic_atomic_store.semantic_replay_state().materialized_records
            if item.record_kind == "claim_assertion"
        ]
        print("provider_calls", len(calls), "committed_claims", len(claims))
        assert len(calls) == 1 and len(claims) == 1
        identity = claims[0].claim_identity
        assert (
            identity is not None
            and identity.assertion_key_at_recording.slot.predicate_id == "project_owner"
        )
        print("Reproduced: negated ownership source committed one positive owner claim")
    finally:
        runtime.close(timeout=30)

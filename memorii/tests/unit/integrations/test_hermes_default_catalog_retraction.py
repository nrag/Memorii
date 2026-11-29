"""Exact withdrawal evidence on the managed Hermes structured tool."""

from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.semantic_ingestion.contracts import ProviderRetraction
from memorii.core.semantic_ingestion.default_catalog_runtime import default_catalog_runtime_rows
from memorii.core.semantic_ingestion.hermes_completed_turn_runtime import HermesCompletedTurnRuntime
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.integrations.hermes_factory import build_local_level2_runtime_binding
from memorii.integrations.hermes_local_authority import authorize_local_level2, authorize_local_structured_tool
from tests.fixtures.semantic_ingestion.default_catalog_proposals import build_default_catalog_proposal


def _grounded_retraction(fixture, *, outer: str, target: str, anchor: str):
    proposal = fixture.proposal()
    return proposal.model_copy(update={
        "mentions": tuple(
            mention.model_copy(update={"mention_context_quote": target})
            for mention in proposal.mentions
        ),
        "facts": (),
        "retractions": (ProviderRetraction(
            local_id="withdrawal", retracted_fact=fixture.fact.model_copy(update={"assertion_quote": target}),
            assertion_quote=outer, retraction_anchor_quote=anchor,
        ),),
    })


@pytest.mark.parametrize("invalid", ["missing_target", "repeated_target", "missing_anchor", "overlapping_anchor", "wrong_endpoint"])
def test_default_catalog_retraction_rejects_invalid_quote_evidence(invalid: str) -> None:
    fixture = build_default_catalog_proposal(default_catalog_runtime_rows()["product_provided_by"])
    outer, anchor, target = "Retract: " + fixture.source, "Retract", fixture.source
    arguments = fixture.tool_arguments()
    if invalid == "missing_target":
        target = "A different proposition."
    elif invalid == "repeated_target":
        outer = "Retract: " + fixture.source + " " + fixture.source
    elif invalid == "missing_anchor":
        anchor = "Withdraw"
    elif invalid == "overlapping_anchor":
        anchor = "tract: " + fixture.subject_quote
    else:
        arguments["object_quote"] = "Another organization"
    arguments["source_quote"] = outer
    proposal = _grounded_retraction(fixture, outer=outer, target=target, anchor=anchor)
    with pytest.raises(ValueError, match="retraction|grounding"):
        HermesCompletedTurnRuntime._validate_default_catalog_tool_proposal(proposal=proposal, arguments=arguments)


@pytest.mark.parametrize("predicate", ["product_provided_by", "work_item_due_on"])
def test_managed_hermes_retraction_cites_exact_nested_proposition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, predicate: str,
) -> None:
    fixture = build_default_catalog_proposal(default_catalog_runtime_rows()[predicate])
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    root = tmp_path / "memorii"
    with StorageAdministrationService(root) as admin, ExitStack() as lifetime:
        admin.initialize()
        authorize_local_level2(hermes_home=tmp_path)
        authorize_local_structured_tool(hermes_home=tmp_path)
        session = "session:retraction"
        binding = build_local_level2_runtime_binding(SimpleNamespace(
            storage_root=root, hermes_home=tmp_path, session_id=session, user_id="raw:user:one",
            agent_identity="profile:primary", platform="cli", agent_context="primary",
            agent_workspace="hermes", parent_session_id=None,
        ))
        runtime = binding.completed_turn_runtime
        assert isinstance(runtime, HermesCompletedTurnRuntime)
        published = binding.service._memory_plane._record_store()
        assert isinstance(published, PublishedMemoryPlaneStore)
        lifetime.callback(published._administration.close)
        lifetime.callback(runtime.close)

        def capture(ordinal: int, source: str) -> None:
            runtime.capture_user_turn(
                session_id=session, turn_ordinal=ordinal, message=source,
                authenticated_author_id=binding.absent_author_id, received_at=datetime.now(UTC),
            )
            assert "memorii_submit_fact" in {item["function"]["name"] for item in runtime.get_tool_schemas()}

        def submit(arguments):
            return runtime.handle_tool_call(tool_name="memorii_submit_fact", arguments=arguments)

        capture(1, fixture.source)
        assert submit(fixture.tool_arguments())["status"] == "committed"
        claims = tuple(
            record for record in admin.memory_plane_store().list_records()
            if record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
        )
        assert len(claims) == 1
        identity = claims[0].content["claim_identity"]
        subject = identity["subject_assertion_ref"]["logical_entity_id_at_assertion"]
        completed_at = datetime.now(UTC)
        assert runtime.complete_captured_turn(
            session_id=session, user_content=fixture.source, assistant_content="Recorded.",
            messages=[
                {"role": "user", "content": fixture.source, "timestamp": completed_at.isoformat()},
                {"role": "assistant", "content": "Recorded.", "timestamp": completed_at.isoformat()},
            ],
            authenticated_author_id=binding.absent_author_id, received_at=completed_at,
        )

        outer = "Retract: " + fixture.source
        capture(2, outer)
        arguments = fixture.tool_arguments()
        arguments["source_quote"] = outer
        proposal = _grounded_retraction(fixture, outer=outer, target=fixture.source, anchor="Retract")
        arguments["proposal"] = proposal.model_dump(mode="json")
        response = submit(arguments)
        assert response["status"] == "committed"
        assert submit(arguments) == response

        def read(view: str):
            return runtime.handle_tool_call(
                tool_name="memorii_read_fact",
                arguments={"predicate_id": predicate, "subject_entity_id": subject, "view": view},
            )

        assert read("current") == {"status": "ok", "items": []}
        assert [item["lifecycle_state"] for item in read("history")["items"]] == ["retracted"]

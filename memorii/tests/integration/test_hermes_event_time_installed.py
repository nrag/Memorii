"""Installed event/time source relation: validate, commit, reopen and read."""

from __future__ import annotations

import json
import os
import shutil
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.provider.open_graph_read import OpenGraphReadRequest
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaOpenGraphTransport,
    ProjectAssertionDispatchResult,
)
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.integrations.hermes_local_authority import authorize_local_level2, select_local_open_graph_profile_v2


def _asset(source: Path, root: Path, relative: str) -> OpenGraphAsset:
    destination = root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    return OpenGraphAsset(relative_path=relative, sha256=sha256(destination.read_bytes()).hexdigest())


@pytest.mark.parametrize("mode", ("primary", "fallback"))
def test_installed_open_event_time_relation_keeps_exact_bound_endpoints(tmp_path, monkeypatch, mode):
    stanza_path = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    spacy_path = os.environ.get("MEMORII_TEST_SPACY_MODEL")
    detector_path = os.environ.get("MEMORII_TEST_OPEN_DETECTOR")
    if not all((stanza_path, spacy_path, detector_path)):
        pytest.skip("requires offline Stanza, spaCy and fastText assets")

    authorize_local_level2(hermes_home=tmp_path)
    root = tmp_path / "memorii" / "open-graph-assets"
    inventory = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    stanza_root, spacy_root = Path(stanza_path), Path(spacy_path)
    stanza_files = tuple(_asset(stanza_root / path, root, path) for path, _ in inventory.files)
    spacy_files = tuple(_asset(path, root, "spacy/en/" + path.relative_to(spacy_root).as_posix())
                        for path in sorted(spacy_root.rglob("*")) if path.is_file())
    detector = _asset(Path(detector_path), root, "language/lid.176.ftz")
    stanza = OpenGraphStanzaPack(
        language="en", analyzer_id=inventory.analyzer_id, library_version=inventory.library_version,
        adapter_version=inventory.adapter_version, distribution_wheel_sha256=inventory.distribution_wheel_sha256,
        processors=inventory.processor_configuration, assets=stanza_files,
    )
    spacy = OpenGraphSpacyPack(
        language="en", analyzer_id="independent-spacy-en", library_version="3.8.14", adapter_version="test",
        distribution_wheel_sha256="d" * 64, processors=("parser",), assets=spacy_files, model_path="spacy/en",
    )
    # Parser-specific dependency roles are capability data, not domain or
    # relationship names. The same logic works for arbitrary source labels.
    stanza_structure = OpenGraphStructurePolicy(
        subject_dependencies=("nsubj",), object_dependencies=("obj", "obl:unmarked"),
        argument_dependencies=("compound", "det"), terminal_punctuation=(".",),
    )
    spacy_structure = OpenGraphStructurePolicy(
        subject_dependencies=("nsubj",), object_dependencies=("dobj", "npadvmod", "obj"),
        argument_dependencies=("compound", "det"), terminal_punctuation=(".",),
    )
    select_local_open_graph_profile_v2(
        hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64,
        language_model=detector, language_runtime_version="0.9.2", minimum_probability_ppm=0,
        minimum_margin_ppm=0, language_pairs=(OpenGraphLanguagePair(
            language="en", stanza=stanza, spacy=spacy,
            stanza_structure=stanza_structure, spacy_structure=spacy_structure,
        ),),
    )
    text = "The handoff preceded Friday."
    citation = text[:-1] if mode == "fallback" else text
    subject = "The handoff" if mode == "fallback" else "handoff"
    attempts = []

    def dispatch(_self, _request, *, permit):
        assert permit()
        attempts.append(1)
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        proposal = ProviderSemanticProposal(
            mentions=(
                ProviderMention(local_id="event", mention_quote="handoff", mention_context_quote=text,
                                proposed_type="event"),
                ProviderMention(local_id="time", mention_quote="Friday", mention_context_quote=text,
                                proposed_type="time_expression"),
            ),
            facts=(ProviderFact(
                local_id="relation", predicate_id="preceded", subject_entity_ref="event",
                object=ProviderEntityObject(entity_ref="time"), assertion_quote=text,
                predicate_anchor_quote="preceded", polarity="positive", commitment="asserted",
            ),), abstained=False,
        )
        response = json.dumps({
            "abstained": False,
            "mentions": [{"id": "event", "quote": "handoff", "context_quote": text, "type_label": "event"},
                         {"id": "time", "quote": "Friday", "context_quote": text,
                          "type_label": "time_expression"}],
            "relationships": [{"id": "relation", "label": "preceded", "subject_id": "event",
                               "object_id": "time", "assertion_quote": text, "anchor_quote": "preceded",
                               "polarity": "positive", "commitment": "asserted", "attributed_to_id": None,
                               "temporal_quotes": []}],
            "literals": [], "action_states": [], "corrections": [], "retractions": [],
        }).encode()
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal, response_bytes=response)

    monkeypatch.setattr(LunaOpenGraphTransport, "dispatch_once", dispatch)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(
        storage_root=tmp_path / "memorii", hermes_home=tmp_path, session_id="session:event-time",
        user_id="user:event-time", agent_identity="profile:primary", platform="cli",
        agent_context="primary", agent_workspace="hermes", parent_session_id=None,
    )
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(context, enable_ontology_observer=False)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(
            user_content=text, assistant_content="Understood.",
            messages=[{"role": "user", "content": text, "timestamp": "2026-09-24T20:00:00Z"},
                      {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id,
            received_at=datetime.now(UTC),
        )
        runtime.wait_for_idle(timeout=180)
        assert len(attempts) == (3 if mode == "fallback" else 1)
        records = binding.service._semantic_atomic_store.semantic_replay_state().materialized_records
        assert sum(item.record_kind == "claim_assertion" for item in records) == 1
        assert not any(item.record_kind in {"action_state", "branch_state"} for item in records)
    finally:
        runtime.close(timeout=10)

    reopened = factory.load()(context, enable_ontology_observer=False)
    assert reopened.completed_turn_runtime is not None
    try:
        result = reopened.completed_turn_runtime.read_open_graph(
            request=OpenGraphReadRequest(predicate="preceded"), session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC),
        )
        assert result.status == "ok" and len(result.claims) == 1
        claim, = result.claims
        assert claim.quote == citation
        assert text[claim.quote_start:claim.quote_end] == citation
        assert (claim.subject.mention, claim.object.mention) == (subject, "Friday")
        for entity in (claim.subject, claim.object):
            assert entity.mention_start is not None and entity.mention_end is not None
            assert text[entity.mention_start:entity.mention_end] == entity.mention
            assert entity.type_status == "unverified"
        if mode == "primary":
            assert (claim.subject.proposed_type, claim.object.proposed_type) == ("event", "time_expression")
        denied = reopened.completed_turn_runtime.read_open_graph(
            request=OpenGraphReadRequest(), session_id=context.session_id,
            authenticated_author_id="another-user", now=datetime.now(UTC),
        )
        assert denied.status == "denied" and not denied.claims
        assert len(attempts) == (3 if mode == "fallback" else 1)
    finally:
        reopened.completed_turn_runtime.close(timeout=10)

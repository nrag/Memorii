"""Selected event-only primary/fallback through the installed Hermes entrypoint."""

from __future__ import annotations

import os
import sysconfig
from datetime import UTC, datetime
from importlib import import_module
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.contracts import ProviderMention, ProviderSemanticProposal
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaOpenGraphTransport,
    ProjectAssertionDispatchResult,
)
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphLanguagePair,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.core.semantic_ingestion.source_event_capability import EventLanguagePack
from memorii.core.semantic_ingestion.source_event_observation import (
    EventLanePolicy,
    EventRolePattern,
    EventStatePattern,
)
from memorii.core.semantic_ingestion.source_event_state_publication_v2 import decode_event_state_publication_record_v2
from memorii.core.semantic_ingestion.source_event_state_read import SourceEventStateReadRequest
from memorii.core.semantic_ingestion.source_syntax_observation import SourceSyntaxPackV1
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    select_local_event_state_capability,
    select_local_open_graph_profile_v2,
    select_local_source_mention_capability,
    select_local_source_syntax_capability,
)
from tests.integration.test_hermes_nominal_capability_installed import _copy


@pytest.mark.parametrize("mode", ("primary", "fallback"))
def test_installed_selected_event_mention_commits_scoped_state_and_reopens(tmp_path, monkeypatch, mode):
    required = ("MEMORII_TEST_STANZA_ASSETS", "MEMORII_TEST_SPACY_MODEL", "MEMORII_TEST_OPEN_DETECTOR")
    if any(not os.environ.get(name) for name in required):
        pytest.skip("explicit offline analyzers and language detector required")
    if os.environ.get("MEMORII_REQUIRE_INSTALLED") == "1":
        roots = {Path(sysconfig.get_path(name)).resolve() for name in ("purelib", "platlib")}
        for name in ("memorii", "memorii.integrations.hermes_factory", "memorii.core.memory_evolution.atomic_store",
                     "memorii.core.provider.service", "memorii.core.semantic_ingestion.source_event_state_publication_v2",
                     "memorii.core.semantic_ingestion.source_event_state_rederivation_v2"):
            origin = Path(import_module(name).__file__).resolve()
            assert any(root in origin.parents for root in roots), f"{name} was not imported from site-packages: {origin}"
    authorize_local_level2(hermes_home=tmp_path)
    root = tmp_path / "memorii/open-graph-assets"
    inventory = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    stanza_root, spacy_root = Path(os.environ["MEMORII_TEST_STANZA_ASSETS"]), Path(os.environ["MEMORII_TEST_SPACY_MODEL"])
    stanza_files = tuple(_copy(stanza_root / name, root, name) for name, _ in inventory.files)
    spacy_files = tuple(_copy(path, root, "spacy/en/" + path.relative_to(spacy_root).as_posix())
                        for path in sorted(spacy_root.rglob("*")) if path.is_file())
    detector = _copy(Path(os.environ["MEMORII_TEST_OPEN_DETECTOR"]), root, "language/lid.176.ftz")
    stanza = OpenGraphStanzaPack(language="en", analyzer_id=inventory.analyzer_id, library_version=inventory.library_version,
        adapter_version=inventory.adapter_version, distribution_wheel_sha256=inventory.distribution_wheel_sha256,
        processors=inventory.processor_configuration, assets=stanza_files)
    spacy = OpenGraphSpacyPack(language="en", analyzer_id="independent-spacy-en", library_version="3.8.14",
        adapter_version="test", distribution_wheel_sha256="d" * 64, processors=("ner", "parser"),
        assets=spacy_files, model_path="spacy/en")
    structure = OpenGraphStructurePolicy(subject_dependencies=("nsubj",), object_dependencies=("dobj", "obj"),
                                         argument_dependencies=("compound", "det"), terminal_punctuation=(".",))
    select_local_open_graph_profile_v2(hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64,
        language_model=detector, language_runtime_version="0.9.2", minimum_probability_ppm=0, minimum_margin_ppm=0,
        language_pairs=(OpenGraphLanguagePair(language="en", stanza=stanza, spacy=spacy,
                                             stanza_structure=structure, spacy_structure=structure),))
    select_local_source_mention_capability(hermes_home=tmp_path)
    select_local_source_syntax_capability(hermes_home=tmp_path, language_packs=(SourceSyntaxPackV1.create(
        language="en", stanza_phrase_head_upos=("NOUN",), spacy_phrase_head_upos=("NOUN",),
        stanza_subtree_relations=("compound", "det"), shared_token_upos=("VERB",)),))
    marker = EventStatePattern(state="finished", marker_lemmas=("finish",), marker_pos=("VERB",), on_event_head=True)
    def policy(manifest):
        return EventLanePolicy(analyzer_manifest_digest=manifest.manifest_digest,
            analyzer_fingerprint=manifest.analyzer_fingerprint, event_pos=("VERB",),
            allowed_dependencies=("nsubj", "punct", "root"), forbidden_lemmas=("never", "no", "not"),
            forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
            terminal_punctuation=(".",), roles=(EventRolePattern(role="actor", dependencies=("nsubj",)),), states=(marker,))
    select_local_event_state_capability(hermes_home=tmp_path, language_packs=(EventLanguagePack(
        language="en", stanza=policy(stanza.manifest().contract()), spacy=policy(spacy.manifest().contract())),))
    text = "Lina finished."
    calls = []
    def dispatch(_self, _request, *, permit):
        assert permit()
        calls.append(mode)
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        proposal = ProviderSemanticProposal(mentions=(ProviderMention(local_id="event", mention_quote="finished",
            mention_context_quote=text),), abstained=False)
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal, response_bytes=b"controlled")
    monkeypatch.setattr(LunaOpenGraphTransport, "dispatch_once", dispatch)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=tmp_path / "memorii", hermes_home=tmp_path, session_id="session:event-only",
        user_id="user:event-only", agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    def open_runtime():
        return factory.load()(context, enable_ontology_observer=False, enable_experimental_event_state=True,
                              enable_experimental_source_mentions=True, enable_experimental_source_syntax=True)
    binding = open_runtime()
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(user_content=text, assistant_content="Understood.", messages=[
            {"role": "user", "content": text, "timestamp": "2026-09-24T20:00:00Z"},
            {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id, received_at=datetime.now(UTC))
        runtime.wait_for_idle(timeout=900)
        assert len(calls) == (1 if mode == "primary" else 3)
        records = binding.service._memory_plane.list_records(source_kind="semantic_ingestion_event_state_publication_v2")
        assert len(records) == 1
        publication = decode_event_state_publication_record_v2(records[0])
        request = SourceEventStateReadRequest(recovery_key_digest=publication.recovery_key_digest)
        result = runtime.read_source_event_states(request=request, session_id=context.session_id,
            authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
        assert result.status == "ok" and len(result.states) == 1
        state, = result.states
        assert (state.event.quote, state.state, state.marker.quote) == ("finished", "finished", "finished")
        assert {(role.role, role.participant.quote) for role in state.roles} == {("actor", "Lina")}
        assert text[state.assertion.start:state.assertion.end] == state.assertion.quote
        denied = runtime.read_source_event_states(request=request, session_id=context.session_id,
            authenticated_author_id="foreign-user", now=datetime.now(UTC))
        assert denied.status == "unavailable" and not denied.states
    finally:
        runtime.close(timeout=30)
    reopened = open_runtime()
    assert reopened.completed_turn_runtime is not None
    try:
        result = reopened.completed_turn_runtime.read_source_event_states(request=request, session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC))
        assert result.status == "ok" and result.states[0].state == "finished"
    finally:
        reopened.completed_turn_runtime.close(timeout=30)

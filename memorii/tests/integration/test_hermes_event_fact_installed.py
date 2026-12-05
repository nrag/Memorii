"""Controlled selected event-role graph write, scoped read and reopen."""
from __future__ import annotations

import json
import os
import shutil
import sys
import sysconfig
from datetime import UTC, datetime
from hashlib import sha256
from importlib import import_module
from importlib.metadata import entry_points
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from memorii.core.provider.open_graph_read import OpenGraphReadRequest
from memorii.core.semantic_ingestion.luna_project_assertion_transport import LunaResponsesSdkError
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.core.semantic_ingestion.source_event_capability import EventLanguagePack
from memorii.core.semantic_ingestion.source_event_fact_publication import decode_source_event_fact_publication_record_v1
from memorii.core.semantic_ingestion.source_event_observation import (
    EventLanePolicy,
    EventRolePattern,
    EventStatePattern,
)
from memorii.core.semantic_ingestion.source_event_state_publication import decode_event_state_publication_record
from memorii.core.semantic_ingestion.source_event_state_read import SourceEventStateReadRequest
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    select_local_event_state_capability,
    select_local_open_graph_profile_v2,
)


def _copy(source: Path, root: Path, relative: str) -> OpenGraphAsset:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return OpenGraphAsset(relative_path=relative, sha256=sha256(target.read_bytes()).hexdigest())


@pytest.mark.parametrize("mode", ("primary", "fallback"))
def test_installed_event_roles_commit_read_and_reopen(tmp_path, monkeypatch, mode):
    names = ("MEMORII_TEST_STANZA_ASSETS", "MEMORII_TEST_SPACY_MODEL", "MEMORII_TEST_OPEN_DETECTOR")
    if any(not os.environ.get(name) for name in names):
        pytest.skip("explicit offline Stanza, spaCy and language detector assets are required")
    if os.environ.get("MEMORII_REQUIRE_INSTALLED") == "1":
        roots = {Path(sysconfig.get_path(name)).resolve() for name in ("purelib", "platlib")}
        for name in ("memorii", "memorii.integrations.hermes_factory", "memorii.core.memory_evolution.atomic_store",
                     "memorii.core.semantic_ingestion.source_event_fact_publication"):
            origin = Path(import_module(name).__file__).resolve()
            assert any(root in origin.parents for root in roots), f"{name} was not imported from site-packages: {origin}"
    stanza_root, spacy_root = Path(os.environ[names[0]]), Path(os.environ[names[1]])
    root = tmp_path / "memorii" / "open-graph-assets"
    authorize_local_level2(hermes_home=tmp_path)
    inventory = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    stanza_files = tuple(_copy(stanza_root / name, root, name) for name, _ in inventory.files)
    spacy_files = tuple(_copy(path, root, "spacy/en/" + path.relative_to(spacy_root).as_posix())
                        for path in sorted(spacy_root.rglob("*")) if path.is_file())
    detector = _copy(Path(os.environ[names[2]]), root, "language/lid.176.ftz")
    stanza = OpenGraphStanzaPack(language="en", analyzer_id=inventory.analyzer_id,
        library_version=inventory.library_version, adapter_version=inventory.adapter_version,
        distribution_wheel_sha256=inventory.distribution_wheel_sha256, processors=inventory.processor_configuration,
        assets=stanza_files)
    spacy = OpenGraphSpacyPack(language="en", analyzer_id="independent-spacy-en", library_version="3.8.14",
        adapter_version="test", distribution_wheel_sha256="d" * 64, processors=("parser",),
        assets=spacy_files, model_path="spacy/en")
    structure = OpenGraphStructurePolicy(subject_dependencies=("nsubj",), object_dependencies=("dobj", "obj"),
        argument_dependencies=("compound", "det"), terminal_punctuation=(".",))
    select_local_open_graph_profile_v2(hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64,
        language_model=detector, language_runtime_version="0.9.2", minimum_probability_ppm=0, minimum_margin_ppm=0,
        language_pairs=(OpenGraphLanguagePair(language="en", stanza=stanza, spacy=spacy,
                                               stanza_structure=structure, spacy_structure=structure),))
    marker = EventStatePattern(state="planned", marker_lemmas=("will",), marker_pos=("AUX",), dependencies=("aux",))
    def policy(manifest, target):
        return EventLanePolicy(analyzer_manifest_digest=manifest.manifest_digest,
            analyzer_fingerprint=manifest.analyzer_fingerprint, event_pos=("VERB",),
            allowed_dependencies=tuple(sorted(("aux", "compound", "det", "nsubj", target, "punct", "root"))),
            forbidden_lemmas=("if", "never", "no", "not"),
            forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
            terminal_punctuation=(".",), roles=(EventRolePattern(role="actor", dependencies=("nsubj",)),
                EventRolePattern(role="target", dependencies=(target,), name_component_pos=("NOUN",))),
            states=(marker,))
    pack = EventLanguagePack(language="en", stanza=policy(stanza.manifest().contract(), "obj"),
                             spacy=policy(spacy.manifest().contract(), "dobj"))
    select_local_event_state_capability(hermes_home=tmp_path, language_packs=(pack,))
    text, quote = "Amir will handle the vendor call.", "Amir will handle the vendor call"
    mentions = [{"id": "event", "quote": "handle", "context_quote": quote, "type_label": None},
                {"id": "person", "quote": "Amir", "context_quote": quote, "type_label": None},
                {"id": "target", "quote": "vendor call", "context_quote": quote, "type_label": None}]
    relationships = [{"id": "role:" + role, "label": role, "subject_id": "event", "object_id": target,
        "assertion_quote": quote, "anchor_quote": "handle", "polarity": "positive", "commitment": "asserted",
        "attributed_to_id": None, "temporal_quotes": []} for role, target in (("actor", "person"), ("target", "target"))]
    response = {"abstained": False, "mentions": mentions, "literals": [], "relationships": relationships,
                "action_states": [], "corrections": [], "retractions": []}
    calls = []
    sdk = ModuleType("openai")
    def create(**kwargs):
        calls.append(kwargs)
        if mode == "fallback":
            raise LunaResponsesSdkError("controlled failure", status_code=503)
        return SimpleNamespace(status="completed", model="controlled-model", output=[], output_text=json.dumps(response))
    def client(**kwargs):
        assert kwargs["max_retries"] == 0
        return SimpleNamespace(responses=SimpleNamespace(create=create))
    sdk.OpenAI, sdk.OpenAIError = client, LunaResponsesSdkError
    monkeypatch.setitem(sys.modules, "openai", sdk)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=tmp_path / "memorii", hermes_home=tmp_path, session_id="session:event-fact",
        user_id="user:event-fact", agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    options = {"enable_ontology_observer": False, "enable_experimental_event_state": True,
               "enable_experimental_event_facts": True}
    binding = factory.load()(context, **options)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(user_content=text, assistant_content="Understood.", messages=[
            {"role": "user", "content": text, "timestamp": "2026-09-24T20:00:00Z"},
            {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id, received_at=datetime.now(UTC))
        runtime.wait_for_idle(timeout=600)
        assert len(calls) == (1 if mode == "primary" else 3)
        records = binding.service._semantic_atomic_store._memory_plane.list_records(
            source_kind="semantic_ingestion_source_event_fact_publication_v1")
        assert len(records) == 1
        publication = decode_source_event_fact_publication_record_v1(records[0])
        assert len(publication.overlay.evidence.records) == 2
        event_records = binding.service._semantic_atomic_store._memory_plane.list_records(
            source_kind="semantic_ingestion_event_state_publication")
        assert len(event_records) == 1
        event_publication = decode_event_state_publication_record(event_records[0])
        state_request = SourceEventStateReadRequest(recovery_key_digest=event_publication.recovery_key_digest)
    finally:
        runtime.close(timeout=10)
    reopened = factory.load()(context, **options)
    assert reopened.completed_turn_runtime is not None
    try:
        reopened.completed_turn_runtime.wait_for_idle(timeout=600)
        for role, participant in (("actor", "Amir"), ("target", "vendor call")):
            result = reopened.completed_turn_runtime.read_open_graph(request=OpenGraphReadRequest(predicate=role),
                session_id=context.session_id, authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC))
            assert result.status == "ok" and len(result.claims) == 1
            claim, = result.claims
            assert claim.subject.mention == "handle" and claim.object.mention == participant
            assert (claim.quote, claim.quote_start, claim.quote_end) == (quote, 0, len(quote))
        states = reopened.completed_turn_runtime.read_source_event_states(request=state_request,
            session_id=context.session_id, authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC))
        assert states.status == "ok" and len(states.states) == 1
        assert states.states[0].state == "planned" and states.states[0].marker.quote == "will"
    finally:
        reopened.completed_turn_runtime.close(timeout=10)

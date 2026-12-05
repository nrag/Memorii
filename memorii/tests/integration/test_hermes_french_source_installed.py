"""Installed controlled verb-path checkpoint with selected local analyzers."""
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
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    select_local_open_graph_profile_v2,
)


def _copy(source: Path, root: Path, relative: str) -> OpenGraphAsset:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    digest = sha256()
    with target.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return OpenGraphAsset(relative_path=relative, sha256=digest.hexdigest())


@pytest.mark.parametrize("mode", ("primary", "fallback"))
def test_installed_french_source_commits_and_reopens(tmp_path, monkeypatch, mode):
    required = ("MEMORII_TEST_FR_STANZA_ROOT", "MEMORII_TEST_FR_SPACY_MODEL", "MEMORII_TEST_OPEN_DETECTOR")
    if any(not os.environ.get(name) for name in required):
        pytest.skip("explicit offline French Stanza, spaCy and detector assets are required")
    stanza_root = Path(os.environ["MEMORII_TEST_FR_STANZA_ROOT"])
    spacy_root = Path(os.environ["MEMORII_TEST_FR_SPACY_MODEL"])
    text, predicate, subject, object_name = "Lina répare Orion.", "répare", "Lina", "Orion"
    root = tmp_path / "memorii" / "open-graph-assets"
    authorize_local_level2(hermes_home=tmp_path)
    inventory = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    stanza_paths = tuple(sorted((stanza_root / "resources.json", *(path for path in (stanza_root / "fr").rglob("*")
                                                                  if path.is_file()))))
    stanza_files = tuple(_copy(path, root, path.relative_to(stanza_root).as_posix()) for path in stanza_paths)
    spacy_files = tuple(_copy(path, root, "spacy/fr/" + path.relative_to(spacy_root).as_posix())
                        for path in sorted(spacy_root.rglob("*")) if path.is_file())
    detector = _copy(Path(os.environ["MEMORII_TEST_OPEN_DETECTOR"]), root, "language/lid.176.ftz")
    stanza = OpenGraphStanzaPack(language="fr", analyzer_id="independent-stanza-fr",
        library_version=inventory.library_version, adapter_version=inventory.adapter_version,
        distribution_wheel_sha256=inventory.distribution_wheel_sha256, processors=("tokenize", "mwt", "pos", "lemma", "depparse", "ner"),
        assets=stanza_files)
    spacy = OpenGraphSpacyPack(language="fr", analyzer_id="independent-spacy-fr", library_version="3.8.14",
        adapter_version="test", distribution_wheel_sha256="d" * 64, processors=("parser",),
        assets=spacy_files, model_path="spacy/fr")
    structure = OpenGraphStructurePolicy(subject_dependencies=("nsubj",), object_dependencies=("dobj", "obj"),
                                         argument_dependencies=("compound", "det"), terminal_punctuation=(".",))
    select_local_open_graph_profile_v2(
        hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64,
        language_model=detector, language_runtime_version="0.9.2", minimum_probability_ppm=0,
        minimum_margin_ppm=0, language_pairs=(OpenGraphLanguagePair(
            language="fr", stanza=stanza, spacy=spacy, stanza_structure=structure, spacy_structure=structure),),
    )
    quote = text[:-1]
    calls = []
    def dispatch(_self, _request, *, permit):
        assert permit()
        calls.append(mode)
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        proposal = ProviderSemanticProposal(mentions=(
            ProviderMention(local_id="a", mention_quote=subject, mention_context_quote=quote),
            ProviderMention(local_id="b", mention_quote=object_name, mention_context_quote=quote),
        ), facts=(ProviderFact(local_id="fact", predicate_id=predicate, subject_entity_ref="a",
            object=ProviderEntityObject(entity_ref="b"), assertion_quote=quote, predicate_anchor_quote=predicate,
            polarity="positive", commitment="asserted"),), abstained=False)
        response = json.dumps({"abstained": False, "mentions": [
            {"id": "a", "quote": subject, "context_quote": quote, "type_label": None},
            {"id": "b", "quote": object_name, "context_quote": quote, "type_label": None}],
            "relationships": [{"id": "fact", "label": predicate, "subject_id": "a", "object_id": "b",
                "assertion_quote": quote, "anchor_quote": predicate, "polarity": "positive",
                "commitment": "asserted", "attributed_to_id": None, "temporal_quotes": []}],
            "literals": [], "action_states": [], "corrections": [], "retractions": []}).encode()
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal, response_bytes=response)
    monkeypatch.setattr(LunaOpenGraphTransport, "dispatch_once", dispatch)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=tmp_path / "memorii", hermes_home=tmp_path,
        session_id="session:nominal", user_id="user:nominal", agent_identity="profile:primary", platform="cli",
        agent_context="primary", agent_workspace="hermes", parent_session_id=None)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(context, enable_ontology_observer=False)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(user_content=text, assistant_content="Understood.", messages=[
            {"role": "user", "content": text, "timestamp": "2026-09-24T20:00:00Z"},
            {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id,
            received_at=datetime.now(UTC))
        runtime.wait_for_idle(timeout=600)
        assert len(calls) == (1 if mode == "primary" else 3)
        records = binding.service._semantic_atomic_store.semantic_replay_state().materialized_records
        assert len([item for item in records if item.record_kind == "claim_assertion"]) == 1
    finally:
        runtime.close(timeout=10)
    reopened = factory.load()(context, enable_ontology_observer=False)
    assert reopened.completed_turn_runtime is not None
    try:
        reopened.completed_turn_runtime.wait_for_idle(timeout=600)
        result = reopened.completed_turn_runtime.read_open_graph(request=OpenGraphReadRequest(predicate=predicate),
            session_id=context.session_id, authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC))
        assert result.status == "ok" and len(result.claims) == 1
        claim, = result.claims
        assert (claim.subject.mention, claim.object.mention) == (subject, object_name)
        assert (claim.quote, claim.quote_start, claim.quote_end) == (quote, 0, len(quote))
        assert claim.quote == text[claim.quote_start:claim.quote_end]
    finally:
        reopened.completed_turn_runtime.close(timeout=10)

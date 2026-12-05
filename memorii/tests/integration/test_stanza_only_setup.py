"""Selection mechanics; no local neural model or provider is called."""
from __future__ import annotations

import json
from hashlib import sha256

import pytest
from memorii.integrations.hermes_local_authority import (
    LocalLevel2AuthorityError,
    load_local_stanza_only_profile,
    main,
)
from memorii.integrations.open_graph_setup import select_configured_stanza_only_profile
from tests.integration.test_open_graph_setup import configured as configured


def _config(configured):
    home, path, assets, original = configured
    config = {key: value for key, value in original.items() if key != "language_pairs"}
    config["stanza_packs"] = [pair["stanza"] for pair in original["language_pairs"]]
    path.write_text(json.dumps(config), encoding="utf-8")
    return home, path, assets, config


def test_selection_stages_only_stanza_and_rechecks_asset(configured):
    home, config, assets, _ = _config(configured)
    selection = select_configured_stanza_only_profile(hermes_home=home, config_path=config, assets=assets,
        model="operator-model", model_release_sha256="c" * 64)
    assert selection.model == "operator-model"
    assert [pack.language for pack in selection.stanza_packs] == ["en"]
    assert load_local_stanza_only_profile(hermes_home=home) == selection
    assert not (home / "memorii/stanza-only-assets/spacy").exists()
    (home / "memorii/stanza-only-assets/en/model.bin").write_bytes(b"changed")
    with pytest.raises(LocalLevel2AuthorityError):
        load_local_stanza_only_profile(hermes_home=home)


def test_cli_reports_unverified_selection_and_requires_model(configured, capsys):
    home, config, assets, _ = _config(configured)
    code = main(["select-stanza-only", "--hermes-home", str(home), "--config", str(config),
        "--assets", str(assets), "--model", "operator-model", "--model-release-sha256", "c" * 64])
    assert code == 0
    value = json.loads(capsys.readouterr().out)
    assert value["status"] == "unverified_candidates"
    assert value["languages"] == ["en"] and value["model"] == "operator-model"
    with pytest.raises(SystemExit):
        main(["select-stanza-only", "--hermes-home", str(home), "--config", str(config), "--assets", str(assets)])


def test_unselected_model_or_untrusted_source_is_rejected(configured):
    home, config, assets, _ = _config(configured)
    kwargs = dict(hermes_home=home, config_path=config, assets=assets,
        model="operator-model", model_release_sha256="c" * 64)
    (assets / "en/model.bin").write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        select_configured_stanza_only_profile(**kwargs)
    assert load_local_stanza_only_profile(hermes_home=home) is None
    assert sha256((assets / "en/model.bin").read_bytes()).hexdigest() != "c" * 64


def test_enrollment_uses_selected_model_and_per_source_authorization(configured):
    from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1
    from memorii.integrations.hermes_factory import _StanzaOnlyEnrollment

    home, config, assets, _ = _config(configured)
    selection = select_configured_stanza_only_profile(hermes_home=home, config_path=config, assets=assets,
        model="selected-luna", model_release_sha256="c" * 64)
    current = [True]
    enrollment = _StanzaOnlyEnrollment(selection=selection, asset_root=home / "memorii/stanza-only-assets",
                                      is_current=lambda: current[0])
    runtime = enrollment.build_runtime(is_authorized=lambda _request: False)
    request = StanzaOnlyRequestV1.for_source(source_id="s", source_digest="d" * 64, source_text="source",
        language="en", selection_digest=selection.selection_digest)
    assert runtime._dispatch._model == "selected-luna"
    assert not runtime._authorized(request)
    runtime = enrollment.build_runtime(is_authorized=lambda _request: True)
    assert runtime._authorized(request)
    current[0] = False
    assert not runtime._authorized(request)


def test_factory_does_not_silently_activate_legacy_path(configured, monkeypatch):
    from types import SimpleNamespace

    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    home, _, _, _ = configured
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=home / "memorii", hermes_home=home, session_id="session:test",
        user_id="user:test", agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None)
    binding = build_local_level2_runtime_binding(context, enable_ontology_observer=False)
    try:
        assert binding.service._provider_ingestion._stanza_only_enrollment is None
        assert not binding.completed_turn_runtime._ordinary_extraction_is_configured()
    finally:
        binding.completed_turn_runtime.close(timeout=60)




def test_enrollment_rederives_exact_selected_stanza_candidate(configured):
    from memorii.core.memory_evolution.stanza_native_syntax import NamedSpan, SyntaxSentence, SyntaxToken
    from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal
    from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor
    from memorii.core.semantic_ingestion.stanza_only_candidate import (
        create_stanza_only_candidate,
        stanza_only_analysis_from_batch,
    )
    from memorii.integrations.hermes_factory import _StanzaOnlyEnrollment

    home, config, assets, _ = _config(configured)
    selection = select_configured_stanza_only_profile(hermes_home=home, config_path=config, assets=assets,
        model="selected-luna", model_release_sha256="c" * 64)
    current = [True]
    enrollment = _StanzaOnlyEnrollment(selection=selection, asset_root=home / "memorii/stanza-only-assets",
                                      is_current=lambda: current[0])
    manifest = selection.stanza_packs[0].manifest().contract()
    sentence = SyntaxSentence(tokens=(SyntaxToken(1, 2, "nsubj", "mira", "PROPN", frozenset(), 0, 4),
        SyntaxToken(2, 0, "root", "leave", "VERB", frozenset(), 5, 9)), names=(NamedSpan(0, 4, "PERSON"),))
    enrollment.extractor = StanzaCandidateExtractor(lambda *_: (sentence,),
        fingerprints={"en": manifest.analyzer_fingerprint})
    text = "Mira left."
    batch = enrollment.extractor.extract(text=text, language="en")
    analysis = stanza_only_analysis_from_batch(batch=batch, source_text=text, source_start=0,
        source_end=len(text), analyzer_manifest_digest=manifest.manifest_digest)
    candidate = create_stanza_only_candidate(source_id="s", source_digest="d" * 64, source_text=text,
        source_start=0, source_end=len(text), language="en", selection_digest=selection.selection_digest,
        origin="stanza", proposal=ProviderSemanticProposal(mentions=batch.proposal.mentions, abstained=False),
        stanza_analysis=analysis)
    assert enrollment.verify_stanza(candidate, text)
    assert not enrollment.verify_stanza(candidate, text + " ")
    current[0] = False
    assert not enrollment.verify_stanza(candidate, text)


def test_enrollment_rederives_full_stanza_proposal(configured):
    from dataclasses import replace

    from memorii.core.memory_evolution.stanza_native_syntax import NamedSpan, SyntaxSentence, SyntaxToken
    from memorii.core.semantic_ingestion.contracts import ProviderEntityObject, ProviderFact, ProviderSemanticProposal
    from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor
    from memorii.core.semantic_ingestion.stanza_only_candidate import (
        create_stanza_only_candidate,
        stanza_only_analysis_from_batch,
    )
    from memorii.integrations.hermes_factory import _StanzaOnlyEnrollment

    home, config, assets, _ = _config(configured)
    selection = select_configured_stanza_only_profile(hermes_home=home, config_path=config, assets=assets,
        model="selected-luna", model_release_sha256="c" * 64)
    enrollment = _StanzaOnlyEnrollment(selection=selection, asset_root=home / "memorii/stanza-only-assets",
                                      is_current=lambda: True)
    manifest = selection.stanza_packs[0].manifest().contract()
    text = "Mira curates Orion"
    sentence = SyntaxSentence(tokens=(
        SyntaxToken(1, 2, "nsubj", "mira", "PROPN", frozenset(), 0, 4),
        SyntaxToken(2, 0, "root", "curate", "VERB", frozenset(), 5, 12),
        SyntaxToken(3, 2, "obj", "orion", "PROPN", frozenset(), 13, 18)),
        names=(NamedSpan(0, 4, "PERSON"), NamedSpan(13, 18, "ORG")))
    extractor = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": manifest.analyzer_fingerprint})
    original_extract = extractor.extract
    batch = original_extract(text=text, language="en")
    fact = ProviderFact(local_id="f", predicate_id="curates", subject_entity_ref="mention:0:4",
        object=ProviderEntityObject(entity_ref="mention:13:18"), assertion_quote=text,
        predicate_anchor_quote="curates", polarity="positive", commitment="asserted")
    proposal = ProviderSemanticProposal(mentions=batch.proposal.mentions, facts=(fact,), abstained=False)
    batch = replace(batch, proposal=proposal)
    extractor.extract = lambda **_kwargs: batch
    enrollment.extractor = extractor
    analysis = stanza_only_analysis_from_batch(batch=batch, source_text=text, source_start=0,
        source_end=len(text), analyzer_manifest_digest=manifest.manifest_digest)
    candidate = create_stanza_only_candidate(source_id="s", source_digest="d" * 64, source_text=text,
        source_start=0, source_end=len(text), language="en", selection_digest=selection.selection_digest,
        origin="stanza", proposal=proposal, stanza_analysis=analysis)
    assert enrollment.verify_stanza(candidate, text)
    batch = replace(batch, proposal=proposal.model_copy(update={"facts": ()}))
    assert not enrollment.verify_stanza(candidate, text)


def test_selected_profile_never_falls_through_to_legacy_factory(configured, monkeypatch):
    from types import SimpleNamespace

    from memorii.integrations.hermes_factory import build_local_level2_runtime_binding

    home, config, assets, _ = _config(configured)
    selection = select_configured_stanza_only_profile(hermes_home=home, config_path=config, assets=assets,
        model="selected-luna", model_release_sha256="c" * 64)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    context = SimpleNamespace(storage_root=home / "memorii", hermes_home=home, session_id="session:test",
        user_id="user:test", agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None)
    binding = build_local_level2_runtime_binding(context, enable_ontology_observer=False)
    try:
        enrollment = binding.service._provider_ingestion._stanza_only_enrollment
        assert enrollment is not None and enrollment.selection == selection
    finally:
        binding.completed_turn_runtime.close(timeout=60)




def test_provider_factory_forwards_selected_enrollment(monkeypatch):
    from memorii.core.provider import factory

    enrollment = object()
    monkeypatch.setattr(factory, "ProviderMemoryService", lambda **kwargs: kwargs)
    result = factory.build_provider_memory_service_from_env(
        revoked_view=object(), _stanza_only_enrollment=enrollment,
    )
    assert result["_stanza_only_enrollment"] is enrollment


@pytest.mark.parametrize("changed", ["prompt", "schema", "examples"])
def test_selection_rejects_changed_luna_behavior(configured, monkeypatch, changed):
    from importlib.resources import files as real_files
    from types import SimpleNamespace

    from memorii.core.semantic_ingestion import open_luna_stanza_profile as profile
    from memorii.core.semantic_ingestion import stanza_luna_fewshot as fewshot

    home, config, assets, _ = _config(configured)
    selection = select_configured_stanza_only_profile(hermes_home=home, config_path=config, assets=assets,
        model="selected-luna", model_release_sha256="c" * 64)
    assert selection.prompt_digest == sha256(fewshot.LUNA_GRAPH_PROMPT.encode("utf-8")).hexdigest()
    assert selection.output_schema_digest == profile.stanza_only_schema_digest()
    if changed == "prompt":
        monkeypatch.setattr(fewshot, "LUNA_GRAPH_PROMPT", fewshot.LUNA_GRAPH_PROMPT + " changed")
    elif changed == "schema":
        monkeypatch.setattr(fewshot, "LUNA_GRAPH_SCHEMA", {**fewshot.LUNA_GRAPH_SCHEMA, "title": "changed"})
    else:
        class AlteredResources:
            def joinpath(self, path):
                if path == "semantic_ingestion/resources/luna_open_examples.v1.json":
                    return SimpleNamespace(read_bytes=lambda: b"changed")
                return real_files("memorii.core").joinpath(path)
        monkeypatch.setattr(profile, "files", lambda package: AlteredResources() if package == "memorii.core"
                            else real_files(package))
    with pytest.raises(LocalLevel2AuthorityError, match="profile selection is unavailable"):
        load_local_stanza_only_profile(hermes_home=home)


def test_current_authority_checks_do_not_rehash_loaded_weights(configured, monkeypatch):
    from memorii.core.semantic_ingestion import open_luna_stanza_profile as profile
    from memorii.integrations.hermes_local_authority import local_stanza_only_profile_is_current

    home, config, assets, _ = _config(configured)
    selection = select_configured_stanza_only_profile(hermes_home=home, config_path=config, assets=assets,
        model="selected-luna", model_release_sha256="c" * 64)
    original = profile.verify_local_assets
    checks = []
    def count_assets(**kwargs):
        checks.append(kwargs["manifest"].analyzer_id)
        return original(**kwargs)
    monkeypatch.setattr(profile, "verify_local_assets", count_assets)
    assert load_local_stanza_only_profile(hermes_home=home) == selection
    assert checks == ["stanza-test"]
    for _ in range(3):
        assert local_stanza_only_profile_is_current(hermes_home=home, selection=selection)
    assert checks == ["stanza-test"]
    path = home / "memorii/local-stanza-only.json"
    saved = path.read_bytes()
    path.write_bytes(saved + b" ")
    assert not local_stanza_only_profile_is_current(hermes_home=home, selection=selection)
    path.write_bytes(saved)
    (home / "memorii/local-level2.json").unlink()
    assert not local_stanza_only_profile_is_current(hermes_home=home, selection=selection)
    assert checks == ["stanza-test"]

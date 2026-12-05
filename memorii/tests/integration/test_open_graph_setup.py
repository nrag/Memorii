"""Synthetic inventories test setup mechanics, not analyzer or provider quality."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    load_local_open_graph_profile,
    main,
)
from memorii.integrations.open_graph_setup import select_configured_open_graph_profile


def _inputs(root: Path):
    assets = root / "supplied"
    def asset(relative, data):
        target = assets / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return {"relative_path": relative, "sha256": sha256(data).hexdigest()}
    detector = asset("language/lid.ftz", b"test-detector")
    stanza = asset("en/model.bin", b"test-stanza")
    spacy = asset("spacy/en/config.cfg", b"test-spacy")
    structure = {"subject_dependencies": ["nsubj"], "object_dependencies": ["obj"],
                 "argument_dependencies": ["compound", "det"], "terminal_punctuation": ["."]}
    config = {"language_model": detector, "language_runtime_version": "0.9.2", "minimum_probability_ppm": 500000,
        "minimum_margin_ppm": 150000, "language_pairs": [{"language": "en",
        "stanza": {"language": "en", "analyzer_id": "stanza-test", "library_version": "1.14.0",
            "adapter_version": "test", "distribution_wheel_sha256": "a" * 64,
            "processors": ["tokenize", "pos", "lemma", "depparse", "ner"], "assets": [stanza]},
        "spacy": {"language": "en", "analyzer_id": "spacy-test", "library_version": "3.8.14",
            "adapter_version": "test", "distribution_wheel_sha256": "b" * 64,
            "processors": ["parser", "ner"], "assets": [spacy], "model_path": "spacy/en"},
        "stanza_structure": structure, "spacy_structure": structure}]}
    config_path = root / "open-config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return config_path, assets, config


@pytest.fixture
def configured(tmp_path, monkeypatch):
    from memorii.core.semantic_ingestion.source_language_detection import FastTextSourceLanguageDetector

    home = tmp_path / "home"
    home.mkdir()
    authorize_local_level2(hermes_home=home)
    monkeypatch.setattr(FastTextSourceLanguageDetector, "from_local_model", lambda **kw: SimpleNamespace(
        model_fingerprint="d" * 64, minimum_probability_ppm=kw["minimum_probability_ppm"],
        minimum_margin_ppm=kw["minimum_margin_ppm"]))
    config, assets, data = _inputs(tmp_path)
    return home, config, assets, data


def test_legacy_spacy_setup_is_retired_before_staging(configured):
    home, config, assets, _ = configured
    with pytest.raises(ValueError, match="spaCy-backed.*retired"):
        select_configured_open_graph_profile(hermes_home=home, config_path=config, assets=assets,
            model="operator-model", model_release_sha256="c" * 64)
    assert not (home / "memorii/open-graph-assets").exists()


def test_legacy_spacy_cli_reports_retirement(configured, capsys):
    home, config, assets, _ = configured
    assert main(["select-open-graph", "--hermes-home", str(home), "--config", str(config), "--assets", str(assets),
                 "--model", "operator-model", "--model-release-sha256", "c" * 64]) == 1
    assert "retired" in json.loads(capsys.readouterr().out)["reason"]


def test_legacy_spacy_selector_does_not_write_profile(configured):
    from memorii.integrations.hermes_local_authority import (
        LocalLevel2AuthorityError,
        select_local_open_graph_profile_v2,
    )
    from memorii.integrations.open_graph_setup import OpenGraphSetupConfig

    home, _, _, original = configured
    config = OpenGraphSetupConfig.model_validate(original)
    with pytest.raises(LocalLevel2AuthorityError, match="spaCy-backed.*retired"):
        select_local_open_graph_profile_v2(hermes_home=home, model="operator-model", model_release_sha256="c" * 64,
            language_model=config.language_model, language_runtime_version=config.language_runtime_version,
            minimum_probability_ppm=config.minimum_probability_ppm, minimum_margin_ppm=config.minimum_margin_ppm,
            language_pairs=config.language_pairs)
    assert not (home / "memorii/local-open-graph.json").exists()


def test_historical_spacy_selection_still_loads_but_cannot_activate(configured):
    from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2
    from memorii.integrations import hermes_local_authority as local
    from memorii.integrations.hermes_factory import _build_local_level2_runtime_binding
    from memorii.integrations.open_graph_setup import OpenGraphSetupConfig, _stage_selected_assets

    home, _, assets, original = configured
    config = OpenGraphSetupConfig.model_validate(original)
    members = (config.language_model, *(asset for pair in config.language_pairs
        for pack in (pair.stanza, pair.spacy) for asset in pack.assets))
    _stage_selected_assets(home=home, root=assets, members=members, directory="open-graph-assets")
    base = local.load_local_level2_authority(hermes_home=home)
    selection = OpenGraphProfileSelectionV2.issue(installation_id=base["installation_id"],
        bootstrap_sidecar_digest=base["sidecar_digest"], model="operator-model", model_release_sha256="c" * 64,
        language_model=config.language_model, language_runtime_version=config.language_runtime_version,
        minimum_probability_ppm=config.minimum_probability_ppm, minimum_margin_ppm=config.minimum_margin_ppm,
        language_pairs=config.language_pairs)
    local._atomic_write(home / "memorii/local-open-graph.json", local._canonical_json(selection.model_dump(mode="json")) + b"\n")
    assert load_local_open_graph_profile(hermes_home=home) == selection
    context = SimpleNamespace(storage_root=home / "memorii", hermes_home=home, session_id="session:test",
        user_id="user:test", agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None)
    with pytest.raises(local.LocalLevel2AuthorityError, match="spaCy-backed.*retired"):
        _build_local_level2_runtime_binding(context)

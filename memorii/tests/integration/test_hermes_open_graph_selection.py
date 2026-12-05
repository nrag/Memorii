"""The installed open selector must not activate unqualified extraction."""

from __future__ import annotations

import json
import sys
from hashlib import sha256
from importlib.metadata import entry_points
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphProfileSelection,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
    open_graph_prompt_digest,
    open_graph_schema_digest,
)
from memorii.integrations.hermes_local_authority import (
    LocalLevel2AuthorityError,
    _atomic_write,
    _canonical_json,
    authorize_local_level2,
    authorize_local_structured_tool,
    load_local_level2_authority,
    load_local_open_graph_profile,
    select_local_open_graph_profile,
    select_local_open_graph_profile_v2,
)


def _pack(root: Path, language: str) -> OpenGraphStanzaPack:
    # These bytes are deliberately not models: the test proves refusal before
    # model load or transport, not language capability or semantic quality.
    relative = f"{language}/model.bin"
    file = root / relative
    file.parent.mkdir(parents=True, exist_ok=True)
    data = f"test-asset:{language}".encode()
    file.write_bytes(data)
    return OpenGraphStanzaPack(
        language=language, analyzer_id=f"test-analyzer:{language}", library_version="1.14.0", adapter_version="1",
        distribution_wheel_sha256="a" * 64, processors=("tokenize", "pos", "lemma", "depparse", "ner"),
        assets=(OpenGraphAsset(relative_path=relative, sha256=sha256(data).hexdigest()),),
    )


def _context(home: Path) -> SimpleNamespace:
    return SimpleNamespace(
        storage_root=home / "memorii", hermes_home=home, session_id="session:open-selector",
        user_id="user:open-selector", agent_identity="profile:primary", platform="cli",
        agent_context="primary", agent_workspace="hermes", parent_session_id=None,
    )


def test_unavailable_open_graph_selection_does_not_mutate_or_block_installed_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    authorize_local_level2(hermes_home=tmp_path)
    assert load_local_open_graph_profile(hermes_home=tmp_path) is None
    asset_root = tmp_path / "memorii" / "open-graph-assets"
    packs = tuple(_pack(asset_root, language) for language in ("de-CH", "en", "es", "fr"))
    with pytest.raises(LocalLevel2AuthorityError, match="independent qualifier is unavailable"):
        select_local_open_graph_profile(
            hermes_home=tmp_path, model="configured-model", model_release_sha256="b" * 64, language_packs=packs,
        )
    assert not (tmp_path / "memorii" / "local-open-graph.json").exists()
    assert load_local_open_graph_profile(hermes_home=tmp_path) is None
    calls: list[object] = []
    sdk = ModuleType("openai")
    sdk.OpenAI = lambda **kwargs: calls.append(kwargs)
    sdk.OpenAIError = Exception
    monkeypatch.setitem(sys.modules, "openai", sdk)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")

    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(_context(tmp_path), enable_ontology_observer=False)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    runtime.close(timeout=180)
    assert not calls


def test_selected_profile_rejects_changed_pack_bytes_and_wire_tampering(tmp_path: Path) -> None:
    authorize_local_level2(hermes_home=tmp_path)
    root = tmp_path / "memorii" / "open-graph-assets"
    pack = _pack(root, "fr")
    base = load_local_level2_authority(hermes_home=tmp_path)
    selected = OpenGraphProfileSelection.issue(
        installation_id=base["installation_id"], bootstrap_sidecar_digest=base["sidecar_digest"],
        model="configured-model", model_release_sha256="b" * 64, language_packs=(pack,),
    )
    assert selected.prompt_digest == open_graph_prompt_digest()
    assert selected.output_schema_digest == open_graph_schema_digest()
    path = tmp_path / "memorii" / "local-open-graph.json"
    _atomic_write(path, _canonical_json(selected.model_dump(mode="json")) + b"\n")
    (root / "fr" / "model.bin").write_bytes(b"changed")
    with pytest.raises(LocalLevel2AuthorityError, match="selection is unavailable"):
        load_local_open_graph_profile(hermes_home=tmp_path)
    (root / "fr" / "model.bin").write_bytes(b"test-asset:fr")
    wire = json.loads(path.read_text())
    wire["model"] = "unbound-model"
    path.write_text(json.dumps(wire, sort_keys=True, separators=(",", ":")) + "\n")
    with pytest.raises(LocalLevel2AuthorityError, match="selection is unavailable"):
        load_local_open_graph_profile(hermes_home=tmp_path)
    assert selected.qualifier_fingerprint is None


def test_v2_public_selection_binds_config_and_preserves_existing_profile_on_failure(tmp_path, monkeypatch):
    from memorii.core.semantic_ingestion.source_language_detection import FastTextSourceLanguageDetector

    authorize_local_level2(hermes_home=tmp_path)
    root = tmp_path / "memorii" / "open-graph-assets"
    stanza = _pack(root, "fr")
    spacy_file = root / "fr" / "independent-spacy.bin"
    spacy_file.write_bytes(b"independent-analyzer")
    detector_file = root / "detector.bin"
    detector_file.write_bytes(b"detector")
    spacy_asset = OpenGraphAsset(relative_path="fr/independent-spacy.bin", sha256=sha256(spacy_file.read_bytes()).hexdigest())
    detector = OpenGraphAsset(relative_path="detector.bin", sha256=sha256(detector_file.read_bytes()).hexdigest())
    spacy = OpenGraphSpacyPack(
        language="fr", analyzer_id="independent-spacy", library_version="1", adapter_version="1",
        distribution_wheel_sha256="b" * 64, processors=("parser",), assets=(spacy_asset,), model_path="fr",
    )
    structure = OpenGraphStructurePolicy(subject_dependencies=("nsubj",), object_dependencies=("obj",),
                                         argument_dependencies=(), terminal_punctuation=(".",))
    pairs = (OpenGraphLanguagePair(language="fr", stanza=stanza, spacy=spacy,
                                   stanza_structure=structure, spacy_structure=structure),)
    detector_checks = []
    monkeypatch.setattr(FastTextSourceLanguageDetector, "from_local_model",
                        lambda **kwargs: detector_checks.append(kwargs))
    config = dict(hermes_home=tmp_path, model="model-one", model_release_sha256="c" * 64,
                  language_model=detector, language_runtime_version="1",
                  minimum_probability_ppm=600_000, minimum_margin_ppm=100_000, language_pairs=pairs)
    selected = select_local_open_graph_profile_v2(**config)
    assert load_local_open_graph_profile(hermes_home=tmp_path) == selected
    assert detector_checks[0]["model_sha256"] == detector.sha256
    selected = select_local_open_graph_profile_v2(**{**config, "model": "model-two"})
    assert selected.model == "model-two"
    path = tmp_path / "memorii" / "local-open-graph.json"
    before = path.read_bytes()
    detector_file.write_bytes(b"changed")
    with pytest.raises(LocalLevel2AuthorityError, match="selection is unavailable"):
        select_local_open_graph_profile_v2(**{**config, "model": "model-three"})
    assert path.read_bytes() == before


def test_stale_open_selection_cannot_block_local_grant_revocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from memorii.integrations.hermes_factory import revoke_local_level2_structured_grant

    authorize_local_level2(hermes_home=tmp_path)
    authorize_local_structured_tool(hermes_home=tmp_path)
    root = tmp_path / "memorii" / "open-graph-assets"
    pack = _pack(root, "fr")
    base = load_local_level2_authority(hermes_home=tmp_path)
    selection = OpenGraphProfileSelection.issue(
        installation_id=base["installation_id"], bootstrap_sidecar_digest=base["sidecar_digest"],
        model="configured-model", model_release_sha256="b" * 64, language_packs=(pack,),
    )
    _atomic_write(tmp_path / "memorii" / "local-open-graph.json", _canonical_json(selection.model_dump(mode="json")) + b"\n")
    calls: list[object] = []
    sdk = ModuleType("openai")
    sdk.OpenAI = lambda **kwargs: calls.append(kwargs)
    sdk.OpenAIError = Exception
    monkeypatch.setitem(sys.modules, "openai", sdk)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    with pytest.raises(LocalLevel2AuthorityError, match="no independent qualifier"):
        factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
        factory.load()(_context(tmp_path), enable_ontology_observer=False)
    revoke_local_level2_structured_grant(context=_context(tmp_path), grant_kind="fact")
    assert not calls

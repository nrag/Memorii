"""Model assets and runtime must be explicitly bound to source segmentation."""

from __future__ import annotations

import sys
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion import model_sentence_profile
from memorii.core.semantic_ingestion.model_sentence_profile import (
    ModelSentenceSelection,
    SentenceModelAsset,
    SentenceRuntimeDependency,
)
from memorii.core.semantic_ingestion.sat_sentence_model import LocalSaTSentenceModel


def _selection(tmp_path, monkeypatch):
    names = ("config.json", "model.safetensors")
    token_names = ("tokenizer.json", "tokenizer_config.json")
    for directory, files in (("model", names), ("tokenizer", token_names)):
        path = tmp_path / directory
        path.mkdir()
        for name in files:
            (path / name).write_bytes((directory + "/" + name).encode())
    model_assets = tuple(SentenceModelAsset(relative_path="model/" + name,
                                            sha256=sha256(("model/" + name).encode()).hexdigest()) for name in names)
    token_assets = tuple(SentenceModelAsset(relative_path="tokenizer/" + name,
                                            sha256=sha256(("tokenizer/" + name).encode()).hexdigest()) for name in token_names)
    dependencies = tuple(SentenceRuntimeDependency(distribution=name, version="1.0") for name in (
        "huggingface-hub", "mosestokenizer", "numpy", "pandas", "safetensors", "scikit-learn", "scipy",
        "skops", "tokenizers", "torch", "tqdm", "transformers", "wtpsplit",
    ))
    monkeypatch.setattr(model_sentence_profile, "version", lambda _name: "1.0")
    selected = ModelSentenceSelection.issue(
        base_selection_digest="a" * 64, model_directory="model", tokenizer_directory="tokenizer",
        model_assets=model_assets, tokenizer_assets=token_assets,
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}", runtime_dependencies=dependencies,
        split_threshold_ppm=500_000, uncertainty_floor_ppm=25_000,
        max_parent_characters=4096, max_sentence_characters=2048,
    )
    return selected


def test_selection_binds_model_tokenizer_runtime_and_exact_profile(tmp_path, monkeypatch):
    selection = _selection(tmp_path, monkeypatch)
    selection.verify_inputs(base_selection_digest="a" * 64, asset_root=tmp_path)
    assert selection.authorizes_policy(selection.policy, base_selection_digest="a" * 64, asset_root=tmp_path)
    assert not selection.authorizes_policy(selection.policy, base_selection_digest="b" * 64, asset_root=tmp_path)
    assert not selection.authorizes_policy(selection.policy.model_copy(update={"split_threshold_ppm": 800_000}),
                                           base_selection_digest="a" * 64, asset_root=tmp_path)
    assert ModelSentenceSelection.model_validate_json(selection.model_dump_json()) == selection
    (tmp_path / "model" / "model.safetensors").write_bytes(b"altered")
    assert not selection.authorizes_policy(selection.policy, base_selection_digest="a" * 64, asset_root=tmp_path)


def test_unlisted_file_or_changed_runtime_is_not_silently_loaded(tmp_path, monkeypatch):
    selection = _selection(tmp_path, monkeypatch)
    (tmp_path / "model" / "unexpected.bin").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="inventory differs"):
        selection.verify_inputs(base_selection_digest="a" * 64, asset_root=tmp_path)
    (tmp_path / "model" / "unexpected.bin").unlink()
    monkeypatch.setattr(model_sentence_profile, "version", lambda _name: "2.0")
    with pytest.raises(ValueError, match="version differs"):
        selection.verify_inputs(base_selection_digest="a" * 64, asset_root=tmp_path)


def test_local_model_uses_only_enrolled_paths_and_offline_loading(tmp_path, monkeypatch):
    selection = _selection(tmp_path, monkeypatch)
    calls = []
    class FakeSaT:
        def __init__(self, model_path, **kwargs):
            calls.append((model_path, kwargs))

        def predict_proba(self, text):
            return [0.1] * len(text)

    monkeypatch.setitem(sys.modules, "wtpsplit", SimpleNamespace(SaT=FakeSaT))
    model = LocalSaTSentenceModel(selection=selection, base_selection_digest="a" * 64, asset_root=tmp_path)
    assert list(model.predict_probabilities("abc")) == [0.1, 0.1, 0.1]
    assert calls == [(str(tmp_path / "model"), {
        "tokenizer_name_or_path": str(tmp_path / "tokenizer"),
        "from_pretrained_kwargs": {"local_files_only": True},
    })]
    assert (model.model_digest, model.tokenizer_digest, model.runtime_digest, model.adapter_digest) == (
        selection.policy.model_digest, selection.policy.tokenizer_digest,
        selection.policy.runtime_digest, selection.policy.adapter_digest,
    )


def test_local_selection_uses_separate_sidecar_and_preserves_existing_selection(tmp_path, monkeypatch):
    from memorii.integrations import hermes_local_authority as local

    local.authorize_local_level2(hermes_home=tmp_path)
    root = tmp_path / "memorii" / "open-graph-assets"
    root.mkdir()
    selection = _selection(root, monkeypatch)
    original_sidecar = tmp_path / "memorii" / "local-open-graph.json"
    original_sidecar.write_bytes(b"preserved v2 profile")
    with pytest.raises(local.LocalLevel2AuthorityError, match="SaT/XLM.*retired"):
        local.select_local_model_sentence_selection(hermes_home=tmp_path, selection=selection)
    assert original_sidecar.read_bytes() == b"preserved v2 profile"
    assert not (tmp_path / "memorii" / "local-model-sentence.json").exists()




def test_operator_can_inventory_and_select_explicit_local_model(tmp_path, monkeypatch, capsys):
    from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2
    from memorii.integrations import hermes_local_authority as local

    local.authorize_local_level2(hermes_home=tmp_path)
    root = tmp_path / "memorii" / "open-graph-assets"
    root.mkdir()
    _selection(root, monkeypatch)
    base = OpenGraphProfileSelectionV2.model_construct(selection_digest="a" * 64)
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_kwargs: base)
    arguments = ["select-model-sentence", "--hermes-home", str(tmp_path), "--model-directory", "model",
                 "--tokenizer-directory", "tokenizer", "--split-threshold-ppm", "500000",
                 "--uncertainty-floor-ppm", "25000", "--max-parent-characters", "4096",
                 "--max-sentence-characters", "2048"]
    assert local.main(arguments) == 1
    assert "SaT/XLM" in capsys.readouterr().out
    assert not (tmp_path / "memorii" / "local-model-sentence.json").exists()




def test_archived_selection_retains_verified_assets_across_configuration_change(tmp_path, monkeypatch):
    from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
        OpenGraphAsset,
        OpenGraphLanguagePair,
        OpenGraphProfileSelectionV2,
        OpenGraphSpacyPack,
        OpenGraphStanzaPack,
        OpenGraphStructurePolicy,
    )
    from memorii.integrations import hermes_local_authority as local

    root = tmp_path / "memorii" / "open-graph-assets"
    root.mkdir(parents=True)
    initial = _selection(root, monkeypatch)

    def asset(name):
        data = name.encode()
        (root / name).write_bytes(data)
        return OpenGraphAsset(relative_path=name, sha256=sha256(data).hexdigest())

    common = dict(language="fr", library_version="1", adapter_version="1", distribution_wheel_sha256="a" * 64)
    structure = OpenGraphStructurePolicy(subject_dependencies=("nsubj",), object_dependencies=("obj",),
                                         argument_dependencies=("amod",), terminal_punctuation=(".",))
    pair = OpenGraphLanguagePair(language="fr", stanza_structure=structure, spacy_structure=structure,
        stanza=OpenGraphStanzaPack(analyzer_id="stanza-fr", processors=("tokenize", "pos", "lemma", "depparse", "ner"),
                                   assets=(asset("stanza"),), **common),
        spacy=OpenGraphSpacyPack(analyzer_id="spacy-fr", processors=("parser",), model_path=".",
                                 assets=(asset("spacy"),), **common))
    base = OpenGraphProfileSelectionV2.issue(
        installation_id="b" * 64, bootstrap_sidecar_digest="c" * 64, model="configured",
        model_release_sha256="d" * 64, language_model=asset("detector"), language_runtime_version="1",
        minimum_probability_ppm=500_000, minimum_margin_ppm=150_000, language_pairs=(pair,),
    )
    selected = ModelSentenceSelection.issue(
        base_selection_digest=base.selection_digest, model_directory=initial.model_directory,
        tokenizer_directory=initial.tokenizer_directory, model_assets=initial.model_assets,
        tokenizer_assets=initial.tokenizer_assets, python_version=initial.python_version,
        runtime_dependencies=initial.runtime_dependencies, split_threshold_ppm=500_000,
        uncertainty_floor_ppm=25_000, max_parent_characters=4096, max_sentence_characters=2048,
    )
    monkeypatch.setattr(local, "_private_luna_stanza_base_consent", lambda **_kwargs: {
        "installation_id": "b" * 64, "sidecar_digest": "c" * 64,
    })
    local.authorize_local_level2(hermes_home=tmp_path)
    current_base = {"value": base}
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_kwargs: current_base["value"])
    local.archive_local_model_sentence_selection(hermes_home=tmp_path, base=base, selection=selected)
    (root / "model" / "model.safetensors").write_bytes(b"replacement model")
    new_model_assets = tuple(
        SentenceModelAsset(relative_path=item.relative_path, sha256=sha256(b"replacement model").hexdigest())
        if item.relative_path == "model/model.safetensors" else item for item in initial.model_assets
    )
    next_base = OpenGraphProfileSelectionV2.issue(
        installation_id="b" * 64, bootstrap_sidecar_digest="c" * 64, model="another-model",
        model_release_sha256="e" * 64, language_model=base.language_model, language_runtime_version="1",
        minimum_probability_ppm=500_000, minimum_margin_ppm=150_000, language_pairs=(pair,),
    )
    next_selection = ModelSentenceSelection.issue(
        base_selection_digest=next_base.selection_digest, model_directory=initial.model_directory,
        tokenizer_directory=initial.tokenizer_directory, model_assets=new_model_assets,
        tokenizer_assets=initial.tokenizer_assets, python_version=initial.python_version,
        runtime_dependencies=initial.runtime_dependencies, split_threshold_ppm=500_000,
        uncertainty_floor_ppm=25_000, max_parent_characters=4096, max_sentence_characters=2048,
    )
    current_base["value"] = next_base
    local.archive_local_model_sentence_selection(hermes_home=tmp_path, base=next_base, selection=next_selection)
    local._atomic_write(tmp_path / "memorii" / "local-model-sentence.json",
                        local._canonical_json(next_selection.model_dump(mode="json")) + b"\n")
    assert local.load_local_model_sentence_selection(hermes_home=tmp_path) == next_selection
    (root / "detector").write_bytes(b"replacement detector")
    restored_base, restored_sentence, archived_assets = local.load_archived_local_model_sentence_selection(
        hermes_home=tmp_path, base_digest=base.selection_digest, sentence_digest=selected.selection_digest,
    )
    assert (restored_base, restored_sentence) == (base, selected)
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
    from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
    from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet

    archived_lanes = SourceLiteralV3LaneSet(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle()),
        selection=restored_base, installation_id=base.installation_id,
        bootstrap_sidecar_digest=base.bootstrap_sidecar_digest, asset_root=archived_assets,
        detector_fingerprint="d" * 64,
    )
    assert archived_lanes.for_language("fr").stanza_manifest == pair.stanza.manifest().contract()
    assert (archived_assets / "detector").read_bytes() == b"detector"
    assert (archived_assets / "model" / "model.safetensors").read_bytes() == b"model/model.safetensors"
    assert local.find_archived_local_model_sentence_selection(
        hermes_home=tmp_path, base_digest=base.selection_digest, policy=selected.policy,
    ) == (base, selected, archived_assets)
    alternate_fields = selected.policy.model_dump(exclude={"schema_id", "schema_version", "policy_digest"})
    alternate_fields["split_threshold_ppm"] = 800_000
    alternate_policy = type(selected.policy).create(**alternate_fields)
    with pytest.raises(ValueError, match="absent or ambiguous"):
        local.find_archived_local_model_sentence_selection(
            hermes_home=tmp_path, base_digest=base.selection_digest, policy=alternate_policy,
        )
    (archived_assets / "detector").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="detector model"):
        local.load_archived_local_model_sentence_selection(
            hermes_home=tmp_path, base_digest=base.selection_digest, sentence_digest=selected.selection_digest,
        )

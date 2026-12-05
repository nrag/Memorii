from hashlib import sha256

import pytest
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphProfileSelectionV2,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)


def test_v2_binds_two_analyzers_detector_and_configured_language(tmp_path, monkeypatch):
    def asset(name, data):
        (tmp_path / name).write_bytes(data)
        return OpenGraphAsset(relative_path=name, sha256=sha256(data).hexdigest())

    stanza_asset, spacy_asset, model_asset = asset("stanza", b"one"), asset("spacy", b"two"), asset("lid", b"three")
    common = dict(language="fr", library_version="1", adapter_version="1", distribution_wheel_sha256="a" * 64)
    stanza = OpenGraphStanzaPack(analyzer_id="stanza-fr", processors=("tokenize", "pos", "lemma", "depparse", "ner"),
                                 assets=(stanza_asset,), **common)
    spacy = OpenGraphSpacyPack(analyzer_id="spacy-fr", processors=("parser",), assets=(spacy_asset,),
                               model_path=".", **common)
    structure = OpenGraphStructurePolicy(subject_dependencies=("nsubj",), object_dependencies=("obj",),
                                         argument_dependencies=("amod",), terminal_punctuation=(".",))
    pair = OpenGraphLanguagePair(language="fr", stanza=stanza, spacy=spacy,
                                 stanza_structure=structure, spacy_structure=structure)
    selection = OpenGraphProfileSelectionV2.issue(
        installation_id="b" * 64, bootstrap_sidecar_digest="c" * 64, model="configured-model",
        model_release_sha256="d" * 64, language_model=model_asset, language_runtime_version="0.9.2",
        minimum_probability_ppm=500_000, minimum_margin_ppm=150_000, language_pairs=(pair,),
    )
    selection.verify_inputs(installation_id="b" * 64, bootstrap_sidecar_digest="c" * 64, asset_root=tmp_path)
    assert selection.language_pairs[0].spacy.manifest().analyzer_kind == "spacy"
    from importlib.resources import files
    from types import SimpleNamespace

    for changed in ("semantic_ingestion/bootstrap_v3_member_identity.py",
                    "semantic_ingestion/bootstrap_v3_interpreter.py", "semantic_ingestion/bootstrap_graph_builtin.py"):
        class ChangedIdentitySource:
            def __init__(self, changed_path):
                self.changed_path = changed_path

            def joinpath(self, path):
                actual = files("memorii.core").joinpath(path)
                if path == self.changed_path:
                    return SimpleNamespace(read_bytes=lambda: actual.read_bytes() + b"\n# changed")
                return actual

        with monkeypatch.context() as patch:
            patch.setattr("memorii.core.semantic_ingestion.open_luna_stanza_profile.files",
                          lambda package, selected=changed: ChangedIdentitySource(selected) if package == "memorii.core" else files(package))
            with pytest.raises(ValueError, match="component"):
                selection.verify_inputs(installation_id="b" * 64, bootstrap_sidecar_digest="c" * 64, asset_root=tmp_path)
    with pytest.raises(ValueError):
        OpenGraphProfileSelectionV2.model_validate({**selection.model_dump(), "minimum_margin_ppm": 1})
    (tmp_path / "lid").write_bytes(b"changed")
    with pytest.raises(ValueError, match="detector model"):
        selection.verify_inputs(installation_id="b" * 64, bootstrap_sidecar_digest="c" * 64, asset_root=tmp_path)

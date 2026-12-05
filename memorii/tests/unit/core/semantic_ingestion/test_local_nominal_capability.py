"""Local nominal selection is explicit, installation-bound and rechecked."""
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.nominal_role_profile import (
    NominalCapabilityConfigV1,
    NominalCapabilitySelectionV1,
    NominalLanguagePackV1,
)
from memorii.core.semantic_ingestion.nominal_role_replay import directory_fingerprint
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphAsset, OpenGraphProfileSelectionV2
from memorii.integrations import hermes_local_authority as local


def _config(root):
    def asset(name):
        (root / name).write_text(name)
        return OpenGraphAsset(relative_path=name, sha256=sha256(name.encode()).hexdigest())
    model = root / "model"
    model.mkdir()
    (model / "config.json").write_text("offline model")
    return NominalCapabilityConfigV1(
        wordnet=asset("wordnet"), multilingual=asset("omw"), nomlex=asset("nomlex"),
        role_model_relative_path="model", role_model_fingerprint=directory_fingerprint(model),
        language_packs=(NominalLanguagePackV1(language="en", index_kind="wordnet_direct"),),
    )


def test_operator_selection_is_separate_and_stale_assets_fail(tmp_path, monkeypatch):
    local.authorize_local_level2(hermes_home=tmp_path)
    root = tmp_path / "memorii" / "open-graph-assets"
    root.mkdir()
    config = _config(root)
    base = OpenGraphProfileSelectionV2.model_construct(selection_digest="a" * 64,
                                                        language_pairs=(SimpleNamespace(language="en"),))
    current_base = [base]
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **kwargs: current_base[0])
    existing = tmp_path / "memorii" / "local-open-graph.json"
    existing.write_bytes(b"existing base profile")
    assert local.load_local_nominal_capability(hermes_home=tmp_path) is None
    selection = NominalCapabilitySelectionV1.create(
        base_profile=base, wordnet=config.wordnet, multilingual=config.multilingual, nomlex=config.nomlex,
        role_model_relative_path=config.role_model_relative_path,
        role_model_fingerprint=config.role_model_fingerprint, language_packs=config.language_packs,
    )
    local._atomic_write(tmp_path / "memorii" / "local-nominal-capability.json",
                        local._canonical_json(selection.model_dump(mode="json")) + b"\n")
    assert existing.read_bytes() == b"existing base profile"
    assert local.load_local_nominal_capability(hermes_home=tmp_path) == selection
    assert local.local_nominal_capability_is_current(hermes_home=tmp_path, selection=selection)
    current_base[0] = OpenGraphProfileSelectionV2.model_construct(selection_digest="b" * 64,
        language_pairs=(SimpleNamespace(language="en"),))
    assert not local.local_nominal_capability_is_current(hermes_home=tmp_path, selection=selection)
    current_base[0] = base
    (root / "wordnet").write_text("changed")
    assert not local.local_nominal_capability_is_current(hermes_home=tmp_path, selection=selection)
    with pytest.raises(local.LocalLevel2AuthorityError):
        local.select_local_nominal_capability(hermes_home=tmp_path, config=config)


def test_operator_cli_reads_explicit_json_config(tmp_path, monkeypatch, capsys):
    local.authorize_local_level2(hermes_home=tmp_path)
    root = tmp_path / "memorii" / "open-graph-assets"
    root.mkdir()
    config = _config(root)
    base = OpenGraphProfileSelectionV2.model_construct(selection_digest="a" * 64,
                                                        language_pairs=(SimpleNamespace(language="en"),))
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **kwargs: base)
    path = tmp_path / "nominal-config.json"
    path.write_text(config.model_dump_json(indent=2))
    assert local.main(["select-nominal-capability", "--hermes-home", str(tmp_path), "--config", str(path)]) == 1
    output = capsys.readouterr().out
    assert '"available":false' in output and "XLM" in output
    assert local.load_local_nominal_capability(hermes_home=tmp_path) is None


def test_factory_rejects_xlm_nominal_before_loading_any_assets():
    from memorii.integrations.hermes_factory import _build_local_level2_runtime_binding

    with pytest.raises(local.LocalLevel2AuthorityError, match="XLM nominal"):
        _build_local_level2_runtime_binding(object(), _enable_experimental_nominal=True)


def test_operator_can_inspect_config_schema(capsys):
    assert local.main(["nominal-capability-schema"]) == 0
    assert '"NominalCapabilityConfigV1"' in capsys.readouterr().out

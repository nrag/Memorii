from __future__ import annotations

import json
import zipfile
from hashlib import sha256

import pytest
from prepare_open_graph_assets import prepare


@pytest.fixture
def asset_spec(tmp_path):
    stanza = tmp_path / "stanza"
    (stanza / "fr").mkdir(parents=True)
    (stanza / "fr" / "model").write_bytes(b"stanza-model")
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.cfg").write_text("[components]\n")
    detector = tmp_path / "language.ftz"
    detector.write_bytes(b"detector")
    wheel = tmp_path / "spacy-9.1.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("spacy-9.1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: spacy\nVersion: 9.1.0\n")
        archive.writestr("spacy-9.1.0.dist-info/WHEEL", "Wheel-Version: 1.0\n")
        archive.writestr("spacy/__init__.py", "__version__ = '9.1.0'\n")
    runtime = tmp_path / "runtime"
    (runtime / "spacy").mkdir(parents=True)
    (runtime / "spacy" / "__init__.py").write_text("__version__ = '9.1.0'\n")
    structure = {"subject_dependencies": ["nsubj"], "object_dependencies": ["obj"],
                 "argument_dependencies": ["det"], "terminal_punctuation": ["."]}
    stanza_pack = {"language": "fr", "assets": [{"relative_path": "fr/model",
                                                    "sha256": sha256(b"stanza-model").hexdigest()}]}
    packs = tmp_path / "packs.json"
    packs.write_text(json.dumps([{"pack": stanza_pack, "structure": structure}]))
    spec = {"language_model": str(detector), "language_runtime_version": "0.9.2",
            "minimum_probability_ppm": 500_000, "minimum_margin_ppm": 150_000,
            "stanza_assets": str(stanza), "stanza_packs": str(packs), "spacy_runtime": str(runtime),
            "spacy_packs": [{"language": "fr", "model_directory": str(model), "distribution_wheel": str(wheel),
                             "adapter_version": "1", "structure": structure}]}
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(spec))
    return spec_path, wheel, structure


def test_prepare_pins_supplied_assets_and_actual_wheel_without_changing_structures(tmp_path, asset_spec):
    spec_path, wheel, structure = asset_spec
    output_assets, output_config = tmp_path / "assets", tmp_path / "config.json"
    prepare(spec=spec_path, output_assets=output_assets, output_config=output_config)
    config = json.loads(output_config.read_text())
    pair, = config["language_pairs"]
    assert pair["spacy"]["library_version"] == "9.1.0"
    assert pair["spacy"]["distribution_wheel_sha256"] == sha256(wheel.read_bytes()).hexdigest()
    assert pair["stanza_structure"] == pair["spacy_structure"] == structure
    assert (output_assets / "fr" / "model").read_bytes() == b"stanza-model"
    assert (output_assets / "spacy" / "fr" / "config.cfg").is_file()
    with pytest.raises(ValueError, match="must not already exist"):
        prepare(spec=spec_path, output_assets=output_assets, output_config=output_config)


def test_prepare_rejects_changed_stanza_asset_before_publishing(tmp_path, asset_spec):
    spec_path, _, _ = asset_spec
    (tmp_path / "stanza" / "fr" / "model").write_bytes(b"substituted")
    with pytest.raises(ValueError, match="digest does not match"):
        prepare(spec=spec_path, output_assets=tmp_path / "assets-2", output_config=tmp_path / "config-2.json")
    assert not (tmp_path / "assets-2").exists()
    assert not (tmp_path / "config-2.json").exists()


def test_prepare_rejects_spacy_runtime_not_matching_the_wheel(tmp_path, asset_spec):
    spec_path, _, _ = asset_spec
    (tmp_path / "runtime" / "spacy" / "__init__.py").write_text("changed\n")
    with pytest.raises(ValueError, match="runtime differs"):
        prepare(spec=spec_path, output_assets=tmp_path / "assets-3", output_config=tmp_path / "config-3.json")
    assert not (tmp_path / "assets-3").exists()
    assert not (tmp_path / "config-3.json").exists()

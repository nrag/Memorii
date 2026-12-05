"""Nominal capability remains opt-in and pins its independent assets."""
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.nominal_role_profile import (
    NominalCapabilitySelectionV1,
    NominalLanguagePackV1,
)
from memorii.core.semantic_ingestion.nominal_role_replay import directory_fingerprint
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphAsset, OpenGraphProfileSelectionV2


def test_nominal_profile_pins_base_profile_model_and_lexical_assets(tmp_path, monkeypatch):
    def asset(name):
        path = tmp_path / name
        path.write_text(name)
        return OpenGraphAsset(relative_path=name, sha256=sha256(name.encode()).hexdigest())

    base = OpenGraphProfileSelectionV2.model_construct(selection_digest="a" * 64,
                                                        language_pairs=(SimpleNamespace(language="en"),))
    wn, omw, nomlex = (asset(value) for value in ("wn", "omw", "nomlex"))
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_text("local model")
    selection = NominalCapabilitySelectionV1.create(
        base_profile=base, wordnet=wn, multilingual=omw, nomlex=nomlex,
        role_model_relative_path="model", role_model_fingerprint=directory_fingerprint(model),
        language_packs=(NominalLanguagePackV1(language="en", index_kind="wordnet_direct"),),
    )
    selection.verify_inputs(base_profile=base, asset_root=tmp_path)
    assert NominalCapabilitySelectionV1.model_validate_json(selection.model_dump_json()) == selection
    (tmp_path / "wn").write_text("changed")
    with pytest.raises(ValueError, match="digest mismatch"):
        selection.verify_inputs(base_profile=base, asset_root=tmp_path)
    (tmp_path / "wn").write_text("wn")
    (model / "config.json").write_text("changed")
    with pytest.raises(ValueError, match="model fingerprint"):
        selection.verify_inputs(base_profile=base, asset_root=tmp_path)
    (model / "config.json").write_text("local model")
    monkeypatch.setattr("memorii.core.semantic_ingestion.nominal_role_profile.nominal_component_fingerprint", lambda: "f" * 64)
    with pytest.raises(ValueError, match="components"):
        selection.verify_inputs(base_profile=base, asset_root=tmp_path)


def test_relational_patterns_and_scope_are_explicit_pack_data():
    from memorii.core.semantic_ingestion.nominal_role_profile import (
        NominalDependencyStepV1,
        RelationalNounPackV1,
        RelationalNounPatternV1,
        RelationalNounScopeV1,
    )

    up = NominalDependencyStepV1(direction="up", relations=("nsubj",))
    down = NominalDependencyStepV1(direction="down", relations=("nmod",))
    copula = NominalDependencyStepV1(direction="down", relations=("cop",))
    pattern = RelationalNounPatternV1(predicate_upos=("NOUN",), subject_path=(down,), object_path=(up,),
                                      assertion_path=(up, copula), assertion_upos=("AUX",))
    assert "label_mode" not in pattern.model_dump(mode="python")
    assert "type_head_upos" not in pattern.model_dump(mode="python")
    assert "label_end_path" not in pattern.model_dump(mode="python")
    assert "assertion_scope" not in pattern.model_dump(mode="python")
    assert "label_mode" not in pattern.model_dump(mode="json")
    assert "assertion_scope" not in pattern.model_dump(mode="json")
    scoped = pattern.model_copy(update={"assertion_scope": "prefix_through_roles",
        "continuation_path": (NominalDependencyStepV1(direction="down", relations=("conj",)),),
        "continuation_relations": ("cc", "cop", "nsubj"),
        "boundary_relations": ("cc",), "boundary_lemmas": ("and",)})
    assert RelationalNounPatternV1.model_validate_json(scoped.model_dump_json()) == scoped
    multiple = scoped.model_copy(update={"continuation_extra_paths": ((down,),)})
    assert RelationalNounPatternV1.model_validate_json(multiple.model_dump_json()) == multiple
    assert scoped.runtime().assertion_scope == "prefix_through_roles"
    assert scoped.runtime().continuation_relations == frozenset({"cc", "cop", "nsubj"})
    marker = pattern.model_copy(update={"label_mode": "verb_marker"})
    assert marker.model_dump(mode="python")["label_mode"] == "verb_marker"
    assert RelationalNounPatternV1.model_validate_json(marker.model_dump_json()) == marker
    typed = pattern.model_copy(update={"type_head_upos": ("NOUN",)})
    assert RelationalNounPatternV1.model_validate_json(typed.model_dump_json()) == typed
    phrase = pattern.model_copy(update={"label_mode": "verb_argument", "label_end_path": (up,)})
    assert RelationalNounPatternV1.model_validate_json(phrase.model_dump_json()) == phrase
    scope = RelationalNounScopeV1(allowed_dependencies=("case", "cop", "det", "nmod", "nsubj", "punct", "root"),
                                  forbidden_lemmas=("not",), forbidden_features=(("Polarity", "Neg"),),
                                  terminal_punctuation=(".",))
    pack = RelationalNounPackV1(stanza_patterns=(pattern,), spacy_patterns=(pattern,),
                                stanza_scope=scope, spacy_scope=scope)
    language = NominalLanguagePackV1(language="en", index_kind="wordnet_direct", relational_noun=pack)
    assert "label_mode" not in language.model_dump(mode="python")["relational_noun"]["stanza_patterns"][0]
    assert language.relational_noun.stanza_patterns[0].runtime().subject_path[0].relations == frozenset({"nmod"})
    assert language.relational_noun.stanza_scope.runtime().forbidden_lemmas == frozenset({"not"})
    selected_pack = pack.model_copy(update={"stanza_patterns": (typed,), "spacy_patterns": (marker,)})
    selected_language = language.model_copy(update={"relational_noun": selected_pack})
    fake_asset = OpenGraphAsset(relative_path="asset", sha256="b" * 64)
    selected = NominalCapabilitySelectionV1.create(
        base_profile=OpenGraphProfileSelectionV2.model_construct(selection_digest="a" * 64),
        wordnet=fake_asset, multilingual=fake_asset, nomlex=fake_asset, role_model_relative_path="model",
        role_model_fingerprint="c" * 64, language_packs=(selected_language,))
    assert NominalCapabilitySelectionV1.model_validate_json(selected.model_dump_json()) == selected
    legacy = NominalCapabilitySelectionV1.create(
        base_profile=OpenGraphProfileSelectionV2.model_construct(selection_digest="a" * 64),
        wordnet=fake_asset, multilingual=fake_asset, nomlex=fake_asset, role_model_relative_path="model",
        role_model_fingerprint="c" * 64, language_packs=(language,))
    assert NominalCapabilitySelectionV1.model_validate_json(legacy.model_dump_json()) == legacy
    with pytest.raises(ValueError):
        RelationalNounScopeV1(allowed_dependencies=("root",), forbidden_lemmas=("NOT",),
                              forbidden_features=(("Polarity", "Neg"),), terminal_punctuation=(".",))

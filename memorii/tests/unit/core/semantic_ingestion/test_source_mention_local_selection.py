"""Explicit source-mention selection follows the current open profile."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.nominal_role_profile import (
    NominalDependencyStepV1,
    RelationalNounPatternV1,
    RelationalNounScopeV1,
)
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2
from memorii.core.semantic_ingestion.source_clause_evidence import SourceClauseLanePolicyV1, SourceClausePackV1
from memorii.core.semantic_ingestion.source_literal_date_role import (
    SourceDateRoleLanePolicyV1,
    SourceDateRolePackV1,
    SourceLiteralDateSelectionV2,
)
from memorii.core.semantic_ingestion.source_nominal_date_observation import NominalDateLanePolicyV1, NominalDatePackV1
from memorii.core.semantic_ingestion.source_syntax_observation import SourceSyntaxPackV1
from memorii.integrations import hermes_local_authority as local


def test_mention_selection_round_trips_and_rejects_changed_base(tmp_path, monkeypatch):
    (tmp_path / "memorii").mkdir()
    monkeypatch.setattr(local, "_canonical_home", lambda home: home)
    monkeypatch.setattr(local, "local_level2_consent_lease", lambda **_: nullcontext())
    base = OpenGraphProfileSelectionV2.model_construct(selection_digest="a" * 64)
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base)
    assert local.load_local_source_mention_capability(hermes_home=tmp_path) is None
    selection = local.select_local_source_mention_capability(hermes_home=tmp_path)
    assert local.load_local_source_mention_capability(hermes_home=tmp_path) == selection
    assert local.local_source_mention_capability_is_current(hermes_home=tmp_path, selection=selection)
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base.model_copy(update={
        "selection_digest": "b" * 64,
    }))
    assert not local.local_source_mention_capability_is_current(hermes_home=tmp_path, selection=selection)
    with pytest.raises(local.LocalLevel2AuthorityError):
        local.load_local_source_mention_capability(hermes_home=tmp_path)


def test_mention_selection_requires_open_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(local, "_canonical_home", lambda home: home)
    monkeypatch.setattr(local, "local_level2_consent_lease", lambda **_: nullcontext())
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: None)
    with pytest.raises(local.LocalLevel2AuthorityError):
        local.select_local_source_mention_capability(hermes_home=tmp_path)


def test_syntax_selection_binds_mention_profile_and_language_pack(tmp_path, monkeypatch):
    (tmp_path / "memorii").mkdir()
    monkeypatch.setattr(local, "_canonical_home", lambda home: home)
    monkeypatch.setattr(local, "local_level2_consent_lease", lambda **_: nullcontext())
    base = OpenGraphProfileSelectionV2.model_construct(
        selection_digest="a" * 64, language_pairs=(SimpleNamespace(language="en"),),
    )
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base)
    pack = SourceSyntaxPackV1.create(language="en", stanza_phrase_head_upos=("NOUN",),
        spacy_phrase_head_upos=("NOUN",), stanza_subtree_relations=("amod",), shared_token_upos=("VERB",))
    assert local.load_local_source_syntax_capability(hermes_home=tmp_path) is None
    with pytest.raises(local.LocalLevel2AuthorityError):
        local.select_local_source_syntax_capability(hermes_home=tmp_path, language_packs=(pack,))
    local.select_local_source_mention_capability(hermes_home=tmp_path)
    selected = local.select_local_source_syntax_capability(hermes_home=tmp_path, language_packs=(pack,))
    assert local.load_local_source_syntax_capability(hermes_home=tmp_path) == selected
    assert local.local_source_syntax_capability_is_current(hermes_home=tmp_path, selection=selected)
    missing_pack = SourceSyntaxPackV1.create(language="fr", stanza_phrase_head_upos=("NOUN",),
        spacy_phrase_head_upos=("NOUN",), stanza_subtree_relations=("amod",), shared_token_upos=("VERB",))
    with pytest.raises(local.LocalLevel2AuthorityError):
        local.select_local_source_syntax_capability(hermes_home=tmp_path, language_packs=(missing_pack,))


def test_literal_date_selection_binds_current_open_profile(tmp_path, monkeypatch):
    (tmp_path / "memorii").mkdir()
    monkeypatch.setattr(local, "_canonical_home", lambda home: home)
    monkeypatch.setattr(local, "local_level2_consent_lease", lambda **_: nullcontext())
    base = OpenGraphProfileSelectionV2.model_construct(selection_digest="a" * 64)
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base)
    assert local.load_local_source_literal_date_capability(hermes_home=tmp_path) is None
    selection = local.select_local_source_literal_date_capability(hermes_home=tmp_path)
    assert local.load_local_source_literal_date_capability(hermes_home=tmp_path) == selection
    assert local.local_source_literal_date_capability_is_current(hermes_home=tmp_path, selection=selection)
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base.model_copy(update={
        "selection_digest": "b" * 64,
    }))
    assert not local.local_source_literal_date_capability_is_current(hermes_home=tmp_path, selection=selection)


def test_literal_date_role_selection_binds_language_and_base(tmp_path, monkeypatch):
    (tmp_path / "memorii").mkdir()
    monkeypatch.setattr(local, "_canonical_home", lambda home: home)
    monkeypatch.setattr(local, "local_level2_consent_lease", lambda **_: nullcontext())
    base = OpenGraphProfileSelectionV2.model_construct(
        selection_digest="a" * 64, language_pairs=(SimpleNamespace(language="en"),),
    )
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base)
    policy = SourceDateRoleLanePolicyV1(
        subject_dependencies=("nsubj",), date_dependencies=("obl",),
        subtree_dependencies=("compound",), allowed_dependencies=("nsubj", "obl", "root"),
        forbidden_lemmas=("if", "not"),
        forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
        terminal_punctuation=(".",),
    )
    pack = SourceDateRolePackV1.create(language="en", stanza=policy, spacy=policy)
    selection = local.select_local_source_literal_date_capability(hermes_home=tmp_path, language_packs=(pack,))
    assert local.load_local_source_literal_date_capability(hermes_home=tmp_path) == selection
    assert local.local_source_literal_date_capability_is_current(hermes_home=tmp_path, selection=selection)
    other_pack = SourceDateRolePackV1.create(language="fr", stanza=policy, spacy=policy)
    with pytest.raises(local.LocalLevel2AuthorityError):
        local.select_local_source_literal_date_capability(hermes_home=tmp_path, language_packs=(other_pack,))
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base.model_copy(update={
        "selection_digest": "b" * 64,
    }))
    assert not local.local_source_literal_date_capability_is_current(hermes_home=tmp_path, selection=selection)


def test_clause_selection_binds_language_and_base(tmp_path, monkeypatch):
    (tmp_path / "memorii").mkdir()
    monkeypatch.setattr(local, "_canonical_home", lambda home: home)
    monkeypatch.setattr(local, "local_level2_consent_lease", lambda **_: nullcontext())
    base = OpenGraphProfileSelectionV2.model_construct(
        selection_digest="a" * 64, language_pairs=(SimpleNamespace(language="en"),),
    )
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base)
    policy = SourceClauseLanePolicyV1(subject_dependencies=("nsubj",), object_dependencies=("obj",),
        argument_dependencies=("compound", "det"), coordination_dependencies=("conj",),
        coordinator_dependencies=("cc",), coordinator_lemmas=("and",), forbidden_lemmas=("if", "not"),
        forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
        terminal_punctuation=(".",))
    pack = SourceClausePackV1.create(language="en", stanza=policy, spacy=policy)
    assert local.load_local_source_clause_capability(hermes_home=tmp_path) is None
    selection = local.select_local_source_clause_capability(hermes_home=tmp_path, language_packs=(pack,))
    assert local.load_local_source_clause_capability(hermes_home=tmp_path) == selection
    assert local.local_source_clause_capability_is_current(hermes_home=tmp_path, selection=selection)
    other = SourceClausePackV1.create(language="fr", stanza=policy, spacy=policy)
    with pytest.raises(local.LocalLevel2AuthorityError):
        local.select_local_source_clause_capability(hermes_home=tmp_path, language_packs=(other,))
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base.model_copy(update={
        "selection_digest": "b" * 64,
    }))
    assert not local.local_source_clause_capability_is_current(hermes_home=tmp_path, selection=selection)


def test_nominal_date_selection_requires_matching_open_and_date_languages(tmp_path, monkeypatch):
    (tmp_path / "memorii").mkdir()
    monkeypatch.setattr(local, "_canonical_home", lambda home: home)
    monkeypatch.setattr(local, "local_level2_consent_lease", lambda **_: nullcontext())
    base = OpenGraphProfileSelectionV2.model_construct(
        selection_digest="a" * 64, language_pairs=(SimpleNamespace(language="en"), SimpleNamespace(language="es")),
    )
    date = SourceLiteralDateSelectionV2.model_construct(language_packs=(SimpleNamespace(language="en"),))
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base)
    monkeypatch.setattr(local, "load_local_source_literal_date_capability", lambda **_: date)
    up = NominalDependencyStepV1(direction="up", relations=("obj",))
    down = NominalDependencyStepV1(direction="down", relations=("nsubj",))
    pattern = RelationalNounPatternV1(predicate_upos=("NOUN",), subject_path=(up, down),
        object_path=(down,), assertion_path=(up,), assertion_upos=("VERB",), name_component_upos=("PROPN",))
    scope = RelationalNounScopeV1(allowed_dependencies=("nsubj", "obj", "root"),
        forbidden_lemmas=("if", "not"), forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
        terminal_punctuation=(".",))
    policy = NominalDateLanePolicyV1(pattern=pattern, scope=scope, governor_lemmas=("have",))
    english = NominalDatePackV1.create(language="en", stanza=policy, spacy=policy)
    spanish = NominalDatePackV1.create(language="es", stanza=policy, spacy=policy)
    assert local.load_local_source_nominal_date_capability(hermes_home=tmp_path) is None
    selection = local.select_local_source_nominal_date_capability(hermes_home=tmp_path, language_packs=(english,))
    assert local.load_local_source_nominal_date_capability(hermes_home=tmp_path) == selection
    assert local.local_source_nominal_date_capability_is_current(hermes_home=tmp_path, selection=selection)
    with pytest.raises(local.LocalLevel2AuthorityError):
        local.select_local_source_nominal_date_capability(hermes_home=tmp_path, language_packs=(spanish,))
    monkeypatch.setattr(local, "load_local_source_literal_date_capability", lambda **_: None)
    assert not local.local_source_nominal_date_capability_is_current(hermes_home=tmp_path, selection=selection)

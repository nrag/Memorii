"""An event-state language pack is an explicit local capability selection."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from memorii.core.semantic_ingestion.source_event_capability import EventLanguagePack
from memorii.integrations import hermes_local_authority as local
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture


def test_event_profile_is_explicit_canonical_and_bound_to_selected_manifests(tmp_path, monkeypatch):
    _, _, selection = _fixture("Lina called Vega.", (
        ("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
        ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()),
    ))
    def manifest(policy):
        value = SimpleNamespace(manifest_digest=policy.analyzer_manifest_digest,
                                analyzer_fingerprint=policy.analyzer_fingerprint)
        return SimpleNamespace(manifest=lambda: SimpleNamespace(contract=lambda: value))
    pair = SimpleNamespace(language="en", stanza=manifest(selection.stanza), spacy=manifest(selection.spacy))
    base = SimpleNamespace(selection_digest="a" * 64, language_pairs=(pair,))
    monkeypatch.setattr(local, "_canonical_home", lambda home: home)
    monkeypatch.setattr(local, "local_level2_consent_lease", lambda **_: nullcontext())
    monkeypatch.setattr(local, "load_local_open_graph_profile", lambda **_: base)
    monkeypatch.setattr(local, "OpenGraphProfileSelectionV2", SimpleNamespace)
    (tmp_path / "memorii").mkdir()
    pack = EventLanguagePack(language="en", stanza=selection.stanza, spacy=selection.spacy)
    assert local.load_local_event_state_capability(hermes_home=tmp_path) is None
    selected = local.select_local_event_state_capability(hermes_home=tmp_path, language_packs=(pack,))
    assert local.load_local_event_state_capability(hermes_home=tmp_path) == selected
    assert local.local_event_state_capability_is_current(hermes_home=tmp_path, selection=selected)
    pair.stanza = manifest(selection.spacy)
    assert not local.local_event_state_capability_is_current(hermes_home=tmp_path, selection=selected)
    with pytest.raises(local.LocalLevel2AuthorityError):
        local.select_local_event_state_capability(hermes_home=tmp_path, language_packs=(pack,))

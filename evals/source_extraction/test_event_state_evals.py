"""Event evaluation enrolls pack data without consulting gold labels."""

import json
from types import SimpleNamespace

import pytest
from run_extraction_evals import _stage_event_state_profile


def test_event_eval_pack_is_bound_to_installed_analyzer_manifests(tmp_path, monkeypatch):
    from memorii.integrations import hermes_local_authority

    policy = {"event_pos": ["VERB"], "allowed_dependencies": ["nsubj", "root"],
              "forbidden_lemmas": ["not"], "forbidden_features": [["Polarity", "Neg"]],
              "terminal_punctuation": ["."], "roles": [], "states": []}
    config = tmp_path / "event.json"
    config.write_text(json.dumps({"language_packs": [{"language": "xx", "stanza": policy, "spacy": policy}]}))
    def analyzer(digit):
        return SimpleNamespace(manifest=lambda: SimpleNamespace(contract=lambda: SimpleNamespace(
            manifest_digest=digit * 64, analyzer_fingerprint=(str(int(digit) + 1)) * 64)))
    base = SimpleNamespace(language_pairs=(SimpleNamespace(language="xx", stanza=analyzer("1"), spacy=analyzer("3")),))
    monkeypatch.setattr(hermes_local_authority, "select_local_event_state_capability", lambda **kwargs: kwargs)
    result = _stage_event_state_profile(config_path=config, home=tmp_path, base_selection=base)
    pack, = result["language_packs"]
    assert pack.language == "xx" and pack.stanza.analyzer_manifest_digest == "1" * 64
    assert pack.spacy.analyzer_fingerprint == "4" * 64
    config.write_text(json.dumps({"language_packs": [{"language": "unknown", "stanza": policy, "spacy": policy}]}))
    with pytest.raises(ValueError, match="base profile"):
        _stage_event_state_profile(config_path=config, home=tmp_path, base_selection=base)
    config.write_text(json.dumps({"language_packs": [{"language": "xx", "stanza": {
        **policy, "analyzer_manifest_digest": "0" * 64}, "spacy": policy}]}))
    with pytest.raises(ValueError, match="identities come from"):
        _stage_event_state_profile(config_path=config, home=tmp_path, base_selection=base)


@pytest.mark.parametrize("mode", ["primary", "fallback"])
def test_class_event_scoring_uses_selected_source_mention(mode):
    from open_class_evals import _selected_event_states
    from tests.unit.core.semantic_ingestion.test_source_event_mention_v2 import (
        _selected,
    )

    _, _, _, proposal, _, record = _selected(mode)
    candidate = SimpleNamespace(candidate=SimpleNamespace(observation=record.observation), bundle=record.bundle)
    states = _selected_event_states(proposal=proposal, candidate=candidate, mention_capability_selected=True)
    assert {(span.text, state) for span, state in states} == {("finished", "finished")}
    assert not _selected_event_states(proposal=proposal, candidate=candidate, mention_capability_selected=False)
    assert not _selected_event_states(proposal=proposal.model_copy(update={"mentions": ()}), candidate=candidate,
                                      mention_capability_selected=True)


@pytest.mark.parametrize("marker", ["event_state_publication_digest_v1", "event_state_publication_digest_v2"])
def test_e2e_scoring_uses_scoped_read_for_both_event_publication_versions(marker):
    from run_extraction_evals import _has_selected_event_publication

    assert _has_selected_event_publication({marker: "a" * 64})
    assert not _has_selected_event_publication({})


def test_e2e_event_states_require_successful_scoped_read():
    from run_extraction_evals import _scoped_event_states

    event = SimpleNamespace(quote="vendor call", start=5, end=16)
    state = SimpleNamespace(event=event, state="planned")
    assert not _scoped_event_states(None)
    assert not _scoped_event_states(SimpleNamespace(status="unavailable", states=[state]))
    scoped = _scoped_event_states(SimpleNamespace(status="ok", states=[state]))
    assert {(span.text, label) for span, label in scoped} == {("vendor call", "planned")}

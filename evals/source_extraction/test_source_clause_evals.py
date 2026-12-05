"""Evaluator clause packs use the selected production contract."""
import json

from run_extraction_evals import _stage_source_clause_profile


def test_clause_eval_enrolls_explicit_role_and_scope_data(tmp_path, monkeypatch):
    from memorii.integrations import hermes_local_authority

    policy = {"subject_dependencies": ["nsubj"], "object_dependencies": ["obj"],
        "argument_dependencies": ["det"], "coordination_dependencies": ["conj"],
        "coordinator_dependencies": ["cc"], "coordinator_lemmas": ["and"], "forbidden_lemmas": ["not"],
        "forbidden_features": [["Mood", "Cnd"], ["Polarity", "Neg"], ["PronType", "Neg"]],
        "terminal_punctuation": ["."]}
    config = tmp_path / "clauses.json"
    config.write_text(json.dumps({"language_packs": [{"language": "xx", "stanza": policy, "spacy": policy}]}))
    monkeypatch.setattr(hermes_local_authority, "select_local_source_clause_capability", lambda **kwargs: kwargs)
    pack, = _stage_source_clause_profile(config_path=config, home=tmp_path)["language_packs"]
    assert pack.language == "xx" and pack.stanza.coordination_dependencies == ("conj",)

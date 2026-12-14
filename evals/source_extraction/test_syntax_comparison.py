"""Compare syntax views through the direct class and a controlled responses service."""
from __future__ import annotations

import json
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import pytest
from belief_worlds import syntax_comparison as trial
from belief_worlds.diagnostic_archive import Cohort, score
from belief_worlds.situation_comparison import _labels, _messages
from belief_worlds.syntax_annotations import ARMS, annotate, requests
from memorii.core.memory_evolution.stanza_native_syntax import (
    NamedSpan,
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.relationship_prompts import render_relationship
from memorii.core.semantic_ingestion.situation_extraction import SituationExtractor


def _sentence():
    # Object before subject, with two predicates and negation on the second only.
    text = "Eso vio Sol pero no quiso volver"
    tree = [(2, "obj", "PRON"), (0, "root", "VERB"), (2, "nsubj", "PROPN"), (6, "cc", "CCONJ"),
            (6, "advmod", "ADV"), (2, "conj", "VERB"), (6, "xcomp", "VERB")]
    tokens = []
    for i, (word, (parent, role, pos)) in enumerate(zip(text.split(), tree, strict=True), 1):
        start = text.index(word)
        features = frozenset({"Polarity=Neg"}) if i == 5 else frozenset()
        tokens.append(SyntaxToken(i, parent, role, word, pos, features, start, start + len(word)))
    return text, SyntaxSentence(tuple(tokens), (NamedSpan(8, 11, "hidden_name_class"),))


def test_intervention_is_only_syntax_and_original_evidence_stays_mandatory():
    text, sentence = _sentence()
    message = next(iter(_messages().values())).model_copy(update={
        "language": "es", "text": text, "digest": sha256(text.encode()).hexdigest(),
    })
    arms = requests(message, "Music", (sentence,))
    prompts = [render_relationship(r.stage, r.observation) for r in arms.values()]
    assert all(p.system == prompts[0].system and p.expected_output_schema == prompts[0].expected_output_schema
               for p in prompts)
    assert all("hidden_name_class" not in p.user for p in prompts)
    control, words, frames, both = [json.loads(p.user) for p in prompts]
    assert control == {"domain": "Music", "source_text": text, "syntax": None}
    assert all({**row, "syntax": None} == control for row in (words, frames, both))
    a, b, c = (row["syntax"][0] for row in (words, frames, both))
    assert a["words"] == c["words"] and not a["frames"] and not a["scopes"]
    assert b["frames"] == c["frames"] and not b["words"] and not b["scopes"]
    assert 'obj 1="Eso"' in b["frames"][0] and 'nsubj 3="Sol"' in b["frames"][0]
    assert "Polarity=Neg" not in c["scopes"][0] and "Polarity=Neg" in c["scopes"][1]
    assert "nsubj" not in b["frames"][1]
    reply = _reply(text)
    reply["relationships"][0]["evidence"] = c["frames"][0]
    for request in arms.values():
        result = request.bind(json.dumps(reply))
        assert not result.view.relationships and "nonliteral_evidence" in result.details["rejections"]
    with pytest.raises(ValueError):
        render_relationship("syntax", {**control, "expected": []})


def test_alignment_requires_unique_root_complete_offsets_and_acyclic_heads():
    text, sentence = _sentence()
    first, root, *rest = sentence.tokens
    for bad in (replace(first, head=0), replace(first, head=1), replace(first, start=1),
                replace(first, id=2), replace(first, end=len(text) + 1)):
        with pytest.raises(ValueError):
            annotate(text, (SyntaxSentence((bad, root, *rest), ()),))
    with pytest.raises(ValueError):
        annotate(text + " extra", (sentence,))
    with pytest.raises(ValueError):
        annotate(text, ())


def test_shared_offsets_and_unknown_dependent_roles_survive_without_a_lexicon():
    base = SyntaxToken(1, 0, "root", "", "X", frozenset(), 0, 3)
    child = replace(base, id=2, head=1, relation="novel:role")
    hints, = annotate("del", (SyntaxSentence((base, child), ()),))
    assert 'novel:role 2="del"' in hints.frames[0] and len(hints.words) == 2


def _reply(text):
    return {
        "mentions": [{"quote": word, "occurrence": 1, "label": "unseen_type"} for word in text.split()[:2]],
        "relationships": [{"subject": 1, "object": 2, "predicate": "unseen_relation", "attribution": None,
                           "polarity": "positive", "modality": "asserted", "evidence": text, "occurrence": 1}],
        "properties": [],
    }


def controlled(calls, *, bad_call=None):
    def complete(**req):
        assert req["text"]["format"]["strict"] and not req["store"] and len(req["input"]) == 2
        wire = json.loads(req["input"][-1]["content"][0]["text"])
        if "decisions" in req["text"]["format"]["schema"]["properties"]:
            assert set(wire) == {"source_text", "relationships"}
            flags = dict.fromkeys(("grounding", "direction", "meaning", "force", "attribution",
                                   "identity", "temporal", "conflict"), False)
            answer = {"decisions": [{**flags, "index": row["index"], "verdict": "insufficient", "evidence": None}
                                    for row in wire["relationships"]]}
        else:
            assert set(wire) == {"source_text", "domain", "syntax"}
            answer = _reply(wire["source_text"])
        calls.append(wire)
        return SimpleNamespace(status="completed", model=req["model"], output=[],
                               output_text=json.dumps({} if len(calls) == bad_call else answer),
                               usage=SimpleNamespace(input_tokens=17, output_tokens=9))

    class Endpoint:
        create = staticmethod(complete)

    class Client:
        responses = Endpoint()

    def sdk(**options):
        assert options["max_retries"] == 0
        return Client()

    return sdk


@pytest.fixture
def local(tmp_path, monkeypatch):
    messages, labels = _messages(), _labels()
    digest = sha256(b"").hexdigest()
    (tmp_path / "english-stanza.json").write_bytes(b"")
    empty = json.dumps({"mentions": [], "relationships": [], "properties": []})
    baseline = {k: SituationExtractor("Music", False).bind(m, empty).discovery.combined for k, m in messages.items()}
    cohort = Cohort(messages, 25, "controlled", "Music", labels, {}, baseline, {}, {"local_pack_sha256": digest})
    previous = json.dumps({"offline": {"E0": score(labels, messages, baseline)},
                           "sources": {k: m.digest for k, m in messages.items()}, "labels_sha256": labels["sha256"]})
    (tmp_path / "original.json").write_text(previous)
    (tmp_path / "repair_archive.json").write_text(json.dumps({
        "diagnostic": "original.json", "sha256": sha256(previous.encode()).hexdigest(),
    }))
    parsed = []

    def extract(*, text, language):
        parsed.append(text)
        word = SyntaxToken(1, 0, "root", "", "X", frozenset(), 0, len(text))
        return SimpleNamespace(language=language, source_digest=sha256(text.encode()).hexdigest(),
                               analyzer_fingerprint=digest, sentences=(SyntaxSentence((word,), ()),))

    monkeypatch.setattr(trial, "ROOT", tmp_path)
    monkeypatch.setattr(trial, "load", lambda _: cohort)
    monkeypatch.setattr(trial, "_local_analyzer",
                        lambda _c, _a, lang: (SimpleNamespace(extract=extract), {lang: (digest, digest)}))
    monkeypatch.setattr(trial, "_live_key", lambda: pytest.fail("unexpected credentials"))
    return parsed


def test_full_comparison_is_paired_and_verification_never_sees_the_parse(local, tmp_path):
    calls = []
    path = trial.run(tmp_path, tmp_path, sdk=controlled(calls))
    report = json.loads(path.read_text())
    assert local == [m.text for m in _messages().values()]
    assert report["mode"] == "controlled" and report["status"] == "complete"
    assert len(calls) == report["cost"]["dispatches"] == 216
    for i, (key, rows) in enumerate(report["cases"].items()):
        offset = i % 4
        assert tuple(rows) == ARMS[offset:] + ARMS[:offset]
        assert all(w["source_text"] == local[i] for w in calls[8*i:8*i + 8])
        assert sum("syntax" in w and w["syntax"] is None for w in calls[8*i:8*i + 8]) == 1
        for arm, row in rows.items():
            assert row["input_digest"] == report["parser"]["inputs"][key]["input_digests"][arm]
            assert row["relationships"][0]["qualification"] == "unverified"
            assert row["decisions"][0]["verdict"] == "insufficient"
    for arm in ARMS:
        assert report["by_arm"][arm]["by_stage"]["syntax"]["dispatches"] == 27
        assert report["by_arm"][arm]["input_tokens"] == 54 * 17
        assert len(report["verification"][arm]["compared"]) == 27
        assert report["stages"]["screened"][arm]["metrics"]["directed_predictions"] == 0
    assert report["offline"]["E0"] == json.loads((tmp_path / "original.json").read_text())["offline"]["E0"]


def test_missing_reply_is_excluded_only_from_affected_contrasts(local, tmp_path):
    calls = []
    with pytest.raises(SystemExit, match="Incomplete"):
        trial.run(tmp_path, tmp_path, sdk=controlled(calls, bad_call=3))
    report = json.loads(next(tmp_path.glob("syntax-controlled.*/comparison.json")).read_text())
    assert report["status"] == "partial" and report["cost"]["dispatches"] == len(calls) == 215
    for stage in ("bound", "screened"):
        paired = report["paired"][stage]
        assert paired["control_to_E7"]["excluded"] == [next(iter(_messages()))]
        assert all(len(paired[f"control_to_{arm}"]["compared"]) == 27 for arm in ("E8", "E9"))


def test_offline_has_no_provider_scores_and_rejects_modified_baseline(local, tmp_path):
    report = json.loads(trial.run(tmp_path, tmp_path).read_text())
    assert report["cost"]["dispatches"] == 0 and "stages" not in report
    with pytest.raises(ValueError, match="Controlled transport"):
        trial.run(tmp_path, tmp_path, live=True, sdk=controlled([]))
    (tmp_path / "original.json").write_text("{}")
    with pytest.raises(ValueError, match="modified offline input"):
        trial.run(tmp_path, tmp_path)

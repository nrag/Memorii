"""End-to-end receipts for a direct-class experiment with a controlled SDK."""

import json
import re
import sys
from copy import deepcopy
from types import SimpleNamespace

import pytest
import run_belief_world_evals as runner
from belief_extractor_eval_fixture import MANIFESTS
from belief_extractor_eval_notes import entity, envelope
from belief_worlds import producer
from belief_worlds.context_controls import run_controls
from belief_worlds.guidance_comparison import paired_change
from belief_worlds.relationship_comparison import compare_relationships
from memorii.core.memory_evolution.stanza_native_syntax import (
    NamedSpan,
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.context_dispatch import ReviewClient
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
)
from test_context_trial import _support
from test_relationship_trial import _links


def _view(exact):
    entities = [{"verdict": "matched"}] * 2
    links = [{"verdict": "matched" if i in exact else "citation_differs"} for i in range(3)]
    return {"available": ["one"], "strict": {"cases": {"one": {"entities": entities, "relationships": links}}},
            "per_message_precision": {"one": {"typed_matches": 2, "typed_predictions": 2,
                                              "directed_matches": 3, "directed_predictions": 3}}}


def test_exact_loss_disqualifies_an_apparent_gain_without_changing_the_scorer():
    baseline = _view({0})
    trade = paired_change(baseline, _view({1, 2}), True)
    assert trade["status"] == "measured" and not trade["eligible_gain"]
    assert trade["delta"]["citations"] == {"added": 2, "lost": 1}
    assert trade["disqualifiers"] == ["lost_citations"]
    gain = _view({0, 1, 2})
    assert paired_change(baseline, gain, True)["eligible_gain"]
    assert not paired_change(baseline, gain, False)["eligible_gain"]
    gain["per_message_precision"]["one"]["typed_predictions"] += 1
    assert not paired_change(baseline, gain, True)["eligible_gain"]
    gain["available"] = []
    assert not paired_change(baseline, gain, True)["eligible_gain"]


def test_opt_in_requires_the_prior_grant_and_live_mode():
    for args in (["--backend", "live"], ["--backend", "fallback", "--allow-prior-schema"]):
        with pytest.raises(SystemExit):
            runner.main(["--world", "vineyard", "--extract-only", "--discovery", "guidance",
                         "--config", "missing", "--assets", "missing", *args])


def _syntax(text, language):
    spans = [m.span() for m in re.finditer(r"\S+", text)]
    tokens = tuple(SyntaxToken(i, i - 1, "dep", text[a:b], "X", frozenset(), a, b)
                   for i, (a, b) in enumerate(spans, 1))
    return (SyntaxSentence(tokens, (NamedSpan(*spans[-1], "ORG"),)),)


def _response(obs, primary):
    text = obs["source_text"]
    if primary:
        return envelope([entity(1, text.split()[0], "referent")])
    if "suggestions" in obs:
        return {"mentions": [{"quote": word, "occurrence": 1, "label": None} for word in text.split()[:3]]}
    if "mentions" in obs:
        reply = _links(text)
        if "pairs" in obs:
            assert 1 <= len(obs["pairs"]) <= 16
            reply["relationships"][0]["predicate"] = "distinct_form"
        return reply
    if "entities" in obs:
        return {"entities": [{"index": row["index"], "label": "participant"} for row in obs["entities"]],
                "relationships": [{"index": row["index"], "label": "participates_in", "reverse": False}
                                  for row in obs["relationships"]]}
    votes = [_support(row["index"], row["evidence"]) for row in obs["relationships"]]
    if votes and obs["relationships"][0]["predicate"] == "participates_in":
        votes[0].update(verdict="insufficient", meaning=False)
    return {"decisions": votes}


def test_operator_pairs_27_direct_results_and_validates_receipts(monkeypatch, tmp_path):
    config = tmp_path / "packs.json"
    config.write_text("[]")
    analyzer = StanzaCandidateExtractor(_syntax, fingerprints={"en": MANIFESTS["en"][1]})
    monkeypatch.setattr(producer, "_local_analyzer", lambda *_: (analyzer, {"en": MANIFESTS["en"]}))
    monkeypatch.setattr(runner, "_live_key", lambda: "controlled-key")
    calls = []
    primaries = []

    def sdk(**options):
        assert options["max_retries"] == 0

        def create(**request):
            assert request["store"] is False and request["max_output_tokens"] == 3072
            obs = json.loads(request["input"][-1]["content"][0]["text"])
            primary = len(request["input"]) > 2
            if primary:
                primaries.append(obs)
            calls.append(request["model"])
            if len(calls) == 2:
                return SimpleNamespace(status="incomplete")
            return SimpleNamespace(model=request["model"], output=[], status="completed",
                                   usage=SimpleNamespace(input_tokens=11, output_tokens=4),
                                   output_text=json.dumps(_response(obs, primary)))

        return SimpleNamespace(responses=SimpleNamespace(create=create))

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=sdk, OpenAIError=ValueError))
    path = tmp_path / "guidance.json"
    rc = runner.main(["--world", "vineyard", "--extract-only", "--backend", "live", "--discovery", "guidance",
                      "--config", str(config), "--assets", str(tmp_path), "--output", str(path), "--allow-prior-schema"])
    report = json.loads(path.read_bytes())
    assert rc in (0, 1) and len(primaries) == 27
    controls = run_controls(ReviewClient(calls[0], lambda: "controlled-key", lambda: True))
    result = compare_relationships(report, controls)
    arms = result["arms"]
    assert set(arms) == {"catalogue", "retained", "guided", "refined"}
    assert not result["controls_passed"] and result["decision"] == "keep_control"
    assert result["all_calls"]["dispatches"] == len(calls) <= 272
    assert result["all_calls"]["input_tokens"] is None
    actual = arms["catalogue"]["all_calls"]["dispatches"]
    assert actual == 27 + 1 + 26 * 3
    assert arms["catalogue"]["dispatch_bounds"] == {"lower": actual, "upper": actual}
    assert result["dispatch_bounds"] == {"lower": len(calls), "upper": len(calls)}
    assert actual + 2 + sum(arms[k]["incremental_cost"]["dispatches"]
                            for k in ("retained", "guided", "refined")) == len(calls)
    assert "total_elapsed_p50_ms" in result and "total_elapsed_p50_ms" not in arms["catalogue"]
    assert arms["retained"]["retention"]["added"] > 0
    assert arms["guided"]["endpoints"]["counts"]["suggested"] <= arms["guided"]["endpoints"]["counts"]["selectable"]
    assert arms["guided"]["endpoints"]["counts"]["pairs"] > 0
    assert arms["refined"]["edits"]["reverted"] > 0
    for name in ("retained", "guided", "refined"):
        assert not arms[name]["eligible_gain"]
        assert arms[name]["screened_available"] == 26
        assert arms[name]["incremental_cost"]["input_tokens"] == 11 * arms[name]["incremental_cost"]["dispatches"]
    context = report["context"]
    assert context["replay"]["usage"]["executed_source_stages"] == 27
    overlay = context["provisional"]
    assert overlay["opening"]["deliveries"] == 25
    assert overlay["question"]["deliveries"] == overlay["signed_release"]["deliveries"] == 26
    assert overlay["question"]["evidence_ids"][:-1] == overlay["signed_release"]["evidence_ids"][:-1]
    guided = context["variants"]["guided"]
    first, second = list(guided["cases"].values())[:2]
    assert not first["proposals"]
    assert all(a["outcome"] == "dependency_unavailable" for a in first["attempts"])
    for field, value, reason in (
        ("pairs", [[1, 1]], "pair indices"), ("attempts", list(reversed(second["attempts"])), "reordered"),
        ("decisions", [], "decisions"), ("proposals", {}, "unearned"),
    ):
        with monkeypatch.context() as patch:
            patch.setitem(second, field, value)
            with pytest.raises(ValueError, match=reason):
                compare_relationships(report, controls)
    with monkeypatch.context() as patch:
        patch.setitem(report["discovery"]["summary"]["cost"], "dispatches", 0)
        with pytest.raises(ValueError, match="primary costs"):
            compare_relationships(report, controls)
    scored = guided["projections"]["screened"]
    with monkeypatch.context() as patch:
        counts = list(scored["per_message_precision"].values())[1]
        patch.setitem(counts, "directed_matches", counts["directed_predictions"] + 1)
        with pytest.raises(ValueError, match="per-message precision"):
            compare_relationships(report, controls)
    with monkeypatch.context() as patch:
        totals = scored["precision"]
        patch.setitem(totals, "typed_matches", totals["typed_matches"] + 1)
        with pytest.raises(ValueError, match="total precision"):
            compare_relationships(report, controls)
    altered = deepcopy(guided["cost"]["guided"])
    altered["input_tokens"] += 1
    guided["cost"]["guided"] = altered
    with pytest.raises(ValueError, match="guidance costs"):
        compare_relationships(report, controls)

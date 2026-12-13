"""Fresh grounded direct cohort through comparison and offline replay."""
import json
import sys
from types import SimpleNamespace

import pytest
import run_belief_world_evals as runner
from belief_extractor_eval_fixture import MANIFESTS
from belief_worlds import producer, relationship_comparison
from belief_worlds.candidate_inputs import load_receipt
from belief_worlds.context_controls import run_controls
from memorii.core.semantic_ingestion.context_dispatch import ReviewClient
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
)
from test_experiment_comparison import _controlled_answer
from test_guidance_comparison import _syntax


def test_fresh_grounded_cohort_comparison_fails_closed_for_unqualified_fixture(monkeypatch, tmp_path, capsys):
    config = tmp_path / "packs.json"
    config.write_text("[]")
    analyzer = StanzaCandidateExtractor(_syntax, fingerprints={"en": MANIFESTS["en"][1]})
    monkeypatch.setattr(producer, "_local_analyzer", lambda *_: (analyzer, {"en": MANIFESTS["en"]}))
    monkeypatch.setattr(runner, "_live_key", lambda: "controlled-key")
    primaries, calls = [], []

    def sdk(**options):
        assert options["max_retries"] == 0

        def create(**request):
            obs = json.loads(request["input"][-1]["content"][0]["text"])
            fields = request["text"]["format"]["schema"]["properties"]
            if "action_states" in fields:
                primaries.append(obs)
            calls.append(request["model"])
            answer = _controlled_answer(obs, fields, len(primaries))
            return SimpleNamespace(model=request["model"], output=[], status="completed",
                                   usage=SimpleNamespace(input_tokens=11, output_tokens=4),
                                   output_text=json.dumps(answer))

        return SimpleNamespace(responses=SimpleNamespace(create=create))

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=sdk, OpenAIError=ValueError))
    path = tmp_path / "grounded.json"
    rc = runner.main(["--world", "vineyard", "--extract-only", "--backend", "live", "--discovery", "grounded",
                      "--config", str(config), "--assets", str(tmp_path), "--output", str(path), "--allow-prior-schema"])
    assert rc in (0, 1) and len(primaries) == 27
    controls = run_controls(ReviewClient(calls[0], lambda: "controlled-key", lambda: True))
    runner._write(tmp_path / "controls.json", controls)
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", ["relationship_comparison", str(tmp_path)])
    relationship_comparison.main()
    comparison = json.loads(capsys.readouterr().out)
    runner._write(tmp_path / "comparison.json", comparison)
    assert comparison["all_calls"]["dispatches"] == len(calls)
    assert set(comparison["arms"]) == {"catalogue", "recovery", "pairs"}
    assert not comparison["controls_passed"] and not comparison["independent_checks_passed"]
    with pytest.raises(ValueError, match="failed direct cohort"):
        load_receipt(tmp_path)

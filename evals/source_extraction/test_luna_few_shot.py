"""Verify few-shot comparisons isolate validated demonstration replacements."""

import json
import os
import subprocess
from hashlib import sha256
from pathlib import Path

import pytest
from luna_direct_class_evals import main
from luna_entity_typing import typing_contract
from luna_few_shot import candidate_examples
from luna_persona_baseline import persona_baseline
from memorii.core.semantic_ingestion.stanza_luna_fewshot import (
    luna_graph_contract,
    luna_graph_examples,
)
from test_luna_direct_class_evals import (
    _ASSERTIONS,
    _DATASET,
    _completed,
    _controlled_factory,
)


@pytest.mark.parametrize("baseline", ["current", "persona"])
def test_few_shot_comparison_changes_only_four_balanced_demo_pairs(tmp_path, baseline):
    requests = []

    def respond(**request):
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": [{"id": 1, "type": "unknown", "quote": "Kestrel",
            "occurrence": 1, "state": "none", "state_anchor": None, "state_evidence": None}]})

    main(["--workflow", "compare-few-shot", "--baseline", baseline, "--model", "controlled", "--corpus", str(_DATASET),
          "--limit", "2", "--output", str(tmp_path / "ignored.json")],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key")
    assert len(requests) == 4
    original, tuned = requests[:2], requests[2:]
    base_contract, base_examples = (persona_baseline() if baseline == "persona" else
                                    (luna_graph_contract(), luna_graph_examples()))
    candidate = candidate_examples(base_examples)
    assert len(candidate) == len(base_examples)
    assert [index for index in range(len(base_examples) // 2)
            if candidate[index * 2:index * 2 + 2] != base_examples[index * 2:index * 2 + 2]] == [2, 3, 4, 5]
    expected_system = typing_contract(base_contract).system_template
    for first, second in zip(original, tuned, strict=True):
        assert first["input"][0]["content"] == second["input"][0]["content"] == expected_system
        assert first["input"][1:-1] == list(base_examples)
        assert second["input"][1:-1] == list(candidate)
        assert first["input"][-1] == second["input"][-1]
        assert json.dumps({k: v for k, v in first.items() if k != "input"}, ensure_ascii=False) == json.dumps(
            {k: v for k, v in second.items() if k != "input"}, ensure_ascii=False)
    report = json.loads((tmp_path / "direct-few-shot.json").read_text())
    assert report["execution_order"] == ["original", "few-shot"]
    assert report["scores"]["original"]["all"]["provider_attempts"] == 2
    assert report["scores"]["few-shot"]["all"]["provider_attempts"] == 2
    a = report["prompt_assets"]["original"]["graph"]
    b = report["prompt_assets"]["few-shot"]["graph"]
    assert a["system_prompt_sha256"] == b["system_prompt_sha256"] == sha256(expected_system.encode()).hexdigest()
    assert a["output_schema_sha256"] == b["output_schema_sha256"]
    assert a["demonstration_messages_sha256"] != b["demonstration_messages_sha256"]
    assert report["entity_typing_diagnostics"]["few-shot"]["en"]["right_span_wrong_type"] == 1
    assert sum(report["paired_exact_graphs"]["all"].values()) == 2
    assert {path.name for path in tmp_path.iterdir()} == {
        "direct-few-shot-original.json", "direct-few-shot-candidate.json", "direct-few-shot.json",
    }


def test_unbound_example_fails_before_any_provider_call(tmp_path, monkeypatch):
    import luna_few_shot

    examples = json.loads(luna_few_shot._EXAMPLES.read_text())
    examples[0]["graph"]["entities"][0]["quote"] = "Absent"
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(examples))
    monkeypatch.setattr(luna_few_shot, "_EXAMPLES", path)
    calls = []
    with pytest.raises(ValueError, match="unbound few-shot"):
        main(["--workflow", "compare-few-shot", "--baseline", "persona", "--model", "controlled",
              "--corpus", str(_DATASET), "--limit", "2", "--output", str(tmp_path / "unused.json")],
             sdk_factory=_controlled_factory(lambda **request: calls.append(request)),
             credential_resolver=lambda: "test-key")
    assert calls == []
    assert not (tmp_path / "direct-few-shot.json").exists()


def test_few_shot_shell_overrides_stale_workflow(tmp_path):
    docker = tmp_path / "docker"
    docker.write_text('#!/bin/sh\nif [ "$1" = run ]; then printf "%s\\n" "$@" > "$DOCKER_ARGS"; fi\n')
    docker.chmod(0o755)
    args_file = tmp_path / "docker-args"
    environment = {"PATH": f"{tmp_path}:{os.defpath}", "DOCKER_ARGS": str(args_file),
                   "OPENAI_API_KEY": "controlled-test-only", "MEMORII_EXTRACTION_WORKFLOW": "compare",
                   "MEMORII_EXTRACTION_DATASET": "few-shot-holdout-v1", "MEMORII_EXTRACTION_BASELINE": "persona"}
    result = subprocess.run(["sh", str(Path(__file__).with_name("run_extraction_evals.sh")), "direct", "live",
                             str(tmp_path / "out"), "compare-few-shot"], env=environment, capture_output=True,
                            text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert "workflow=compare-few-shot" in result.stdout
    args = args_file.read_text()
    assert "MEMORII_EVAL_DIRECT_WORKFLOW=compare-few-shot" in args
    assert "MEMORII_EVAL_CORPUS=/labels/few-shot-holdout-v1/labels.jsonl" in args

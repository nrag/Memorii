"""Verify the entity-typing comparison changes only type and quote guidance."""

import json
import os
import subprocess
from hashlib import sha256
from pathlib import Path

import pytest
from luna_direct_class_evals import main
from luna_entity_typing import (
    MENTION_QUOTE_GUIDANCE,
    SOURCE_TYPE_GUIDANCE,
    typing_contract,
)
from luna_persona_baseline import persona_baseline
from memorii.core.semantic_ingestion.stanza_luna_fewshot import luna_graph_contract
from test_luna_direct_class_evals import (
    _ASSERTIONS,
    _DATASET,
    _completed,
    _controlled_factory,
)

_RUNNER = Path(__file__).with_name("run_extraction_evals.sh")
_ORIGINAL_LABEL_RULE = (
    "Prefer an established label when the meaning fits. "
    "Use a concise snake_case label for a distinct, supported concept outside the examples below."
)
_ORIGINAL_QUOTE_RULES = {
    "current": "Copy its exact identifying words, omitting a generic type word or article unless it belongs to the identity.",
    "persona": "Copy its exact identifying words, omitting a type word or article unless it belongs to the name.",
}


@pytest.mark.parametrize("baseline", ["current", "persona"])
def test_typing_prompt_replaces_only_label_and_quote_rules(baseline):
    contract = luna_graph_contract() if baseline == "current" else persona_baseline()[0]
    candidate = typing_contract(contract)
    assert candidate.system_template.count(SOURCE_TYPE_GUIDANCE) == 1
    assert candidate.system_template.count(MENTION_QUOTE_GUIDANCE) == 1
    assert _ORIGINAL_LABEL_RULE not in candidate.system_template
    assert _ORIGINAL_QUOTE_RULES[baseline] not in candidate.system_template
    reconstructed = (candidate.system_template.replace(SOURCE_TYPE_GUIDANCE, _ORIGINAL_LABEL_RULE, 1)
                     .replace(MENTION_QUOTE_GUIDANCE, _ORIGINAL_QUOTE_RULES[baseline], 1))
    assert reconstructed == contract.system_template
    assert candidate.output_schema == contract.output_schema
    assert candidate.user_template == contract.user_template
    assert candidate.registration_digest != contract.registration_digest


@pytest.mark.parametrize("baseline", ["current", "persona"])
def test_typing_comparison_preserves_baseline_and_reports_type_diagnostics(tmp_path, baseline, capsys):
    requests = []

    def respond(**request):
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": [{"id": 1, "type": "unknown", "quote": "Kestrel",
            "occurrence": 1, "state": "none", "state_anchor": None, "state_evidence": None}]})

    arguments = ["--baseline", baseline, "--model", "controlled", "--corpus", str(_DATASET), "--limit", "2"]
    kwargs = {"sdk_factory": _controlled_factory(respond), "credential_resolver": lambda: "test-key"}
    main(["--workflow", "one-call", "--output", str(tmp_path / "solo.json"), *arguments], **kwargs)
    solo = requests[:]
    requests.clear()
    main(["--workflow", "compare-entity-typing", "--output", str(tmp_path / "ignored.json"), *arguments], **kwargs)
    assert "Selected direct workflow: compare-entity-typing" in capsys.readouterr().out
    assert len(requests) == 4
    original, typed = requests[:2], requests[2:]
    assert original == solo
    contract = luna_graph_contract() if baseline == "current" else persona_baseline()[0]
    candidate_system = typing_contract(contract).system_template
    for first, second in zip(original, typed, strict=True):
        assert json.dumps({key: value for key, value in first.items() if key != "input"}, ensure_ascii=False) == json.dumps(
            {key: value for key, value in second.items() if key != "input"}, ensure_ascii=False)
        assert first["input"][1:] == second["input"][1:]
        assert second["input"][0]["content"] == candidate_system
    report = json.loads((tmp_path / "direct-entity-typing.json").read_text())
    assert report["execution_order"] == ["original", "typing"]
    assert report["scores"]["original"]["all"]["provider_attempts"] == 2
    assert report["scores"]["typing"]["all"]["provider_attempts"] == 2
    for arm, wire in (("original", original[0]), ("typing", typed[0])):
        digest = sha256(wire["input"][0]["content"].encode("utf-8")).hexdigest()
        assert report["prompt_assets"][arm]["graph"]["system_prompt_sha256"] == digest
        for group in ("en", "es"):
            metrics = report["entity_typing_diagnostics"][arm][group]
            assert metrics == {"expected_mentions": 2, "matched_spans": 1,
                               "matched_typed_spans": 0, "right_span_wrong_type": 1}
    assert sum(report["paired_exact_graphs"]["all"].values()) == 2
    assert {path.name for path in tmp_path.iterdir()} == {
        "solo.json", "direct-entity-typing-original.json", "direct-entity-typing-candidate.json",
        "direct-entity-typing.json",
    }


def test_explicit_shell_workflow_overrides_stale_environment(tmp_path):
    docker = tmp_path / "docker"
    docker.write_text('#!/bin/sh\nif [ "$1" = run ]; then printf "%s\\n" "$@" > "$DOCKER_ARGS"; fi\n')
    docker.chmod(0o755)
    args_file = tmp_path / "docker-args"
    environment = {"PATH": f"{tmp_path}:{os.defpath}", "DOCKER_ARGS": str(args_file),
                   "OPENAI_API_KEY": "controlled-test-only", "MEMORII_EXTRACTION_WORKFLOW": "compare",
                   "MEMORII_EXTRACTION_DATASET": "entity-typing-v1", "MEMORII_EXTRACTION_BASELINE": "persona"}
    result = subprocess.run(["sh", str(_RUNNER), "direct", "live", str(tmp_path / "out"),
                             "compare-entity-typing"], env=environment, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert "workflow=compare-entity-typing" in result.stdout
    args = args_file.read_text()
    assert "MEMORII_EVAL_DIRECT_WORKFLOW=compare-entity-typing" in args
    assert "MEMORII_EVAL_CORPUS=/labels/entity-typing-v1/labels.jsonl" in args

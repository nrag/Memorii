"""Ensure the prompt-order comparison changes only the requested system text."""

import json
from hashlib import sha256

import pytest
from luna_direct_class_evals import main
from luna_persona_baseline import persona_baseline
from luna_prompt_order import reorder_contract
from memorii.core.semantic_ingestion.stanza_luna_fewshot import luna_graph_contract
from test_luna_direct_class_evals import (
    _ASSERTIONS,
    _DATASET,
    _completed,
    _controlled_factory,
)


@pytest.mark.parametrize("baseline", ["current", "persona"])
def test_reordered_contract_moves_exact_sections_without_rewriting(baseline):
    contract = luna_graph_contract() if baseline == "current" else persona_baseline()[0]
    original = contract.system_template
    candidate = reorder_contract(contract)
    output = candidate.system_template
    goal, remainder = original.split("## Persona types\n")
    persona, remainder = remainder.split("## Grounding, scope, and event state\n")
    grounding, examples = remainder.split("## Positive and negative examples\n")
    directive = "Return only the required structured response."
    expected = (goal.replace(directive + " ", "") + "## Grounding, scope, and event state\n" + grounding
                + "## Persona types\n" + persona + "## Positive and negative examples\n" + examples
                + "\n\n" + directive)
    assert output == expected
    assert candidate.output_schema == contract.output_schema
    assert candidate.user_template == contract.user_template
    assert candidate.registration_digest != contract.registration_digest


@pytest.mark.parametrize("baseline", ["current", "persona"])
def test_order_comparison_sends_identical_requests_except_system_prompt(tmp_path, baseline):
    requests = []

    def respond(**request):
        requests.append(request)
        return _completed({**_ASSERTIONS, "entities": []})

    arguments = ["--baseline", baseline, "--model", "controlled", "--corpus", str(_DATASET), "--limit", "2"]
    kwargs = {"sdk_factory": _controlled_factory(respond), "credential_resolver": lambda: "test-key"}
    main(["--workflow", "one-call", "--output", str(tmp_path / "solo.json"), *arguments], **kwargs)
    solo = requests[:]
    requests.clear()
    main(["--workflow", "compare-prompt-order", "--output", str(tmp_path / "ignored.json"), *arguments], **kwargs)
    assert len(requests) == 4
    original, reordered = requests[:2], requests[2:]
    assert original == solo
    for first, second in zip(original, reordered, strict=True):
        first_body = {key: value for key, value in first.items() if key != "input"}
        second_body = {key: value for key, value in second.items() if key != "input"}
        assert json.dumps(first_body, ensure_ascii=False) == json.dumps(second_body, ensure_ascii=False)
        assert first["input"][1:] == second["input"][1:]
        assert first["input"][0]["content"] != second["input"][0]["content"]
    report = json.loads((tmp_path / "direct-prompt-order.json").read_text())
    assert report["execution_order"] == ["original", "reordered"]
    assert report["scores"]["original"]["all"]["provider_attempts"] == 2
    assert report["scores"]["reordered"]["all"]["provider_attempts"] == 2
    for arm, wire in (("original", original[0]), ("reordered", reordered[0])):
        digest = sha256(wire["input"][0]["content"].encode("utf-8")).hexdigest()
        assert report["prompt_assets"][arm]["graph"]["system_prompt_sha256"] == digest
    assert sum(report["paired_exact_graphs"]["all"].values()) == 2
    assert {path.name for path in tmp_path.iterdir()} == {
        "solo.json", "direct-prompt-original.json", "direct-prompt-reordered.json", "direct-prompt-order.json",
    }

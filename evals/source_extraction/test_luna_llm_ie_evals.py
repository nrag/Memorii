"""Verify paired review accounting and strict source scoring without provider calls."""

import json
from types import SimpleNamespace

import pytest
from luna_entity_typing import typing_contract
from luna_few_shot import candidate_examples
from luna_llm_ie_evals import _REVIEW_PROMPT, main
from luna_persona_baseline import persona_baseline
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkError,
)
from test_luna_direct_class_evals import _ASSERTIONS, _controlled_factory


class FakeReviewExtractor:
    """Exercise the adapter's expected llm-ie calls without the optional dependency."""

    def __init__(self, inference_engine, prompt_template, review_mode, review_prompt, system_prompt):
        assert prompt_template == "{{source}}" and review_mode == "revision"
        self.engine = inference_engine
        self.system = system_prompt
        self.review_prompt = review_prompt

    def extract(self, text):
        messages = [{"role": "system", "content": self.system}, {"role": "user", "content": text}]
        first = self.engine.chat(messages)
        messages.extend(({"role": "assistant", "content": first["response"]},
                         {"role": "user", "content": self.review_prompt}))
        final = self.engine.chat(messages)
        return [SimpleNamespace(text=text, start=0, end=len(text), status="success", gen_text=final["response"])]


def _response(model, graph):
    return SimpleNamespace(status="completed", model=model, output=[], output_text=json.dumps(graph))


def test_same_llm_ie_invocation_scores_both_stages_and_request_identity(tmp_path):
    requests = []
    first = {**_ASSERTIONS, "entities": []}
    revised = {**_ASSERTIONS, "entities": [{"id": 1, "type": "mural", "quote": "La Orilla", "occurrence": 1,
                "state": "none", "state_anchor": None, "state_evidence": None}]}

    def respond(**request):
        requests.append(request)
        return _response("controlled", first if len(requests) % 2 else revised)

    output = tmp_path / "report.json"
    main(["--model", "controlled", "--limit", "2", "--output", str(output)],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key", extractor_type=FakeReviewExtractor)
    report = json.loads(output.read_text())
    assert report["mode"] == "controlled" and len(report["selected_notes_sha256"]) == 64
    assert report["extractor_type"].endswith(".FakeReviewExtractor")
    assert len(requests) == 4
    system = typing_contract(persona_baseline()[0]).system_template
    examples = list(candidate_examples(persona_baseline()[1]))
    for draft, review in ((requests[0], requests[1]), (requests[2], requests[3])):
        assert draft["input"][0] == review["input"][0] == {"role": "system", "content": system}
        assert draft["input"][1:-1] == review["input"][1:-3] == examples
        assert draft["input"][-1] == review["input"][-3]
        assert review["input"][-2] == {"role": "assistant", "content": json.dumps(first)}
        assert review["input"][-1] == {"role": "user", "content": [{"type": "input_text", "text": _REVIEW_PROMPT}]}
        assert {k: v for k, v in draft.items() if k != "input"} == {k: v for k, v in review.items() if k != "input"}
        assert draft["reasoning"] == {"effort": "none"} and draft["max_output_tokens"] == 1000
        assert draft["text"]["format"]["strict"] is True
    for case in report["cases"]:
        assert case["draft"]["response"] == json.dumps(first)
        assert case["revision"]["response"] == json.dumps(revised)
        assert case["draft"]["provider_attempts"] == case["revision"]["provider_attempts"] == 1
        assert case["draft"]["proposed_entities"] == 0 and case["revision"]["proposed_entities"] == 1
    assert report["scores"]["draft"]["all"]["provider_attempts"] == 2
    assert report["scores"]["revision"]["all"]["provider_attempts"] == 2
    assert sum(report["paired_exact_graphs"]["all"].values()) == 2


@pytest.mark.parametrize("failure_call", [1, 2])
def test_failed_provider_phase_is_counted_and_preserves_prior_draft(tmp_path, failure_call):
    requests = []
    first = {**_ASSERTIONS, "entities": []}

    def respond(**request):
        requests.append(request)
        if len(requests) == failure_call:
            raise OpenAIResponsesSdkError("controlled failure")
        return _response("controlled", first)

    output = tmp_path / "report.json"
    main(["--model", "controlled", "--limit", "1", "--output", str(output)],
         sdk_factory=_controlled_factory(respond), credential_resolver=lambda: "test-key", extractor_type=FakeReviewExtractor)
    case = json.loads(output.read_text())["cases"][0]
    assert len(requests) == failure_call
    assert case["draft"]["provider_attempts"] == 1
    assert case["revision"]["provider_attempts"] == failure_call - 1
    if failure_call == 2:
        assert case["draft"]["response"] == json.dumps(first) and case["revision"]["outcome"] == "provider_error"
    else:
        assert case["draft"]["outcome"] == "provider_error" and case["revision"]["outcome"] == "not_attempted"

"""Frozen request assets for the prior one-call Luna persona baseline."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from memorii.core.prompts.registry import (
    RegisteredPromptContract,
    prompt_registration_digest,
)
from memorii.core.prompts.render import PromptRenderer
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    _sdk_failure_outcome,
)
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkError,
    OpenAIResponsesSdkFactory,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot import (
    luna_graph_contract,
    luna_graph_examples,
)

PERSONA_PROMPT_DIGEST = "a7571e287347062d8d242d47dfbc75603b1434562b6b3b48b618c2b05f622dbe"
PERSONA_EXAMPLES_DIGEST = "9b2268f8eab8daeb6f7f46fb80a5818c9cd67d8d003e290ddb280b0f9402e87f"


def persona_baseline() -> tuple[RegisteredPromptContract, tuple[dict[str, str], ...]]:
    """Recover the exact prior contract and eight original example pairs."""
    current = luna_graph_contract()
    system = Path(__file__).with_suffix(".txt").read_text(encoding="utf-8").removesuffix("\n")
    baseline = current.model_copy(update={"system_template": system})
    digest = prompt_registration_digest(baseline, baseline.runtime_registration)
    examples = luna_graph_examples()[:16]
    example_bytes = json.dumps(examples, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if digest != PERSONA_PROMPT_DIGEST or sha256(example_bytes).hexdigest() != PERSONA_EXAMPLES_DIGEST:
        raise ValueError("The frozen Luna persona baseline no longer matches the recorded request assets")
    return baseline.model_copy(update={"registration_digest": digest}), examples


def persona_sdk_factory(
    contract: RegisteredPromptContract,
    examples: tuple[dict[str, str], ...],
    sdk_factory: OpenAIResponsesSdkFactory | None = None,
) -> OpenAIResponsesSdkFactory:
    """Swap the request messages at the eval SDK seam, keeping production transport and binding."""
    renderer = PromptRenderer()

    def factory(*, api_key: str, timeout: float, max_retries: int):
        if sdk_factory is None:
            try:
                from openai import OpenAI, OpenAIError
            except ImportError as error:
                raise OpenAIResponsesSdkError("The OpenAI SDK is unavailable") from error
            try:
                sdk = OpenAI(api_key=api_key, base_url="https://api.openai.com/v1",
                             timeout=timeout, max_retries=max_retries)
            except OpenAIError as error:
                raise OpenAIResponsesSdkError("Could not initialize the OpenAI SDK") from error
            provider_errors = (OpenAIError,)
        else:
            sdk = sdk_factory(api_key=api_key, timeout=timeout, max_retries=max_retries)
            provider_errors = ()

        def create(**request):
            source = request["input"][-1]["content"][0]["text"]
            rendered = renderer.render(contract=contract, variables={"source_text": source})
            if rendered.expected_output_schema != request["text"]["format"]["schema"]:
                raise ValueError("The frozen Luna persona baseline has a different response schema")
            request["input"] = [
                {"role": "system", "content": rendered.system},
                *examples,
                {"role": "user", "content": [{"type": "input_text", "text": rendered.user}]},
            ]
            try:
                return sdk.responses.create(**request)
            except provider_errors as error:
                # The production transport recognizes the same closed outcomes
                # when a test or historical baseline supplies its SDK factory.
                status = "failed" if _sdk_failure_outcome(error) == "retryable_failure" else "incomplete"
                return SimpleNamespace(status=status)

        return SimpleNamespace(responses=SimpleNamespace(create=create))

    return factory

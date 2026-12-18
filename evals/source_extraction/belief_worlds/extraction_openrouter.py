"""OpenRouter adapter for the existing direct class. Only the HTTP boundary changes."""
from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any
from urllib.request import OpenerDirector

from memorii.core.semantic_ingestion.belief_entity_discovery import _usage

from .jury_openrouter import OpenRouter


@dataclass(frozen=True)
class Model:
    slug: str
    canonical: str


MODELS = {
    "luna": Model("openai/gpt-6-luna", "openai/gpt-6-luna-20260922"),
    "sol": Model("openai/gpt-6-sol", "openai/gpt-6-sol-20260922"),
    "sonnet": Model("anthropic/claude-sonnet-5", "anthropic/claude-sonnet-5-20260630"),
}
VERIFIER = "luna"
EXTRACTION_EFFORT = "low"
VERIFICATION_EFFORT = "none"


def portable_schema(schema: dict) -> dict:
    """Represent bounds in descriptions for Claude. The original typed parser enforces them."""
    limits = ("minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems")
    result = dict(schema)
    constraints = [f"{key}={result.pop(key)}" for key in limits if key in result]
    if constraints:
        result["description"] = " ".join([schema.get("description", ""), *constraints]).strip()
    for collection in ("$defs", "properties"):
        if collection in schema:
            result[collection] = {k: portable_schema(v) for k, v in schema[collection].items()}
    if "items" in schema:
        result["items"] = portable_schema(schema["items"])
    if "anyOf" in schema:
        result["anyOf"] = [portable_schema(v) for v in schema["anyOf"]]
    return result


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None
    output_tokens: int | None


@dataclass(frozen=True)
class Incomplete:
    reason: str


@dataclass(frozen=True)
class Response:
    model: str
    status: str
    usage: Usage
    output_text: str | None = None
    incomplete_details: Incomplete | None = None


def _body(model: str, effort: str, args: dict) -> bytes:
    system, user = args["input"]
    part, = user["content"]
    fmt = args["text"]["format"]
    if (args["model"] != model or args["store"] is not False or args["background"] is not False
            or system["role"] != "system" or user["role"] != "user" or part["type"] != "input_text"
            or fmt["type"] != "json_schema" or fmt["strict"] is not True):
        raise ValueError("Unexpected direct extraction envelope")
    request = {
        "model": model, "messages": [system, {"role": "user", "content": part["text"]}],
        "response_format": {"type": "json_schema", "json_schema": {
            "name": fmt["name"], "strict": True, "schema": portable_schema(fmt["schema"]),
        }},
        "provider": {"require_parameters": True, "allow_fallbacks": False},
        "stream": False, "max_tokens": args["max_output_tokens"],
        "reasoning": {"effort": effort, "exclude": True},
    }
    return json.dumps(request, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def _response(model: Model, body: dict, receipt: dict) -> Response:
    usage = body.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    counts = Usage(_usage(usage.get("prompt_tokens")), _usage(usage.get("completion_tokens")))
    details = usage.get("completion_tokens_details")
    cost = usage.get("cost")
    receipt["reasoning_tokens"] = _usage(details.get("reasoning_tokens")) if isinstance(details, dict) else None
    valid_cost = (type(cost) is int and cost >= 0) or (type(cost) is float and math.isfinite(cost) and cost >= 0)
    receipt["cost_usd"] = cost if valid_cost else None
    if body.get("model") not in (model.slug, model.canonical):
        receipt["error"] = "model_mismatch"
        return Response("", "failed", counts)
    receipt["reported_model"] = body["model"]
    provider = body.get("provider")
    if isinstance(provider, str) and len(provider) <= 100:
        receipt["provider"] = provider
    choices = body.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        receipt["error"] = "invalid_choices"
        return Response(model.slug, "failed", counts)
    choice = choices[0]
    reason = choice.get("finish_reason")
    if reason in ("length", "content_filter"):
        receipt["incomplete_reason"] = "max_output_tokens" if reason == "length" else "content_filter"
        return Response(model.slug, "incomplete", counts,
                        incomplete_details=Incomplete(receipt["incomplete_reason"]))
    message = choice.get("message")
    if (reason != "stop" or choice.get("error") is not None or not isinstance(message, dict)
            or message.get("role") != "assistant" or message.get("refusal") or message.get("tool_calls")
            or not isinstance(message.get("content"), str) or not message["content"].strip()):
        receipt["error"] = "unexpected_completion"
        if reason == "refusal" or (isinstance(message, dict) and message.get("refusal")):
            issue = "refusal"
        elif reason == "tool_calls" or (isinstance(message, dict) and message.get("tool_calls")):
            issue = "tool_calls"
        elif reason == "error" or choice.get("error") is not None:
            issue = "provider_error"
        elif reason != "stop":
            issue = "unexpected_finish"
        elif message is None:
            issue = "missing_message"
        elif not isinstance(message, dict):
            issue = "invalid_message"
        elif message.get("role") != "assistant":
            issue = "wrong_role"
        elif message.get("content") is None or isinstance(message.get("content"), str):
            issue = "empty_content"
        else:
            issue = "invalid_content"
        receipt["completion_issue"] = issue
        return Response(model.slug, "failed", counts)
    return Response(model.slug, "completed", counts, message["content"])


@dataclass
class Gateway:
    """One factory per model and effort. Receipts deliberately exclude prompts and response text."""

    model: Model
    effort: str
    opener: OpenerDirector | None = field(default=None, repr=False)
    receipts: list[dict] = field(default_factory=list)
    before_send: Callable[[dict], None] | None = field(default=None, repr=False)

    def __call__(self, *, api_key: str, timeout: float, max_retries: int) -> Client:
        if max_retries != 0:
            raise ValueError("The comparison requires single-attempt calls")
        return Client(Endpoint(self, OpenRouter(api_key, timeout=timeout, opener=self.opener)))


@dataclass(frozen=True)
class Endpoint:
    gateway: Gateway
    router: OpenRouter = field(repr=False)

    def payload(self, kwargs: dict) -> bytes:
        return _body(self.gateway.model.slug, self.gateway.effort, kwargs)

    def decode(self, kwargs: dict, body: dict, receipt: dict) -> Response:
        return _response(self.gateway.model, body, receipt)

    def create(self, **kwargs: Any) -> Response:
        model = self.gateway.model
        payload = self.payload(kwargs)
        receipt: dict = {"model": model.slug, "effort": self.gateway.effort,
                         "request_sha256": sha256(payload).hexdigest(), "max_tokens": kwargs["max_output_tokens"]}
        if self.gateway.before_send is not None:
            self.gateway.before_send(receipt)
        self.gateway.receipts.append(receipt)
        reply = self.router.post(payload, diagnostics=receipt)
        if reply.error or reply.body is None:
            receipt["error"] = reply.error or "missing_body"
            return Response(model.slug, "failed", Usage(None, None))
        return self.decode(kwargs, reply.body, receipt)


@dataclass(frozen=True)
class Client:
    responses: Endpoint

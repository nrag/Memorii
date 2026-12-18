"""Single-attempt OpenRouter transport for synthetic world evaluations."""

from __future__ import annotations

import http.client
import json
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .jury import Reply, Seat

_ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
_MAX_REPLY_BYTES = 256 * 1024


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OpenRouter:
    def __init__(self, api_key: str, *, timeout: float = 60, opener=None) -> None:
        self._api_key = api_key
        self._timeout = timeout
        self._opener = opener if opener is not None else build_opener(_NoRedirect())

    def __call__(self, seat: Seat) -> Reply:
        return self.post(seat.request_bytes)

    def post(self, request_bytes: bytes, *, diagnostics: dict | None = None) -> Reply:
        request = Request(_ENDPOINT, data=request_bytes, headers={
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }, method="POST")
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                raw = response.read(_MAX_REPLY_BYTES + 1)
        except HTTPError as error:
            try:
                if diagnostics is not None:
                    self._error_fields(error, diagnostics)
            finally:
                error.close()
            return Reply(None, f"http_{error.code}")
        except (URLError, TimeoutError, OSError, http.client.HTTPException):
            return Reply(None, "transport_error")
        if len(raw) > _MAX_REPLY_BYTES:
            return Reply(None, "oversized_reply")
        try:
            body = json.loads(raw)
        except (UnicodeError, ValueError):
            return Reply(None, "invalid_response_body")
        if not isinstance(body, dict) or "error" in body:
            return Reply(None, "provider_error")
        return Reply(body)

    @staticmethod
    def _error_fields(error: HTTPError, diagnostics: dict) -> None:
        # Gateway messages and upstream raw text may echo request content.
        try:
            body = json.loads(error.read(8192))
        except (ValueError, OSError, http.client.HTTPException):
            return
        obj = body.get("error") if isinstance(body, dict) else None
        if not isinstance(obj, dict):
            return
        # An upstream error may be nested under a numeric gateway code.
        # Extract the same fixed vocabulary at either level. Never persist raw.
        metadata = obj.get("metadata")
        upstream = metadata.get("raw") if isinstance(metadata, dict) else None
        if isinstance(upstream, str):
            try:
                upstream = json.loads(upstream)
            except (ValueError, RecursionError):
                upstream = None
        if isinstance(upstream, dict):
            upstream = upstream.get("error", upstream)
        for key, allowed in {
            "code": ("invalid_request_error", "invalid_json_schema", "unsupported_parameter",
                     "context_length_exceeded", "rate_limit_exceeded", "invalid_value",
                     "content_filter", "content_policy_violation", "invalid_prompt",
                     "unsupported_value", "invalid_model", "invalid_request"),
            "type": ("invalid_request_error", "server_error", "rate_limit_error",
                     "permission_error", "authentication_error", "moderation_error"),
            "param": ("response_format", "response_format.json_schema", "max_tokens", "messages",
                      "model", "reasoning", "reasoning.effort", "provider"),
        }.items():
            if obj.get(key) in allowed:
                diagnostics["error_" + key] = obj[key]
            elif isinstance(upstream, dict) and upstream.get(key) in allowed:
                diagnostics["error_" + key] = upstream[key]

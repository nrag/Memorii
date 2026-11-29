"""Observe synthetic host journeys against a fixed loopback model server."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

_LOOPBACK = "127.0.0.1"
_CHAT_COMPLETIONS = "/v1/chat/completions"
_MAX_BODY_BYTES = 4 << 20
_READ_BYTES = 16 << 10


@dataclass(frozen=True)
class ChatCompletionWitness:
    request_sha256: str
    response_sha256: str
    requested_model: str
    response_model: str | None
    completion_id: str | None
    provider_request_id: str | None
    request_roles: tuple[str, ...]
    response_roles: tuple[str, ...]
    status: int
    request_body: bytes = field(repr=False)
    response_body: bytes = field(repr=False)

    @property
    def has_assistant_completion(self) -> bool:
        return (
            self.status == 200
            and self.response_model is not None
            and self.completion_id is not None
            and "assistant" in self.response_roles
        )


def _completion_identity(body: bytes, media_type: str) -> tuple[str | None, str | None, tuple[str, ...]]:
    try:
        if media_type == "text/event-stream":
            normalized = body.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            events = [
                b"\n".join(line[5:].removeprefix(b" ") for line in event.split(b"\n") if line.startswith(b"data:"))
                for event in normalized.split(b"\n\n")
            ]
            frames = [event for event in events if event]
            if not frames or frames.pop() != b"[DONE]":
                return None, None, ()
            messages = [json.loads(frame) for frame in frames]
            message_key = "delta"
        else:
            messages = [json.loads(body)]
            message_key = "message"
        models = {message["model"] for message in messages}
        ids = {message["id"] for message in messages}
        roles = {
            choice[message_key]["role"]
            for message in messages
            for choice in message["choices"]
            if "role" in choice[message_key]
        }
        if len(models) == len(ids) == 1:
            model, completion_id = models.pop(), ids.pop()
            if isinstance(model, str) and model and isinstance(completion_id, str) and completion_id:
                return model, completion_id, tuple(sorted(roles))
    except (KeyError, TypeError, ValueError):
        pass
    return None, None, ()


@contextmanager
def observe_loopback_model(
    upstream_port: int,
    *,
    observe: Callable[[ChatCompletionWitness], None],
    observe_accepted_request: Callable[[bytes, str], None] | None = None,
    port: int = 0,
    upstream_timeout: int = 60,
) -> Iterator[str]:
    """Yield a base URL and call observe after a complete upstream response.

    The optional request callback runs when the upstream accepts the exact
    bytes, independently of whether the host receives a completion. Bodies
    stay in the caller's memory for synthetic-case assertions. Incoming
    authorization headers are neither sent upstream nor recorded.
    """
    if not 1 <= upstream_port <= 65_535 or not 0 <= port <= 65_535 or upstream_port == port:
        raise ValueError("invalid loopback model observer port")
    if not 1 <= upstream_timeout <= 240:
        raise ValueError("invalid loopback model observer timeout")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 60

        def do_POST(self) -> None:  # noqa: N802 - HTTP handler API
            self.close_connection = True
            if self.path != _CHAT_COMPLETIONS:
                self.send_error(404)
                return
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get("Transfer-Encoding") or len(lengths) != 1:
                self.send_error(400)
                return
            try:
                length = int(lengths[0])
                if not 0 < length <= _MAX_BODY_BYTES:
                    self.send_error(413)
                    return
                body = self.rfile.read(length)
                if len(body) != length:
                    self.send_error(400)
                    return
                payload = json.loads(body)
                model = payload["model"]
                roles = tuple(message["role"] for message in payload["messages"])
                if not isinstance(model, str) or not model or not all(isinstance(role, str) for role in roles):
                    raise ValueError("invalid chat metadata")
            except (KeyError, OSError, TypeError, ValueError):
                self.send_error(400)
                return
            self.relay(body, model, roles)

        def relay(self, body: bytes, model: str, roles: tuple[str, ...]) -> None:
            started = False
            try:
                with closing(HTTPConnection(_LOOPBACK, upstream_port, timeout=upstream_timeout)) as upstream:
                    upstream.request("POST", _CHAT_COMPLETIONS, body, {"Content-Type": "application/json"})
                    response = upstream.getresponse()
                    if (
                        300 <= response.status < 400
                        or response.getheader("Content-Encoding") not in (None, "identity")
                        or (response.length is not None and response.length > _MAX_BODY_BYTES)
                    ):
                        self.send_error(502)
                        return
                    media_type = response.getheader("Content-Type", "").partition(";")[0].strip().lower()
                    if media_type not in {"application/json", "text/event-stream", "text/plain"}:
                        media_type = "application/octet-stream"
                    if response.status == 200 and observe_accepted_request is not None:
                        observe_accepted_request(body, model)
                    received = bytearray()
                    self.send_response(response.status)
                    self.send_header("Content-Type", media_type)
                    self.send_header("Transfer-Encoding", "chunked")
                    self.send_header("Connection", "close")
                    started = True
                    self.end_headers()
                    while part := response.read1(_READ_BYTES):
                        if len(received) + len(part) > _MAX_BODY_BYTES:
                            return
                        received.extend(part)
                        self.wfile.write(f"{len(part):x}\r\n".encode("ascii") + part + b"\r\n")
                    if response.length not in (None, 0):
                        return
                    output = bytes(received)
                    response_model, completion_id, response_roles = _completion_identity(output, media_type)
                    observe(ChatCompletionWitness(
                        request_sha256=sha256(body).hexdigest(),
                        response_sha256=sha256(output).hexdigest(),
                        requested_model=model,
                        response_model=response_model,
                        completion_id=completion_id,
                        provider_request_id=response.getheader("X-Request-ID"),
                        request_roles=roles,
                        response_roles=response_roles,
                        status=response.status,
                        request_body=body,
                        response_body=output,
                    ))
                    self.wfile.write(b"0\r\n\r\n")
            except (HTTPException, OSError):
                if not started:
                    self.send_error(502)

        def log_message(self, _format: str, *args: object) -> None:
            return

    with ThreadingHTTPServer((_LOOPBACK, port), Handler) as server:
        if server.server_address[1] == upstream_port:
            raise ValueError("observer cannot listen on its upstream port")
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://{_LOOPBACK}:{server.server_address[1]}"
        finally:
            server.shutdown()
            thread.join()

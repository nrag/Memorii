from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing, contextmanager
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit

import pytest
from tests.integration.hostcompat.loopback_model_observer import ChatCompletionWitness, observe_loopback_model

_CHAT = "/v1/chat/completions"
_REQUEST = b'{ "model": "fixture-model", "messages": [{"role":"user","content":"example"}] }'
_JSON = b'{"id":"completion-1","model":"returned-model","choices":[{"message":{"role":"assistant","content":"ok"}}]}'
_SSE = (
    b'data: {"id":"completion-1","model":"returned-model","choices":[{"delta":{"role":"assistant"}}]}\n\n'
    b'data: {"id":"completion-1","model":"returned-model","choices":[{"delta":{"content":"ok"}}]}\n\n'
    b'data: [DONE]\n\n'
)


@contextmanager
def _provider(
    body: bytes,
    content_type: str,
    status: int,
    received: list[tuple[str, str | None, bytes]],
) -> Iterator[int]:
    class Provider(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self) -> None:  # noqa: N802 - HTTP handler API
            request_body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append((self.path, self.headers.get("Authorization"), request_body))
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("X-Request-ID", "provider-request-1")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for part in (body[:19], body[19:]):
                if part:
                    self.wfile.write(f"{len(part):x}\r\n".encode("ascii") + part + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")

        def log_message(self, _format: str, *args: object) -> None:
            return

    with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize(
    ("status", "content_type", "body", "complete"),
    [
        (200, "application/json", _JSON, True),
        (200, "text/event-stream", _SSE, True),
        (200, "text/event-stream", _SSE.removesuffix(b"data: [DONE]\n\n"), False),
        (429, "application/json", b'{"error":"rate limited"}', False),
    ],
)
def test_observer_relays_exact_payload_and_witnesses_only_complete_model_responses(
    status: int, content_type: str, body: bytes, complete: bool,
) -> None:
    received: list[tuple[str, str | None, bytes]] = []
    witnesses: list[ChatCompletionWitness] = []
    accepted: list[tuple[bytes, str]] = []
    with (
        _provider(body, content_type, status, received) as upstream_port,
        observe_loopback_model(
            upstream_port,
            observe=witnesses.append,
            observe_accepted_request=lambda raw, model: accepted.append((raw, model)),
        ) as url,
        closing(HTTPConnection(urlsplit(url).netloc, timeout=5)) as client,
    ):
        client.request("POST", _CHAT, _REQUEST, {"Authorization": "Bearer local-fixture-only"})
        response = client.getresponse()
        assert response.status == status
        assert response.getheader("Content-Type") == content_type
        assert response.read() == body

    assert received == [(_CHAT, None, _REQUEST)]
    assert accepted == ([(_REQUEST, "fixture-model")] if status == 200 else [])
    [witness] = witnesses
    assert witness.request_sha256 == sha256(_REQUEST).hexdigest()
    assert witness.response_sha256 == sha256(body).hexdigest()
    assert witness.request_roles == ("user",)
    assert witness.requested_model == "fixture-model"
    assert witness.provider_request_id == "provider-request-1"
    assert witness.status == status
    assert witness.has_assistant_completion is complete
    if complete:
        assert witness.response_model == "returned-model"
        assert witness.completion_id == "completion-1"
        assert witness.response_roles == ("assistant",)


def test_observer_rejects_oversized_request_without_contacting_upstream() -> None:
    received: list[tuple[str, str | None, bytes]] = []
    witnesses: list[ChatCompletionWitness] = []
    with (
        _provider(_JSON, "application/json", 200, received) as upstream_port,
        observe_loopback_model(upstream_port, observe=witnesses.append) as url,
        closing(HTTPConnection(urlsplit(url).netloc, timeout=5)) as client,
    ):
        client.request("POST", _CHAT, b"", {"Content-Length": str(5 << 20)})
        assert client.getresponse().status == 413
    assert not received
    assert not witnesses

"""Opt-in offline inference for the direct meaning trial. The child gets no provider environment."""

from __future__ import annotations

import hashlib
import json
import math
import os
import socket
import subprocess
import sys
import time
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from memorii.core.prompts.models import RenderedPrompt

_PACKET_LIMIT = 1_048_576
_SETTINGS = {"n_ctx": 8192, "n_threads": 6, "n_gpu_layers": -1, "seed": 0, "verbose": False}
_PROTOCOL = "qwen35"
_WORKER = Path(__file__).resolve()


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _runtime_files(folder: Path) -> tuple[Path, ...]:
    files = tuple(sorted(p for p in (folder / "llama_cpp").rglob("*")
                         if p.is_file() and p.suffix in {".py", ".so", ".dylib", ".dll"}))
    if not files or not (folder / "llama_cpp/__init__.py").is_file():
        raise FileNotFoundError("Missing local inference runtime")
    return files


def _runtime_digest(folder: Path, files: tuple[Path, ...]) -> str:
    return hashlib.sha256(json.dumps([(p.relative_to(folder).as_posix(), _digest(p))
                                      for p in files]).encode()).hexdigest()


def _stamp(path: Path) -> tuple[int, int, int, int]:
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


@dataclass(frozen=True)
class ReaderAssets:
    """Host-selected local files. Digests must be pinned before accepting any messages."""

    weights: Path
    runtime: Path
    dependencies: Path
    weight_digest: str
    runtime_digest: str

    def verify(self) -> tuple[Path, ...]:
        files = _runtime_files(self.runtime)
        if (_runtime_digest(self.runtime, files) != self.runtime_digest
                or _digest(self.weights) != self.weight_digest or not self.dependencies.is_dir()):
            raise ValueError("Offline reader manifest mismatch")
        return (self.weights, *files, _WORKER)


def _send(channel: socket.socket, data: dict) -> None:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    if len(payload) > _PACKET_LIMIT:
        raise ValueError("Local reader envelope too large")
    channel.sendall(len(payload).to_bytes(4, "big") + payload)


def _receive(channel: socket.socket, deadline: float | None = None) -> dict:
    def take(size: int) -> bytes:
        buf = bytearray()
        while len(buf) < size:
            if deadline is not None:
                _limit(channel, deadline)
            block = channel.recv(size - len(buf))
            if not block:
                raise OSError("Local reader ended before response")
            buf.extend(block)
        return bytes(buf)

    size = int.from_bytes(take(4), "big")
    if not 0 < size <= _PACKET_LIMIT:
        raise ValueError("Invalid local reader frame")
    return json.loads(take(size))


def _limit(channel: socket.socket, deadline: float) -> None:
    remaining = deadline - time.monotonic()
    if not math.isfinite(remaining) or remaining <= 0:
        raise TimeoutError("Local reader deadline expired")
    channel.settimeout(remaining)


class LocalMeaningReader(AbstractContextManager):
    """A single lazy offline worker per trial, with no state shared across model inputs."""

    def __init__(self, assets: ReaderAssets) -> None:
        self.assets = assets
        self._stamps = {path: _stamp(path) for path in assets.verify()}
        self._process: subprocess.Popen | None = None
        self._connection: socket.socket | None = None
        self._lock = Lock()
        self._closed = False
        self.times: list[float] = []
        self.peak_rss_bytes = 0
        self.failures: list[str] = []
        self.fingerprint = hashlib.sha256(json.dumps([
            assets.weight_digest, assets.runtime_digest, _PROTOCOL, _SETTINGS, _digest(_WORKER),
            sys.version, sys.platform,
        ], sort_keys=True).encode()).hexdigest()

    def current(self) -> bool:
        try:
            return not self._closed and all(_stamp(p) == stamp for p, stamp in self._stamps.items())
        except OSError:
            return False

    def _connect(self) -> socket.socket:
        if self._connection is None:
            parent, child = socket.socketpair()
            try:
                with child:
                    self._process = subprocess.Popen(
                        [sys.executable, "-I", "-B", str(_WORKER), str(child.fileno()),
                         str(self.assets.weights), str(self.assets.runtime), str(self.assets.dependencies)],
                        pass_fds=(child.fileno(),), stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        env={"PATH": os.defpath, "OMP_NUM_THREADS": "2"},
                    )
            except OSError:
                parent.close()
                raise
            self._connection = parent
        return self._connection

    def __call__(self, rendered: RenderedPrompt, deadline: float) -> str:
        if not self._lock.acquire(blocking=False):
            raise ValueError("Local reader already in use")
        start = time.monotonic()
        try:
            if not self.current() or rendered.prompt_ref not in {"source_meaning_read:v1", "source_meaning_compare:v1"}:
                raise ValueError("Invalid local reader selection")
            channel = self._connect()
            _limit(channel, deadline)
            _send(channel, {"system": rendered.system, "user": rendered.user,
                            "schema": rendered.expected_output_schema,
                            "budget": rendered.model_defaults.max_tokens})
            result = _receive(channel, deadline)
            if "failure" in result:
                self.failures.append(result["failure"])
                raise ValueError("Local model output unavailable")
            if not self.current() or time.monotonic() >= deadline:
                raise TimeoutError("Expired local review")
            self.peak_rss_bytes = max(self.peak_rss_bytes, result["peak_rss_bytes"])
            return result["output"]
        except (OSError, ValueError) as error:
            if isinstance(error, OSError):
                self.failures.append("timeout" if isinstance(error, TimeoutError) else "worker_error")
                self._stop()
            raise
        finally:
            self.times.append(time.monotonic() - start)
            self._lock.release()

    def _stop(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
        if self._process is not None:
            self._process.terminate()
            try:
                self._process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
            self._process = None

    def __exit__(self, *args: object) -> None:
        self._closed = True
        self._stop()


def _decoding_shape(value: object) -> object:
    # The native sampler expands string caps into thousands of nested rules.
    # Keep generation structural. The strict wire model enforces every limit.
    if isinstance(value, dict):
        return {k: _decoding_shape(v) for k, v in value.items() if k not in {"maxLength", "maxItems"}}
    if isinstance(value, list):
        return [_decoding_shape(v) for v in value]
    return value


def _worker() -> None:
    import resource

    fd, weights, runtime, dependencies = sys.argv[1:]
    sys.path[:0] = [runtime, dependencies]
    import llama_cpp

    with socket.socket(fileno=int(fd)) as channel:
        model = llama_cpp.Llama(model_path=weights, **_SETTINGS)
        if model.metadata.get("general.architecture") != _PROTOCOL:
            raise ValueError("Unexpected local tokenizer")
        while True:
            try:
                request = _receive(channel)
            except OSError:
                break
            # Tokenize message data independently so it cannot introduce chat control tokens.
            tokens = []
            for text, control in (
                ("<|im_start|>system\n", True), (request["system"], False),
                ("<|im_end|>\n<|im_start|>user\n", True), (request["user"], False),
                ("<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", True),
            ):
                tokens.extend(model.tokenize(text.encode(), add_bos=False, special=control))
            if not 0 < request["budget"] <= model.n_ctx() - len(tokens):
                _send(channel, {"failure": "context_limit"})
                continue
            model.reset()
            model._ctx.kv_cache_clear()
            # Constrain JSON shape only. No linguistic vocabulary or rules enter decoding.
            shape = llama_cpp.LlamaGrammar.from_json_schema(
                json.dumps(_decoding_shape(request["schema"])), verbose=False,
            )
            answer = model.create_completion(prompt=tokens, max_tokens=request["budget"],
                                             temperature=0, grammar=shape, seed=0)
            choice, = answer["choices"]
            if choice["finish_reason"] != "stop":
                _send(channel, {"failure": "truncated"})
                continue
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            _send(channel, {"output": choice["text"], "peak_rss_bytes": peak if sys.platform == "darwin" else peak * 1024})
        model.close()


if __name__ == "__main__":
    _worker()

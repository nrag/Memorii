"""Optional offline PostgreSQL and local model scoring for one synthetic case."""

from __future__ import annotations

import hashlib
import json
import math
import select
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pg_search.checkpoints import COLBERT, QWEN
from pydantic import BaseModel, ConfigDict

from memorii.core.retrieval.message_records import Message, text

_DB = "pgvector/pgvector:pg16"
_MODELS = "memorii-pg-search:cpu"
_VOLUME = "memorii-search-checkpoints"
_ROOT = Path(__file__).resolve().parent
_FILES = ("__init__.py", "checkpoints.py", "materialize.py", "models.py", "pipeline.py", "index.sql", "postings.sql")
_TIMEOUT = 180


class BackendUnavailable(OSError):
    """Discard the entire optional attempt. No connection or cached data may be reused."""


class _Score(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    version: str
    value: float


class _Response(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    fingerprint: str
    scores: tuple[_Score, ...]
    approximate_misses: int | None
    compared: int


def _docker(*args: str) -> str:
    try:
        result = subprocess.run(
            ["docker", *args], check=True, capture_output=True, timeout=35, stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise BackendUnavailable("Cannot run the offline Docker comparison") from exc
    return result.stdout.decode().strip()


def _line(worker: subprocess.Popen[bytes]) -> bytes:
    if worker.stdout is None or not select.select([worker.stdout], [], [], _TIMEOUT)[0]:
        raise BackendUnavailable("Offline scoring timed out")
    line = worker.stdout.readline(1024 * 1024)
    if not line.endswith(b"\n"):
        raise BackendUnavailable("Offline worker stopped or returned an incomplete result")
    return line


class Session:
    """Every query ranks the same complete source versions. Reranking can use only a subset."""

    def __init__(self, worker: subprocess.Popen[bytes]):
        self.worker = worker
        self.population: frozenset[str] | None = None
        self.closed = False
        self.compared = 0
        self.approximate_misses = 0

    def score(self, query: str, rows: tuple[Message, ...]) -> dict[str, float]:
        return self._request("score", query, rows)

    def rerank(self, query: str, rows: tuple[Message, ...]) -> dict[str, float]:
        return self._request("rerank", query, rows)

    def _request(
        self, operation: Literal["score", "rerank"], query: str, rows: tuple[Message, ...],
    ) -> dict[str, float]:
        if self.closed or self.worker.stdin is None:
            raise BackendUnavailable("Closed scoring attempt")
        try:
            versions = {m.version: m.source_id for m in rows}
            if not text(query) or len(set(versions.values())) != len(rows):
                raise ValueError("Missing query or conflicting source")
            if self.population is None:
                self.population = frozenset(versions)
            if not versions.keys() <= self.population or (operation == "score" and versions.keys() != self.population):
                raise ValueError("Changed snapshot")
            if not rows:
                return {}
            payload = json.dumps({
                "operation": operation, "query": query,
                "rows": [(m.version, m.text) for m in sorted(rows, key=lambda m: m.source_id)],
            }, ensure_ascii=False, separators=(",", ":")).encode()
            self.worker.stdin.write(payload + b"\n")
            self.worker.stdin.flush()
            reply = _Response.model_validate_json(_line(self.worker))
            if reply.fingerprint != hashlib.sha256(payload).hexdigest():
                raise ValueError("Changed model input")
            values = {entry.version: entry.value for entry in reply.scores}
            if (
                len(values) != len(reply.scores) or not values.keys() <= versions.keys()
                or not values or any(not math.isfinite(v) or not 0 <= v <= 1 for v in values.values())
            ):
                raise ValueError("Invalid score")
            if operation == "rerank":
                if values.keys() != versions.keys() or reply.compared or reply.approximate_misses is not None:
                    raise ValueError("Incomplete reranking")
            else:
                missed = reply.approximate_misses
                if missed is None or not 0 <= missed <= reply.compared <= len(rows) or reply.compared == 0:
                    raise ValueError("Missing exact comparison")
                self.compared += reply.compared
                self.approximate_misses += missed
            return {versions[v]: score for v, score in values.items()}
        except (ValueError, OSError) as exc:
            self.closed = True
            raise BackendUnavailable("Offline channel unavailable. Discard the attempt.") from exc


@contextmanager
def backend() -> Iterator[Session]:
    """Fresh isolated database and a CPU-only worker. Never build or download dependencies."""
    _docker("volume", "inspect", "--format", "{{.Name}}", _VOLUME)
    _docker("image", "inspect", "--format", "{{.Id}}", _MODELS, _DB)
    name = "memorii-read-" + uuid4().hex
    common = ["run", "--rm", "--pull=never", "--log-driver=none", "--cpus=2", "--tmpfs", "/tmp"]
    # Only the model process joins this loopback namespace. There is no host port or external route.
    db = _docker(
        *common, "--name", name, "--network", "none", "--detach", "--tmpfs", "/var/lib/postgresql/data",
        "-e", "POSTGRES_HOST_AUTH_METHOD=trust", _DB,
        "postgres", "-c", "listen_addresses=127.0.0.1", "-c", "log_statement=none",
        "-c", "log_min_error_statement=panic", "-c", "statement_timeout=60000",
    )
    try:
        bind = [
            f"--mount=type=bind,source={_ROOT.parent / 'pg_search' / filename},target=/app/pg_search/{filename},readonly"
            for filename in _FILES
        ]
        command = [
            "docker", *common, "--name", name + "-models", "--interactive", "--network", f"container:{db}",
            "--read-only", *bind,
            f"--mount=type=bind,source={_ROOT / 'pg' / 'worker.py'},target=/app/worker.py,readonly",
            f"--mount=type=volume,source={_VOLUME},target=/models,readonly,volume-nocopy",
            "-e", "HF_HUB_OFFLINE=1", "-e", "OMP_NUM_THREADS=2", "-e", "HOME=/tmp",
            _MODELS, "python", "-B", "-u", "/app/worker.py",
        ]
        try:
            worker = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as exc:
            raise BackendUnavailable("Cannot start offline models") from exc
        with worker:
            session = Session(worker)
            try:
                if _line(worker).strip() != f"ready {COLBERT} {QWEN}".encode():
                    raise BackendUnavailable("Local model verification failed")
                yield session
            finally:
                session.closed = True
                if worker.stdin is not None:
                    worker.stdin.close()
                try:
                    worker.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    _docker("stop", "--time", "2", name + "-models")
    finally:
        _docker("stop", "--time", "3", db)

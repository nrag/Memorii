"""Single-owner, crash-safe receipts for an explicitly authorized synthetic run."""

from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import sqlite3
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from belief_worlds.extraction_openrouter import MODELS, Gateway
from grounded_reader import Request, decode
from pydantic import BaseModel

from memorii.core.retrieval.message_records import digest


@dataclass(frozen=True)
class Budget:
    attempts: int
    per_request: int
    total_usd: float
    reserve_usd: float
    input_bytes: int
    output_tokens: int
    timeout: float

    def __post_init__(self):
        if any(
            type(v) is not int or v <= 0
            for v in (self.attempts, self.per_request, self.input_bytes, self.output_tokens)
        ):
            raise ValueError("Invalid attempt or context limit")
        if any(
            type(v) not in (int, float) or not math.isfinite(v) or v <= 0
            for v in (self.reserve_usd, self.total_usd, self.timeout)
        ):
            raise ValueError("Invalid time or price limit")


class Call(Protocol):
    @property
    def stage(self) -> str: ...
    @property
    def system(self) -> str: ...
    @property
    def user(self) -> str: ...
    @property
    def schema(self) -> type[BaseModel]: ...
    @property
    def registration_digest(self) -> str: ...
    @property
    def upstream(self) -> tuple[str, ...]: ...


@dataclass(frozen=True)
class Receipt:
    content: bytes | None
    input_tokens: int | None
    output_tokens: int | None
    usd: float | None


Send = Callable[[Call, Budget], Receipt]


class Luna:
    model = MODELS["luna"].slug

    def __init__(self, secret: str):
        if not secret.strip():
            raise ValueError("Live evaluation needs a private OpenRouter credential")
        self._secret = secret

    def __call__(self, call: Call, budget: Budget) -> Receipt:
        client = Gateway(MODELS["luna"], "none")
        reply = client(api_key=self._secret, timeout=budget.timeout, max_retries=0).responses.create(
            model=client.model.slug,
            store=False,
            background=False,
            input=[
                {"role": "system", "content": call.system},
                {"role": "user", "content": [{"type": "input_text", "text": call.user}]},
            ],
            text={
                "format": {
                    "type": "json_schema",
                    "name": "evidence_" + call.stage,
                    "strict": True,
                    "schema": call.schema.model_json_schema(),
                }
            },
            max_output_tokens=budget.output_tokens,
        )
        return Receipt(
            reply.output_text.encode() if reply.status == "completed" and reply.output_text else None,
            reply.usage.input_tokens,
            reply.usage.output_tokens,
            client.receipts[-1].get("cost_usd"),
        )


class Journal:
    """Reopen only this exact active run. A reservation without a receipt stops dispatch."""

    def __init__(self, path: Path, *, run: str, model: str, budget: Budget, send: Send):
        if not run.strip() or not model.strip():
            raise ValueError("Missing run identity")
        self.identity = digest([run, model, asdict(budget)])
        self.path, self.budget, self.send = path, budget, send
        self.reused = 0
        self.cancelled = False
        self.stopped: str | None = None

    def __enter__(self):
        # A separate inode avoids conflicting with SQLite's own byte locks on macOS.
        self.lock = os.open(str(self.path) + ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            descriptor = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                if os.fstat(descriptor).st_mode & 0o077:
                    raise ValueError("Private run file required")
            finally:
                os.close(descriptor)
            self.db = sqlite3.connect(self.path, isolation_level=None)
            self.db.execute("CREATE TABLE IF NOT EXISTS identity (id INTEGER PRIMARY KEY, run TEXT NOT NULL)")
            self.db.execute("INSERT OR IGNORE INTO identity VALUES(1,?)", (self.identity,))
            if self.db.execute("SELECT run FROM identity").fetchall() != [(self.identity,)]:
                raise ValueError("Changed run, policy or model")
            self.db.execute("""CREATE TABLE IF NOT EXISTS attempts(
                id INTEGER PRIMARY KEY, request TEXT, status TEXT, reply BLOB, inputs INTEGER,
                outputs INTEGER, cost REAL, elapsed REAL, seal TEXT)""")
            for row in self.db.execute("SELECT * FROM attempts"):
                ident, key, state, data, *counts, seal = row
                if state == "reserved":
                    self.stopped = "unknown_charge"
                elif seal != self._seal(ident, key, state, data, counts):
                    raise ValueError("Receipt or response changed")
                elif state == "unknown":
                    self.stopped = "unknown_charge"
                elif state == "overrun":
                    self.stopped = "reservation_exceeded"
            return self
        except (ValueError, sqlite3.Error, OSError):
            self.close()
            raise

    def close(self):
        if hasattr(self, "db"):
            self.db.close()
        os.close(self.lock)

    def __exit__(self, *_):
        self.close()

    def _seal(self, ident, key, state, data, counts):
        return digest([self.identity, ident, key, state, hashlib.sha256(data or b"").hexdigest(), counts])

    def totals(self):
        rows = self.db.execute("SELECT status, inputs, outputs, cost, elapsed FROM attempts").fetchall()
        unknown = sum(r[3] is None for r in rows)
        return dict(
            attempts=len(rows),
            accepted=sum(r[0] == "accepted" for r in rows),
            reused=self.reused,
            unknown_charges=unknown,
            stopped=self.stopped,
            input_tokens=sum(r[1] or 0 for r in rows),
            output_tokens=sum(r[2] or 0 for r in rows),
            cost_usd=None if unknown else sum(r[3] for r in rows),
            known_usd=sum(r[3] or 0 for r in rows),
            provider_seconds=sum(r[4] or 0 for r in rows),
        )

    def reader(self, packet: str) -> Callable[[Request], bytes | None]:
        # Ancestors must have completed in this exact traversal, even on a cache hit.
        lineage: list[str] = []

        def transport(call: Request) -> bytes | None:
            if tuple(lineage[: len(call.upstream)]) != call.upstream:
                raise ValueError("Changed stage ancestry")
            raw = self.request(packet, call, lambda data: decode(call, data))
            if raw is not None:
                lineage.append(hashlib.sha256(raw).hexdigest())
            return raw

        return transport

    def request(self, scope: str, call: Call, check: Callable[[bytes], object]) -> bytes | None:
        budget = self.budget
        payload = [
            call.stage,
            call.system,
            call.user,
            call.schema.model_json_schema(),
            call.registration_digest,
            call.upstream,
        ]
        if len(json.dumps(payload, ensure_ascii=False).encode()) > budget.input_bytes or not scope:
            self.stopped = "invalid_context"
            return None
        key = digest([self.identity, scope, payload])
        past = self.db.execute("SELECT status, reply FROM attempts WHERE request=? ORDER BY id", (key,)).fetchall()
        for status, raw in past:
            if status == "accepted" and not self.cancelled:
                check(raw)
                self.reused += 1
                return raw
        for _ in range(len(past), budget.per_request):
            if self.cancelled or self.stopped:
                return None
            count, spent = self.db.execute("SELECT count(*),COALESCE(sum(cost),0) FROM attempts").fetchone()
            if count >= budget.attempts or spent + budget.reserve_usd > budget.total_usd:
                self.stopped = "budget"
                return None
            ident = self.db.execute("INSERT INTO attempts(request,status) VALUES(?,'reserved')", (key,)).lastrowid
            started = time.monotonic()
            try:
                reply = self.send(call, budget)
            except (TimeoutError, OSError):
                reply = Receipt(None, None, None, None)
            elapsed = time.monotonic() - started
            amount = reply.usd
            cost = (
                float(amount)
                if amount is not None and type(amount) in (int, float) and math.isfinite(amount) and amount >= 0
                else None
            )
            state = "rejected"
            data = None
            if cost is None:
                self.stopped = "unknown_charge"
                state = "unknown"
            elif cost > budget.reserve_usd:
                self.stopped = "reservation_exceeded"
                state = "overrun"
            elif self.cancelled or elapsed > budget.timeout:
                state = "expired"
            elif (
                reply.content
                and type(reply.input_tokens) is int
                and reply.input_tokens >= 0
                and type(reply.output_tokens) is int
                and 0 <= reply.output_tokens <= budget.output_tokens
            ):
                try:
                    check(reply.content)
                except ValueError:
                    state = "invalid"
                else:
                    state = "accepted"
                    data = reply.content
            counts = [reply.input_tokens, reply.output_tokens, cost, elapsed]
            seal = self._seal(ident, key, state, data, counts)
            self.db.execute(
                """UPDATE attempts SET status=?,reply=?,inputs=?,outputs=?,cost=?,elapsed=?,seal=?
                               WHERE id=? AND status='reserved'""",
                (state, data, *counts, seal, ident),
            )
            if data is not None:
                return data
        return None

"""Shared corpus and scoring backend. The CLI runs indexed retrieval and reading."""
from __future__ import annotations

import hashlib
import json
import math
import select
import subprocess
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from uuid import uuid4

from evidence_holdout import FULL, HASHES, History, history
from evidence_reading.postgres import _DB, _FILES, _MODELS, _ROOT, _VOLUME, _docker
from evidence_reading.ranked_reader import TRIAL
from evidence_reading.run import implementation, write
from pg_search.checkpoints import COLBERT, QWEN

from memorii.core.retrieval.message_records import Message, digest
from memorii.core.retrieval.message_search import identifier_gaps, search_synthetic
from memorii.core.retrieval.planner import RetrievalPlanner
from memorii.domain.retrieval import RetrievalScope

ROOT = Path(__file__).resolve().parent
FROZEN = "677b866be1273ab2af5e61edb1bc409e12314bb5132e6f1948ea8bc9dd98fe91"
LIMITS = replace(TRIAL.limits, scan=1024)


def dataset(path: Path):
    body = (path / FULL).read_bytes()
    if hashlib.sha256(body).hexdigest() != HASHES[FULL] or implementation() != FROZEN:
        raise ValueError("Unregistered corpus or reader revision")
    rows = json.loads(body)
    if len(rows) != 500 or len({r["question_id"] for r in rows}) != 500:
        raise ValueError("Unexpected population")
    return rows


def stamp(value: str) -> datetime:
    return datetime.strptime(value, "%Y/%m/%d (%a) %H:%M").replace(tzinfo=UTC)


def key(session: int, turn: int) -> str:
    return f"s{session:04d}t{turn:04d}"


def eligible(h: History) -> tuple[Message, ...]:
    clock = stamp(h.clock)
    rows = []
    for s in h.sessions:
        when = stamp(s.recorded)
        if when <= clock:
            for i, (role, text) in enumerate(s.turns):
                if text.strip():
                    rows.append(Message(key(s.position, i), text, when, role, language="en"))
    return tuple(sorted(rows, key=lambda m: (m.retained_at, m.source_id)))


def sealed(path: Path, value: dict) -> str:
    seal = digest(value)
    if path.exists():
        if load(path) != value:
            raise ValueError("Changed frozen artifact")
    else:
        write(path, {"seal": seal, "data": value})
    return seal


def load(path: Path) -> dict:
    row = json.loads(path.read_bytes())
    if digest(row["data"]) != row["seal"]:
        raise ValueError("Corrupt frozen artifact")
    return row["data"]


def policy():
    paths = [ROOT / "full_worker.py", ROOT / "retrieve.py", _ROOT / "pg/worker.py",
             *(_ROOT.parent / "pg_search" / name for name in _FILES)]
    return dict(corpus=HASHES[FULL], reader=FROZEN, ranker=QWEN, encoder=COLBERT,
                code=digest([hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]),
                limits=asdict(LIMITS), profile="transcript-control", focused=True, maxsim="exact")


def _line(proc):
    if not select.select([proc.stdout], [], [], 1200)[0]:
        raise TimeoutError("Scoring timeout")
    line = proc.stdout.readline(1024 * 1024)
    if not line.endswith(b"\n"):
        raise OSError("No valid local response")
    return line.rstrip(b"\n")


@contextmanager
def models():
    name = "memorii-transfer-" + uuid4().hex
    common = ["run", "--rm", "--pull=never", "--log-driver=none", "--tmpfs", "/tmp"]
    db = _docker(*common, "--name", name, "--network", "none", "--detach", "--tmpfs",
                 "/var/lib/postgresql/data", "-e", "POSTGRES_HOST_AUTH_METHOD=trust", _DB, "postgres",
                 "-c", "listen_addresses=127.0.0.1", "-c", "log_min_error_statement=panic")
    try:
        files = [(_ROOT.parent / "pg_search" / f, "pg_search/" + f) for f in _FILES]
        files.extend([(_ROOT / "pg/worker.py", "worker.py"), (ROOT / "full_worker.py", "full_worker.py")])
        command = ["docker", *common, "--interactive", "--name", name + "-models", "--network", "container:" + db,
                   "--read-only", "--cpus=8",
                   *(f"--mount=type=bind,source={src},target=/app/{dst},readonly" for src, dst in files),
                   f"--mount=type=volume,source={_VOLUME},target=/models,readonly,volume-nocopy",
                   "-e", "HF_HUB_OFFLINE=1", "-e", "OMP_NUM_THREADS=8", "-e", "OPENBLAS_NUM_THREADS=1",
                   "-e", "HOME=/tmp", _MODELS, "python", "-B", "-u", "/app/full_worker.py"]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                if _line(proc).decode() != f"ready {COLBERT} {QWEN}":
                    raise ValueError("Checkpoints unavailable")
                def invoke(operation, query, rows):
                    data = json.dumps(dict(operation=operation, query=query, rows=[
                        (m.version, m.text) for m in rows]), ensure_ascii=False).encode()
                    proc.stdin.write(data + b"\n")
                    proc.stdin.flush()
                    seal, reply = json.loads(_line(proc))
                    if seal != hashlib.sha256(data).hexdigest():
                        raise ValueError("Changed ranking request")
                    if operation == "build":
                        if reply["count"] != len(rows) or reply["chunks"] < len(rows):
                            raise ValueError("Incomplete indexing")
                        return reply["chunks"]
                    mapping = {m.version: m.source_id for m in rows}
                    if not reply or (operation == "rerank" and reply.keys() != mapping.keys()) or any(
                        k not in mapping or not math.isfinite(v) or not 0 <= v <= 1 for k, v in reply.items()
                    ):
                        raise ValueError("Unbound model result")
                    return {mapping[k]: v for k, v in reply.items()}
                yield invoke
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    _docker("stop", "--time", "2", name + "-models")
    finally:
        _docker("stop", "--time", "3", db)


def capture(h: History, rows):
    return digest([h.question, h.clock, [m.version for m in rows]])


def rank_control(h: History, invoke):
    rows = eligible(h)
    plan = RetrievalPlanner().message_plan(h.question, RetrievalScope(task_id="transfer"), LIMITS)
    start = monotonic()
    base = dict(snapshot=capture(h, rows), eligible=len(rows), total=sum(len(s.turns) for s in h.sessions))
    if not rows:
        return dict(**base, selected=[], candidates=[], flags=["incomplete_support"], gaps=[], chunks=0, seconds=0)
    chunks = invoke("build", "", rows)
    result = search_synthetic(h.question, rows, reference_time=stamp(h.clock), limits=LIMITS, mode="ranked",
                              focused=True, rewrites=plan.parts[:LIMITS.rewrites] if len(plan.parts) > 1 else (),
                              scorer=lambda q, docs: invoke("score", q, docs),
                              rerank=lambda q, docs: invoke("rerank", q, docs))
    if "optional_channel_unavailable" in result.limitations or "semantic" not in result.channels:
        raise ValueError("Incomplete search channels")
    pool = {m.source_id: m for m in rows}
    selected = tuple(m.source_id for m in result.messages)
    gaps = tuple(identifier_gaps(h.question, tuple(pool[k] for k in result.candidates), selected, ()))
    exhausted = "follow_up_exhausted" in result.limitations
    flags = [f for f in result.limitations if f == "context_limited"]
    if gaps or exhausted or "incomplete_support" in result.limitations:
        flags.append("incomplete_support")
    if exhausted:
        flags.append("follow_up_exhausted")
        if not any(not g.in_pool for g in gaps):
            gaps = ()
    return dict(**base, selected=list(selected), candidates=list(result.candidates), flags=flags,
                gaps=[asdict(g) for g in gaps], chunks=chunks, seconds=round(monotonic()-start, 3))


def retrieve_control(data: Path, out: Path):
    rows = dataset(data)
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    identity = sealed(out / "policy.json", policy())
    seals = []
    with models() as invoke:
        for i, row in enumerate(rows):
            path = out / f"rank-{i:03d}.json"
            h = history(row)
            if path.exists():
                item = load(path)
                if item["policy"] != identity or item["snapshot"] != capture(h, eligible(h)):
                    raise ValueError("Changed source snapshot or ranking")
            else:
                item = dict(policy=identity, **rank_control(h, invoke))
                print(i + 1, item["eligible"], len(item["selected"]), item["seconds"], flush=True)
            seals.append(sealed(path, item))
    sealed(out / "ranking.json", dict(policy=identity, seals=seals))


if __name__ == "__main__":
    from .standard import main
    main()

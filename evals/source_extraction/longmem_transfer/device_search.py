"""Run the same full-history ranking with a local Metal device and an isolated database."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from evidence_holdout import history
from evidence_reading.postgres import _DB, _FILES, _MODELS, _ROOT, _docker

from memorii.core.retrieval.message_records import digest

from .retrieve import ROOT, _line, capture, dataset, eligible, load, policy, rank_control as rank, sealed


def settings():
    return {**policy(), "device": "metal", "additional": digest([hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "accelerator.py", ROOT / "device_search.py")])}


def provenance(folder):
    """Allow only the frozen prefix from before the first long-context allocation failure."""
    if not (folder / "parent.json").exists():
        return folder / "policy.json", []
    parent = load(folder / "parent.json")
    if (digest(parent) != "b46b11f2396bea413331dd0d21b50ee3eeeb94813c3670b8ec5b4376e89646b6"
            or digest(load(folder / "policy.json")) != parent["policy"]):
        raise ValueError("Unregistered pre-streaming run")
    return folder / "continuation.json", parent["seals"]


@contextmanager
def workers(gpu: Path):
    name = "memorii-postings-" + uuid4().hex
    common = ["run", "--rm", "--pull=never", "--log-driver=none", "--tmpfs", "/tmp", "--cpus=2"]
    db = _docker(*common, "--name", name, "--network", "none", "--detach", "--tmpfs",
                 "/var/lib/postgresql/data", "-e", "POSTGRES_HOST_AUTH_METHOD=trust", _DB, "postgres",
                 "-c", "listen_addresses=127.0.0.1", "-c", "log_min_error_statement=panic")
    try:
        files = [(_ROOT.parent / "pg_search" / f, "pg_search/" + f) for f in _FILES]
        files.extend([(_ROOT / "pg/worker.py", "worker.py"), (ROOT / "accelerator.py", "accelerator.py")])
        command = ["docker", *common, "--interactive", "--name", name + "-db", "--network", "container:" + db,
                   "--read-only", *(f"--mount=type=bind,source={s},target=/app/{d},readonly" for s, d in files),
                   "-e", "HF_HUB_OFFLINE=1", "-e", "HOME=/tmp", _MODELS, "python", "-B", "-u", "/app/accelerator.py",
                   "postgres"]
        local = [str(gpu / "gpu/bin/python"), "-B", "-u", str(ROOT / "accelerator.py"), str(gpu / "models")]
        env = dict(PATH=os.environ["PATH"], HOME=str(gpu), HF_HUB_OFFLINE="1",
                   PYTHONPATH=os.pathsep.join([str(_ROOT.parent), str(_ROOT / "pg")]), OMP_NUM_THREADS="2",
                   TOKENIZERS_PARALLELISM="false")
        with (subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as pg,
              subprocess.Popen(local, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as model):
            try:
                if _line(model) != b"ready" or _line(pg) != b"ready":
                    raise ValueError("Local ranking services unavailable")

                def invoke(operation, query, rows):
                    data = json.dumps(dict(operation=operation, query=query,
                                           rows=[(m.version, m.text) for m in rows]), ensure_ascii=False).encode()

                    def call(proc):
                        proc.stdin.write(data + b"\n")
                        proc.stdin.flush()
                        fingerprint, result = json.loads(_line(proc))
                        if fingerprint != hashlib.sha256(data).hexdigest():
                            raise ValueError("Changed input")
                        return result

                    scores = call(model)
                    if operation == "build":
                        if call(pg) != len(rows) or scores["count"] != len(rows) or scores["chunks"] < len(rows):
                            raise ValueError("Incomplete index")
                        return scores["chunks"]
                    mapping = {m.version: m.source_id for m in rows}
                    if (not scores or not scores.keys() <= mapping.keys()
                            or any(not math.isfinite(v) or not 0 <= v <= 1 for v in scores.values())):
                        raise ValueError("Invalid ranking")
                    if operation == "rerank":
                        if scores.keys() != mapping.keys():
                            raise ValueError("Missing reranker score")
                        return {mapping[k]: v for k, v in scores.items()}
                    lexical = call(pg)
                    if not set(lexical) <= set(range(1, len(rows)+1)):
                        raise ValueError("Invalid posting")
                    fused = {}
                    for ranking in (lexical, [i for _, i in sorted(
                        ((-scores[m.version], i) for i, m in enumerate(rows, 1) if m.version in scores))]):
                        for pos, index in enumerate(ranking[:12], 1):
                            fused[index] = fused.get(index, 0.0) + 1 / (12 + pos)
                    ordered = sorted(fused, key=lambda i: (-fused[i], i))[:12]
                    return {rows[i-1].source_id: 1 / r for r, i in enumerate(ordered, 1)}
                yield invoke
            finally:
                for worker in (pg, model):
                    worker.stdin.close()
    finally:
        _docker("stop", "--time", "3", db)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("data", type=Path)
    cli.add_argument("work", type=Path)
    cli.add_argument("--limit", type=int, default=500)
    args = cli.parse_args()
    rows = dataset(args.data)
    out = args.work / "device"
    out.mkdir(mode=0o700, exist_ok=True)
    policy_path, previous = provenance(out)
    identity = sealed(policy_path, settings())
    seals = []
    with workers(args.work) as invoke:
        for i, row in enumerate(rows[:args.limit]):
            path = out / f"rank-{i:03d}.json"
            h = history(row)
            if i < len(previous):
                item = load(path)
                if digest(item) != previous[i] or item["snapshot"] != capture(h, eligible(h)):
                    raise ValueError("Pre-streaming packet mismatch")
            elif path.exists():
                item = load(path)
                if item["policy"] != identity or item["snapshot"] != capture(h, eligible(h)):
                    raise ValueError("Changed snapshot")
            else:
                item = dict(policy=identity, **rank(h, invoke))
                print(i + 1, item["eligible"], len(item["selected"]), item["seconds"], flush=True)
            seals.append(sealed(path, item))
    if len(seals) == 500:
        sealed(out / "ranking.json", dict(policy=identity, seals=seals, inherited=len(previous)))


if __name__ == "__main__":
    main()

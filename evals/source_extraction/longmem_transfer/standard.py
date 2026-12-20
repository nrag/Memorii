"""Indexed public LongMemEval-S run with a single bounded provider ledger."""

from __future__ import annotations

import argparse
import hashlib
import os
from dataclasses import asdict, replace
from pathlib import Path

from belief_worlds import extraction_openrouter, jury_openrouter
from belief_worlds.extraction_openrouter import MODELS, Gateway, Model
from evidence_holdout import history
from evidence_reading.__main__ import _keychain_secret
from evidence_reading.attempts import Budget, Call, Journal, Luna, Receipt
from evidence_reading.run import BUDGET, write
from memorii.core.retrieval import (
    conversation_ranking,
    conversation_search,
    indexed_search,
)
from memorii.core.retrieval.message_records import digest

from .compare import evaluate
from .indexed import IndexedReader
from .measure import profile
from .retrieve import ROOT, dataset, eligible, models, policy, sealed

READERS = {
    "luna": MODELS["luna"],
    "terra": Model("openai/gpt-6.1-terra", "openai/gpt-6.1-terra-20261026"),
}


class Dispatch:
    """Keep discovery and assessment fixed when changing the reader."""

    def __init__(self, secret: str, reader: str = "luna"):
        self.reader = READERS[reader]
        self.luna = Luna(secret)
        self._secret = secret

    def __call__(self, call: Call, budget: Budget) -> Receipt:
        if call.stage in ("hints", "plan", "assess") or self.reader == READERS["luna"]:
            return self.luna(call, budget)
        gateway = Gateway(self.reader, "low")
        reply = gateway(
            api_key=self._secret, timeout=budget.timeout, max_retries=0
        ).responses.create(
            model=self.reader.slug,
            store=False,
            background=False,
            input=[
                {"role": "system", "content": call.system},
                {
                    "role": "user",
                    "content": [{"type": "input_text", "text": call.user}],
                },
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
            reply.output_text.encode()
            if reply.status == "completed" and reply.output_text
            else None,
            reply.usage.input_tokens,
            reply.usage.output_tokens,
            gateway.receipts[-1].get("cost_usd"),
        )


def manifest(reader: str) -> dict:
    inputs = [
        Path(indexed_search.__file__),
        Path(conversation_ranking.__file__),
        Path(conversation_search.__file__),
        Path(extraction_openrouter.__file__),
        Path(jury_openrouter.__file__),
        *sorted(ROOT.glob("*.py")),
        *sorted(ROOT.rglob("*.yaml")),
    ]
    code = digest(
        [
            hashlib.sha256(p.read_bytes()).hexdigest()
            for p in inputs
            if not p.name.startswith("test_")
        ]
    )
    config = policy()
    return {
        "corpus": config["corpus"],
        "ranking": config["code"],
        "encoder": config["encoder"],
        "ranker": config["ranker"],
        "contracts": config["reader"],
        "implementation": code,
        "discovery": asdict(MODELS["luna"]),
        "planner": asdict(MODELS["luna"]),
        "reader": asdict(READERS[reader]),
        "grader": asdict(MODELS["luna"]),
        "indexes": ["qa", "entities", "conversation"],
        "conversation": {
            "width": conversation_search.WIDTH,
            "stride": conversation_search.STRIDE,
            "depth": conversation_search.DEPTH,
            "offset": conversation_search.OFFSET,
        },
        "cutoff": 0.95,
        "max_messages": 32,
        "max_bytes": 24000,
    }


def collect_one(direct: IndexedReader, row: dict, out: Path, number: int) -> dict:
    public = history(row)
    result = direct.retrieve(public)
    record = result.record()
    # Persist diagnostics even when only original search survived a provider failure.
    if (
        direct.journal.stopped
        or "optional_channel_unavailable" in result.packet.limitations
    ):
        write(
            out / "incomplete.json",
            {"number": number, "search": record, "usage": direct.journal.totals()},
        )
        raise RuntimeError(direct.journal.stopped or "Incomplete discovery or ranking")
    parent = sealed(out / f"search-{number:03d}.json", record)
    reading = direct.read(public, result)
    if direct.journal.stopped or not reading.complete:
        raise RuntimeError(
            direct.journal.stopped or reading.failure or "Incomplete reading"
        )
    prediction = sealed(
        out / f"answer-{number:03d}.json",
        {"search": parent, "reading": reading.model_dump(mode="json")},
    )
    # Only now can the scorer see the reference. It checks evidence against the same originals.
    grade = evaluate(row, result.verify(public), reading, direct.journal, prediction)
    if "failure" in grade:
        raise RuntimeError(grade["failure"])
    metrics = profile(row, dict(record, eligible=len(eligible(public))))
    return {"answer": prediction, "retrieval": metrics, "strict": grade}


def run(data: Path, out: Path, dispatch: Dispatch, cap: float) -> None:
    rows = dataset(data)
    budget = replace(
        BUDGET, attempts=len(rows) * BUDGET.attempts, total_usd=cap, input_bytes=240000
    )
    if cap < budget.reserve_usd:
        raise ValueError("Budget below single-request reservation")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = next(k for k, v in READERS.items() if v == dispatch.reader)
    config = manifest(name)
    with Journal(
        out / "attempts.sqlite",
        run=digest(config),
        model=dispatch.reader.slug,
        budget=budget,
        send=dispatch,
    ) as journal:
        sealed(out / "indexed-policy.json", config)
        if journal.stopped:
            raise RuntimeError(journal.stopped)
        results = []
        try:
            with models() as invoke, models() as window_backend:
                direct = IndexedReader(journal, invoke, window_backend)
                for i, row in enumerate(rows):
                    item = collect_one(direct, row, out, i)
                    sealed(out / f"assessment-{i:03d}.json", item)
                    results.append(item)
                    print(i + 1, len(rows), journal.totals(), flush=True)
        finally:
            write(out / "usage.json", journal.totals())
        sealed(
            out / "indexed-results.json",
            {
                "policy": digest(config),
                "results": results,
                "correct": sum(r["strict"]["correct"] for r in results),
                "complete_proof": sum(r["strict"]["complete_proof"] for r in results),
            },
        )


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("data", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reader", choices=tuple(READERS), default="luna")
    cli.add_argument(
        "--budget-usd",
        type=float,
        required=True,
        help="Authorize public model calls up to this run budget",
    )
    args = cli.parse_args()
    secret = os.environ.get("OPENROUTER_API_KEY") or _keychain_secret()
    run(args.data, args.out, Dispatch(secret, args.reader), args.budget_usd)

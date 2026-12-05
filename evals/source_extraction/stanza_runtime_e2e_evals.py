"""Evaluate unverified Stanza-only candidates through the installed Hermes runtime.

Fallback uses the real production transport and durable journal with a local,
controlled failing SDK. It makes no provider calls or semantic graph writes.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import threading
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace

from memorii.core.semantic_ingestion.stanza_only_luna_transport import (
    StanzaOnlyLunaTransport,
)
from memorii.core.semantic_ingestion.stanza_only_read import (
    StanzaOnlyReadRequest,
    StanzaOnlyReadResult,
)
from memorii.integrations.hermes_local_authority import authorize_local_level2
from memorii.integrations.open_graph_setup import select_configured_stanza_only_profile
from stanza_runtime_class_evals import CORPUS_SHA256, graph_scores


def _write_report(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".partial")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _actual_attempt_bounds(*, mode: str, read: StanzaOnlyReadResult) -> tuple[int | None, int | None]:
    if mode == "fallback":
        return 0, 0
    if read.status == "unavailable":
        return None, None
    return read.provider_attempts_lower_bound, read.provider_attempts_upper_bound


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("fallback", "live"), required=True)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--assets", required=True, type=Path)
    parser.add_argument("--corpus", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--case-timeout", type=int, default=600)
    parser.add_argument("--model", default=os.environ.get("MEMORII_EXTRACTION_MODEL", "gpt-6-luna"))
    parser.add_argument("--model-release-sha256", default=os.environ.get("MEMORII_EXTRACTION_MODEL_RELEASE_SHA256"))
    args = parser.parse_args()
    data = args.corpus.read_bytes()
    if sha256(data).hexdigest() != CORPUS_SHA256:
        raise ValueError("the extraction corpus does not match the original 50-note dataset")
    notes = [json.loads(line) for line in data.splitlines() if line.strip()]
    if len(notes) != 50 or (args.limit is not None and not 1 <= args.limit <= len(notes)):
        raise ValueError("the corpus or selected note limit is invalid")
    if args.case_timeout < 1 or args.output.exists() or not args.output.parent.is_dir():
        raise ValueError("output or case timeout is invalid")
    if args.mode == "live" and (not os.environ.get("OPENAI_API_KEY") or not args.model_release_sha256):
        raise ValueError("live mode requires a private API key and an operator-supplied model identity digest")
    selected = notes if args.limit is None else notes[:args.limit]

    # A failed SDK response exercises the production transport, prompt,
    # durable dispatch permits, and three-failure recovery without network.
    attempts = 0
    lock = threading.Lock()
    class ControlledEndpoint:
        def create(self, **_kwargs):
            nonlocal attempts
            with lock:
                attempts += 1
            return SimpleNamespace(status="failed")
    def sdk_factory(**_kwargs):
        return SimpleNamespace(responses=ControlledEndpoint())
    original_init = StanzaOnlyLunaTransport.__init__
    def controlled_init(self, *values, **kwargs):
        kwargs["sdk_factory"] = sdk_factory
        original_init(self, *values, **kwargs)
    if args.mode == "fallback":
        StanzaOnlyLunaTransport.__init__ = controlled_init
        os.environ["OPENAI_API_KEY"] = "controlled-evaluation-only"
    rows = []
    totals: dict[str, Counter] = {"all": Counter(), "en": Counter(), "es": Counter()}
    try:
        with tempfile.TemporaryDirectory(prefix="memorii-stanza-e2e-") as directory:
            home = Path(directory)
            authorize_local_level2(hermes_home=home)
            model = "controlled-fallback-model" if args.mode == "fallback" else args.model
            model_digest = (sha256(b"controlled-fallback-model").hexdigest()
                            if args.mode == "fallback" else args.model_release_sha256)
            select_configured_stanza_only_profile(hermes_home=home, config_path=args.config,
                assets=args.assets, model=model, model_release_sha256=model_digest)
            factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
            context = SimpleNamespace(storage_root=home / "memorii", hermes_home=home, session_id="session:e2e",
                user_id="user:e2e", agent_identity="profile:primary", platform="cli", agent_context="primary",
                agent_workspace="hermes", parent_session_id=None)
            binding = factory.load()(context, enable_ontology_observer=False)
            runtime = binding.completed_turn_runtime
            if runtime is None:
                raise RuntimeError("installed Hermes completed-turn runtime is unavailable")
            try:
                runtime.wait_for_idle(timeout=args.case_timeout)
                for index, note in enumerate(selected):
                    session = f"session:stanza-e2e:{index}"
                    previous_attempts = attempts
                    receipt = runtime.sync_completed_turn(user_content=note["text"], assistant_content="Understood.",
                        messages=[{"role": "user", "content": note["text"], "timestamp": "2026-09-24T20:00:00Z"},
                                  {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
                        session_id=session, authenticated_author_id=binding.absent_author_id, received_at=datetime.now(UTC))
                    runtime.wait_for_idle(timeout=args.case_timeout)
                    source_id = getattr(receipt, "source_id", None)
                    if not isinstance(source_id, str) or not source_id:
                        raise RuntimeError("public Hermes receipt lacks the admitted user source identity")
                    read = runtime.read_stanza_only_candidates(request=StanzaOnlyReadRequest(source_id=source_id),
                        session_id=session, authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
                    candidate = read.candidate if read.status == "ok" else None
                    counts = graph_scores(note, candidate)
                    controlled = attempts - previous_attempts if args.mode == "fallback" else 0
                    lower, upper = _actual_attempt_bounds(mode=args.mode, read=read)
                    for key in ("all", note["language"]):
                        totals[key].update(counts)
                        totals[key]["notes"] += 1
                        totals[key]["simulated_provider_attempts"] += controlled
                        totals[key]["actual_provider_attempts_lower_bound"] += lower or 0
                        totals[key]["actual_provider_attempts_upper_bound"] += upper or 0
                        totals[key]["actual_provider_attempts_unknown_cases"] += int(lower is None)
                        totals[key]["candidate_read_ok"] += int(read.status == "ok")
                    rows.append({"id": note["id"], "language": note["language"], "source_id": source_id,
                        "candidate_read_status": read.status, "candidate_origin": candidate.origin if candidate else None,
                        "semantic_status": candidate.semantic_status if candidate else None,
                        "simulated_provider_attempts": controlled,
                        "actual_provider_attempts_lower_bound": lower, "actual_provider_attempts_upper_bound": upper,
                        "actual_provider_attempts": lower if lower == upper else None,
                        "candidate": candidate.model_dump(mode="json") if candidate else None, **counts})
                    report = {"mode": args.mode, "evaluation": "hermes_unverified_candidate_e2e",
                        "complete": len(rows) == len(notes), "selected_cases_completed": len(rows) == len(selected),
                        "corpus_sha256": CORPUS_SHA256, "model": model,
                        "model_identity": "simulated" if args.mode == "fallback" else "operator_supplied",
                        "candidate_scores": {k: dict(v) for k, v in totals.items()},
                        "committed_graph_scores": "not evaluated: unverified candidates do not commit graph facts",
                        "strict_note_passes": "not scored: literal, correction and retraction outputs are not fully scored",
                        "cases": rows}
                    _write_report(args.output, report)
                    print(f"{len(rows)}/{len(selected)} {note['id']}: {read.status}, {controlled} simulated calls", flush=True)
            finally:
                runtime.close(timeout=args.case_timeout)
    finally:
        StanzaOnlyLunaTransport.__init__ = original_init


if __name__ == "__main__":
    main()

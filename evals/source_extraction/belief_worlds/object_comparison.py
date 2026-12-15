"""Compare source-local grouping, missing relationship questions and a separate scalar pass."""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path
from urllib.request import OpenerDirector

from memorii.core.semantic_ingestion.context_prompts import (
    VERIFICATION_STAGES,
    context_contract,
)
from memorii.core.semantic_ingestion.relationship_prompts import relationship_contract
from memorii.core.semantic_ingestion.schema_population import BusinessSchema
from run_belief_world_jury import _private_key

from . import (
    object_archive,
    occurrence_archive,
    occurrence_population,
    relationship_review,
    review_archive,
)
from . import population_trial as trial
from .candidate_inputs import _read
from .contextual_mentions import BASE
from .contextual_scores import show, summarize
from .diagnostic_archive import load
from .diagnostic_runner import DEFAULT_DIRECTORY
from .discovery_session import _digest, implementation_digest
from .extraction_openrouter import (
    EXTRACTION_EFFORT,
    VERIFICATION_EFFORT,
    Gateway,
    portable_schema,
)
from .object_population import GROUP
from .object_trial import ARMS, execute
from .population_graph import Question, check_questions
from .proposition_archive import REFERENCE_SHA256, REPORT_SHA256, load_inputs
from .referent_comparison import EXAMINE, SELECT, Trial
from .referent_recovery import Ledger
from .review_pages import TYPED_STAGE
from .situation_comparison import Session, _labels, _messages
from .type_comparison import _save


def _shared_attempts(attempts: list[dict]) -> list[dict]:
    """Include retries in each consumer's standalone estimate without duplicating actual charges."""
    def key(row: dict) -> tuple:
        return row["source"], row["stage"], row["input_digest"], row.get("claims_digest")

    consumers: dict[tuple, list[str]] = {}
    for row in attempts:
        group = consumers.setdefault(key(row), [])
        for arm in row["consumers"]:
            if arm not in group:
                group.append(arm)
    return [{**row, "consumers": consumers[key(row)]} for row in attempts]


def _check_control(report: dict, frozen: dict, arm: str = BASE) -> None:
    for stage, data in report["arms"][arm]["stages"].items():
        check = {"metrics": data["metrics"], "scalars": data["scalars"]["counts"],
                 "questions": data["graph"]["questions"]}
        if _digest(frozen[stage]) != _digest(check):
            raise ValueError(f"Frozen reference changed during {stage}")


def _run(base: Path, mode: str, opener: OpenerDirector | None, resume: Path | None, directory: Path,
         preserve_mentions: bool, review: bool) -> Path:
    live = mode == "live"
    offline = mode == "offline"
    code, assets = implementation_digest(), trial._inputs()
    print("Checking source, schema and frozen control receipts...", flush=True)
    cohort = load(base)
    schema = BusinessSchema.parse(trial.SCHEMA.read_text(encoding="utf-8"))
    plans, reference = load_inputs(base, cohort, schema, offline=True)
    controls, proxies = object_archive.read(base, plans, schema, offline and not (preserve_mentions or review))
    questions = [Question.model_validate(q) for q in _read(trial.QUESTIONS.read_bytes())["questions"]]
    check_questions(questions, schema, cohort)
    contracts = {k: relationship_contract(k) for k in (GROUP, "populate", EXAMINE)}
    contracts["verify"] = context_contract("verify")
    report: dict = {
        "mode": mode, "status": "in_progress", "implementation": code, "assets": assets,
        "entrypoint": "DirectDiagnostic.bind" if offline else "DirectDiagnostic.extract",
        "model": trial.MODEL.slug, "gateway": None if offline else "OpenRouter",
        "extraction_effort": EXTRACTION_EFFORT, "verification_effort": VERIFICATION_EFFORT,
        "prompts": {k: c.registration_digest for k, c in contracts.items()},
        "wire_schemas": {k: _digest(portable_schema(c.output_schema)) for k, c in contracts.items()},
        "archives": cohort.pins, "discovery_sha256": REPORT_SHA256, "reference_sha256": REFERENCE_SHA256,
        "sources": {k: m.digest for k, m in cohort.messages.items()}, "labels_sha256": cohort.labels["sha256"],
        "scope": "Frozen selected referents and joint reply. Only identical ordered claims reuse verification. "
                 "Scalar values and alias groups are provisional. Costs count new calls and retries only.",
        "attempts": [], "cases": {},
    }
    frozen: dict[str, occurrence_archive.FrozenObjects] = {}
    saved: dict[str, review_archive.History] = {}
    expected: dict = {}
    if preserve_mentions or review:
        report["object_archive_sha256"] = occurrence_archive.ARCHIVE_SHA256
        report["scope"] += (" Restore all literal occurrences alongside grouped predictions. "
                            "Only shared proposition fields are eligible for additional questions.")
        frozen = occurrence_archive.read(base, report, plans, controls, schema)
        if review:
            saved, expected = review_archive.read(base, report, plans, controls, frozen, schema)
            report.update(occurrence_sha256=review_archive.ARCHIVE_SHA256,
                          journal_sha256=review_archive.JOURNAL_SHA256,
                          review_sizes=relationship_review.SIZES, baseline="A+C", control="P4-A")
            report["scope"] += (" Separate object pairs, batch sizes and typed review. Offline pairs filter "
                                "previous supplemental answers. Changed reviews require new decisions.")
            typed = contracts[TYPED_STAGE] = context_contract(TYPED_STAGE)
            report["prompts"][TYPED_STAGE] = typed.registration_digest
            report["wire_schemas"][TYPED_STAGE] = _digest(portable_schema(typed.output_schema))
            if report["wire_schemas"][TYPED_STAGE] != report["wire_schemas"]["verify"]:
                raise ValueError("Review treatments must retain the same output schema")
        elif offline:
            report["scope"] += " The constrained arm filters saved answers only. No new verification."
    elif offline:
        report["scalar_proxy_sha256"] = object_archive.MAPPING_SHA256
        report["scope"] += (" Offline proxies use nested spans, archived field decisions and the separate "
                            "incremental mapping values. No new inference or verification.")
    arms = occurrence_population.ARMS if preserve_mentions else ARMS
    if review:
        arms = relationship_review.ARMS
    stages = ["original", "repaired"] if offline and not (preserve_mentions or review) else [
        "original", "repaired", "screened"]
    clients: dict[str, tuple[Gateway, Session]] = {}
    log = Ledger(report["attempts"])
    path = directory / "comparison.json"

    def experiment() -> Trial:
        report["cases"] = {}
        return Trial(cohort, schema, report, path, {a: {} for a in arms},
                     {s: {a: {} for a in arms} for s in stages}, clients, recovery=log)

    def compare(runner: Trial) -> None:
        if review:
            relationship_review.execute(runner, plans, controls, frozen, saved)
        elif preserve_mentions:
            occurrence_population.execute(runner, plans, controls, frozen)
        else:
            execute(runner, plans, controls, proxies)

    if not offline:
        log.load(directory / "progress.json", report)
    runner = experiment()
    if resume:
        log.preview = True
        compare(runner)
        log.validate_replay()
        print(f"Replayed {log.summary()['reused_calls']} successful calls. "
              f"Reachable gaps {len(log.pending)}.", flush=True)
        if mode == "preview":
            prefix = _family(preserve_mentions, review)
            path = Path(tempfile.mkdtemp(prefix=f"{prefix}-preview.", dir=base)) / "comparison.json"
        elif log.pending:
            log.preview = False
            log.pending.clear()
    if not log.preview:
        if not offline:
            key = _private_key() if live else "controlled"
            if not key or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
                raise ValueError("Expected a private OpenRouter key without whitespace")
            for stage in contracts:
                effort = VERIFICATION_EFFORT if stage in VERIFICATION_STAGES else EXTRACTION_EFFORT
                gateway = Gateway(trial.MODEL, effort, opener)
                clients[stage] = gateway, Session(trial.MODEL.slug, report["prompts"], key, gateway)
            log.save()
            if not path.exists():
                _save(path, report)
        print("Report path", path, flush=True)
        runner = experiment()
        compare(runner)
    if (code != implementation_digest() or assets != trial._inputs() or cohort.messages != _messages()
            or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Inputs changed during direct comparison")
    if not offline:
        report["recovery"] = log.summary()
        report["attempts"] = _shared_attempts(log.attempts)
    if review:
        relationship_review.finish(runner, questions, expected)
    elif preserve_mentions and offline:
        occurrence_population.summarize_offline(runner, questions)
    else:
        summarize(cohort, runner.mentions, runner.stages, questions, report)
    _check_control(report, reference[SELECT], relationship_review.CONTROL if review else BASE)
    report["frozen_comparison"] = reference[SELECT]
    _save(path, report)
    show(report)
    if offline:
        print("Offline projections only. Changed relationship batches still require independent review.")
    else:
        print("New dispatches", report["recovery"]["new_cost"]["dispatches"],
              "| reused", report["recovery"]["reused_calls"])
    print("Report saved to", path, flush=True)
    if mode != "preview" and report["status"] != "complete":
        raise SystemExit("Partial trial. Inspect excluded sources and attempt receipts.")
    return path


def _family(preserve_mentions: bool, review: bool) -> str:
    if review and preserve_mentions:
        raise ValueError("Choose only one comparison")
    if review:
        return "relationship-review"
    return "occurrence-population" if preserve_mentions else "object-population"


def run(base: Path = DEFAULT_DIRECTORY, *, live: bool = False, opener: OpenerDirector | None = None,
        resume: Path | None = None, preserve_mentions: bool = False, review: bool = False) -> Path:
    if live and opener is not None:
        raise ValueError("Live runs cannot inject a transport")
    if resume:
        resume = resume.resolve(strict=True)
        if resume.name != "comparison.json" or not (resume.parent / "progress.json").is_file():
            raise ValueError("Expected comparison.json with its progress checkpoint")
    mode = "live" if live else "controlled" if opener is not None else "preview" if resume else "offline"
    family = _family(preserve_mentions, review)
    directory = resume.parent if resume else Path(tempfile.mkdtemp(prefix=f"{family}-{mode}.", dir=base))
    if mode in ("offline", "preview"):
        return _run(base, mode, opener, resume, directory, preserve_mentions, review)
    # Checkpoint files are replaced atomically. Lock a stable sibling for the entire run.
    import fcntl

    with (directory / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("This trial is already running") from exc
        return _run(base, mode, opener, resume, directory, preserve_mentions, review)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--live", action="store_true", help="Run new treatments with Luna via OpenRouter")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--preserve-mentions", action="store_true",
                       help="Replay grouped objects on all occurrences and constrain new fields by proposition")
    group.add_argument("--relationship-review", action="store_true",
                       help="Compare distinct object pairs, review sizes and typed review against frozen A+C")
    parser.add_argument("--resume", type=Path, help="Continue a checkpoint, or preview it without --live")
    args = parser.parse_args()
    try:
        run(args.directory, live=args.live, resume=args.resume, preserve_mentions=args.preserve_mentions,
            review=args.relationship_review)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None

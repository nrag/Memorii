"""Direct comparison of source-only and incremental proposition mapping."""
from __future__ import annotations

import argparse
import tempfile
from collections import Counter
from pathlib import Path
from urllib.request import OpenerDirector

from memorii.core.semantic_ingestion.context_prompts import _decode, context_contract
from memorii.core.semantic_ingestion.proposition_mapping import (
    MappedProposals,
    PropositionMapping,
)
from memorii.core.semantic_ingestion.relationship_prompts import relationship_contract
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)
from run_belief_world_jury import _private_key

from . import population_trial as trial
from .candidate_inputs import _read
from .contextual_mentions import BASE, catalogue
from .contextual_scores import show, summarize
from .diagnostic_history import Prefix
from .diagnostic_requests import DirectDiagnostic, Result
from .diagnostic_runner import DEFAULT_DIRECTORY
from .discovery_session import _digest, implementation_digest
from .extraction_openrouter import (
    EXTRACTION_EFFORT,
    VERIFICATION_EFFORT,
    Gateway,
    portable_schema,
)
from .participant_comparison import _record_view
from .population_binding import _accepted, bind_pair
from .population_graph import Question, check_questions
from .proposition_archive import REFERENCE_SHA256, REPORT_SHA256, Inputs, load_inputs
from .proposition_history import History, refine
from .proposition_projection import project
from .referent_comparison import Trial
from .referent_recovery import Ledger
from .situation_comparison import Session, _labels, _messages
from .type_comparison import _save

MAPPING = "map_propositions"
INCREMENTAL = "incremental"
ARMS = (BASE, INCREMENTAL)


def _request(plan: PropositionMapping, prefix: Prefix, schema: BusinessSchema) -> DirectDiagnostic:
    message = plan.compiler.message
    # Only this request may see prior observations. Binding always uses the current message alone.
    def bind(text: str) -> Result:
        proposals = plan.bind(text)
        source_only = trial._request(message, plan.compiler.mentions, schema)
        original, repaired, audit = bind_pair(source_only, schema, proposals.population.model_dump_json())
        return Result(repaired.view, repaired.discovery,
                      {"reply": _decode(text), "proposals": proposals, "pair": (original, repaired), "repair": audit})

    return DirectDiagnostic(message, MAPPING, plan.observation(), bind, prefix.past)


def _dispositions(proposals: MappedProposals, reply: dict, result: Result, case: dict) -> list[dict]:
    outcomes = {p["proposition"]: p["reason"] for p in reply["unresolved"]}
    identifiers = {("reference", i): p for i, p in enumerate(proposals.references, 1)}
    identifiers.update({("value", i): p for i, p in enumerate(proposals.values, 1)})
    passed = _accepted(result)
    bound = {identifiers[i] for i in passed}
    decisions = {d["member_id"]: d["verdict"] for d in case.get("decisions", ())}
    links = iter(result.view.relationships)
    for key, index in identifiers.items():
        verdict = "rejected"
        if key in passed:
            if key[0] == "value":
                verdict = "bound_unverified_value"
            else:
                link = next(links)
                verdict = decisions.get(link.member_id, "bound_unscreened_link")
        outcomes.setdefault(index, []).append(verdict)
    for index, reason in proposals.rejected:
        outcomes.setdefault(index, []).append(reason)
    return [{"proposition": i, "bound": i in bound, "outcomes": v if isinstance(v, list) else [v]}
            for i, v in sorted(outcomes.items())]


def _one(runner: Trial, arm: str, inputs: Inputs, history: History) -> History | None:
    message = inputs.original.message
    key = message.source_id
    case = runner.report["cases"][key][arm]
    labels = {e.proposed_type for e in inputs.selected.entities}
    labels.update(e.proposed_type for e in inputs.alternatives.alternate.entities)
    speaker, prior = history.query(message, labels)
    selected = refine(inputs, prior)
    runner.mentions[arm][key] = selected
    _record_view(runner.report["cases"][key], arm, selected)
    compiler = SchemaPopulation.prepare(message, catalogue(message, selected), runner.schema)
    plan = PropositionMapping(compiler, inputs.propositions, speaker, tuple(c.hint for c in prior))
    req = _request(plan, history.prefix, runner.schema)
    case.update(input_digest=_digest(req.observation), prefix=history.receipt(),
                candidates=[{"source": c.source, "mention": c.position} for c in prior],
                discovery_rejections=inputs.rejected_participants, observation=req.observation)
    if runner.report["mode"] == "offline":
        req.check()
        proxy, losses = project(inputs, plan)
        result = req.bind(proxy.model_dump_json())
        case.update(outcome="archive_proxy", projection_losses=losses)
    else:
        result = runner.request(req, [arm], case)
        if result is None:
            return None
    details = result.details
    proposals = details["proposals"]
    case["value_occurrence_edits"] = list(proposals.value_edits)
    audit = {"mapping": details["reply"], "repair": details["repair"], "extraction": case["outcome"]}
    runner.publish(key, [arm], details["pair"], audit)
    case["dispositions"] = _dispositions(proposals, details["reply"], details["pair"][1], case)
    if len(case["dispositions"]) != len(plan.propositions):
        raise ValueError("Incomplete disposition ledger")
    stage = "screened" if "screened" in runner.stages else "repaired"
    if key not in runner.stages[stage][arm]:
        return None
    advanced = history.advance(message, runner.stages[stage][arm][key], prior, proposals.identities)
    case["identity_proposals"] = list(advanced.suggestions[len(history.suggestions):])
    case["after"] = advanced.receipt()
    return advanced


def _execute(runner: Trial, inputs: dict[str, Inputs]) -> None:
    empty = History(Prefix.empty(runner.cohort.messages, reviewed=False))
    opening: History | None = empty
    for i, (key, item) in enumerate(inputs.items()):
        branch = i >= runner.cohort.opening
        row = runner.report["cases"][key] = {arm: {} for arm in ARMS}
        _one(runner, BASE, item, empty)
        if opening is None:
            row[INCREMENTAL]["outcome"] = "missing_opening_prefix"
        else:
            updated = _one(runner, INCREMENTAL, item, opening.fork() if branch else opening)
            if not branch:
                opening = updated
        if not runner.log.preview:
            print(f"{i+1}/{len(inputs)} {key} | " + " | ".join(
                f"{arm} {row[arm]['outcome']}" for arm in ARMS), flush=True)


def _finish(runner: Trial, questions: list[Question]) -> None:
    report = runner.report
    if report["mode"] != "offline":
        report["recovery"] = runner.log.summary()
    summarize(runner.cohort, runner.mentions, runner.stages, questions, report)
    for arm in ARMS:
        entries = [case[arm] for case in report["cases"].values()]
        outcomes = [p["outcomes"] for c in entries for p in c.get("dispositions", ())]
        report["arms"][arm]["mapping"] = {
            "propositions": len(outcomes),
            "with_bound_output": sum(p["bound"] for c in entries for p in c.get("dispositions", ())),
            "abstained": sum(len(c.get("mapping", {}).get("unresolved", ())) for c in entries),
            "outcomes": dict(Counter(v for row in outcomes for v in row)),
            "sources_with_candidates": sum(bool(c.get("candidates")) for c in entries),
            "identity_proposals": sum(len(c.get("identity_proposals", ())) for c in entries),
        }


def run(base: Path = DEFAULT_DIRECTORY, *, live: bool = False, resume: Path | None = None,
        opener: OpenerDirector | None = None) -> Path:
    if live and opener is not None:
        raise ValueError("Cannot inject a transport into a live trial")
    mode = "live" if live else "controlled" if opener is not None else "preview" if resume else "offline"
    code, assets = implementation_digest(), trial._inputs()
    print("Checking archived discovery, typed mentions and reference scores...", flush=True)
    cohort = trial.load(base)
    schema = BusinessSchema.parse(trial.SCHEMA.read_text(encoding="utf-8"))
    inputs, reference = load_inputs(base, cohort, schema, offline=mode == "offline")
    questions = [Question.model_validate(q) for q in _read(trial.QUESTIONS.read_bytes())["questions"]]
    check_questions(questions, schema, cohort)
    contracts = {MAPPING: relationship_contract(MAPPING), "verify": context_contract("verify")}
    report: dict = {
        "mode": mode, "status": "in_progress", "implementation": code, "assets": assets,
        "entrypoint": "DirectDiagnostic.bind" if mode == "offline" else "DirectDiagnostic.extract",
        "model": trial.MODEL.slug, "gateway": "OpenRouter" if mode != "offline" else None,
        "extraction_effort": EXTRACTION_EFFORT, "verification_effort": VERIFICATION_EFFORT,
        "prompts": {s: c.registration_digest for s, c in contracts.items()},
        "wire_schemas": {s: _digest(portable_schema(c.output_schema)) for s, c in contracts.items()},
        "archives": cohort.pins, "discovery_sha256": REPORT_SHA256, "reference_sha256": REFERENCE_SHA256,
        "sources": {k: m.digest for k, m in cohort.messages.items()}, "labels_sha256": cohort.labels["sha256"],
        "scope": "Frozen discovery. Baseline uses the current source. Incremental uses its own prior candidates. "
                 "Advisory identities and unverified values. Only links receive independent review in live mode.",
        "attempts": [], "cases": {},
    }
    clients: dict[str, tuple[Gateway, Session]] = {}
    stages = ["original", "repaired"] if mode == "offline" else ["original", "repaired", "screened"]
    log = Ledger(report["attempts"])
    if resume is None:
        directory = Path(tempfile.mkdtemp(prefix=f"proposition-mapping-{mode}.", dir=base))
    else:
        resume = resume.resolve(strict=True)
        if resume.name != "comparison.json" or not (resume.parent / "progress.json").is_file():
            raise ValueError("Expected comparison.json with its progress checkpoint")
        directory = resume.parent
    path = directory / "comparison.json"

    def experiment() -> Trial:
        report["cases"] = {}
        return Trial(cohort, schema, report, path, {a: {} for a in ARMS},
                     {s: {a: {} for a in ARMS} for s in stages}, clients, recovery=log)

    if mode != "offline":
        log.load(directory / "progress.json", report)
    runner = experiment()
    if resume is not None:
        log.preview = True
        _execute(runner, inputs)
        log.validate_replay()
        print(f"Replayed {log.summary()['reused_calls']} successful calls. Reachable gaps {len(log.pending)}.",
              flush=True)
        if mode == "preview":
            path = Path(tempfile.mkdtemp(prefix="proposition-mapping-preview.", dir=base)) / "comparison.json"
        elif log.pending:
            log.preview = False
            log.pending.clear()
    if not log.preview:
        if mode != "offline":
            key = _private_key() if live else "controlled"
            if not key or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
                raise ValueError("Expected a private OpenRouter key without whitespace")
            for stage in contracts:
                gateway = Gateway(trial.MODEL, VERIFICATION_EFFORT if stage == "verify" else EXTRACTION_EFFORT, opener)
                clients[stage] = gateway, Session(trial.MODEL.slug, report["prompts"], key, gateway)
            log.save()
            if not path.exists():
                _save(path, report)
        print("Report path", path, flush=True)
        runner = experiment()
        _execute(runner, inputs)
    if (code != implementation_digest() or assets != trial._inputs() or cohort.messages != _messages()
            or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Inputs changed during direct comparison")
    _finish(runner, questions)
    report["frozen_comparison"] = reference
    _save(path, report)
    show(report)
    for arm in ARMS:
        counts = report["arms"][arm]["mapping"]
        print(f"{arm} | {counts['with_bound_output']}/{counts['propositions']} propositions with bound output"
              f" | {counts['identity_proposals']} suggested identities")
    print("Report saved to", path, flush=True)
    if report["status"] != "complete" and mode != "preview":
        raise SystemExit("Partial results. Inspect gaps before resuming.")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--live", action="store_true", help="Use OpenRouter for mapping and independent review")
    parser.add_argument("--resume", type=Path, help="Continue a report or preview remaining work without --live")
    args = parser.parse_args()
    try:
        run(args.directory, live=args.live, resume=args.resume)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None

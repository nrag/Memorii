"""Paired direct Luna trial of source occurrence selection and per-owner field examination."""
from __future__ import annotations

import argparse
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from time import sleep
from urllib.request import OpenerDirector

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt
from memorii.core.semantic_ingestion.context_prompts import (
    _decode,
    context_contract,
    parse_verification,
)
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.referent_fields import (
    FieldExamination,
    ReferentSelection,
)
from memorii.core.semantic_ingestion.relationship_candidates import Discovery
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    PopulationReply,
    relationship_contract,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)
from run_belief_world_jury import _private_key

from . import population_trial as trial
from . import referent_archive as archive
from .candidate_inputs import _read
from .contextual_mentions import BASE, catalogue
from .contextual_population import _empty, _record, _verification_key
from .contextual_scores import show, summarize
from .diagnostic_archive import Cohort, load
from .diagnostic_requests import DirectDiagnostic, Result, evidence
from .diagnostic_runner import DEFAULT_DIRECTORY, Views, _paired
from .discovery_session import _digest, implementation_digest
from .extraction_openrouter import (
    EXTRACTION_EFFORT,
    VERIFICATION_EFFORT,
    Gateway,
    portable_schema,
)
from .participant_comparison import _record_view
from .population_binding import _compiler, bind_pair
from .population_graph import Question, check_questions
from .referent_recovery import (
    ATTEMPTS,
    PAGE_SIZE,
    Ledger,
    approved_view,
    encode,
    retryable,
)
from .situation_comparison import Session, _labels, _messages
from .type_comparison import _save

SELECT, FIELDS, BOTH = "referents", "fields", "combined"
ARMS = (BASE, SELECT, FIELDS, BOTH)
PICK, EXAMINE = "select_referents", "examine_fields"


def _selection(plan: ReferentSelection) -> DirectDiagnostic:
    def bind(raw: str) -> Result:
        return Result(plan.bind(raw), None, {"reply": _decode(raw)})

    return DirectDiagnostic(plan.message, PICK, plan.observation(), bind)


def _page(plan: FieldExamination, view: ExtractionResult) -> DirectDiagnostic:
    def bind(raw: str) -> Result:
        fields = plan.bind(raw)
        return Result(view, None, {"reply": _decode(raw), "references": [f.model_dump() for f in fields]})

    return DirectDiagnostic(plan.compiler.message, EXAMINE, plan.observation(), bind)


def verification_request(graph: Discovery) -> DirectDiagnostic:
    def bind(text: str) -> Result:
        answer = parse_verification(text)
        view = graph.screen(answer)
        decisions = [{"member_id": graph.new_links[d.index - 1].member_id, "verdict": d.verdict}
                     for d in answer.decisions]
        return Result(view, graph, {"reply": answer.model_dump(mode="json"), "decisions": decisions})

    return DirectDiagnostic(graph.catalogue.message, "verify", graph.observation(), bind)


@dataclass
class Trial:
    cohort: Cohort
    schema: BusinessSchema
    report: dict
    path: Path
    mentions: Views
    stages: dict[str, Views]
    clients: dict[str, tuple[Gateway, Session]]
    stop: bool = False
    recovery: Ledger | None = None

    def __post_init__(self) -> None:
        self.log = self.recovery or Ledger(self.report["attempts"])

    def request(self, req: DirectDiagnostic, consumers: list[str], row: dict,
                graph: Discovery | None = None, inherited: int = 0) -> Result | None:
        if req.message != self.cohort.messages[req.message.source_id]:
            raise ValueError("Changed source in direct trial")
        if req.past:
            sources = list(self.cohort.messages.values())
            prior = tuple(sources[:min(sources.index(req.message), self.cohort.opening)])
            if (req.stage != "map_propositions" or req.past != prior
                    or any(m.scope != req.message.scope or m.observed_at >= req.message.observed_at for m in prior)):
                raise ValueError("Invalid earlier source set in direct trial")
        if graph is None:
            req.check()
        digest = _digest(req.observation)
        source = req.message.source_id
        key = (source, req.stage, digest)
        questions = req.observation.get("questions", [])
        if not isinstance(questions, list):
            raise TypeError("Expected field questions")
        history = self.log.find(key, graph, consumers[0])
        prior = self.log.prior(history)
        used = self.log.count(history) + inherited
        if used > ATTEMPTS:
            raise ValueError("Trial attempt limit exceeded")
        if prior is not None:
            event = self.log.attempts[prior]
            row.update(outcome=event["outcome"], reason=event["reason"], attempt=prior)
            reply = self.log.answers[prior]
            if graph is not None and prior < self.log.offset:
                if bool(graph.new_links) != (event["outcome"] == "completed"):
                    raise ValueError("Verifier outcome disagrees with graph")
                for arm in consumers:
                    original = self.log.prior_evidence.get((prior, arm))
                    if original is not None and original != _digest(row["repaired"]):
                        raise ValueError("Rebinding changed the original verified graph")
                result = approved_view(graph, reply, row["repaired"])
            else:
                result = req.bind(encode(reply))
            validate_source(req.message, result.view)
            for arm in consumers:
                if arm not in event["consumers"]:
                    event["consumers"].append(arm)
            return result
        if self.log.preview or used >= ATTEMPTS or self.stop:
            row.update(outcome="pending" if used < ATTEMPTS else "exhausted")
            self.log.pending.append({"source": source, "stage": req.stage, "arm": consumers[0],
                                     "input_digest": digest, "attempts_used": used,
                                     "questions": len(questions)})
            return None
        gateway, session = self.clients[req.stage]
        metadata: dict = {}
        if graph is not None:
            metadata["claims_digest"] = _verification_key(graph)
        if req.stage == EXAMINE:
            metadata["questions"] = len(questions)

        def reserve(receipt: dict) -> None:
            # A crash after the HTTP send has an unknown billing outcome. Charge one
            # attempt to the retry limit until the final receipt atomically replaces it.
            self.log.save({
                **metadata, "source": source, "stage": req.stage, "arm": consumers[0],
                "consumers": list(consumers), "input_digest": digest, "attempt_number": used + 1,
                "model": gateway.model.slug, "gateway": receipt, "dispatched": True,
                "outcome": "interrupted", "reason": "delivery_unknown",
                "input_tokens": None, "output_tokens": None, "elapsed_seconds": 0.0,
            })

        while True:
            attempt = ReviewAttempt(req.stage)
            if graph is not None and not graph.new_links:
                attempt.outcome = "no_candidates"
                result = req.bind('{"decisions":[]}')
            else:
                gateway.before_send = reserve
                try:
                    result = req.extract(session.client(req.stage, req.message), attempt)
                finally:
                    gateway.before_send = None
            stop = _record(self.report, attempt, gateway, source, list(consumers), digest)
            index = len(self.log.attempts) - 1
            event = self.log.attempts[index]
            used += int(attempt.dispatched)
            event.update(metadata, attempt_number=used)
            if req.stage == EXAMINE:
                reason = event.get("reason") or ""
                if reason.startswith("field/"):
                    question_index = int(reason.split("/")[1])
                    if 1 <= question_index <= len(questions):
                        question = questions[question_index - 1]
                        event["field_error"] = {"question": question_index, "field": question["field"],
                                                "owner": question["owner"]}
            row.update(outcome=event["outcome"], reason=event["reason"], attempt=index)
            if result is not None:
                self.log.answers[index] = result.details["reply"]
            self.log.save()
            if result is not None:
                return result
            print(f"  {source} | {req.stage} | attempt {used}/{ATTEMPTS} | {event['reason']}", flush=True)
            can_retry = retryable(event)
            if not can_retry or used >= ATTEMPTS:
                self.stop = stop and event["reason"] != "http_400"
                self.log.pending.append({"source": source, "stage": req.stage, "arm": consumers[0],
                                         "input_digest": digest, "attempts_used": used,
                                         "reason": event["reason"]})
                return None
            if event["outcome"] != "malformed":
                sleep(2 ** (used - 1))

    def decide(self, req: DirectDiagnostic, consumers: list[str], rows: list[dict],
               proxy: str | None, inherited: int = 0) -> Result | None:
        row: dict = {"input_digest": _digest(req.observation), "observation": req.observation}
        rows.append(row)
        if self.report["mode"] == "offline":
            if proxy is None or self.clients or req.past or req.message != self.cohort.messages[req.message.source_id]:
                raise ValueError("Expected a detached proxy on the current source")
            req.check()
            result = req.bind(proxy)
            row["outcome"] = "archive_proxy"
        else:
            if proxy is not None:
                raise ValueError("Archived suggestions cannot supply live decisions")
            result = self.request(req, consumers, row, inherited=inherited)
        if result is not None:
            validate_source(req.message, result.view)
            row.update(result.details)
        return result

    def examination_pages(self, compiler: SchemaPopulation) -> list[tuple[FieldExamination, int]]:
        pages = []
        for page in FieldExamination.pages(compiler):
            key = (compiler.message.source_id, EXAMINE, _digest(page.observation()))
            original = self.log.find(key)
            if self.log.prior(original) is not None or len(page.questions) <= PAGE_SIZE:
                pages.append((page, 0))
                continue
            for start in range(0, len(page.questions), PAGE_SIZE):
                questions = page.questions[start:start+PAGE_SIZE]
                pages.append((FieldExamination(compiler, questions), self.log.count(original)))
        return pages

    def examine(self, compiler: SchemaPopulation, view: ExtractionResult, arms: list[str],
                saved: archive.Replay | None, audit: dict) -> list[FieldReference] | None:
        pages = self.examination_pages(compiler)
        audit["questions"] = sum(len(p.questions) for p, _ in pages)
        audit["planned_pages"] = len(pages)
        audit["pages"] = []
        links: list[FieldReference] = []
        complete = True
        for page, inherited in pages:
            proxy = saved.examine(page).model_dump_json() if saved else None
            answer = self.decide(_page(page, view), arms, audit["pages"], proxy, inherited)
            if answer is None:
                complete = False
            else:
                links.extend(FieldReference.model_validate(row) for row in answer.details["references"])
        if not complete:
            audit["outcome"] = "incomplete"
            return None
        if len(links) > 48:
            audit["outcome"] = "reference_budget_exceeded"
            return None
        audit["outcome"] = "complete"
        return links

    def publish(self, key: str, arms: list[str], pair: tuple[Result, Result], audit: dict) -> None:
        for stage, result in zip(("original", "repaired"), pair, strict=True):
            audit[stage] = evidence(result)
            for arm in arms:
                self.stages[stage][arm][key] = result.view
        if self.report["mode"] != "offline":
            graph = pair[1].discovery
            if graph is None:
                raise ValueError("Missing repaired graph")
            req = verification_request(graph)
            vote = self.request(req, arms, audit, graph)
            audit["verification"] = audit.pop("outcome")
            audit["verification_attempt"] = audit.pop("attempt", None)
            if vote is not None:
                audit["decisions"] = vote.details["decisions"]
                for arm in arms:
                    self.stages["screened"][arm][key] = vote.view
        for arm in arms:
            self.report["cases"][key][arm].update(audit)

    def populate(self, key: str, req: DirectDiagnostic, consumers: list[str], saved: archive.Replay | None) -> None:
        case = self.report["cases"][key]
        digest = _digest(req.observation)
        ordinary = [a for a in consumers if a in (BASE, SELECT)]
        examined = [a for a in consumers if a in (FIELDS, BOTH)]
        compiler = _compiler(req, self.schema)
        audit: dict = {"input_digest": digest}
        if saved:
            reply, omitted = saved.transfer(compiler)
            audit.update(extraction="archived" if compiler == saved.proposals[0][0] else "projection",
                         omitted=omitted)
            initial, repaired, audit["repair"] = bind_pair(req, self.schema, reply.model_dump_json())
            pair = (initial, repaired)
        else:
            def bind(text: str) -> Result:
                original, fixed, receipt = bind_pair(req, self.schema, text)
                return Result(fixed.view, fixed.discovery, {"reply": receipt["reply"],
                              "pair": (original, fixed), "repair": receipt})

            outcome: dict = {}
            result = self.request(replace(req, bind=bind), consumers, outcome)
            audit.update(extraction=outcome["outcome"], population_attempt=outcome.get("attempt"))
            if result is None:
                for arm in consumers:
                    case[arm].update(audit)
                return
            pair = result.details["pair"]
            audit["repair"] = result.details["repair"]
            reply = PopulationReply.model_validate(audit["repair"]["reply"])
        self.publish(key, ordinary, pair, audit)
        field_audit: dict = {"input_digest": digest, "scalar_source": ordinary[0], "examination": {}}
        for arm in examined:
            case[arm].update(field_audit)
        links = self.examine(compiler, self.mentions[ordinary[0]][key], examined, saved,
                             field_audit["examination"])
        if links is None:
            return
        combined = PopulationReply(references=links, values=reply.values)
        first, fixed, field_audit["repair"] = bind_pair(req, self.schema, combined.model_dump_json())
        field_audit["extraction"] = "archive_proxy" if saved else "completed"
        self.publish(key, examined, (first, fixed), field_audit)

    def one(self, key: str, inputs: archive.Inputs, saved: archive.Replay | None) -> None:
        message = self.cohort.messages[key]
        case = self.report["cases"][key] = {a: {} for a in ARMS}
        selected = None
        decisions: list[dict] = []
        case[SELECT]["selection"] = decisions
        case[BOTH]["selection_source"] = SELECT
        if inputs.selector.candidates:
            answer = self.decide(_selection(inputs.selector), [SELECT, BOTH], decisions,
                                 saved.selection.model_dump_json() if saved else None)
            if answer is not None:
                selected = answer.view
        else:
            selected = inputs.selector.bind('{"selections":[],"discard":[]}')
        batches: dict[str, tuple[DirectDiagnostic, list[str]]] = {}
        for arm in ARMS:
            view = inputs.baseline if arm in (BASE, FIELDS) else selected
            if view is None:
                case[arm]["extraction"] = "selection_failed"
                continue
            self.mentions[arm][key] = view
            _record_view(case, arm, view)
            rows = catalogue(message, view)
            if not rows:
                _empty(self.cohort, key, [arm], self.stages, self.report)
                continue
            req = trial._request(message, rows, self.schema)
            req.check()
            batches.setdefault(_digest(req.observation), (req, []))[1].append(arm)
        # A terminal transport error stops dispatch, never replay of later saved work.
        for request, arms in batches.values():
            self.populate(key, request, arms, saved)


def run(base: Path, *, live: bool = False, opener: OpenerDirector | None = None,
        resume: Path | None = None, sha256: str | None = None) -> Path:
    if resume is None or not live:
        return _run(base, live=live, opener=opener, resume=resume, sha256=sha256)
    # A repeated command must not start a second set of paid calls in another terminal.
    import fcntl

    with resume.open("rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("This comparison already has a running continuation") from exc
        return _run(base, live=True, opener=opener, resume=resume, sha256=sha256)


def _run(base: Path, *, live: bool = False, opener: OpenerDirector | None = None,
        resume: Path | None = None, sha256: str | None = None) -> Path:
    if live and opener is not None:
        raise ValueError("Live runs cannot inject a transport")
    mode = "live" if live else "controlled" if opener is not None else "preview" if resume else "offline"
    code, assets = implementation_digest(), trial._inputs()
    print("Checking frozen discovery, type decisions and source identities...", flush=True)
    cohort = load(base)
    schema = BusinessSchema.parse(trial.SCHEMA.read_text(encoding="utf-8"))
    plans = archive.inputs(base, cohort, schema)
    saved = archive.replay(base, cohort, schema, plans) if mode == "offline" else {}
    questions = [Question.model_validate(q) for q in _read(trial.QUESTIONS.read_bytes())["questions"]]
    check_questions(questions, schema, cohort)
    contracts = {k: relationship_contract(k) for k in (PICK, EXAMINE, "populate")}
    contracts["verify"] = context_contract("verify")
    report: dict = {
        "mode": mode, "status": "in_progress", "implementation": code, "assets": assets,
        "entrypoint": "DirectDiagnostic.bind" if saved else "DirectDiagnostic.extract",
        "model": None if saved else trial.MODEL.slug, "gateway": None if saved else "OpenRouter",
        "extraction_effort": EXTRACTION_EFFORT, "verification_effort": VERIFICATION_EFFORT,
        "prompts": {s: c.registration_digest for s, c in contracts.items()},
        "wire_schemas": {s: _digest(portable_schema(c.output_schema)) for s, c in contracts.items()},
        "archives": cohort.pins, "typing_sha256": archive.REPORT_SHA256, "labels_sha256": cohort.labels["sha256"],
        "sources": {k: m.digest for k, m in cohort.messages.items()},
        "scope": "Frozen upstream candidates. Field arms replace links and share scalar proposals. "
                 "Screening covers repaired links only. No implicit qualification of properties.",
        "cases": {}, "attempts": [],
    }
    for plan in plans.values():
        if plan.selector.candidates:
            _selection(plan.selector).check()
    clients: dict[str, tuple[Gateway, Session]] = {}
    stage_names = ["original", "repaired"]
    if saved:
        report["population_sha256"] = archive.POPULATION_SHA256
        report["scope"] += (" Proxy selection by source agreement. Field answers pool compatible archived replies."
                            " Insufficient means absent from archives. No new decisions or verifier votes.")
    else:
        stage_names.append("screened")

    def experiment(log: Ledger, output: Path) -> Trial:
        report["cases"] = {}
        return Trial(cohort, schema, report, output, {a: {} for a in ARMS},
                     {s: {a: {} for a in ARMS} for s in stage_names}, clients, recovery=log)

    preview = mode == "preview"
    log = Ledger(report["attempts"], preview=preview)
    if resume is None:
        if sha256 is not None:
            raise ValueError("A report checksum requires --resume")
        output = Path(tempfile.mkdtemp(prefix=f"referent-fields-{mode}.", dir=base))
    else:
        resume = resume.resolve(strict=True)
        if sha256:
            if (resume.parent / "progress.json").exists():
                raise ValueError("Use the original pinned comparison or resume a new trial without --sha256")
            log.import_report(resume, sha256, report)
            output = resume.parent / ("controlled" if opener is not None else "resumed")
            if (output / "comparison.json").exists() and not (output / "progress.json").exists():
                raise ValueError("Continuation checkpoint missing. Refusing to repeat paid calls")
        else:
            output = resume.parent
            if resume.name != "comparison.json" or not (output / "progress.json").exists():
                raise ValueError("Legacy reports need --sha256 with the original report digest")
            if "parent" in _read((output / "progress.json").read_bytes())["header"]:
                raise ValueError("Repeat the original --resume command with the original file and --sha256")
    path = output / "comparison.json"
    if not saved:
        log.load(output / "progress.json", report)
    check = None
    if resume is not None:
        # Check all archived dependencies before accessing credentials or paying for a gap.
        log.preview = True
        check = experiment(log, path)
        for source, plan in plans.items():
            check.one(source, plan, None)
        log.validate_replay()
        print(f"Revalidated {log.summary()['reused_calls']} successful requests. "
              f"{len(log.pending)} reachable gaps before dependent work.", flush=True)
        if preview:
            path = Path(tempfile.mkdtemp(prefix="referent-fields-preview.", dir=base)) / "comparison.json"
        elif log.pending:
            log.preview = False
            log.pending.clear()
    if not saved and not log.preview:
        key = _private_key() if live else "controlled"
        if not key or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
            raise ValueError("Expected a private OpenRouter key without whitespace")
        for stage in contracts:
            gate = Gateway(trial.MODEL, VERIFICATION_EFFORT if stage == "verify" else EXTRACTION_EFFORT, opener)
            clients[stage] = gate, Session(trial.MODEL.slug, report["prompts"], key, gate)
    print("Report path", path, flush=True)
    if log.preview and check is not None:
        runner = check
    else:
        runner = experiment(log, path)
        if not saved:
            log.save()
        if not path.exists():
            _save(path, report)
        for i, (source, plan) in enumerate(plans.items(), 1):
            runner.one(source, plan, saved.get(source))
            print(f"{i}/{len(plans)} {source} | {len(report['attempts'])} attempts recorded", flush=True)
    stages = runner.stages
    if not saved:
        report["recovery"] = log.summary()
    summarize(cohort, runner.mentions, stages, questions, report)
    report["interactions"] = {
        s: {"fields_with_referents": _paired(cohort, v, SELECT, BOTH),
            "referents_with_fields": _paired(cohort, v, FIELDS, BOTH)}
        for s, v in stages.items()
    }
    if (code != implementation_digest() or assets != trial._inputs() or cohort.messages != _messages()
            or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Inputs changed during the comparison")
    _save(path, report)
    show(report)
    print("Report saved to", path, flush=True)
    if not saved:
        new = report["recovery"]["new_cost"]
        print(f"New calls {new['dispatches']} | reused {report['recovery']['reused_calls']} | "
              f"new cost USD {new['cost_usd'] if new['cost_usd'] is not None else 'unknown'}")
    if not preview and report["status"] != "complete":
        raise SystemExit("Partial comparison. Inspect excluded messages and attempt outcomes.")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--live", action="store_true", help="Use OpenRouter for fresh decisions and verification")
    parser.add_argument("--resume", type=Path, help="Continue a comparison, or preview it without --live")
    parser.add_argument("--sha256", help="Pin the original pre-checkpoint comparison for import")
    args = parser.parse_args()
    try:
        run(args.directory, live=args.live, resume=args.resume, sha256=args.sha256)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None

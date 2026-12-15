"""Compare independent schema guidance and situation extraction directly on source messages."""

from __future__ import annotations

import argparse
import json
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from build_belief_world_grading import read_vineyard_extraction_labels
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceEgressPermit,
    SourceMessage,
)
from memorii.core.semantic_ingestion.context_dispatch import (
    ReviewAttempt,
    ReviewClient,
    TrialOutput,
)
from memorii.core.semantic_ingestion.context_prompts import (
    VERIFICATION_STAGES,
    context_contract,
)
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkFactory,
)
from memorii.core.semantic_ingestion.relationship_prompts import (
    SITUATION_STAGES,
    Vocabulary,
    relationship_contract,
    render_relationship,
)
from memorii.core.semantic_ingestion.situation_extraction import (
    SituationExtractor,
    parse_vocabulary,
)
from run_belief_extractor_evals import _live_key
from run_belief_world_evals import DEFAULT_MODEL

from .context_run import attempt_cost
from .discovery_session import _digest, implementation_digest
from .meaning_trial import _measure, _ratio
from .reviewed_extraction_scoring import score_reviewed_extraction
from .statement_comparison import _changes
from .type_comparison import _save
from .vineyard import load_vineyard

ROOT = Path(__file__).resolve().parent
ARMS = ("control", "schema", "joint", "combined")
CONTRASTS = (("schema", "control"), ("joint", "control"), ("combined", "control"),
             ("combined", "schema"), ("combined", "joint"))


def _messages() -> dict[str, SourceMessage]:
    bundle, branch = load_vineyard(ROOT)
    messages = {d.locator: d.message for d in (*bundle.deliveries, branch)}
    if bundle.opening_count != 25 or len(messages) != 27 or any(
        k != m.source_id or m.scope != bundle.scope for k, m in messages.items()
    ):
        raise ValueError("Expected the full opening history and both independent continuations")
    return messages


def _labels() -> dict:
    folder = ROOT / "world_drafts"
    return read_vineyard_extraction_labels({
        **json.loads((folder / "vineyard_equipment_depot.json").read_bytes()),
        "expected_graph": json.loads((folder / "vineyard_expected_graph.json").read_bytes()),
    }, world_drafts=folder)


def _registrations() -> dict[str, str]:
    return {**{s: relationship_contract(s).registration_digest for s in SITUATION_STAGES},
            "verify": context_contract("verify").registration_digest}


@dataclass(frozen=True)
class Session:
    model: str
    registrations: dict[str, str]
    key: str = field(repr=False)
    sdk: OpenAIResponsesSdkFactory | None

    def client(self, stage: str, message: SourceMessage | None = None) -> ReviewClient:
        if (stage == "vocabulary") != (message is None):
            raise ValueError("Domain preparation cannot contain a source")
        permit = None if message is None else SourceEgressPermit(
            source_id=message.source_id, revision=message.revision, digest=message.digest, scope=message.scope,
            model=self.model, expires_at=datetime.now(UTC) + timedelta(minutes=1),
        )

        def active() -> bool:
            contract = context_contract(stage) if stage in VERIFICATION_STAGES else relationship_contract(stage)
            return contract.registration_digest == self.registrations[stage] and (
                message is None or (permit is not None and permit.applies(message, self.model, datetime.now(UTC)))
            )

        return ReviewClient(self.model, lambda: self.key, active, self.sdk, require_incomplete_model=True)


def _extractors(domain: str, guide: Vocabulary) -> dict[str, SituationExtractor]:
    return {name: SituationExtractor(domain, joint=name in ("joint", "combined"),
                                    vocabulary=guide if name in ("schema", "combined") else None)
            for name in ARMS}


def _record(attempts: list[dict], attempt: ReviewAttempt, arm: str, source: str | None) -> bool:
    attempts.append({"source": source, "arm": arm, **asdict(attempt)})
    return attempt.outcome in ("denied", "unavailable") or attempt.reason == "envelope_or_model"


def _one(session: Session, message: SourceMessage, name: str, extractor: SituationExtractor,
         attempts: list[dict], views: dict, details: dict) -> bool:
    key = message.source_id
    attempt = ReviewAttempt(extractor.stage)
    graph = extractor.extract(message, session.client(extractor.stage, message), attempt)
    stop = _record(attempts, attempt, name, key)
    details["extraction"] = attempt.outcome
    if graph is None:
        return stop
    discovery = graph.discovery
    result = discovery.combined
    views["bound"][name][key] = result
    details.update({
        "mention_slots": graph.positions, "groups": graph.groups,
        "properties": [{**asdict(item), "value": item.value.model_dump(), "evidence": item.evidence.model_dump()}
                       for item in graph.properties],
        "rejections": [*graph.rejected, *discovery.rejections],
        "binding": asdict(discovery.catalogue.trace(discovery.receipts)),
        "entities": [e.model_dump(mode="json") for e in result.entities],
        "relationships": [r.model_dump(mode="json") for r in result.relationships],
    })
    verify = ReviewAttempt("verify")
    trial = TrialOutput()
    trial.verify_changes(session.client("verify", message), verify,
                         tuple(link.member_id for link in discovery.new_links),
                         discovery.observation, discovery.screen)
    details["verification"] = verify.outcome
    if "screened" in trial.views:
        views["screened"][name][key] = trial.views["screened"]
        details["decisions"] = [row.model_dump(mode="json") for row in trial.decisions]
    return _record(attempts, verify, name, key)


def _stage(labels: dict, messages: dict[str, SourceMessage],
           arms: dict[str, dict[str, ExtractionResult]]) -> dict:
    common = {k: m for k, m in messages.items() if all(k in arm for arm in arms.values())}
    scores: dict[str, dict] = {}
    contrasts = {}
    output = {"compared": list(common), "excluded": [k for k in messages if k not in common],
              "arms": scores, "contrasts": contrasts}
    if not common:
        return output
    subset = {"messages": [row for row in labels["messages"] if row["id"] in common]}
    for name, arm in arms.items():
        paired = {k: arm[k] for k in common}
        metrics = _measure(subset, common, paired)
        metrics["mention_precision"] = _ratio(metrics["entities"]["exact_span"], metrics["predicted_spans"])
        scores[name] = {"metrics": metrics, "cases": score_reviewed_extraction(subset, common, paired)["cases"]}
    for treatment, control in CONTRASTS:
        changes = {k: _changes(scores[control]["cases"][k], scores[treatment]["cases"][k]) for k in common}
        counts = {what: {how: sum(len(c[what][how]) for c in changes.values()) for how in ("added", "lost")}
                  for what in next(iter(changes.values()))}
        contrasts[f"{treatment}_vs_{control}"] = {"delta": counts, "cases": changes}
    return output


def _coverage(labels: dict, guide: Vocabulary) -> dict:
    """Join vocabulary to annotations only after all model calls have finished."""
    counts = {}
    for kind, field_name, terms in (
        ("entities", "type", {c.name.casefold() for c in guide.concepts}),
        ("relationships", "predicate", {r.predicate.casefold() for r in guide.roles}),
    ):
        expected = Counter(row[field_name].casefold() for source in labels["messages"]
                           for row in source["expected"][kind])
        counts[kind] = {
            "expected_distinct": len(expected), "suggested_distinct": len(terms),
            "shared_distinct": len(terms.intersection(expected)),
            "expected_rows": expected.total(), "covered_rows": sum(expected[t] for t in terms),
            "missing": {term: n for term, n in expected.items() if term not in terms},
        }
    return counts


def _show(stage: str, results: dict) -> None:
    def percent(value: float | None) -> str:
        return f"{value:.1%}" if value is not None else "n/a"

    print(f"{stage} | {len(results['compared'])} paired messages | precision / recall")
    for name, result in results["arms"].items():
        m = result["metrics"]
        print(f"  {name} | mentions {percent(m['mention_precision'])} / {percent(m['mention_recall'])} | "
              f"typed {percent(m['typed_precision'])} / {percent(m['typed_recall'])} | "
              f"links {percent(m['directed_precision'])} / {percent(m['directed_recall'])} | "
              f"exact citations {m['relationships']['exact_citation']}/{m['relationships']['expected']}")


def _preflight(domain: str, messages: dict[str, SourceMessage]) -> None:
    render_relationship("vocabulary", {"domain": domain})
    for joint in (False, True):
        extractor = SituationExtractor(domain, joint)
        for message in messages.values():
            render_relationship(extractor.stage, extractor.observation(message))


def _execute(session: Session, domain: str, messages: dict[str, SourceMessage], output: Path,
             report: dict, views: dict) -> None:
    attempts = report["attempts"]
    setup = ReviewAttempt("vocabulary")
    guide = session.client(setup.stage).request(setup, {"domain": domain}, parse_vocabulary)
    _record(attempts, setup, "preparation", None)
    if guide is None:
        return
    report["vocabulary"] = guide.model_dump(mode="json")
    report["vocabulary_digest"] = _digest(report["vocabulary"])
    _save(output, report)
    extractors = _extractors(domain, guide)
    for offset, (key, message) in enumerate(messages.items()):
        rows = report["cases"][key] = {}
        start = offset % len(ARMS)
        for name in ARMS[start:] + ARMS[:start]:
            details = rows[name] = {}
            stop = _one(session, message, name, extractors[name], attempts, views, details)
            _save(output, report)
            if stop:
                return
        success = sum(key in arm for arm in views["screened"].values())
        print(f"{offset + 1}/{len(messages)} {key} | {success}/4 screened | "
              f"{sum(a['dispatched'] for a in attempts)} calls", flush=True)


def run(domain: str, directory: Path, *, live: bool = False, sdk: OpenAIResponsesSdkFactory | None = None,
        model: str = DEFAULT_MODEL) -> Path | None:
    if live and sdk is not None:
        raise ValueError("Live comparisons cannot inject a transport")
    messages = _messages()
    code, prompts = implementation_digest(), _registrations()
    labels_digest = sha256((ROOT / "world_drafts/vineyard_extraction_labels.json").read_bytes()).hexdigest()
    _preflight(domain, messages)
    count = len(messages) * len(ARMS)
    print(f"{model} | {len(messages)} messages | 1 vocabulary + {count} extractions + up to {count} checks",
          flush=True)
    if not live and sdk is None:
        print("Offline preflight only. No provider calls.")
        return None
    session = Session(model, prompts, _live_key() if live else "controlled", sdk)
    directory.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="direct-situations.", dir=directory)) / "comparison.json"
    print("Report path", output, flush=True)
    report: dict = {
        "status": "in_progress", "mode": "live" if live else "controlled", "model": model,
        "entrypoint": "SituationExtractor.extract", "domain": domain, "implementation": code,
        "sources": {k: m.digest for k, m in messages.items()}, "prompts": prompts,
        "reviewed_labels_sha256": labels_digest, "attempts": [], "cases": {},
    }
    views: dict[str, dict[str, dict[str, ExtractionResult]]] = {
        stage: {name: {} for name in ARMS} for stage in ("bound", "screened")
    }
    _save(output, report)
    _execute(session, domain, messages, output, report, views)
    if implementation_digest() != code or prompts != _registrations() or messages != _messages():
        raise ValueError("Implementation, prompt or corpus drift during comparison")
    labels = _labels()
    if labels["sha256"] != labels_digest:
        raise ValueError("Reviewed labels changed during comparison")
    if "vocabulary" in report:
        report["vocabulary_coverage"] = _coverage(labels, Vocabulary.model_validate(report["vocabulary"]))
    report["cost"] = attempt_cost(report["attempts"])
    report["by_arm"] = {arm: attempt_cost([a for a in report["attempts"] if a["arm"] == arm])
                        for arm in ("preparation", *ARMS)}
    report["stages"] = {stage: _stage(labels, messages, arms) for stage, arms in views.items()}
    report["status"] = "partial" if any(s["excluded"] for s in report["stages"].values()) else "complete"
    _save(output, report)
    for stage, results in report["stages"].items():
        _show(stage, results)
    print(f"{report['status']} | {report['cost']['dispatches']} calls | report saved to {output}")
    if report["status"] != "complete":
        failed = [a for a in report["attempts"] if a["outcome"] not in ("completed", "no_candidates")]
        raise SystemExit(f"Incomplete comparison. First failure: {failed[0]['stage']} "
                         f"{failed[0]['reason'] or failed[0]['outcome']}")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", required=True, help="Short, non-sensitive business description")
    parser.add_argument("--directory", type=Path, default=Path("/private/tmp/memorii-vineyard-replay"))
    parser.add_argument("--model", default=DEFAULT_MODEL)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--live", action="store_true")
    args = parser.parse_args()
    run(args.domain, args.directory, live=args.live, model=args.model)


if __name__ == "__main__":
    main()

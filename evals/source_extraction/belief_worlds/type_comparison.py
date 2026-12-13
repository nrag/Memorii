"""Compare source-bound type reviews on a frozen direct extraction cohort."""
from __future__ import annotations

import argparse
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceEgressPermit,
    SourceMessage,
)
from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt, ReviewClient
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkFactory,
)
from memorii.core.semantic_ingestion.relationship_prompts import (
    TYPE_REVIEW_STAGES,
    relationship_contract,
    render_relationship,
)
from memorii.core.semantic_ingestion.semantic_type_review import (
    TypeReading,
    TypeReview,
    TypeReviewBatch,
    prepare_type_review,
)
from memorii.tools.identity_hygiene import scan_vineyard_report_identity
from run_belief_extractor_evals import _live_key
from run_belief_world_evals import _write

from .candidate_inputs import Receipt
from .candidate_replay import _compare
from .context_run import attempt_cost
from .contextual_extraction import _project_all, frozen_inputs, reviewed_labels
from .discovery_session import implementation_digest
from .meaning_trial import _measure
from .reviewed_extraction_scoring import score_reviewed_extraction


@dataclass(frozen=True)
class Arm:
    name: str
    stage: str
    links: bool


ARMS = (
    Arm("plain", "classify", False),
    Arm("relationships", "classify", True),
    Arm("descriptions", "describe", False),
    Arm("combined", "describe", True),
)


def _requests(page: TypeReviewBatch):
    for arm in ARMS:
        if not arm.links or page.evidence.relationships:
            yield arm, page.observation(relationships=arm.links)


def prepare(directory: Path) -> tuple[Receipt, str, dict[str, TypeReview]]:
    receipt, report, base, trials = frozen_inputs(directory)
    _, semantic, _ = _project_all(receipt, base, trials, report["context"]["replay"], None, "")
    reviews = {}
    for item in receipt.inputs:
        key = item.message.source_id
        trial = trials[key]
        locked = frozenset(r.member for r in trial.reasons if r.reason != "no_prior_name").union(
            base[key].details["conflicts"], (d.member for d in semantic[key].decisions),
        )
        reviews[key] = prepare_type_review(
            item.message, trial.control, semantic[key].combined, aliases=item.aliases,
            supported=item.supported, locked=locked, recovered=item.recovered,
        )
    return receipt, report["model"], reviews


def preflight(reviews: dict[str, TypeReview]) -> dict:
    counts = Counter()
    for review in reviews.values():
        for page in review.pages:
            for arm, wire in _requests(page):
                render_relationship(arm.stage, wire)
                counts[arm.name] += 1
    return {
        "messages": len(reviews), "mentions": sum(len(r.refinement.entities) for r in reviews.values()),
        "pages": sum(len(r.pages) for r in reviews.values()), "requests": dict(counts), "total": sum(counts.values()),
        "unchanged_sources": [k for k, review in reviews.items() if not review.pages],
    }


def _registrations() -> dict[str, str]:
    return {stage: relationship_contract(stage).registration_digest for stage in TYPE_REVIEW_STAGES}


@dataclass(frozen=True)
class Session:
    model: str
    registrations: dict[str, str]
    sdk: OpenAIResponsesSdkFactory | None = None

    def client(self, message: SourceMessage, key: str) -> ReviewClient:
        permit = SourceEgressPermit(
            source_id=message.source_id, revision=message.revision, digest=message.digest, scope=message.scope,
            model=self.model, expires_at=datetime.now(UTC) + timedelta(minutes=1),
        )

        def active() -> bool:
            return permit.applies(message, self.model, datetime.now(UTC)) and _registrations() == self.registrations

        return ReviewClient(self.model, lambda: key, active, self.sdk)


def _details(row: TypeReading) -> dict:
    return {
        "member": row.member, "mention": row.mention.model_dump(mode="json"), "baseline": row.original,
        "status": row.status, "reason": row.reason,
        "citation": row.citation.model_dump(mode="json") if row.citation else None,
        "answer": row.answer.model_dump(mode="json") if row.status != "rejected" else None,
    }


def _run_source(review: TypeReview, session: Session, key: str, attempts: list[dict], offset: int
                ) -> tuple[dict[str, ExtractionResult], dict, bool]:
    message = review.refinement.review.message
    answers: dict[str, list[tuple[TypeReading, ...]]] = {arm.name: [] for arm in ARMS}
    reused = {arm.name: [] for arm in ARMS}
    stop = False
    for number, page in enumerate(review.pages, 1):
        requests = list(_requests(page))
        # Rotate which treatment goes first without feeding any reply into a sibling.
        first = (offset + number - 1) % len(requests)
        for arm, wire in requests[first:] + requests[:first]:
            attempt = ReviewAttempt(arm.stage)
            rows = session.client(message, key).request(
                attempt, wire, partial(page.bind, describe=arm.stage == "describe"),
            )
            attempts.append({"source": message.source_id, "arm": arm.name, "page": number, **asdict(attempt)})
            targets = (arm,) if page.evidence.relationships else tuple(a for a in ARMS if a.stage == arm.stage)
            for target in targets:
                if target != arm:
                    reused[target.name].append({"page": number, "from": arm.name})
                if rows is not None:
                    answers[target.name].append(rows)
            if attempt.outcome in ("denied", "unavailable") or attempt.reason == "envelope_or_model":
                stop = True
                break
        if stop:
            break
    results = {name: review.apply(tuple(pages)) for name, pages in answers.items() if len(pages) == len(review.pages)}
    details = {
        name: {"complete": name in results, "reused": reused[name],
               "decisions": [_details(r) for page in pages for r in page]}
        for name, pages in answers.items()
    }
    return results, details, stop


def _score(receipt: Receipt, reviews: dict[str, TypeReview], views: dict[str, dict[str, ExtractionResult]]) -> dict:
    labels = reviewed_labels(receipt)
    messages = {i.message.source_id: i.message for i in receipt.inputs}
    raw = {i.message.source_id: i.raw for i in receipt.inputs}
    fixed = {key: r.refinement.review.original for key, r in reviews.items()}
    common = [k for k in fixed if all(k in view for view in views.values())]
    # Only the scorer sees expected labels. Record which baseline misses could change at fixed offsets.
    cases = score_reviewed_extraction(labels, messages, fixed)["cases"]
    annotated = {}
    for key, review in reviews.items():
        spans = [fixed[key].entities[i].span for i in review.refinement.entities]
        positions = {(span.start, span.end) for span in spans}
        annotated[key] = [
            {**row, "editable": (row["mention"]["start"], row["mention"]["end"]) in positions}
            for row in cases[key]["entities"]
        ]
    result = {"baseline": _measure(labels, messages, fixed), "baseline_entities": annotated, "compared": common,
              "excluded": [k for k in fixed if k not in common], "arms": {}, "contrasts": {}}
    if not common:
        return result
    subset = {"messages": [row for row in labels["messages"] if row["id"] in common]}
    cohort = {k: messages[k] for k in common}
    values = {name: {k: view[k] for k in common} for name, view in {"baseline": fixed, **views}.items()}
    for name in views:
        paired = _compare(subset, cohort, raw, values["baseline"], values[name])["paired"]
        if any(any(v.values()) for metric, v in paired["delta"].items() if metric != "entities"):
            raise ValueError("Type-only comparison changed a protected score")
        result["arms"][name] = paired
    for name, control in (("relationships", "plain"), ("descriptions", "plain"),
                          ("combined", "relationships"), ("combined", "descriptions")):
        paired = _compare(subset, cohort, raw, values[control], values[name])["paired"]
        result["contrasts"][f"{name}_vs_{control}"] = paired["delta"]["entities"]
    return result


def _save(output: Path, report: dict) -> None:
    if scan_vineyard_report_identity(report):
        raise ValueError("Unexpected protocol identity in report")
    _write(output, report)


def run(directory: Path, *, live: bool = False, sdk: OpenAIResponsesSdkFactory | None = None) -> Path | None:
    if live and sdk is not None:
        raise ValueError("Live comparisons cannot inject a transport")
    digest, registrations = implementation_digest(), _registrations()
    receipt, model, reviews = prepare(directory)
    plan = preflight(reviews)
    print(f"{model} | {plan['messages']} messages | {plan['mentions']} editable mentions | "
          f"{plan['total']} planned requests", flush=True)
    if not live and sdk is None:
        print("Offline preflight only. No provider calls.")
        return None
    session = Session(model, registrations, sdk)
    key = _live_key() if live else "controlled"
    output = Path(tempfile.mkdtemp(prefix="direct-typing.", dir=directory.parent)) / "comparison.json"
    print("Report path", output, flush=True)
    attempts: list[dict] = []
    cases: dict[str, dict] = {}
    report = {
        "mode": "live" if live else "controlled", "status": "in_progress", "model": model,
        "source_run": receipt.metadata, "implementation": digest, "prompts": registrations, "plan": plan,
        "attempts": attempts, "cases": cases,
    }
    views: dict[str, dict[str, ExtractionResult]] = {arm.name: {} for arm in ARMS}
    for number, (source, review) in enumerate(reviews.items(), 1):
        results, cases[source], stop = _run_source(review, session, key, attempts, number - 1)
        for name, value in results.items():
            views[name][source] = value
        _save(output, report)
        print(f"{number}/{len(reviews)} messages | {len(results)}/{len(ARMS)} arms | "
              f"{sum(a['dispatched'] for a in attempts)} dispatches", flush=True)
        if stop:
            print("Stopped after transport or permission failure", attempts[-1]["reason"] or attempts[-1]["outcome"])
            break
    if implementation_digest() != digest or registrations != _registrations():
        raise ValueError("Implementation or prompts changed during comparison")
    report.update(_score(receipt, reviews, views))
    report["status"] = "partial" if report["excluded"] else "complete"
    report["cost"] = attempt_cost(attempts)
    report["by_arm"] = {}
    for name in views:
        rows = [row for case in cases.values() for row in case[name]["decisions"]]
        report["by_arm"][name] = {
            "cost": attempt_cost([a for a in attempts if a["arm"] == name]),
            "decisions": dict(Counter(row["status"] for row in rows)),
            "rejections": dict(Counter(row["reason"] for row in rows if row["reason"])),
        }
    _save(output, report)
    print(f"{report['status']} | {len(report['compared'])} paired messages | report saved to {output}")
    if report["excluded"]:
        raise SystemExit("Incomplete comparison. Only messages with all four arms were scored together.")
    fixed = report["baseline"]["entities"]
    print(f"Fixed baseline: {fixed['exact_span_and_type']}/{fixed['exact_span']} typed")
    for name, pair in report["arms"].items():
        entities = pair["candidate"]["entities"]
        delta = pair["delta"]["entities"]
        print(f"{name}: {entities['exact_span_and_type']}/{entities['exact_span']} typed "
              f"(+{delta['added']} -{delta['lost']} vs fixed)")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Validate all requests locally")
    mode.add_argument("--live", action="store_true", help="Send the enrolled messages for Luna type review")
    args = parser.parse_args()
    run(args.directory.resolve(), live=args.live)


if __name__ == "__main__":
    main()

"""Compare syntax hints with a fresh unannotated Luna control. Offline by default."""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path
from time import perf_counter

from memorii.core.semantic_ingestion.belief_entity_contracts import SourceMessage
from memorii.core.semantic_ingestion.context_prompts import context_contract
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkFactory,
)
from memorii.core.semantic_ingestion.relationship_prompts import relationship_contract
from run_belief_extractor_evals import _live_key

from .candidate_inputs import ROOT, _read
from .context_run import attempt_cost
from .diagnostic_archive import Cohort, load, score
from .diagnostic_requests import DirectDiagnostic
from .diagnostic_runner import DEFAULT_DIRECTORY, Views, _execute, _paired
from .discovery_session import _digest, implementation_digest
from .offline_comparison import _pinned
from .producer import _local_analyzer
from .situation_comparison import Session, _labels, _messages
from .syntax_annotations import ARMS, requests
from .type_comparison import _save

DEFAULT_ASSETS = Path("/private/tmp/memorii-multilingual-assets")
Batch = dict[str, dict[str, DirectDiagnostic]]


def _registrations() -> dict[str, str]:
    return {"syntax": relationship_contract("syntax").registration_digest,
            "verify": context_contract("verify").registration_digest}


def _baseline(base: Path, cohort: Cohort) -> dict:
    pin = _read((ROOT / "repair_archive.json").read_bytes())
    previous = _read(_pinned(base / pin["diagnostic"], pin["sha256"]))
    baseline = score(cohort.labels, cohort.messages, cohort.baseline)
    if (baseline["excluded"] or previous["offline"]["E0"] != baseline
            or previous["sources"] != {k: m.digest for k, m in cohort.messages.items()}
            or previous["labels_sha256"] != cohort.labels["sha256"]):
        raise ValueError("Historical E0 or source cohort changed")
    return {"E0": baseline, "receipt_sha256": pin["sha256"]}


def _prepare(messages: dict[str, SourceMessage], domain: str, config: bytes, assets: Path) -> tuple[Batch, dict]:
    languages = {message.language for message in messages.values()}
    if len(languages) != 1 or not (language := next(iter(languages))):
        raise ValueError("Expected one declared language for the pinned parser pack")
    analyzer, specs = _local_analyzer(config, assets, language)
    batch: Batch = {}
    receipts = {}
    for key, message in messages.items():
        started = perf_counter()
        parsed = analyzer.extract(text=message.text, language=language)
        if (key != message.source_id or parsed.source_digest != message.digest or parsed.language != language
                or parsed.analyzer_fingerprint != specs[language][1]):
            raise ValueError("Unexpected parser source or analyzer")
        # The prompt builder gets native syntax only. No candidate graph or named spans are projected.
        arms = requests(message, domain, parsed.sentences)
        elapsed = perf_counter() - started
        for request in arms.values():
            request.check()
        digests = {arm: _digest(r.observation) for arm, r in arms.items()}
        if len(set(digests.values())) != len(ARMS):
            raise ValueError("Missing or indistinguishable syntax treatments")
        receipts[key] = {
            "input_digests": digests, "preparation_seconds": elapsed, "sentences": len(parsed.sentences),
            "words": sum(len(s.tokens) for s in parsed.sentences), "hints": arms["E9"].observation["syntax"],
        }
        batch[key] = arms
    return batch, {"analyzer": specs, "inputs": receipts}


def _loop(batch: Batch, session: Session, report: dict, output: Path, bound: Views, screened: Views) -> None:
    for index, (key, arms) in enumerate(batch.items()):
        rows = report["cases"][key] = {}
        start = index % len(ARMS)
        for arm in ARMS[start:] + ARMS[:start]:
            request = arms[arm]
            if (request.message.source_id != key or _digest(request.observation)
                    != report["parser"]["inputs"][key]["input_digests"][arm]):
                raise ValueError("Request changed after preflight")
            rows[arm] = {}
            if _execute(request, session, report, arm, bound, screened):
                _save(output, report)
                return
        _save(output, report)
        print(f"{index + 1}/{len(batch)} {key} | {sum(key in v for v in screened.values())}/4 screened | "
              f"{sum(a['dispatched'] for a in report['attempts'])} calls", flush=True)


def _finish(cohort: Cohort, report: dict, bound: Views, screened: Views) -> None:
    attempts = report["attempts"]
    report["cost"] = attempt_cost(attempts)
    report["by_arm"] = {}
    for arm in ARMS:
        rows = [a for a in attempts if a["arm"] == arm]
        report["by_arm"][arm] = {
            **attempt_cost(rows),
            "by_stage": {s: attempt_cost([r for r in rows if r["stage"] == s]) for s in ("syntax", "verify")},
        }
    report["stages"], report["paired"], report["verification"] = {}, {}, {}
    for stage, views in (("bound", bound), ("screened", screened)):
        report["stages"][stage] = {arm: score(cohort.labels, cohort.messages, views[arm]) for arm in ARMS}
        report["paired"][stage] = {
            f"control_to_{arm}": _paired(cohort, views, "control", arm) for arm in ARMS[1:]
        }
    for arm in ARMS:
        report["verification"][arm] = _paired(
            cohort, {"bound": bound[arm], "screened": screened[arm]}, "bound", "screened",
        )
    missing = any(view["excluded"] for stage in report["stages"].values() for view in stage.values())
    report["status"] = "partial" if missing else "complete"


def _show(arm: str, view: dict) -> None:
    if "metrics" not in view:
        print(arm, "unmeasured")
        return
    m = view["metrics"]
    links = m["relationships"]
    print(f"{arm} | {len(view['compared'])} messages | {m['entities']['exact_span']}/{m['entities']['expected']} spans"
          f" | {m['typed_matches']} typed | {m['directed_matches']}/{links['expected']} directed"
          f" | {links['exact_citation']} exact citations")


def run(base: Path, assets: Path, *, live: bool = False, sdk: OpenAIResponsesSdkFactory | None = None) -> Path:
    if live and sdk is not None:
        raise ValueError("Controlled transport cannot be used for a live comparison")
    version, prompts = implementation_digest(), _registrations()
    print("Checking the saved cohort and preparing local syntax...", flush=True)
    cohort = load(base)
    offline = _baseline(base, cohort)
    _show("Saved E0", offline["E0"])
    config = _pinned(base / "english-stanza.json", cohort.pins["local_pack_sha256"])
    batch, parser = _prepare(cohort.messages, cohort.domain, config, assets)
    count = len(batch) * len(ARMS)
    mode = "live" if live else "offline" if sdk is None else "controlled"
    output = Path(tempfile.mkdtemp(prefix=f"syntax-{mode}.", dir=base)) / "comparison.json"
    report: dict = {
        "mode": mode, "status": "in_progress", "model": cohort.model, "entrypoint": "DirectDiagnostic.extract",
        "domain": cohort.domain, "implementation": version, "prompts": prompts,
        "sources": {k: m.digest for k, m in cohort.messages.items()}, "labels_sha256": cohort.labels["sha256"],
        "archives": cohort.pins, "offline": offline, "parser": parser, "attempts": [], "cases": {},
        "arms": {"control": "unannotated", "E7": "words", "E8": "frames", "E9": "words, frames and scopes"},
    }
    print(f"{len(batch)} messages | {count} prepared inputs | {output}", flush=True)
    _save(output, report)
    if live or sdk is not None:
        print(f"{mode} | {cohort.model} | {count} extractions and up to {count} independent checks", flush=True)
        session = Session(cohort.model, prompts, _live_key() if live else "controlled", sdk)
        bound: Views = {arm: {} for arm in ARMS}
        screened: Views = {arm: {} for arm in ARMS}
        _loop(batch, session, report, output, bound, screened)
        _finish(cohort, report, bound, screened)
    else:
        report.update(status="offline_complete", pending_live=list(ARMS), cost=attempt_cost([]))
    if (version != implementation_digest() or prompts != _registrations()
            or cohort.messages != _messages() or cohort.labels["sha256"] != _labels()["sha256"]):
        raise ValueError("Comparison inputs changed during the run")
    _save(output, report)
    for stage, results in report.get("stages", {}).items():
        for arm, view in results.items():
            _show(f"{stage} {arm}", view)
    print(f"{report['status']} | {report['cost']['dispatches']} calls")
    print("Report saved to", output, flush=True)
    if report["status"] == "partial":
        raise SystemExit("Incomplete comparison. Inspect excluded sources and attempt reasons in the report.")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--assets", type=Path, default=DEFAULT_ASSETS)
    parser.add_argument("--live", action="store_true", help="Call Luna for control, E7, E8 and E9")
    args = parser.parse_args()
    run(args.directory, args.assets, live=args.live)


if __name__ == "__main__":
    main()

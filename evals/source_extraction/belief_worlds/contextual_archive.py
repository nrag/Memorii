"""Replay the frozen contextual type decisions over either of two independent span sets."""

from __future__ import annotations

import argparse
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.participant_typing import (
    DISCOVERY,
    TYPING,
    ContextualTyping,
    ParticipantDiscovery,
    _position,
    _view,
)
from memorii.core.semantic_ingestion.relationship_prompts import (
    ContextualTypingDecision,
    ContextualTypingReply,
    relationship_contract,
)
from memorii.core.semantic_ingestion.schema_population import BusinessSchema

from .candidate_inputs import _read
from .diagnostic_archive import Cohort, load, score
from .diagnostic_runner import DEFAULT_DIRECTORY
from .discovery_session import _digest
from .offline_comparison import _pinned
from .participant_comparison import (
    CLASSIFY,
    COMBINED,
    CONTROL,
    DISCOVER,
    _coverage,
    _hints,
    _record_view,
)
from .population_trial import MODEL, SCHEMA
from .syntax_comparison import _baseline

REPORT_SHA256 = "96efb26d4a09297b800a0cbc85ff441c0a41aeb34d7a5f606e66b835bc1b2f5c"
_REPORT = "participant-typing-live.4en4f2e9/comparison.json"


def _bind(plan: ContextualTyping, page: dict) -> ExtractionResult:
    if page["outcome"] != "completed" or page["input_digest"] != _digest(plan.observation()):
        raise ValueError("Missing or mismatched contextual typing page")
    decisions = []
    for row in page["receipts"]:
        # The archive omits invalid quotes. A rejected decision must remain untyped.
        if row.get("reason") == "unbound_type_evidence":
            decision = ContextualTypingDecision(index=row["index"], choice=None, evidence=None, occurrence=None)
        elif row.get("abstained"):
            decision = ContextualTypingDecision(index=row["index"], choice=row["choice"], evidence=None, occurrence=None)
        else:
            start, end = row["evidence"]
            proof = SourceSpan(start=start, end=end, quote=plan.message.text[start:end])
            decision = ContextualTypingDecision(index=row["index"], choice=row["choice"], evidence=proof.quote,
                                                occurrence=_position(plan.message, proof))
        decisions.append(decision)
    bound = plan.bind(ContextualTypingReply(decisions=decisions).model_dump_json())
    for actual, saved in zip(bound.receipts, page["receipts"], strict=True):
        if list(actual["mention"]) != saved["mention"] or "reason" in actual:
            raise ValueError("Contextual typing evidence changed")
    return bound.view


def _replay(message: SourceMessage, original: ExtractionResult, schema: BusinessSchema,
            case: dict, inputs: dict, arm: str) -> ExtractionResult:
    hints = ()
    if arm == COMBINED:
        discovery, = case[DISCOVER]["pages"]
        digest = _digest(ParticipantDiscovery(message).observation())
        if discovery["outcome"] != "completed" or discovery["input_digest"] != digest or inputs[DISCOVER] != digest:
            raise ValueError("Different participant discovery input")
        hints = _hints(message, discovery)
        original = _view(message, {hint.mention: None for hint in hints})
    else:
        retained = {}
        _record_view(retained, CONTROL, original)
        if retained[CONTROL] != case[CONTROL]:
            raise ValueError("Different retained occurrences")
        if inputs[CLASSIFY] != [page["input_digest"] for page in case[arm]["pages"]]:
            raise ValueError("Different contextual typing input")
    plans = ContextualTyping.pages(message, original, schema, hints)
    results = [_bind(plan, page) for plan, page in zip(plans, case[arm]["pages"], strict=True)]
    view = ContextualTyping.merge(message, original, results)
    replay = {}
    _record_view(replay, arm, view)
    if replay[arm]["mentions"] != case[arm]["mentions"]:
        raise ValueError("Contextual typing predictions changed")
    return view


def _load(base: Path, cohort: Cohort, schema: BusinessSchema, arm: str) -> dict[str, ExtractionResult]:
    report = _read(_pinned(base / _REPORT, REPORT_SHA256))
    frozen = _baseline(base, cohort)
    stages = (TYPING,) if arm == CLASSIFY else (DISCOVERY, TYPING)
    if (report["mode"] != "live" or report["status"] != "complete" or report["model"] != MODEL.slug
            or report["archives"] != cohort.pins or report["labels_sha256"] != cohort.labels["sha256"]
            or report["sources"] != {key: m.digest for key, m in cohort.messages.items()}
            or list(report["cases"]) != list(cohort.messages) or list(report["inputs"]) != list(cohort.messages)
            or report["baseline_receipt"] != frozen["receipt_sha256"] or report["frozen_metrics"] != frozen["E0"]["metrics"]
            or schema != BusinessSchema.parse(_pinned(SCHEMA, report["schema_sha256"]).decode())
            or any(report["prompts"][s] != relationship_contract(s).registration_digest for s in stages)):
        raise ValueError("Mismatched contextual typing archive")
    views = {key: _replay(message, cohort.baseline[key], schema, report["cases"][key], report["inputs"][key], arm)
             for key, message in cohort.messages.items()}
    measured = score(cohort.labels, cohort.messages, views)
    measured["endpoints"] = _coverage(cohort.labels, measured["cases"])
    if measured != report["arms"][arm]:
        raise ValueError("Contextual typing score changed")
    return views


def load_typed(base: Path, cohort: Cohort, schema: BusinessSchema) -> dict[str, ExtractionResult]:
    """Return only the contextual typing of the retained historical occurrences."""
    return _load(base, cohort, schema, CLASSIFY)


def load_supplement(base: Path, cohort: Cohort, schema: BusinessSchema) -> dict[str, ExtractionResult]:
    """Return the separate proposition-discovery treatment for span diagnostics."""
    return _load(base, cohort, schema, COMBINED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    directory = parser.parse_args().directory
    try:
        cohort = load(directory)
        views = load_typed(directory, cohort, BusinessSchema.parse(SCHEMA.read_text(encoding="utf-8")))
        result = score(cohort.labels, cohort.messages, views)
        mentions = result["metrics"]["entities"]
        endpoints = _coverage(cohort.labels, result["cases"])
        print(f"Retained contextual typing | {len(views)} messages | "
              f"spans {mentions['exact_span']}/{mentions['expected']} | "
              f"typed {mentions['exact_span_and_type']}/{mentions['expected']} | "
              f"both endpoints typed {endpoints['typed']}/{endpoints['expected']}")
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None

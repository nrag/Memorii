"""Immutable discovery and comparator inputs for direct proposition mapping."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_prompts import context_contract
from memorii.core.semantic_ingestion.participant_typing import ParticipantDiscovery
from memorii.core.semantic_ingestion.proposition_mapping import Proposition
from memorii.core.semantic_ingestion.relationship_prompts import (
    PopulationReply,
    relationship_contract,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

from . import population_trial as trial
from . import referent_archive as archive
from .candidate_inputs import _read
from .contextual_archive import _REPORT, DISCOVER, REPORT_SHA256
from .contextual_mentions import BASE, catalogue
from .diagnostic_archive import Cohort, score
from .diagnostic_requests import evidence
from .discovery_session import _digest
from .offline_comparison import _pinned
from .population_binding import bind_pair
from .referent_comparison import ARMS, SELECT
from .referent_recovery import approved_view, encode

REFERENCE = "referent-fields-live.wylj_8vd/resumed/comparison.json"
REFERENCE_SHA256 = "21e5d2dc73144de44be707cd30d5047cc29c3e6cbaafa1b6da14bf002b50967a"


@dataclass(frozen=True)
class Inputs:
    selected: ExtractionResult
    alternatives: archive.Inputs
    propositions: tuple[Proposition, ...]
    original: SchemaPopulation
    offline_reply: PopulationReply | None
    rejected_participants: int


def _discovery(message: SourceMessage, page: dict) -> tuple[tuple[Proposition, ...], int]:
    if (page["outcome"] != "completed"
            or page["input_digest"] != _digest(ParticipantDiscovery(message).observation())):
        raise ValueError("Discovery source changed")

    def span(interval: list[int]) -> SourceSpan:
        start, end = interval
        return SourceSpan(start=start, end=end, quote=message.text[start:end])

    groups: dict[int, list[dict]] = {}
    rejected = 0
    for row in page["receipts"]:
        group = groups.setdefault(row["proposition"], [])
        if "reason" in row:
            rejected += 1
        else:
            group.append(row)
    if not groups or list(groups) != list(range(1, len(groups) + 1)):
        raise ValueError("Incomplete proposition order")
    result = []
    for group in groups.values():
        if not group or any(p["evidence"] != group[0]["evidence"] for p in group):
            raise ValueError("Missing or inconsistent proposition receipt")
        result.append(Proposition(span(group[0]["evidence"]),
                                  tuple((span(p["mention"]), p["role"]) for p in group)))
    return tuple(result), rejected


def load_inputs(base: Path, cohort: Cohort, schema: BusinessSchema, *, offline: bool) -> tuple[dict[str, Inputs], dict]:
    saved = _read(_pinned(base / REFERENCE, REFERENCE_SHA256))
    if (saved["status"] != "complete" or saved["mode"] != "live" or saved["model"] != trial.MODEL.slug
            or saved["sources"] != {k: m.digest for k, m in cohort.messages.items()}
            or list(saved["cases"]) != list(cohort.messages) or saved["assets"] != trial._inputs()
            or saved["labels_sha256"] != cohort.labels["sha256"] or saved["archives"] != cohort.pins
            or saved["typing_sha256"] != REPORT_SHA256
            or any(saved["prompts"][s] != relationship_contract(s).registration_digest
                   for s in ("populate", "select_referents", "examine_fields"))
            or saved["prompts"]["verify"] != context_contract("verify").registration_digest):
        raise ValueError("Frozen direct comparison has different inputs")
    plans = archive.inputs(base, cohort, schema)
    pages = _read(_pinned(base / _REPORT, REPORT_SHA256))["cases"]
    inputs: dict[str, Inputs] = {}
    verified: dict[str, dict[str, ExtractionResult]] = {arm: {} for arm in ARMS}
    for key, message in cohort.messages.items():
        source = saved["cases"][key]
        decision, = source[SELECT]["selection"]
        selection = plans[key].selector
        if decision["input_digest"] != _digest(selection.observation()):
            raise ValueError("Mismatched selected catalogue")
        selected = selection.bind(encode(decision["reply"]))
        propositions, rejected = _discovery(message, pages[key][DISCOVER]["pages"][0])
        original = SchemaPopulation.prepare(message, catalogue(message, selected), schema)
        inputs[key] = Inputs(selected, plans[key], propositions, original,
                             PopulationReply.model_validate(source[SELECT]["repair"]["reply"]) if offline else None,
                             rejected)
        # Historical decisions stay in this separate comparator. Rebuild the bound claims first.
        for arm, row in source.items():
            view = plans[key].baseline if row["input_digest"] == source[BASE]["input_digest"] else selected
            req = trial._request(message, catalogue(message, view), schema)
            if _digest(req.observation) != row["input_digest"]:
                raise ValueError("Historical population input drift")
            _, result, audit = bind_pair(req, schema, encode(row["repair"]["reply"]))
            if (result.discovery is None or _digest(audit) != _digest(row["repair"])
                    or _digest(evidence(result)) != _digest(row["repaired"])):
                raise ValueError("Historical proposals changed")
            receipt = {"claims": _digest(row["repaired"]["relationships"]), "verdicts": row["decisions"]}
            verified[arm][key] = approved_view(result.discovery, receipt, row["repaired"]).view

    references = {}
    for arm, rows in verified.items():
        historic = saved["arms"][arm]["stages"]
        if score(cohort.labels, cohort.messages, rows)["metrics"] != historic["screened"]["metrics"]:
            raise ValueError("Historical comparison no longer scores identically")
        references[arm] = {name: {"metrics": stage["metrics"],
                                  "scalars": stage["scalars"]["counts"],
                                  "questions": stage["graph"]["questions"]}
                           for name, stage in historic.items()}
    return inputs, references

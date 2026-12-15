"""Conditional offline replay of saved population replies. Never a source of live proposals."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import TypeVar

from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    FieldReference,
    FieldValue,
    PopulationReply,
    relationship_contract,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

from . import population_trial as trial
from .candidate_inputs import ROOT, _read
from .diagnostic_archive import Cohort
from .discovery_session import _digest
from .offline_comparison import _pinned
from .population_binding import _compiler, bind_pair

Item = TypeVar("Item", FieldReference, FieldValue)
PIN = ROOT / "population_pair_archive.json"


def _positions(mentions: tuple[CatalogueMention, ...]) -> dict[tuple[str, int, str | None], int]:
    result = {(m.quote, m.occurrence, m.label): i for i, m in enumerate(mentions, 1)}
    if len(result) != len(mentions):
        raise ValueError("Duplicate typed occurrence")
    return result


def positions(before: tuple[CatalogueMention, ...], after: tuple[CatalogueMention, ...]) -> dict[int, int]:
    target = _positions(after)
    return {i: target[key] for key, i in _positions(before).items() if key in target}


def project(old: SchemaPopulation, new: SchemaPopulation, reply: PopulationReply) -> tuple[PopulationReply, dict]:
    """Move exact operands and full field definitions only. Keep every original evidence seed."""
    if old.message != new.message:
        raise ValueError("Cannot transfer proposals across messages")
    owners = positions(old.mentions, new.mentions)
    offered = {s: i for i, s in enumerate(new.fields, 1)}
    fields = {i: offered[s] for i, s in enumerate(old.fields, 1) if s in offered}
    counts: Counter[str] = Counter()

    def remap(row: Item) -> list[Item]:
        if row.owner not in owners:
            counts["owner"] += 1
            return []
        if row.slot not in fields or old.fields[row.slot - 1].owner_type != old.mentions[row.owner - 1].label:
            counts["slot"] += 1
            return []
        updates = {"owner": owners[row.owner], "slot": fields[row.slot]}
        if row.attribution is not None:
            if row.attribution not in owners:
                counts["attribution"] += 1
                return []
            updates["attribution"] = owners[row.attribution]
        if isinstance(row, FieldReference):
            if row.target not in owners:
                counts["target"] += 1
                return []
            updates["target"] = owners[row.target]
        return [row.model_copy(update=updates)]

    projected = PopulationReply(references=[x for r in reply.references for x in remap(r)],
                                values=[x for v in reply.values for x in remap(v)])
    return projected, dict(counts)


def assisted_replies(base: Path, cohort: Cohort, schema: BusinessSchema) -> dict[str, tuple[SchemaPopulation, PopulationReply]]:
    # Only offline. These older calls saw reviewed mentions. Rebind their source
    # proposals, never their decisions or graph, to measure compatibility.
    pin = _read(PIN.read_bytes())
    saved = _read(_pinned(base / pin["comparison"], pin["sha256"]))
    if (saved["implementation"] != pin["producer"] or saved["mode"] != "live"
            or saved["prompts"]["populate"] != relationship_contract("populate").registration_digest
            or saved["sources"] != {k: m.digest for k, m in cohort.messages.items()}
            or saved["assets"] != trial._inputs() or saved["labels_sha256"] != cohort.labels["sha256"]
            or saved["archives"] != cohort.pins or list(saved["cases"]) != list(cohort.messages)):
        raise ValueError("Different population archive or cohort")
    replies = {}
    for k, old in trial._batch(cohort, schema).items():
        case = saved["cases"][k]
        if (case["extraction"] != "completed" or _digest(old.observation) != case["input_digest"]
                or case["input_digest"] != saved["inputs"][k]):
            raise ValueError("Incomplete archived extraction")
        shared = case["shared"]
        _, _, audit = bind_pair(old, schema, json.dumps(shared["reply"]))
        if _digest(audit) != _digest(shared):
            raise ValueError("Archived proposal or binding drift")
        replies[k] = (_compiler(old, schema), PopulationReply.model_validate(shared["reply"]))
    return replies

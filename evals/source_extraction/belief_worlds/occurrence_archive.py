"""Rebind the complete grouped predictions from a pinned direct-class trial."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
from memorii.core.semantic_ingestion.mention_grouping import MentionGrouping
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldValue,
    MentionGroupingReply,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

from . import population_trial as trial
from .candidate_inputs import _read
from .contextual_mentions import catalogue
from .contextual_population import _verification_key
from .diagnostic_requests import DirectDiagnostic, evidence
from .discovery_session import _digest
from .object_archive import Control
from .object_population import grouping_request, missing_pages, value_request
from .object_trial import ALL, OBJECTS
from .offline_comparison import _pinned
from .population_binding import bind_pair
from .proposition_archive import Inputs
from .referent_comparison import _page
from .referent_recovery import encode

ARCHIVE = "object-population-live.fuw87q00/comparison.json"
ARCHIVE_SHA256 = "8de6504ab725ed86c5f05f449151f92c209926fd92ec17d70c19fdc8e6ea0a82"


@dataclass(frozen=True)
class FrozenObjects:
    groups: MentionGroupingReply
    representatives: ExtractionResult
    compiler: SchemaPopulation
    joint: Control
    broad: Control


def _receipt(request: DirectDiagnostic, row: dict) -> str:
    if (row["outcome"] != "completed" or row["input_digest"] != _digest(request.observation)
            or row["observation"] != request.observation):
        raise ValueError("Saved decision does not belong to this request")
    return encode(row["reply"])


def _bind_saved(req: DirectDiagnostic, schema: BusinessSchema, reply: PopulationReply,
                row: dict, attempts: list[dict], control: Control) -> Control:
    first, fixed, audit = bind_pair(req, schema, reply.model_dump_json())
    if (fixed.discovery is None or row["extraction"] != "complete"
            or _digest(audit) != _digest(row["repair"])
            or _digest(evidence(first)) != _digest(row["original"])
            or _digest(evidence(fixed)) != _digest(row["repaired"])):
        raise ValueError("Grouped population did not reproduce")
    key = _verification_key(fixed.discovery)
    if row["verification"] == "frozen_exact":
        if key != control.key or row["decisions"] != control.decisions:
            raise ValueError("Wrong shared verifier receipt")
    else:
        attempt = attempts[row["verification_attempt"]]
        expected = "completed" if fixed.discovery.new_links else "no_candidates"
        if (attempt["source"] != req.message.source_id or attempt["stage"] != "verify"
                or row["verification"] != expected or attempt["outcome"] != expected
                or attempt["claims_digest"] != key
                or attempt["input_digest"] != _digest(fixed.discovery.observation())):
            raise ValueError("Different verification input for saved population")
    return Control(reply, (first, fixed), audit, key, row["decisions"])


def _source(plan: Inputs, schema: BusinessSchema, control: Control, rows: dict,
            attempts: list[dict]) -> FrozenObjects:
    original = plan.original
    message = original.message
    grouped, combined = rows[OBJECTS], rows[ALL]
    groups = MentionGroupingReply(groups=[])
    view = plan.selected
    if grouped["grouping"]:
        record, = grouped["grouping"]
        group = grouping_request(MentionGrouping(message, original.mentions))
        raw = _receipt(group, record)
        view = group.bind(raw).view
        groups = MentionGroupingReply.model_validate(record["reply"])
    compiler = SchemaPopulation.prepare(message, catalogue(message, view), schema)
    req = trial._request(message, compiler.mentions, schema)
    if compiler == original:
        joint = control.reply
    else:
        record, = grouped["joint"]["requests"]
        joint = PopulationReply.model_validate_json(_receipt(req, record))
    objects = _bind_saved(req, schema, joint, grouped, attempts, control)

    scalar, = combined["scalar"]["requests"]
    values = value_request(compiler, view)
    result = values.bind(_receipt(values, scalar))
    refs = list(joint.references)
    coverage = combined["coverage"]
    if coverage["outcome"] != "complete" or combined["scalar"]["outcome"] != "complete":
        raise ValueError("Missing grouped specialist response")
    pages = missing_pages(compiler, joint, objects.pair[1])
    for page, record in zip(pages, coverage["pages"], strict=True):
        refs.extend(page.bind(_receipt(_page(page, view), record)))
    proposal = PopulationReply(references=refs, values=[
        FieldValue.model_validate(v) for v in result.details["values"]
    ])
    broad = _bind_saved(req, schema, proposal, combined, attempts, control)
    return FrozenObjects(groups, view, compiler, objects, broad)


def read(base: Path, report: dict, plans: dict[str, Inputs], controls: dict[str, Control],
         schema: BusinessSchema) -> dict[str, FrozenObjects]:
    # The ungrouped field trial was incomplete. Its responses never supply this experiment.
    saved = _read(_pinned(base / ARCHIVE, ARCHIVE_SHA256))
    same = ("model", "sources", "assets", "archives", "prompts", "wire_schemas", "labels_sha256",
            "discovery_sha256", "reference_sha256", "extraction_effort", "verification_effort")
    if (saved["mode"] != "live" or saved["entrypoint"] != "DirectDiagnostic.extract"
            or saved["gateway"] != "OpenRouter" or list(saved["cases"]) != list(plans)
            or any(saved[name] != report[name] for name in same)):
        raise ValueError("Incompatible object trial inputs")
    return {k: _source(plan, schema, controls[k], saved["cases"][k], saved["attempts"])
            for k, plan in plans.items()}

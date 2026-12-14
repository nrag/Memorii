"""Compare the same complete population reply before and after literal citation repair."""
from __future__ import annotations

from typing import TypeVar

from memorii.core.semantic_ingestion.context_prompts import _decode
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    FieldReference,
    FieldValue,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

from .diagnostic_requests import DirectDiagnostic, Result
from .discovery_session import _digest
from .population_evidence import repair

_Row = TypeVar("_Row", FieldReference, FieldValue)


def _compiler(request: DirectDiagnostic, schema: BusinessSchema) -> SchemaPopulation:
    rows = request.observation.get("mentions")
    if request.stage != "populate" or request.past or not isinstance(rows, list):
        raise ValueError("Expected a single-source population request")
    mentions = []
    for row in rows:
        if not isinstance(row, dict):
            raise TypeError("Expected an indexed mention")
        mentions.append(CatalogueMention.model_validate({k: v for k, v in row.items() if k != "index"}))
    compiler = SchemaPopulation.prepare(request.message, tuple(mentions), schema)
    if _digest(compiler.observation()) != _digest(request.observation):
        raise ValueError("Population observation does not match the source and schema")
    return compiler


def _accepted(result: Result) -> set[tuple[str, int]]:
    """Map back to original positions, including references skipped before catalogue binding."""
    if result.discovery is None:
        raise ValueError("Missing population discovery")
    rejected = set()
    for reason in result.details["rejections"]:
        kind, ordinal, _ = reason.split("/")
        rejected.add((kind, int(ordinal)))
    accepted = {("value", i) for i in range(1, result.details["proposed_values"] + 1)} - rejected
    refs = (i for i in range(1, result.details["proposed_references"] + 1) if ("reference", i) not in rejected)
    for i, receipt in zip(refs, result.discovery.receipts, strict=True):
        if receipt.review_index is not None:
            accepted.add(("reference", i))
    return accepted


def _binding_key(row: FieldReference | FieldValue) -> str:
    # With fixed slots and exact occurrences, only scalar deduplication ignores the proof and normalization.
    if isinstance(row, FieldValue):
        return row.model_dump_json(exclude={"evidence", "occurrence", "normalized"})
    return row.model_dump_json()


def bind_pair(request: DirectDiagnostic, schema: BusinessSchema, text: str) -> tuple[Result, Result, dict]:
    """Run both views through the original binder and retain the pre-rejection proposals."""
    compiler = _compiler(request, schema)
    reply = PopulationReply.model_validate(_decode(text))
    saved = reply.model_dump(mode="json")
    original = request.bind(text)
    validate_source(request.message, original.view)
    accepted = _accepted(original)
    candidate = repair(compiler, reply.model_copy(deep=True))
    edits: list[dict] = []
    conflicts: list[dict] = []

    def reconcile(kind: str, before: list[_Row], after: list[_Row]) -> list[_Row]:
        reserved = {_binding_key(row): i for i, row in enumerate(before, 1) if (kind, i) in accepted}
        rows: list[_Row] = []
        for i, (old, new) in enumerate(zip(before, after, strict=True), 1):
            citation = {"evidence": new.evidence, "occurrence": new.occurrence}
            if old.model_copy(update=citation).model_dump_json() != new.model_dump_json():
                raise ValueError("Citation repair changed proposal semantics")
            if (old.evidence, old.occurrence) != (new.evidence, new.occurrence):
                if (kind, i) in accepted:
                    raise ValueError("Citation repair changed an accepted proposal")
                if reserved.get(_binding_key(new), 0) > i:
                    conflicts.append({"kind": kind, "ordinal": i})
                    new = old
                else:
                    edits.append({"kind": kind, "ordinal": i, **citation})
            rows.append(new)
        return rows

    updated = PopulationReply(
        references=reconcile("reference", reply.references, candidate.references),
        values=reconcile("value", reply.values, candidate.values),
    )
    repaired = request.bind(updated.model_dump_json())
    validate_source(request.message, repaired.view)
    if not accepted.issubset(_accepted(repaired)):
        raise ValueError("Citation repair displaced an accepted proposal")
    return original, repaired, {
        "reply": saved, "reply_sha256": _digest(saved), "edits": edits, "conflicts": conflicts,
    }

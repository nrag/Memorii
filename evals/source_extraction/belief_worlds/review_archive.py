"""Reconstruct both literal populations from the preceding direct trial."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from memorii.core.semantic_ingestion.relationship_prompts import PopulationReply
from memorii.core.semantic_ingestion.schema_population import BusinessSchema

from . import population_trial as trial
from .candidate_inputs import _read
from .contextual_mentions import BASE
from .discovery_session import _digest
from .object_archive import Control
from .object_population import missing_pages
from .occurrence_archive import FrozenObjects, _bind_saved, _receipt
from .occurrence_population import BROAD, LITERAL, LOCAL, _restore
from .offline_comparison import _pinned
from .proposition_archive import Inputs
from .proposition_fields import PropositionFields
from .referent_comparison import _page, verification_request
from .referent_recovery import encode

ARCHIVE = "occurrence-population-live.lhxeltxw/comparison.json"
ARCHIVE_SHA256 = "599ff863f3c2169e450243ec35f02db6c3b1d3953eedb0a39ef5ed8fc1860d87"
JOURNAL_SHA256 = "03b6c2e5f6df507bb18e549f0c176ab2fdcedffae15c6d30a017bb600bf8eb1f"


@dataclass(frozen=True)
class History:
    literal: Control
    supplemental: Control


def read(base: Path, report: dict, plans: dict[str, Inputs], controls: dict[str, Control],
         frozen: dict[str, FrozenObjects], schema: BusinessSchema) -> tuple[dict[str, History], dict]:
    path = base / ARCHIVE
    saved = _read(_pinned(path, ARCHIVE_SHA256))
    journal = _read(_pinned(path.with_name("progress.json"), JOURNAL_SHA256))
    same = ("model", "sources", "assets", "archives", "prompts", "wire_schemas", "labels_sha256",
            "discovery_sha256", "reference_sha256", "extraction_effort", "verification_effort",
            "object_archive_sha256")
    if (saved["mode"] != "live" or saved["status"] != "complete" or saved["gateway"] != "OpenRouter"
            or saved["entrypoint"] != "DirectDiagnostic.extract" or list(saved["cases"]) != list(plans)
            or any(saved[k] != report[k] for k in same)
            or journal["digest"] != _digest([journal["header"], journal["records"]])):
        raise ValueError("Incompatible literal trial inputs")
    result = {}
    for key, plan in plans.items():
        current = plan.original
        request = trial._request(current.message, current.mentions, schema)
        prior = frozen[key]
        rows = saved["cases"][key]
        joint = PopulationReply(references=prior.joint.reply.references, values=prior.broad.reply.values)
        literal = _restore(prior.compiler, current, joint)
        baseline = _bind_saved(request, schema, literal, rows[LITERAL], saved["attempts"], prior.joint)
        pages = missing_pages(current, literal, baseline.pair[1])
        selection = PropositionFields.prepare(current, plan.propositions, pages)
        row = rows[LOCAL]
        coverage = row["coverage"]
        if coverage["outcome"] != "complete" or any(coverage[k] != v for k, v in selection.audit.items()):
            raise ValueError("Supplemental question selection changed")
        references = list(literal.references)
        for page, record in zip(selection.pages, coverage["pages"], strict=True):
            raw = _receipt(_page(page, plan.selected), record)
            references.extend(ref for ref in page.bind(raw) if selection.accepts(ref))
        historical = {BASE: controls[key], LITERAL: baseline, BROAD: prior.broad}
        reference = historical[row["identical_to"]] if row["identical_to"] else baseline
        proposal = PopulationReply(references=references, values=literal.values)
        supplement = _bind_saved(request, schema, proposal, row, saved["attempts"], reference)
        if row["verification"] == "completed":
            # Exercise all seven evidence checks again when the full verifier reply exists.
            graph = supplement.pair[1].discovery
            if graph is None:
                raise ValueError("Missing supplemental graph")
            reply = journal["records"][row["verification_attempt"]]["reply"]
            if verification_request(graph).bind(encode(reply)).details["decisions"] != supplement.decisions:
                raise ValueError("Supplemental verifier receipt changed")
        result[key] = History(baseline, supplement)
    return result, {arm: _digest(saved["arms"][arm]["stages"]) for arm in (BASE, LITERAL, LOCAL)}

"""Read archived direct-class receipts without conferring any new extraction authority."""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityProposal,
    ExtractionResult,
    SourceMessage,
)
from memorii.core.semantic_ingestion.context_prompts import _decode
from memorii.core.semantic_ingestion.experiment_candidates import recover_mentions
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_candidates import (
    Catalogue,
    _ordinal,
    prepare_catalogue,
)
from memorii.core.semantic_ingestion.relationship_pairs import (
    missing_pairs,
    uncovered_directions,
)
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
    Link,
    LinkReply,
)
from run_belief_world_evals import _receipt_digest

from .discovery_session import implementation_digest
from .experiment_comparison import _recovery
from .relationship_comparison import REPORT_PROFILES, compare_relationships
from .vineyard import load_vineyard

ROOT = Path(__file__).resolve().parent


def _read(data: bytes) -> dict:
    value = _decode(data.decode("utf-8"))
    if not isinstance(value, dict):
        raise TypeError("Expected a report object")
    json.dumps(value, allow_nan=False)
    return value


def _view(raw: ExtractionResult, proposal: dict) -> ExtractionResult:
    if set(proposal) != {"entities", "relationships"}:
        raise ValueError("Unexpected candidate fields")
    return ExtractionResult.model_validate_json(json.dumps({**raw.model_dump(mode="json"), **proposal}))


@dataclass(frozen=True)
class CandidateInput:
    message: SourceMessage
    raw: ExtractionResult
    control: ExtractionResult | None
    recovered: bool
    slots: tuple[tuple[int, int], ...]
    supported: frozenset[str]
    pairs: ExtractionResult | None
    requested: tuple[tuple[int, int], ...] | None
    reused_control: bool
    aliases: tuple[EntityProposal, ...]


def _catalogue(message: SourceMessage, raw: ExtractionResult, case: dict) -> Catalogue:
    expanded = _view(raw, case["proposals"]["expanded"])
    mentions = []
    for i, entity in enumerate(expanded.entities):
        if i < len(raw.entities) and raw.entities[i] == entity:
            continue
        occurrence = _ordinal(message.text, entity.span)
        if occurrence is None:
            raise ValueError("Invalid catalogue occurrence")
        mentions.append(CatalogueMention(quote=entity.span.quote, occurrence=occurrence, label=entity.proposed_type))
    catalogue = prepare_catalogue(message, raw, (), ()).bind(CatalogueReply(mentions=mentions))
    if catalogue.expanded != expanded or catalogue.typed != _view(raw, case["proposals"]["typed"]):
        raise ValueError("Catalogue projection changed protected members")
    return catalogue


def _screen(catalogue: Catalogue, case: dict, screen: dict) -> ExtractionResult:
    """Rebind accepted rows. The discarded provider text is neither available nor needed."""
    trace = case["binding_trace"]
    rows = [row for row in trace["rows"] if not row["reasons"]]
    raw = catalogue.expanded
    combined = _view(raw, case["proposals"]["combined"])
    new = combined.relationships[len(raw.relationships):]
    items = []
    for i, (receipt, claim) in enumerate(zip(rows, new, strict=True), 1):
        if receipt["review_index"] != i or receipt["claim"] != [claim.span.start, claim.span.end]:
            raise ValueError("Link receipt does not match its position")
        items.append(Link(subject=receipt["subject"], object=receipt["object"], attribution=receipt["attribution"],
                          predicate=claim.predicate, polarity=claim.polarity, modality=claim.modality,
                          evidence=claim.span.quote, occurrence=receipt["occurrence"]))
    discovery = catalogue.bind(LinkReply(relationships=items))
    if discovery.rejections or discovery.combined != combined:
        raise ValueError("Cannot rebind the original relationship proposals")
    votes = {v["member_id"]: v["verdict"] for v in screen["decisions"]}
    if len(votes) != len(screen["decisions"]) or set(votes) != {row.member_id for row in new}:
        raise ValueError("Incomplete screen")
    projected = catalogue.project(tuple(row for row in new if votes[row.member_id] == "supported"))
    if projected != _view(raw, screen["proposals"]["screened"]):
        raise ValueError("Unverified change to the screened graph")
    validate_source(catalogue.message, projected)
    return projected


def _control(message: SourceMessage, result: dict, case: dict, recovery: dict, trace: dict,
             pair: dict | None) -> CandidateInput:
    raw = ExtractionResult.model_validate_json(json.dumps(result))
    validate_source(message, raw)
    diagnostics = _recovery(recovery, case, result, trace)
    adapter = bool(diagnostics["adapter_projections"])
    control = paired = None
    aliases = ()
    slots: tuple[tuple[int, int], ...] = ()
    if adapter:
        control = _view(raw, recovery["proposals"]["mentions"])
        survivors = []
        for entity in control.entities[len(raw.entities):]:
            ordinal = _ordinal(message.text, entity.span)
            if not ordinal or not entity.proposed_type:
                raise ValueError("Unbound recovery mention")
            survivors.append((entity.span.quote, ordinal, entity.proposed_type))
        restored, reasons = recover_mentions(message, raw, tuple(survivors))
        if reasons or restored != control or control.relationships:
            raise ValueError("Recovery is limited to independent literal mentions")
    elif "screened" in recovery["proposals"]:
        catalogue = _catalogue(message, raw, case)
        aliases = catalogue.aliases
        binding = catalogue.trace()
        slots = binding.slots
        if ([list(slot) for slot in slots] != case["binding_trace"]["slots"]
                or list(binding.read_only) != case["binding_trace"]["read_only"]):
            raise ValueError("Original slots changed")
        control = _screen(catalogue, case, recovery)
        if pair and "screened" in pair["proposals"]:
            planned = missing_pairs(message, control, slots)
            allowed = set(uncovered_directions(message, control, slots))
            if (tuple(tuple(p) for p in pair["pairs"]) != planned
                    or pair["binding_trace"]["slots"] != case["binding_trace"]["slots"]):
                raise ValueError("Pair coordinates differ from the original request")
            for link in pair["binding_trace"]["rows"]:
                direction = (link["subject"], link["object"])
                if direction not in allowed or tuple(sorted(direction)) not in planned:
                    raise ValueError("Unsolicited pair orientation")
            ids = {e.member_id for e in control.entities}
            extended = replace(catalogue, expanded=control,
                               aliases=tuple(e for e in catalogue.aliases if e.member_id not in ids))
            paired = _screen(extended, pair, pair)
    if pair and paired is None and "screened" in pair["proposals"]:
        raise ValueError("Pair answers without a screened source")
    supported = frozenset(v["member_id"] for v in recovery["decisions"] if v["verdict"] == "supported")
    return CandidateInput(message, raw, control, adapter, slots, supported, paired,
                          tuple(tuple(p) for p in pair["pairs"]) if pair else None, recovery["reused_control"], aliases)


@dataclass(frozen=True)
class Receipt:
    inputs: tuple[CandidateInput, ...]
    opening_count: int
    metadata: dict
    canonical: dict
    labels_digest: str


def load_receipt(directory: Path) -> Receipt:
    candidates = [directory / f"{p}.json" for p in REPORT_PROFILES if (directory / f"{p}.json").is_file()]
    if len(candidates) != 1 or candidates[0].stem not in ("experiments", "grounded"):
        raise ValueError("Expected one recovery-enabled direct report")
    data = {p.name: p.read_bytes() for p in (candidates[0], directory / "controls.json", directory / "comparison.json")}
    digests = {name: sha256(blob).hexdigest() for name, blob in data.items()}
    report, controls, comparison = map(_read, data.values())
    discovery = report["discovery"]
    current = implementation_digest()
    archive_data = (ROOT / "candidate_archive.json").read_bytes()
    archive = _read(archive_data)
    historical = discovery["shared"]["code"] != current
    if historical:
        if (archive["files"] != digests or archive["producer"] != discovery["shared"]["code"]):
            raise ValueError("Unknown or altered historical input bundle")
    elif compare_relationships(report, controls) != comparison:
        raise ValueError("Comparison does not reproduce")
    bundle, release = load_vineyard(ROOT)
    deliveries = (*bundle.deliveries, release)
    if (report["report_version"] != 2 or report["mode"] != "extraction_only"
            or report["entrypoint"] != "BeliefAwareEntityExtractor.extract"
            or discovery["profile"] != candidates[0].stem or report["prior"] != "incremental_in_memory"
            or report["world"] != bundle.world or report["language"] != bundle.language
            or not comparison["controls_passed"] or not comparison["independent_checks_passed"]
            or comparison["run_id"] != discovery["run_id"]
            or discovery["shared"]["ordered_sources"] != _receipt_digest(deliveries)
            or report["identity"]["prefix_sha256"] != _receipt_digest(deliveries[:bundle.opening_count])):
        raise ValueError("Unrecognized or failed direct cohort")
    context = report["context"]
    recovery = context["variants"]["recovery"]["cases"]
    pairs = context["variants"].get("pairs", {}).get("cases", {})
    phases = ["opening"] * bundle.opening_count + ["question", "signed_release"]
    inputs = []
    for delivery, row, phase in zip(deliveries, report["cases"], phases, strict=True):
        key = delivery.locator
        if row["delivery"] != key or row["phase"] != phase:
            raise ValueError("Source order or branch differs from original deliveries")
        inputs.append(_control(delivery.message, row["result"], context["cases"][key], recovery[key],
                               discovery["traces"][key], pairs.get(key)))
    graph = comparison["arms"]["catalogue"]["graph"]
    return Receipt(tuple(inputs), bundle.opening_count, {
        "files": digests, "producer": discovery["shared"]["code"], "replay": current,
        "archive_sha256": sha256(archive_data).hexdigest() if historical else None,
        "historical": historical, "run_id": discovery["run_id"], "original_calls": comparison["all_calls"],
        "new_dispatches": 0, "original_status": comparison["status"],
    }, {"strict": graph["reconstruction"]["strict"], "branches": graph["construction"]["readiness_by_branch"],
        "forbidden_effects": graph["construction"]["forbidden_effects"]}, report["identity"]["reviewed_labels_sha256"])

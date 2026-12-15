"""Bounded independent verification of an immutable ordered population."""
from __future__ import annotations

from dataclasses import dataclass, replace

from memorii.core.semantic_ingestion.context_prompts import (
    Verification,
    parse_verification,
    render_review,
)
from memorii.core.semantic_ingestion.context_review import validate_decisions
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_candidates import Discovery
from memorii.core.semantic_ingestion.schema_population import BusinessSchema

from .contextual_population import _verification_key
from .diagnostic_requests import DirectDiagnostic
from .discovery_session import _digest
from .population_verification import Screening
from .referent_comparison import verification_request

TYPED_STAGE = "verify_typed"


@dataclass(frozen=True)
class Page:
    start: int
    graph: Discovery
    request: DirectDiagnostic
    digest: str


@dataclass(frozen=True)
class Response:
    digest: str
    text: str


def _typed(graph: Discovery, schema: BusinessSchema) -> DirectDiagnostic:
    request = verification_request(graph)
    rows = request.observation["relationships"]
    if not isinstance(rows, list):
        raise TypeError("Expected a relationship list")
    slots = graph.catalogue.slots
    accepted = (r for r in graph.receipts if r.review_index is not None)
    for row, receipt in zip(rows, accepted, strict=True):
        owner = slots[receipt.subject - 1].proposed_type
        target = slots[receipt.object - 1].proposed_type
        if owner not in schema.objects or target not in schema.objects or owner is None:
            raise ValueError("Missing declared endpoint type")
        targets = schema.objects[owner].references.get(row["predicate"])
        if not targets or target not in targets:
            raise ValueError("Missing directed reference definition")
        row.update(subject_type=owner, object_type=target,
                   definition={"owner_type": owner, "name": row["predicate"], "targets": list(targets)})
    return replace(request, stage=TYPED_STAGE)


def prepare(graph: Discovery, *, size: int | None = None, schema: BusinessSchema | None = None) -> tuple[Page, ...]:
    """Change only batch size or only context. Rebase indices on verified source receipts."""
    if (size is None) == (schema is None) or (size is not None and (type(size) is not int or size < 1)):
        raise ValueError("Select exactly one verification treatment")
    validate_source(graph.catalogue.message, graph.combined)
    if graph.catalogue.expanded.relationships or graph.combined != graph.catalogue.project(graph.new_links):
        raise ValueError("Expected a detached population")
    parent = _verification_key(graph)
    receipts = [r for r in graph.receipts if r.review_index is not None]
    width = size or max(1, len(receipts))
    result = []
    for start in range(0, len(receipts), width):
        links = graph.new_links[start:start + width]
        local = tuple(replace(r, review_index=i) for i, r in enumerate(receipts[start:start + width], 1))
        subset = replace(graph, new_links=links, combined=graph.catalogue.project(links), receipts=local)
        req = _typed(subset, schema) if schema is not None else verification_request(subset)
        prompt = render_review(req.stage, req.observation)
        signature = _digest([parent, start, _verification_key(subset), req.stage, prompt.prompt_hash])
        result.append(Page(start, subset, req, signature))
    return tuple(result)


def screen(graph: Discovery, responses: tuple[Response, ...], *, size: int | None = None,
           schema: BusinessSchema | None = None) -> Screening:
    pages = prepare(graph, size=size, schema=schema)
    decisions = []
    for page, response in zip(pages, responses, strict=True):
        if response.digest != page.digest:
            raise ValueError("Review reply belongs to another page")
        answer = parse_verification(response.text)
        validate_decisions(answer, tuple(link.span.quote for link in page.graph.new_links))
        for decision in sorted(answer.decisions, key=lambda d: d.index):
            decisions.append(decision.model_copy(update={"index": page.start + decision.index}))
    screened = graph.screen(Verification(decisions=decisions))
    validate_source(graph.catalogue.message, screened)
    return Screening(screened, tuple(decisions))

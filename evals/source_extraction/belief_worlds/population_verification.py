"""Isolate advisory review of each bound reference in one schema population."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
from memorii.core.semantic_ingestion.context_prompts import (
    Verification,
    VerificationDecision,
    parse_verification,
    render_review,
)
from memorii.core.semantic_ingestion.context_review import validate_decisions
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_candidates import Discovery

from .discovery_session import _digest


@dataclass(frozen=True)
class ReviewUnit:
    member_id: str
    digest: str
    _wire: str = field(repr=False)

    @property
    def observation(self) -> dict[str, object]:
        """Expose a detached copy of the registered prompt's only input."""
        return json.loads(self._wire)


@dataclass(frozen=True)
class ReviewResponse:
    """The caller retains routing metadata outside the verifier's JSON."""

    member_id: str
    digest: str
    text: str = field(repr=False)


@dataclass(frozen=True)
class Screening:
    screened: ExtractionResult
    decisions: tuple[VerificationDecision, ...]


def prepare(discovery: Discovery) -> tuple[ReviewUnit, ...]:
    message = discovery.catalogue.message
    validate_source(message, discovery.combined)
    if (discovery.catalogue.expanded.relationships
            or discovery.combined != discovery.catalogue.project(discovery.new_links)):
        raise ValueError("Expected a detached population of new relationships")
    rows = discovery.observation()["relationships"]
    if not isinstance(rows, list):
        raise TypeError("Expected a list of discovery relationships")
    # Include the source envelope and all bound claims, even when only a sibling changed.
    batch = _digest(discovery.combined.model_dump(mode="json"))
    units = []
    for link, row in zip(discovery.new_links, rows, strict=True):
        prompt = render_review("verify", {"source_text": message.text, "relationships": [{**row, "index": 1}]})
        digest = _digest((batch, link.member_id, prompt.prompt_hash))
        units.append(ReviewUnit(link.member_id, digest, prompt.user))
    return tuple(units)


def screen(discovery: Discovery, responses: tuple[ReviewResponse, ...]) -> Screening:
    """Require one response per unit in original order before projecting any links."""
    units = prepare(discovery)
    if len(responses) != len(units):
        raise ValueError("Expected one review response per relationship")
    decisions = []
    for index, (unit, response) in enumerate(zip(units, responses, strict=True), 1):
        if (response.member_id, response.digest) != (unit.member_id, unit.digest):
            raise ValueError("Review response does not match the bound input")
        answer = parse_verification(response.text)
        validate_decisions(answer, (discovery.new_links[index - 1].span.quote,))
        decisions.append(answer.decisions[0].model_copy(update={"index": index}))
    screened = discovery.screen(Verification(decisions=decisions))
    return Screening(screened, tuple(decisions))

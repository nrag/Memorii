"""Review only directed gaps in a screened source-local catalogue."""
from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from memorii.core.semantic_ingestion.experiment_review import _recover_screen
from memorii.core.semantic_ingestion.relationship_pairs import missing_pairs, uncovered_directions
from memorii.core.semantic_ingestion.relationship_prompts import parse_links

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.context_dispatch import ReviewClient, TrialOutput
    from memorii.core.semantic_ingestion.relationship_candidates import Catalogue, Discovery


def review_pairs(catalogue: Catalogue, discovery: Discovery | None,
                 control: TrialOutput, client: ReviewClient) -> None:
    if discovery is not None:
        _recover_screen(discovery, control, client)
    variant = control.variants["pairs"]
    screened = control.variants["recovery"].views.get("screened")
    if screened is None or control.revoked:
        return
    slots = tuple((item.span.start, item.span.end) for item in catalogue.slots)
    variant.pairs = missing_pairs(catalogue.message, screened, slots)
    allowed = set(uncovered_directions(catalogue.message, screened, slots))
    selected = {tuple(sorted(pair)) for pair in variant.pairs}
    variant.binding_trace = catalogue.trace()
    if not variant.pairs:
        variant.attempts[0].outcome = "no_candidates"
        variant.attempts[1].outcome = "no_candidates"
        variant.binding_trace = catalogue.trace(())
        variant.rejections["links"] = ()
        variant.rejections["pairs"] = ()
        variant.views.update(combined=screened, screened=screened)
        return
    existing = {entity.member_id for entity in screened.entities}
    current = replace(catalogue, expanded=screened,
                      aliases=tuple(item for item in catalogue.aliases if item.member_id not in existing))
    observation = current.observation()
    observation["pairs"] = [{"left": left, "right": right} for left, right in variant.pairs]

    def bind(text: str) -> Discovery:
        answer = parse_links(text)
        accepted = [item for item in answer.relationships
                    if (item.subject, item.object) in allowed
                    and tuple(sorted((item.subject, item.object))) in selected]
        variant.rejections["pairs"] = ("unsolicited_or_covered",) * (len(answer.relationships) - len(accepted))
        return current.bind(answer.model_copy(update={"relationships": accepted}))

    variant.attempts[0].outcome = "unavailable"
    result = client.request(variant.attempts[0], observation, bind)
    if result is not None and not control.revoked:
        variant.screen_discovery(result, client)
        variant.binding_trace = catalogue.trace(result.receipts)

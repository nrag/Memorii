"""Independent advisory variants of one source-bound relationship catalogue."""

from __future__ import annotations

from typing import TYPE_CHECKING

from memorii.core.semantic_ingestion.context_prompts import Normalization, parse_normalization
from memorii.core.semantic_ingestion.relationship_candidates import Catalogue
from memorii.core.semantic_ingestion.relationship_guidance import (
    prepare_refinement,
    retain_suggestions,
    suggest_pairs,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.context_dispatch import ReviewClient, TrialOutput


def _reuse(catalogue: Catalogue, control: TrialOutput, variant: TrialOutput) -> None:
    variant.binding_trace = catalogue.trace()
    if "screened" not in control.views or control.binding_trace is None:
        return
    variant.reused_control = True
    for attempt in variant.attempts:
        attempt.outcome = "reused_control"
    variant.views.update(combined=control.views["combined"], screened=control.views["screened"])
    variant.binding_trace = catalogue.trace(control.binding_trace.rows)
    variant.new_links = control.new_links
    variant.rejections["links"] = control.rejections["links"]
    variant.decisions = control.decisions


def _retain(catalogue: Catalogue, control: TrialOutput, client: ReviewClient) -> None:
    variant = control.variants["retained"]
    try:
        retained = retain_suggestions(catalogue, control.suggestions)
    except ValueError:
        variant.attempts[0].outcome = "unavailable"
        variant.attempts[0].reason = "invalid_candidates"
        return
    if len(retained.slots) == len(catalogue.slots):
        _reuse(retained, control, variant)
    else:
        variant.discover_links(retained, client)


def _guide(catalogue: Catalogue, control: TrialOutput, client: ReviewClient) -> None:
    variant = control.variants["guided"]
    try:
        variant.pairs = suggest_pairs(catalogue, control.sentences)
    except ValueError:
        variant.binding_trace = catalogue.trace()
        variant.attempts[0].outcome = "unavailable"
        variant.attempts[0].reason = "syntax_unavailable"
        return
    if not variant.pairs:
        _reuse(catalogue, control, variant)
    else:
        variant.discover_links(catalogue, client)


def _refine(catalogue: Catalogue, control: TrialOutput, client: ReviewClient) -> None:
    screened = control.views.get("screened")
    if screened is None:
        return
    variant = control.variants["refined"]
    refine, verify = variant.attempts
    refine.outcome = "unavailable"
    try:
        batch = prepare_refinement(catalogue.message, screened, catalogue.hints, catalogue.aliases)
    except ValueError:
        refine.reason = "invalid_candidates"
        return
    if batch.empty:
        refine.outcome = "no_candidates"
        edit = batch.normalize(Normalization(entities=[], relationships=[]))
    else:
        edit = client.request(refine, batch.observation(), lambda text: batch.normalize(parse_normalization(text)))
        if edit is None:
            return
    variant.views.update(typed=edit.typed, normalized=edit.normalized)
    members = tuple(screened.relationships[offset].member_id for offset in edit.changed)
    variant.verify_changes(client, verify, members, edit.observation, edit.screen)


def review_variants(catalogue: Catalogue, control: TrialOutput, client: ReviewClient) -> None:
    for review in (_retain, _guide, _refine):
        if control.revoked:
            return
        review(catalogue, control, client)

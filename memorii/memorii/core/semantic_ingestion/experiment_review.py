"""Independent, detached reviews of one shared extraction and catalogue."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from memorii.core.semantic_ingestion.context_prompts import parse_verification
from memorii.core.semantic_ingestion.context_review import ReviewDecision, validate_decisions
from memorii.core.semantic_ingestion.experiment_candidates import (
    bind_frames,
    prepare_typing,
    project_links,
    recover_mentions,
)
from memorii.core.semantic_ingestion.relationship_candidates import Catalogue, Discovery
from memorii.core.semantic_ingestion.relationship_prompts import LinkReply, parse_frames, parse_project, parse_types

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
    from memorii.core.semantic_ingestion.belief_entity_discovery import DiscoveryTrace
    from memorii.core.semantic_ingestion.context_dispatch import ContextTrial, ReviewAttempt, ReviewClient, TrialOutput


def review_mentions(trial: ContextTrial, raw: ExtractionResult, trace: DiscoveryTrace) -> None:
    pending = trace.take_mentions(raw)
    if pending is None:
        return
    variant = trial.output.variants["recovery"]
    if pending.mentions is None:
        variant.rejections["mentions"] = ("duplicate_member_id",)
        return
    try:
        view, reasons = recover_mentions(trial.message, raw, pending.mentions)
    except ValueError:
        variant.rejections["mentions"] = ("invalid_candidates",)
        return
    variant.views["mentions"] = view
    variant.rejections["mentions"] = reasons


def _verify_partition(discovery: Discovery, part: slice, attempt: ReviewAttempt,
                      client: ReviewClient) -> tuple[ReviewDecision, ...] | None:
    links = discovery.new_links[part]
    accepted = tuple(row for row in discovery.receipts if row.review_index is not None)[part]
    receipts = tuple(replace(row, review_index=i) for i, row in enumerate(accepted, 1))
    subset = Discovery(discovery.catalogue, discovery.catalogue.project(links), links, receipts)

    def bind(text: str) -> tuple[ReviewDecision, ...]:
        answer = parse_verification(text)
        validate_decisions(answer, tuple(link.span.quote for link in links))
        return tuple(ReviewDecision(member_id=links[item.index - 1].member_id, verdict=item.verdict)
                     for item in answer.decisions)

    attempt.outcome = "unavailable"
    return client.request(attempt, subset.observation(), bind)


def _recover_screen(discovery: Discovery, control: TrialOutput, client: ReviewClient) -> None:
    variant = control.variants["recovery"]
    if "screened" in control.views:
        variant.reused_control = True
        variant.new_links = control.new_links
        variant.decisions = control.decisions
        variant.views["screened"] = control.views["screened"]
        for attempt in variant.attempts:
            attempt.outcome = "reused_control"
        return
    verify = control.attempts[-1]
    if not (control.new_links >= 2 and verify.dispatched and verify.outcome == "incomplete"
            and verify.reason == "max_output_tokens"):
        return
    variant.new_links = control.new_links
    midpoint = (control.new_links + 1) // 2
    completed = 0
    for attempt, part in zip(variant.attempts, (slice(midpoint), slice(midpoint, None)), strict=True):
        decisions = _verify_partition(discovery, part, attempt, client)
        if control.revoked:
            return
        if decisions is not None:
            completed += 1
            variant.decisions += decisions
    if completed:
        supported = {vote.member_id for vote in variant.decisions if vote.verdict == "supported"}
        links = tuple(row for row in discovery.new_links if row.member_id in supported)
        variant.views["screened" if completed == 2 else "partial"] = discovery.catalogue.project(links)


def _type_mentions(catalogue: Catalogue, control: TrialOutput, client: ReviewClient) -> None:
    screened = control.views.get("screened")
    if screened is None:
        return
    variant = control.variants["typing"]
    attempt, = variant.attempts
    attempt.outcome = "unavailable"
    try:
        batch = prepare_typing(catalogue, screened)
    except ValueError:
        attempt.reason = "invalid_candidates"
        return
    if batch.empty:
        attempt.outcome = "no_candidates"
        variant.views["typed"] = screened
        return
    typed = client.request(attempt, batch.observation(), lambda text: batch.apply(parse_types(text)))
    if typed is not None:
        variant.views["typed"] = typed


def _propositions(catalogue: Catalogue, variant: TrialOutput, client: ReviewClient) -> None:
    frames, project, _ = variant.attempts
    variant.binding_trace = catalogue.trace()
    if len(catalogue.slots) < 2:
        frames.outcome = "no_candidates"
        variant.rejections["frames"] = ()
    else:
        frames.outcome = "unavailable"
        bound = client.request(frames, catalogue.observation(), lambda text: bind_frames(catalogue, parse_frames(text)))
        if bound is None:
            return
        variant.frames, variant.rejections["frames"] = bound
    if not variant.frames:
        project.outcome = "no_candidates"
        variant.rejections["project"] = ()
        discovery = catalogue.bind(LinkReply(relationships=[]))
    else:
        project.outcome = "unavailable"
        observation = catalogue.observation()
        observation["frames"] = [frame.model_dump(mode="json") for frame in variant.frames]
        projected = client.request(project, observation,
                                   lambda text: project_links(catalogue, variant.frames, parse_project(text)))
        if projected is None:
            return
        discovery, variant.frame_indices, variant.rejections["project"] = projected
    variant.screen_discovery(discovery, client)


def review_experiments(catalogue: Catalogue, discovery: Discovery | None,
                       control: TrialOutput, client: ReviewClient) -> None:
    if discovery is not None:
        _recover_screen(discovery, control, client)
    if not control.revoked:
        _type_mentions(catalogue, control, client)
    if not control.revoked:
        _propositions(catalogue, control.variants["propositions"], client)

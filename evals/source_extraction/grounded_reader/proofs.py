"""One proof at a time, over an immutable packet. No scoring or transport inputs."""

from __future__ import annotations

from collections.abc import Sequence

from memorii.core.retrieval.evidence_selection import tokens

from .models import (
    Continuity,
    Judgment,
    Observation,
    Opposition,
    Passage,
    Review,
    Route,
    Step,
    Verdict,
)


class InvalidProof(ValueError):
    """Claim-local failure after a valid transport batch."""


def bind(steps: Sequence[Step], packet: Observation) -> tuple[Passage, ...]:
    texts = {m.source_id: m.text.encode() for m in packet.messages}
    result: list[Passage] = []
    for step in steps:
        if step.source not in texts or not step.quote.strip() or not step.premise.strip():
            raise InvalidProof("missing_evidence")
        text = texts[step.source]
        quote = step.quote.encode()
        start = text.find(quote)
        if start < 0 or text.find(quote, start + 1) >= 0:
            raise InvalidProof("nonunique_quote")
        end = start + len(quote)
        if any(p.source == step.source and p.start < end and start < p.end for p in result):
            raise InvalidProof("overlapping_passages")
        result.append(Passage(source=step.source, quote=step.quote, premise=step.premise, start=start, end=end))
    if not result:
        raise InvalidProof("missing_chain")
    return tuple(result)


def judgment(
    before: Judgment,
    evidence: Sequence[Step],
    packet: Observation,
    verdict: Verdict,
    explanation: str,
    gap: str = "",
) -> Judgment:
    if not explanation.strip() or (verdict == "unresolved") != bool(gap.strip()):
        raise InvalidProof("inconsistent_explanation")
    passages = bind(evidence, packet)
    return Judgment(
        ordinal=before.ordinal, statement=before.statement, part=before.part,
        verdict=verdict, explanation=explanation, gap=gap,
        passages=passages, sources=tuple(dict.fromkeys(p.source for p in passages)),
    )


def flag(claim: Judgment, packet: Observation, removed: tuple[str, ...]) -> bool:
    if claim.verdict == "unresolved" or not claim.passages or removed:
        return True
    ids = set(claim.sources)
    if any(set(c.sources) == ids and c.verdict != claim.verdict for c in packet.claims):
        return True
    if claim.verdict != "supports":
        return False
    latest = next(m.source_id for m in reversed(packet.messages) if m.source_id in ids)
    replies = {link.from_id for link in packet.links if link.kind == "reply" and link.to_id == latest}
    return any(
        m.source_id in replies - ids and tokens(m.text) & tokens(claim.statement)
        for m in packet.messages
    )


def review(old: Judgment, row: Review, packet: Observation, flagged: bool) -> Judgment:
    proposal = judgment(old, row.evidence, packet, row.verdict, row.explanation, row.gap)
    if not old.passages or not set(proposal.sources) <= set(old.sources):
        raise InvalidProof("outside_chain")
    if old.verdict != "unresolved" and row.verdict != old.verdict and set(proposal.sources) != set(old.sources):
        raise InvalidProof("partial_rebuttal")
    if not flagged:
        covered = all(
            any(p.source == s.source and p.start <= s.start and s.end <= p.end for p in proposal.passages)
            for s in old.passages
        )
        # An unchanged verdict may still identify a conflict in the draft's rationale.
        if row.verdict == old.verdict:
            eligible = row.draft_implies not in ("unclear", old.verdict)
        else:
            eligible = row.verdict != "unresolved" and row.draft_implies == row.verdict
        if not eligible or set(proposal.sources) != set(old.sources) or not covered:
            raise InvalidProof("incidental_disagreement")
    return proposal


def continuity(old: Judgment, row: Continuity, packet: Observation) -> Judgment | None:
    if not row.explanation.strip():
        raise InvalidProof("missing_explanation")
    if row.result in ("irrelevant", "uncertain"):
        if row.steps or row.current_source is not None:
            raise InvalidProof("inconsistent_skip")
        return None
    proposal = judgment(
        old, row.steps, packet, "supports" if row.result == "matches" else "contradicts", row.explanation,
    )
    if not set(old.sources) <= set(proposal.sources):
        raise InvalidProof("lost_support")
    if len(proposal.sources) < 2 or proposal.sources != tuple(
        m.source_id for m in packet.messages if m.source_id in proposal.sources
    ):
        raise InvalidProof("delivery_order")

    visited: set[str] = set()
    active: set[str] = set()
    qualified = False
    previous = None
    latest = None
    for step in row.steps:
        transition = step.source, step.parent, step.effect
        if transition == previous:
            continue
        if step.source in visited:
            raise InvalidProof("conflicting_transition")
        if not visited:
            if step.effect != "origin" or step.parent is not None:
                raise InvalidProof("missing_origin")
        elif step.effect == "origin" or step.parent is None or step.parent not in active:
            raise InvalidProof("inactive_parent")
        elif step.effect in ("replaces", "revises"):
            active.remove(step.parent)
        visited.add(step.source)
        previous = transition
        if step.effect not in ("origin", "establishes"):
            qualified = True
        if step.effect != "distinguishes":
            active.add(step.source)
            latest = step.source
    if not qualified:
        raise InvalidProof("no_identity_link")
    if latest == proposal.sources[0] or latest != row.current_source:
        raise InvalidProof("stale_current")
    return proposal


def opposition(old: Judgment, row: Opposition, packet: Observation) -> Judgment:
    verdict: Verdict = "unresolved"
    if row.affirmative != row.negative:
        verdict = "supports" if row.affirmative == "proven" else "contradicts"
    proposal = judgment(old, row.evidence, packet, verdict, row.explanation, row.gap)
    if set(proposal.sources) != set(old.sources):
        raise InvalidProof("changed_chain")
    return proposal


def resolve(
    old: Judgment, route: Route, path: Judgment | None, challenge: Judgment | None,
) -> tuple[Judgment, str]:
    if route.locked:
        return old, "locked_clock"
    offers = [item for item in (path, challenge) if item is not None]
    if not offers:
        return old, "no_proposal"
    if any(not set(old.sources) <= set(item.sources) for item in offers):
        return old, "lost_support"
    outcomes = {item.verdict for item in offers}
    definite = outcomes - {"unresolved"}
    if len(definite) > 1:
        return old, "conflicting_proofs"
    target = next(iter(definite), "unresolved")
    if target == old.verdict:
        return old, "unchanged"
    supporting = [item for item in offers if item.verdict == target]
    # Continuity is first, regardless of the arrival order of responses.
    best = min(supporting, key=lambda item: len(item.sources))
    corroborated = len(supporting) == 2 or route.corroboration == target
    if not corroborated:
        if target == "unresolved":
            if not route.proof_gap:
                return old, "unsupported_downgrade"
        elif old.verdict != "unresolved":
            return old, "unsupported_reversal"
        elif len(outcomes) > 1 or (best is challenge and route.proof_gap):
            return old, "insufficient_resolution"
    return best, "continuity" if best is path else "opposition"


def unsupported(old: Judgment, reason: str) -> Judgment:
    return Judgment(
        ordinal=old.ordinal, part=old.part, statement=old.statement, verdict="unresolved",
        explanation=reason, gap=reason, passages=old.passages,
        sources=tuple(dict.fromkeys(p.source for p in old.passages)),
    )

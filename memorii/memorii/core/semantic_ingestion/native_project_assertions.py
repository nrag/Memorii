"""Deterministic, local-only extraction from exact native user statements."""

from __future__ import annotations

import re

from memorii.core.semantic_ingestion.contracts import (
    ProviderCorrection,
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)

NATIVE_PROJECT_ASSERTION_PARSER = "memorii.native.local-project-assertions.v1"

# An identifier is one project label followed by its numeric code. Restricting
# the first expression avoids consuming modal or reported clauses as a name.
_PROJECT = r"[A-Z][A-Za-z0-9_-]{0,63} [0-9]{1,16}"
_PERSON = r"[A-Z][A-Za-z'-]{0,63}(?: [A-Z][A-Za-z'-]{0,63}){0,3}"
_OWNER = rf"(?P<project>{_PROJECT}) project owner is (?P<owner>{_PERSON})\."
_ASSERTION = re.compile(_OWNER)
_CORRECTION = re.compile(
    rf"(?P<previous>{_OWNER})"
    rf"(?P<replacement> Correction: (?P<replacement_project>{_PROJECT})"
    rf" project owner is (?P<replacement_owner>{_PERSON})\.)",
)


def _fact(
    project: str, owner: str, quote: str, *, prefix: str,
) -> tuple[tuple[ProviderMention, ProviderMention], ProviderFact]:
    project_id = prefix + "project"
    owner_id = prefix + "owner"
    return (
        (
            ProviderMention(
                local_id=project_id, mention_quote=project, mention_context_quote=quote, proposed_type="ProjectId",
            ),
            ProviderMention(
                local_id=owner_id, mention_quote=owner, mention_context_quote=quote, proposed_type="PersonName",
            ),
        ),
        ProviderFact(
            local_id=prefix + "claim", predicate_id="project_owner", subject_entity_ref=project_id,
            object=ProviderEntityObject(entity_ref=owner_id), assertion_quote=quote,
            predicate_anchor_quote="owner", polarity="positive", commitment="asserted",
        ),
    )


def propose_native_project_assertion(text: str) -> tuple[ProviderSemanticProposal, str] | None:
    """Return an exact quote and a typed proposal, or abstain."""
    match = _ASSERTION.fullmatch(text)
    if match is not None:
        mentions, fact = _fact(match["project"], match["owner"], text, prefix="")
        return ProviderSemanticProposal(mentions=mentions, facts=(fact,), abstained=False), text

    correction = _CORRECTION.fullmatch(text)
    if (
        correction is None or correction["project"] != correction["replacement_project"]
        or correction["owner"] == correction["replacement_owner"]
    ):
        return None
    previous_mentions, previous = _fact(
        correction["project"], correction["owner"], correction["previous"], prefix="previous-",
    )
    quote = correction["replacement"]
    replacement_mentions, replacement = _fact(
        correction["replacement_project"], correction["replacement_owner"], quote, prefix="replacement-",
    )
    proposal = ProviderSemanticProposal(
        mentions=previous_mentions + replacement_mentions,
        corrections=(ProviderCorrection(
            local_id="correct-project-owner", corrected_fact=previous, replacement_fact=replacement,
            assertion_quote=quote, correction_anchor_quote="Correction",
        ),),
        abstained=False,
    )
    return proposal, quote

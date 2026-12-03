"""Executable vocabulary for direct agent-local relation edits."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

LearnedRelationId = Literal["mentors", "job_shadows"]

JOB_SHADOWING_WITHHELD_PAIRS = (("Quinn", "Sasha"), ("Taylor", "Winter"))
_WITHHELD_PAIR_KEYS = frozenset(
    frozenset(name.casefold() for name in pair) for pair in JOB_SHADOWING_WITHHELD_PAIRS
)


def is_withheld_job_shadowing_pair(roles: tuple[str, str]) -> bool:
    return frozenset(name.casefold() for name in roles) in _WITHHELD_PAIR_KEYS


@dataclass(frozen=True)
class RegisteredLearnedRelation:
    relation_id: LearnedRelationId
    anchor: str
    definition: str


LEARNED_RELATIONS = (
    RegisteredLearnedRelation("mentors", "mentors", "A person mentors another person."),
    RegisteredLearnedRelation("job_shadows", "job-shadows", "A person observes another person's work through job shadowing."),
)

_NAME = r"[A-Z][A-Za-z'-]{0,63}"


def registered_learned_relation(relation_id: str) -> RegisteredLearnedRelation | None:
    return next((relation for relation in LEARNED_RELATIONS if relation.relation_id == relation_id), None)


def direct_learned_relation_roles(
    text: str, *, relation: RegisteredLearnedRelation,
) -> tuple[str, str] | None:
    """Return exactly the two ordered roles in the registered assertion."""
    match = re.fullmatch(rf"({_NAME}) {re.escape(relation.anchor)} ({_NAME})\.", text)
    if match is None:
        return None
    subject, object_name = match.groups()
    if relation.relation_id == "job_shadows" and subject.casefold() == object_name.casefold():
        return None
    return subject, object_name

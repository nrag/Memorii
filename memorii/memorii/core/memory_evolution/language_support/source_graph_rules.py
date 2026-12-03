"""Contracts for closed language-pack source extraction frames."""

import re
from dataclasses import dataclass, field
from typing import Literal

SourceEntityKind = Literal[
    "person", "project", "organization", "team", "service", "document", "event", "time_expression"
]
EventState = Literal["planned", "completed"]
SourcePredicate = Literal[
    "owner", "reviewer", "operator", "depends_on", "member_of", "applies_to", "assigned_to",
    "performed_by", "counterparty", "target", "deadline", "scheduled_for", "occurred_at", "issued_by", "issued_on",
]


@dataclass(frozen=True)
class Frame:
    pattern: str
    roles: tuple[tuple[str, SourceEntityKind], ...]
    relationships: tuple[tuple[SourcePredicate, str, str], ...] = ()
    event_state: EventState | None = None
    fragment: bool = False
    regex: re.Pattern[str] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        compiled = re.compile(self.pattern)
        roles = dict(self.roles)
        if len(roles) != len(self.roles) or not roles.keys() <= compiled.groupindex.keys():
            raise ValueError("Source frame roles must name unique regex groups")
        if self.fragment and self.relationships:
            raise ValueError("Fragment frames can only propose entity mentions")
        if any(subject not in roles or obj not in roles for _, subject, obj in self.relationships):
            raise ValueError("Source frame relationship endpoints must name roles")
        object.__setattr__(self, "regex", compiled)

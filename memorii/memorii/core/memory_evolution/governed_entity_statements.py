"""Exact participant statements accepted by the governed entity profile."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from memorii.core.memory_evolution.directory_source import (
    HostObservedSourceV1,
    OwnershipSubjectMentionV1,
    VerifiedOwnershipSource,
    is_ownership_person_name,
)


@dataclass(frozen=True)
class GovernedEntityStatement:
    predicate_id: Literal["entity_type", "service_owner", "split_from"]
    assertion: str
    anchor: str
    subject: OwnershipSubjectMentionV1
    subject_context: str
    object_text: str
    object_mention: OwnershipSubjectMentionV1 | None = None
    alias: tuple[str, int, int] | None = None


def governed_entity_statements(source: VerifiedOwnershipSource) -> tuple[GovernedEntityStatement, ...]:
    """Read only direct definitions and relations in authenticated source bytes."""
    proof, text = source.proof, source.text
    if (
        not isinstance(proof, HostObservedSourceV1)
        or proof.kind != "participant_assertion"
        or not proof.subject.matches(text)
    ):
        return ()
    primary = proof.subject
    if primary.subject.kind == "project":
        alias = _project_alias(text, primary)
        if alias is None:
            return ()
        return (GovernedEntityStatement("entity_type", text, "project", primary, text, "project", alias=alias),)

    head, separator, tail = text.partition(". ")
    if not separator or primary.start != 0 or head not in (
        f"{primary.quote} is a service",
        f"{primary.quote} is a separate internal platform service",
    ):
        return ()
    definition = f"{head}."
    statements = [GovernedEntityStatement("entity_type", definition, "service", primary, definition, "service")]
    parent = proof.split_from_project
    if parent is not None:
        line = f"{primary.quote} was split from {parent.quote}. "
        parent_start = len(definition) + 1 + len(primary.quote) + len(" was split from ")
        if not tail.startswith(line) or parent.start != parent_start or not parent.matches(text):
            return ()
        tail = tail[len(line):]
        statements.append(GovernedEntityStatement(
            "split_from", line.rstrip(), "was split from", primary, definition, parent.quote, object_mention=parent,
        ))
    owner, owner_separator, remainder = tail.partition(" owns ")
    if not owner_separator or remainder != f"{primary.quote}." or not is_ownership_person_name(owner):
        return ()
    statements.append(GovernedEntityStatement("service_owner", tail, "owns", primary, definition, owner))
    return tuple(statements)


def _project_alias(text: str, subject: OwnershipSubjectMentionV1) -> tuple[str, int, int] | None:
    before, after = text[:subject.start], text[subject.end:]
    if before == "" and after.startswith(" is a project also called ") and after.endswith("."):
        start = subject.end + len(" is a project also called ")
        end = len(text) - 1
    elif before == "The " and after.startswith(" project is also known as ") and after.endswith("."):
        start = subject.end + len(" project is also known as ")
        end = len(text) - 1
    elif before.endswith(" is an alias for the ") and after == " project.":
        start = 0
        end = len(before) - len(" is an alias for the ")
    else:
        return None
    alias = text[start:end]
    if not alias or alias != alias.strip() or any(character in alias for character in ".!?;\r\n"):
        return None
    return alias, start, end

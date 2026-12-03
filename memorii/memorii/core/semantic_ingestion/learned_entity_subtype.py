"""Closed installed subtype capability and its source grounding."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.semantic_ingestion.contracts import ProviderEntityObject, ProviderSemanticProposal, contract_digest
from memorii.core.semantic_ingestion.coverage_observation import CoverageSourceSpan
from memorii.core.semantic_ingestion.default_catalog_corpus import load_default_catalog_acceptance_corpus


class EntitySubtypeDeclaration(BaseModel):
    """The installed direct StaffEngineer classification of a Person."""

    type_id: Literal["StaffEngineer"] = "StaffEngineer"
    parent_type_id: Literal["Person"] = "Person"
    description: Literal["A person explicitly identified as a staff engineer."] = (
        "A person explicitly identified as a staff engineer."
    )
    aliases: tuple[Literal["staff engineer"], Literal["staff-level engineer"]] = Field(
        default=("staff engineer", "staff-level engineer"), strict=False,
    )
    identity_policy_id: Literal["introduced"] = "introduced"
    fact_scope: Literal["personal"] = "personal"
    evidence_rule_id: Literal["direct_reporting_subject_title"] = "direct_reporting_subject_title"

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class LearnedEntitySubtypeAuthoringRequest(BaseModel):
    parent_version_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    entity_type: EntitySubtypeDeclaration
    source_id: str = Field(min_length=1)
    source_span: CoverageSourceSpan

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


@lru_cache(maxsize=1)
def subtype_registry_digest(subtype: EntitySubtypeDeclaration) -> str:
    # The installed grammar has one closed declaration. Its aliases and ID
    # are fixed, unique, and checked against the independently packaged base.
    corpus = load_default_catalog_acceptance_corpus()
    reserved = {item.type_id.casefold() for item in corpus.entity_types}
    reserved.update(item.relation_id.casefold() for item in corpus.rows)
    if any(key.casefold() in reserved for key in (subtype.type_id, *subtype.aliases)):
        raise ValueError("learned entity declaration collides with the packaged catalog")
    declarations = sorted(
        [item.model_dump(mode="json") for item in corpus.entity_types] + [subtype.model_dump(mode="json")],
        key=lambda item: item["type_id"],
    )
    return contract_digest(
        b"memorii.learned-ontology.entity-type-registry.v1",
        {"declarations": tuple(declarations)},
    )


@dataclass(frozen=True)
class SubtypeReportingAssertion:
    subject: str
    object: str
    has_subtype_title: bool


_REPORTING_ASSERTION = re.compile(
    r"(?:(Staff engineer|Staff-level engineer) )?([A-Z][a-z]+) reports to ([A-Z][a-z]+)\.",
)


def direct_subtype_reporting_assertion(text: str) -> SubtypeReportingAssertion | None:
    match = _REPORTING_ASSERTION.fullmatch(text)
    if match is None:
        return None
    title, subject, object_name = match.groups()
    if subject == object_name:
        return None
    return SubtypeReportingAssertion(subject, object_name, title is not None)


SUBTYPE_WITHHELD_SUBJECTS = frozenset({"Quinn", "Taylor", "Robin", "Morgan"})


def grounded_subtype_subject(text: str, proposal: ProviderSemanticProposal) -> bool:
    match = direct_subtype_reporting_assertion(text)
    if match is None or not match.has_subtype_title or proposal.abstained or len(proposal.facts) != 1:
        return False
    if proposal.corrections or proposal.retractions or proposal.action_states or proposal.identity_operations:
        return False
    fact = proposal.facts[0]
    if (
        fact.predicate_id != "reports_to" or fact.assertion_quote != text
        or fact.predicate_anchor_quote != "reports to" or fact.polarity != "positive"
        or fact.commitment != "asserted" or fact.attributed_to_entity_ref is not None
        or not isinstance(fact.object, ProviderEntityObject)
    ):
        return False
    roles = {mention.local_id: mention for mention in proposal.mentions}
    if len(roles) != len(proposal.mentions) or len(roles) != 2:
        return False
    subject = roles.get(fact.subject_entity_ref)
    object_name = roles.get(fact.object.entity_ref)
    return (
        subject is not None and subject.proposed_type == "Person"
        and subject.mention_quote == match.subject and subject.mention_context_quote == text
        and object_name is not None and object_name.proposed_type == "Person"
        and object_name.mention_quote == match.object and object_name.mention_context_quote == text
    )

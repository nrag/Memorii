"""Choose literal witnesses for distinct, provisional directed object fields."""
from __future__ import annotations

from dataclasses import replace

from memorii.core.semantic_ingestion.mention_grouping import MentionGrouping
from memorii.core.semantic_ingestion.proposition_mapping import Proposition
from memorii.core.semantic_ingestion.referent_fields import FieldExamination
from memorii.core.semantic_ingestion.relationship_prompts import (
    MentionGroupingReply,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import SchemaPopulation

from .diagnostic_requests import Result
from .object_population import missing_pages
from .population_binding import _accepted
from .proposition_fields import PropositionFields


def select(compiler: SchemaPopulation, propositions: tuple[Proposition, ...], groups: MentionGroupingReply,
           joint: PopulationReply, bound: Result, audit: dict) -> PropositionFields:
    """Collapse questions only. Aliases never replace endpoints in a claim or its evidence."""
    MentionGrouping(compiler.message, compiler.mentions).bind(groups.model_dump_json())
    if bound.discovery is None or bound.discovery.catalogue != compiler._empty().catalogue:
        raise ValueError("Expected a bound result for this source and catalogue")
    aliases = {a: g.representative for g in groups.groups for a in g.aliases}

    def identity(owner: int, slot: int, target: int) -> tuple[int, int, int]:
        return aliases.get(owner, owner), slot, aliases.get(target, target)

    accepted = _accepted(bound)
    occupied = {identity(r.owner, r.slot, r.target) for i, r in enumerate(joint.references, 1)
                if ("reference", i) in accepted}
    local = PropositionFields.prepare(compiler, propositions, missing_pages(compiler, joint, bound))
    choices: dict[tuple[int, int, int], list[tuple[int, int, int]]] = {}
    self_pairs = covered = 0
    for page in local.pages:
        for q in page.questions:
            for target in q.targets:
                key = identity(q.owner, q.slot, target)
                if key[0] == key[2]:
                    self_pairs += 1
                elif key in occupied:
                    covered += 1
                else:
                    choices.setdefault(key, []).append((q.owner, q.slot, target))

    # Prefer existing representatives, then catalogue order. Only pairs with a shared
    # proposition are eligible, so an alias can be the only faithful witness.
    def rank(pair: tuple[int, int, int]) -> tuple[int, int, int]:
        owner, _, target = pair
        return int(owner in aliases) + int(target in aliases), owner, target

    chosen = {key: min(options, key=rank) for key, options in choices.items()}
    keep = set(chosen.values())
    questions = []
    for page in local.pages:
        for q in page.questions:
            targets = tuple(t for t in q.targets if (q.owner, q.slot, t) in keep)
            if targets:
                questions.append(replace(q, targets=targets))
    selected = PropositionFields.prepare(compiler, propositions, [FieldExamination(compiler, tuple(questions))])
    audit.update(objects=len(compiler.mentions) - len(aliases), aliases=len(aliases),
                 eligible=local.audit["targets_after"], self_pairs=self_pairs, already_bound=covered,
                 redundant=sum(len(v) - 1 for v in choices.values()), selected=len(keep),
                 alias_witnesses=sum(k != v for k, v in chosen.items()),
                 witnesses=[{"identity": list(k), "literal": list(v)} for k, v in chosen.items()])
    if len(keep) != selected.audit["targets_after"]:
        raise ValueError("Lost a literal witness during repagination")
    return selected

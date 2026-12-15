"""Ask only about absent directions. Eligible fields and endpoints come from the input contract."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass

from memorii.core.semantic_ingestion.context_prompts import _decode
from memorii.core.semantic_ingestion.relationship_prompts import (
    PAIR_LIMIT,
    CompletionReference,
    CompletionReply,
    FieldReference,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

from .diagnostic_requests import DirectDiagnostic, Result
from .population_binding import _compiler, bind_pair
from .population_diagnostics import _rebind
from .population_replay import _restore

STAGE = "complete_links"


@dataclass(frozen=True)
class Pair:
    owner: int
    target: int
    slots: tuple[int, ...]


def _clauses(text: str, hints: list[dict]) -> list[tuple[int, int, int]]:
    """Read only token coordinates and scope membership from the pinned syntax receipt."""
    tokens = []
    clause = 0
    for sentence in hints:
        members: dict[int, int] = {}
        for scope in sentence["scopes"]:
            clause += 1
            ranges = scope.split(" covers ", 1)[1].split(" ", 1)[0]
            for group in ranges.split(","):
                first, _, last = group.partition("-")
                for token in range(int(first), int(last or first) + 1):
                    members[token] = clause
        for word in sentence["words"]:
            coordinates, literal = word.split(" ", 1)
            token_id, offsets = coordinates.split("@")
            lo, hi = map(int, offsets.split(":"))
            if not 0 <= lo < hi <= len(text) or json.JSONDecoder().raw_decode(literal)[0] != text[lo:hi]:
                raise ValueError("Syntax token differs from the source")
            tokens.append((lo, hi, members.get(int(token_id), 0)))
    return tokens


def _pages(compiler: SchemaPopulation, seed: PopulationReply, control: Result,
           hints: list[dict]) -> tuple[tuple[Pair, ...], ...]:
    tokens = _clauses(compiler.message.text, hints)
    scopes = {}
    for i, e in enumerate(control.view.entities, 1):
        scopes[i] = {c for lo, hi, c in tokens if c and lo < e.span.end and hi > e.span.start}
    allowed: dict[tuple[str, str], list[int]] = defaultdict(list)
    for slot, field in enumerate(compiler.fields, 1):
        for label in field.targets:
            allowed[field.owner_type, label].append(slot)
    covered = {(r.owner, r.target) for r in seed.references}
    groups: dict[tuple[int, int], list[Pair]] = defaultdict(list)
    for owner, src in enumerate(compiler.mentions, 1):
        for target, dst in enumerate(compiler.mentions, 1):
            if owner == target or (owner, target) in covered or src.label is None or dst.label is None:
                continue
            slots = allowed.get((src.label, dst.label))
            if slots:
                # Syntax controls ordering only. Cross-clause alternatives remain eligible.
                common = scopes[owner] & scopes[target]
                groups[min(common or scopes[owner], default=0), owner].append(Pair(owner, target, tuple(slots)))
    pages: list[list[Pair]] = []
    for key in sorted(groups):
        group = groups[key]
        group.sort(key=lambda p: (not (scopes[p.owner] & scopes[p.target]), abs(p.target - p.owner), p.target))
        for offset in range(0, len(group), PAIR_LIMIT):
            block = group[offset:offset + PAIR_LIMIT]
            if not pages or len(pages[-1]) + len(block) > PAIR_LIMIT:
                pages.append([])
            pages[-1].extend(block)
    return tuple(tuple(page) for page in pages)


@dataclass(frozen=True)
class Completion:
    request: DirectDiagnostic
    schema: BusinessSchema
    compiler: SchemaPopulation
    control: Result
    seed: PopulationReply
    pages: tuple[tuple[Pair, ...], ...]

    @classmethod
    def prepare(cls, request: DirectDiagnostic, schema: BusinessSchema, control: Result,
                hints: list[dict]) -> Completion:
        compiler = _compiler(request, schema)
        seed = _restore(compiler, control.view, control.details["properties"])
        replay = _rebind(request, seed)
        if replay.view != control.view or replay.details["properties"] != control.details["properties"]:
            raise ValueError("Cannot reproduce the control on these occurrences")
        return cls(request, schema, compiler, control, seed, _pages(compiler, seed, control, hints))

    def diagnostic(self, ordinal: int) -> DirectDiagnostic:
        page = self.pages[ordinal]
        observation = {
            "source_text": self.request.message.text,
            "mentions": self.compiler.observation()["mentions"],
            "pairs": [{"index": i, "owner": pair.owner, "target": pair.target,
                       "fields": [{"slot": s, "name": self.compiler.fields[s-1].name} for s in pair.slots]}
                      for i, pair in enumerate(page, 1)],
        }

        def bind(text: str) -> Result:
            answer = CompletionReply.model_validate(_decode(text))
            ids = [r.pair for r in answer.references] + answer.abstain
            if sorted(ids) != list(range(1, len(page) + 1)):
                raise ValueError("Expected one decision per offered direction")
            refs = []
            for choice in sorted(answer.references, key=lambda r: r.pair):
                pair = page[choice.pair-1]
                if choice.slot not in pair.slots:
                    raise ValueError("Field not offered for this pair")
                refs.append(FieldReference(owner=pair.owner, target=pair.target,
                                           **choice.model_dump(exclude={"pair"})))
            reply = PopulationReply(references=refs, values=[])
            _, expanded, audit = bind_pair(self.request, self.schema, reply.model_dump_json())
            return Result(expanded.view, expanded.discovery, {
                **expanded.details, "answer": answer.model_dump(mode="json"), "repair": audit,
            })

        return DirectDiagnostic(self.request.message, STAGE, observation, bind)

    def archived_choices(self, ordinal: int, previous: PopulationReply) -> CompletionReply:
        """Offline proxy only. Earlier, already bound proposals cannot adjudicate other pairs."""
        selected, abstain = [], []
        for i, pair in enumerate(self.pages[ordinal], 1):
            match = [r for r in previous.references if (r.owner, r.target) == (pair.owner, pair.target)
                     and r.slot in pair.slots]
            if len(match) == 1:
                selected.append(CompletionReference(pair=i, **match[0].model_dump(exclude={"owner", "target"})))
            else:
                abstain.append(i)
        return CompletionReply(references=selected, abstain=abstain)

    def merge(self, results: list[Result]) -> Result:
        """Rebind the append-only union. Preserve all original member identities and values."""
        added = []
        for i, (page, result) in enumerate(zip(self.pages, results, strict=True)):
            if result.view.source != self.control.view.source or result.view.entities != self.control.view.entities:
                raise ValueError("Completion belongs to another source or catalogue")
            rows = _restore(self.compiler, result.view, result.details["properties"])
            allowed = {(p.owner, p.target): p.slots for p in page}
            for row in rows.references:
                if row.slot not in allowed.pop((row.owner, row.target), ()):
                    raise ValueError(f"Unexpected completion on page {i+1}")
                added.append(row)
        merged = _rebind(self.request, PopulationReply(
            references=[*self.seed.references, *added], values=self.seed.values))
        if (merged.view.relationships[:len(self.seed.references)] != self.control.view.relationships
                or merged.view.entities != self.control.view.entities
                or merged.details["properties"] != self.control.details["properties"]):
            raise ValueError("Completion changed an existing proposal")
        return merged

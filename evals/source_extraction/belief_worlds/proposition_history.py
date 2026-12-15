"""Read candidate history without treating a shared spelling as a shared identity."""
from __future__ import annotations

from dataclasses import dataclass, replace

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
)
from memorii.core.semantic_ingestion.participant_typing import _view
from memorii.core.semantic_ingestion.proposition_mapping import PriorCandidate
from memorii.core.semantic_ingestion.relationship_evidence import contains

from .diagnostic_history import Prefix
from .discovery_session import _digest
from .proposition_archive import Inputs


@dataclass(frozen=True)
class Candidate:
    source: str
    position: int
    hint: PriorCandidate


@dataclass(frozen=True)
class History:
    prefix: Prefix
    # Advisory cross-source edges. They never replace a mention or authorize an assertion.
    suggestions: tuple[tuple[str, int, str, int], ...] = ()

    def fork(self) -> History:
        return replace(self, prefix=self.prefix.fork())

    def receipt(self) -> dict:
        return {**self.prefix.receipt(), "suggested_identities": len(self.suggestions),
                "suggestions_digest": _digest(self.suggestions)}

    def query(self, message: SourceMessage, labels: set[str | None]) -> tuple[int, tuple[Candidate, ...]]:
        graph = self.prefix.graph
        if graph is None:
            raise ValueError("Reviewed history is not a source of candidates")
        header = self.prefix.query(message)
        speaker = header["speaker"]
        if type(speaker) is not int:
            raise ValueError("Invalid speaker index")
        visible = {v["surface"] for v in graph.lookup(message)}
        candidates: list[Candidate] = []
        # Keep repeated and ambiguous occurrences distinct, including different speakers.
        for source, frame in reversed(list(zip(self.prefix.past, self.prefix.frames, strict=True))):
            for i, item in enumerate(frame["mentions"], 1):
                if item["label"] not in labels or not item["label"]:
                    continue
                predicates = tuple(dict.fromkeys(
                    r["predicate"] for r in frame["relationships"] if i in (r["subject"], r["object"])
                ))[:12]
                candidates.append(Candidate(source.source_id, i, PriorCandidate(
                    item["quote"], item["label"], frame["speaker"], predicates)))
        # Prioritize literal witnesses and their surrounding occurrences. No free-text retrieval.
        linked = {(s, i) for s, i, _, _ in self.suggestions} | {(s, i) for _, _, s, i in self.suggestions}
        candidates.sort(key=lambda c: (c.hint.quote not in visible, (c.source, c.position) not in linked,
                                       not c.hint.predicates, c.hint.speaker != speaker))
        return speaker, tuple(candidates[:64])

    def advance(self, message: SourceMessage, result: ExtractionResult, prior: tuple[Candidate, ...],
                matches: tuple[tuple[int, int], ...]) -> History:
        prefix = self.prefix.predicted(message, result)
        sources = {m.source_id for m in self.prefix.past}
        links = []
        for local, number in matches:
            if not (1 <= local <= len(result.entities) and 1 <= number <= len(prior)):
                raise ValueError("Identity outside the candidate view")
            item = prior[number - 1]
            if item.source not in sources or item.hint.label != result.entities[local - 1].proposed_type:
                raise ValueError("Identity cannot leave its prior view")
            links.append((message.source_id, local, item.source, item.position))
        return History(prefix, (*self.suggestions, *links))


def refine(inputs: Inputs, prior: tuple[Candidate, ...]) -> ExtractionResult:
    """Reconcile independent participant spans without names, class lists or parsing rules."""
    message = inputs.original.message
    primary = {(e.span, e.proposed_type) for e in inputs.alternatives.baseline.entities}
    alternate = {(e.span, e.proposed_type) for e in inputs.alternatives.alternate.entities}
    known = {(p.hint.quote, p.hint.label) for p in prior}
    agreement = primary & alternate
    supported = {(s, t) for s, t in primary | alternate
                 if t and ((s, t) in agreement or (s.quote, t) in known)}
    originals = {e.span: e.proposed_type for e in inputs.selected.entities}
    kept = {}
    for span, label in originals.items():
        if label is None:
            continue
        options = [s for s, t in supported if label == t and contains(span, s)
                   and originals.get(s, label) == label]
        # Never choose between distinct nested participants or overwrite an existing type.
        chosen = options[0] if len(options) == 1 else span
        kept[chosen] = label
    participants = [s for p in inputs.propositions for s, _ in p.participants]
    for span in sorted(participants, key=lambda p: (p.start, p.end)):
        choices = {t for s, t in supported if span == s}
        if len(kept) < 64 and span not in kept and len(choices) == 1:
            kept[span] = next(iter(choices))
    return _view(message, kept)

"""Branch-local views for the reviewed and self-generated graph interventions."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field, replace

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
)
from memorii.core.semantic_ingestion.grounded_candidates import validate_source

from .diagnostic_inputs import Reviewed
from .discovery_session import _digest
from .provisional import ProvisionalGraph


@dataclass(frozen=True)
class Prefix:
    """One graph per arm. Expose local indices, never review or source identifiers."""

    scope: str
    allowed: dict[str, SourceMessage]
    graph: ProvisionalGraph | None
    past: tuple[SourceMessage, ...] = ()
    frames: tuple[dict, ...] = ()
    referents: dict[str, int] = field(default_factory=dict)

    @classmethod
    def empty(cls, messages: dict[str, SourceMessage], *, reviewed: bool) -> Prefix:
        scope, = {m.scope for m in messages.values()}
        allowed = dict(messages)
        graph = None if reviewed else ProvisionalGraph(scope, lambda m: allowed.get(m.source_id) == m)
        return cls(scope, allowed, graph)

    def fork(self) -> Prefix:
        return replace(self, graph=self.graph.fork() if self.graph is not None else None)

    def _check(self, message: SourceMessage) -> None:
        if any(m.scope != self.scope or self.allowed.get(m.source_id) != m or not m.actor_id
               for m in (*self.past, message)):
            raise ValueError("Out-of-scope or unrecognized prior graph source")
        if any(m.observed_at >= message.observed_at or m.source_id == message.source_id for m in self.past):
            raise ValueError("Graph query must follow its entire prefix")

    def _speaker(self, message: SourceMessage) -> int:
        return list(dict.fromkeys(m.actor_id for m in (*self.past, message))).index(message.actor_id) + 1

    def query(self, message: SourceMessage) -> dict[str, object]:
        self._check(message)
        return {"speaker": self._speaker(message), "prior": deepcopy(list(self.frames))}

    def receipt(self) -> dict:
        return {"sources": [m.source_id for m in self.past], "digest": _digest(self.frames),
                "mentions": sum(len(f["mentions"]) for f in self.frames),
                "relationships": sum(len(f["relationships"]) for f in self.frames)}

    def reviewed(self, review: Reviewed) -> Prefix:
        if self.graph is not None:
            raise ValueError("No review input allowed in generated history")
        source = review.typed.message
        self._check(source)
        refs = self.referents.copy()
        mentions = []
        for i, (e, ref) in enumerate(zip(review.typed.slots, review.referents, strict=True)):
            # Only the equality partition of earlier referents is exposed, never their names.
            key = f"name:{ref}" if ref else f"local:{len(self.frames)}:{i}"
            mentions.append({"quote": e.span.quote, "label": e.proposed_type,
                             "referent": refs.setdefault(key, len(refs) + 1)})
        claims = [dict(inferred=inferred, **edge.model_dump(exclude={"evidence", "occurrence"}))
                  for edge, inferred in zip(review.links, review.inferred, strict=True)]
        frame = {"speaker": self._speaker(source), "mentions": mentions, "relationships": claims}
        return replace(self, past=(*self.past, source), frames=(*self.frames, frame), referents=refs)

    def predicted(self, source: SourceMessage, result: ExtractionResult) -> Prefix:
        if self.graph is None:
            raise ValueError("No predictions allowed in reviewed history")
        self._check(source)
        validate_source(source, result)
        graph = self.graph.fork()
        update = graph.advance(source, result, ())
        state = graph.export()
        offset = len(state["entities"]) - update["entities"]
        nodes = state["entities"][offset:]
        positions = {e["id"]: i for i, e in enumerate(nodes, 1)}
        mentions = [{"quote": e["surface"], "label": e["type_label"], "referent": offset + i}
                    for i, e in enumerate(nodes, 1)]
        claims = []
        # Proposal-local identities stay distinct. Surface similarity cannot merge them.
        for link, belief in zip(state["claims"], state["beliefs"], strict=True):
            if link["subject"] not in positions:
                continue
            if link["id"] != belief["claim_id"] or link["object"] not in positions:
                raise ValueError("Incomplete provisional claim")
            claims.append({
                "subject": positions[link["subject"]], "object": positions[link["object"]],
                "predicate": link["predicate"], "modality": belief["modality"], "polarity": belief["polarity"],
                "attribution": positions[link["attribution"]] if link["attribution"] else None,
                "inferred": belief["basis"] == "inferred",
            })
        if len(claims) != update["claims"]:
            raise ValueError("Unmapped provisional relationship")
        frame = {"speaker": self._speaker(source), "mentions": mentions, "relationships": claims}
        return replace(self, graph=graph, past=(*self.past, source), frames=(*self.frames, frame))

"""A source-scoped graph view of unverified extraction candidates."""
from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from memorii.core.semantic_ingestion.contracts import (
    ProviderActionState,
    ProviderCorrection,
    ProviderObject,
    ProviderRetraction,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaCandidateQuoteV1
from memorii.core.semantic_ingestion.stanza_only_read import StanzaOnlyReadResult


class StanzaCandidateNode(BaseModel):
    node_id: str
    text: str
    proposed_type: str | None
    citation: StanzaCandidateQuoteV1
    status: Literal["unverified"] = "unverified"
    model_config = ConfigDict(extra="forbid", frozen=True)


class StanzaCandidateEdge(BaseModel):
    edge_id: str
    predicate: str
    subject_id: str
    object: ProviderObject
    polarity: Literal["positive", "negative"]
    commitment: Literal["asserted", "believed", "reported", "quoted", "questioned", "instructed", "hypothetical"]
    attributed_to_id: str | None
    citation: StanzaCandidateQuoteV1
    predicate_citation: StanzaCandidateQuoteV1
    other_citations: tuple[StanzaCandidateQuoteV1, ...]
    status: Literal["unverified"] = "unverified"
    model_config = ConfigDict(extra="forbid", frozen=True)


class StanzaCandidateOperation(BaseModel):
    proposal: ProviderActionState | ProviderCorrection | ProviderRetraction
    citations: tuple[StanzaCandidateQuoteV1, ...]
    status: Literal["unverified"] = "unverified"
    model_config = ConfigDict(extra="forbid", frozen=True)


class StanzaCandidateGraph(BaseModel):
    source_id: str
    source_digest: str
    origin: Literal["luna", "stanza"]
    status: Literal["unverified"] = "unverified"
    nodes: tuple[StanzaCandidateNode, ...]
    edges: tuple[StanzaCandidateEdge, ...]
    operations: tuple[StanzaCandidateOperation, ...]
    rejected_members: tuple[str, ...]
    model_config = ConfigDict(extra="forbid", frozen=True)


class StanzaCandidateGraphResult(BaseModel):
    status: Literal["ok", "source_only", "indeterminate", "pending", "unavailable"]
    graph: StanzaCandidateGraph | None = None
    provider_attempts_lower_bound: int = 0
    provider_attempts_upper_bound: int = 0
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.status == "ok") != (self.graph is not None):
            raise ValueError("candidate graph status does not match its evidence")
        return self


def candidate_graph_view(read: StanzaOnlyReadResult) -> StanzaCandidateGraphResult:
    """Project an already-authorized candidate; do not create committed facts."""
    candidate = read.candidate
    if read.status != "ok" or candidate is None:
        return StanzaCandidateGraphResult(status=read.status, provider_attempts_lower_bound=read.provider_attempts_lower_bound,
                                          provider_attempts_upper_bound=read.provider_attempts_upper_bound)

    def quote(member: str, field: str) -> StanzaCandidateQuoteV1:
        matches = tuple(item for item in candidate.quotes if item.member_id == member and item.field == field)
        if len(matches) != 1:
            raise ValueError("candidate graph evidence is incomplete")
        return matches[0]

    nodes = tuple(StanzaCandidateNode(node_id=item.local_id, text=item.mention_quote, proposed_type=item.proposed_type,
        citation=quote(item.local_id, "mention")) for item in candidate.proposal.mentions)
    edges = tuple(StanzaCandidateEdge(edge_id=item.local_id, predicate=item.predicate_id,
        subject_id=item.subject_entity_ref, object=item.object, polarity=item.polarity, commitment=item.commitment,
        attributed_to_id=item.attributed_to_entity_ref, citation=quote(item.local_id, item.local_id + ".assertion"),
        predicate_citation=quote(item.local_id, item.local_id + ".predicate"),
        other_citations=tuple(row for row in candidate.quotes if row.member_id == item.local_id
            and row.field not in {item.local_id + ".assertion", item.local_id + ".predicate"}))
        for item in candidate.proposal.facts)
    operations = tuple(StanzaCandidateOperation(proposal=item,
        citations=tuple(row for row in candidate.quotes if row.member_id == item.local_id))
        for item in (*candidate.proposal.action_states, *candidate.proposal.corrections, *candidate.proposal.retractions))
    graph = StanzaCandidateGraph(source_id=candidate.source_id, source_digest=candidate.source_digest,
        origin=candidate.origin, nodes=nodes, edges=edges, operations=operations, rejected_members=candidate.rejected_members)
    return StanzaCandidateGraphResult(status="ok", graph=graph, provider_attempts_lower_bound=read.provider_attempts_lower_bound,
                                      provider_attempts_upper_bound=read.provider_attempts_upper_bound)

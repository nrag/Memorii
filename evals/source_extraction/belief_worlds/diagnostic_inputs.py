"""Training-only interventions. Project exactly the permitted inputs for each question."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from belief_extractor_eval_fixture import rule_pack
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.belief_entity_qualification import (
    qualify_candidate,
)
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_candidates import (
    Catalogue,
    Discovery,
    _ordinal,
)
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CitationReply,
    FlatGraph,
    Link,
    LinkReply,
    SelectedCitation,
)
from memorii.core.semantic_ingestion.situation_extraction import SituationExtractor
from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import (
    _occurrence_context,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    create_stanza_only_candidate,
)

from .discovery_session import _digest


def _occurrence(message: SourceMessage, span: dict) -> int:
    quote = SourceSpan(start=span["start"], end=span["end"], quote=span["text"])
    index = _ordinal(message.text, quote)
    if index is None:
        raise ValueError("Reviewed span does not identify an exact source occurrence")
    return index


@dataclass(frozen=True)
class Reviewed:
    untyped: Catalogue
    typed: Catalogue
    links: tuple[Link, ...]
    inferred: tuple[bool, ...]
    referents: tuple[str | None, ...]

    @classmethod
    def read(cls, message: SourceMessage, row: dict, extractor: SituationExtractor) -> Reviewed:
        if row["id"] != message.source_id or row["text_sha256"] != message.digest:
            raise ValueError("Review belongs to another message")
        # Order by position so annotation order never communicates a role or direction.
        entities = sorted(row["expected"]["entities"], key=lambda x: (x["mention"]["start"], x["mention"]["end"]))
        slots = {e["id"]: i for i, e in enumerate(entities, 1)}
        if len(slots) != len(entities):
            raise ValueError("Non-unique review identifiers")

        def catalogue(typed: bool) -> Catalogue:
            mentions = [CatalogueMention(
                quote=e["mention"]["text"], occurrence=_occurrence(message, e["mention"]),
                label=e["type"] if typed else None,
            ) for e in entities]
            reply = FlatGraph(mentions=mentions, relationships=[], properties=[])
            bound = extractor.bind(message, reply.model_dump_json())
            if bound.rejected or bound.positions != tuple(range(1, len(mentions) + 1)):
                raise ValueError("Reviewed mention catalogue failed source binding")
            return bound.discovery.catalogue

        edges = row["expected"]["relationships"]
        links = tuple(Link(
            subject=slots[e["subject_id"]], object=slots[e["object_id"]], predicate=e["predicate"],
            modality=e.get("commitment", "asserted"), polarity=e.get("polarity", "positive"),
            attribution=slots[e["attributed_to_id"]] if "attributed_to_id" in e else None,
            evidence=e["evidence"]["text"], occurrence=_occurrence(message, e["evidence"]),
        ) for e in edges)
        return cls(catalogue(False), catalogue(True), links, tuple(bool(e.get("inferred")) for e in edges),
                   tuple(e.get("refers_to") for e in entities))

    def discovery_input(self, *, pairs: bool) -> dict[str, object]:
        candidates = {tuple(sorted((link.subject, link.object))) for link in self.links} if pairs else set()
        return {**self.typed.observation(), "pairs": [{"left": a, "right": b} for a, b in sorted(candidates)]}

    def citation_input(self) -> dict[str, object]:
        return {
            "source_text": self.typed.message.text, "mentions": self.typed.observation()["mentions"],
            "relationships": [dict(index=i, **edge.model_dump(exclude={"evidence", "occurrence"}))
                              for i, edge in enumerate(self.links, 1)],
        }

    def bind_citations(self, reply: CitationReply) -> CitationTest:
        selected = {r.index: r for r in reply.citations}
        if len(selected) != len(reply.citations) or any(i > len(self.links) for i in selected):
            raise ValueError("Duplicate or unknown citation index")
        indices = tuple(sorted(selected))
        links = [self.links[i - 1].model_copy(update={
            "evidence": selected[i].evidence, "occurrence": selected[i].occurrence,
        }) for i in indices]
        discovery = self.typed.bind(LinkReply(relationships=links))
        validate_source(self.typed.message, discovery.combined)
        return CitationTest(discovery, indices, _qualification(self, discovery, selected))

    def supplied_citations(self) -> CitationTest:
        # No predicate span was annotated. Use the entire assertion as the anchor,
        # never fabricate a narrower predicate token to satisfy a host rule.
        return self.bind_citations(CitationReply(citations=[
            SelectedCitation(index=i, evidence=x.evidence, occurrence=x.occurrence, anchor=x.evidence)
            for i, x in enumerate(self.links, 1)
        ]))


@dataclass(frozen=True)
class CitationTest:
    discovery: Discovery
    indices: tuple[int, ...]
    qualification: list[dict[str, Any]]


def _qualification(review: Reviewed, discovery: Discovery, selected: dict[int, SelectedCitation]) -> list[dict]:
    """Run the actual source binder and fact qualifier independently of verifier votes."""
    message = review.typed.message
    if not message.language:
        raise ValueError("Source language required for qualification")
    mentions = []
    for i, slot in enumerate(review.typed.slots, 1):
        ordinal = _ordinal(message.text, slot.span)
        context = _occurrence_context(message.text, slot.span.quote, ordinal) if ordinal else None
        if context:
            mentions.append(ProviderMention(local_id=f"entity:{i}", proposed_type=slot.proposed_type,
                                            mention_quote=slot.span.quote, mention_context_quote=context))
    rows = [{"index": i, "status": "abstained", "reason": "no_citation"} for i in range(1, len(review.links) + 1)]
    facts = []
    for i, receipt in zip(sorted(selected), discovery.receipts, strict=True):
        item = selected[i]
        if receipt.reasons:
            rows[i-1].update(status="unbound", reason=receipt.reasons[0])
            continue
        edge = review.links[i-1]
        facts.append(ProviderFact(
            local_id=f"relationship:{i}", subject_entity_ref=f"entity:{edge.subject}",
            object=ProviderEntityObject(entity_ref=f"entity:{edge.object}"),
            attributed_to_entity_ref=f"entity:{edge.attribution}" if edge.attribution else None,
            predicate_id=edge.predicate, polarity=edge.polarity, commitment=edge.modality,
            assertion_quote=item.evidence, predicate_anchor_quote=item.anchor,
        ))
        rows[i-1].update(status="unbound", reason="candidate_binding")
    if facts:
        candidate = create_stanza_only_candidate(
            source_id=message.source_id, source_digest=message.digest, source_text=message.text,
            source_start=0, source_end=len(message.text), language=message.language,
            selection_digest=_digest([item.model_dump() for item in selected.values()]), origin="luna",
            proposal=ProviderSemanticProposal(mentions=tuple(mentions), facts=tuple(facts), abstained=False),
        )
        _, _, diagnostics, _ = qualify_candidate(message, candidate, rule_pack(message.language))
        for d in diagnostics:
            i = int(d.member_id.split(":")[-1])
            rows[i-1].update(status=d.disposition, reason=d.reason)
    return rows


def qualification_summary(cases: dict[str, list[dict]]) -> dict:
    return {k: dict(Counter(row[k] for rows in cases.values() for row in rows)) for k in ("status", "reason")}


def strict_sources(messages: dict[str, SourceMessage], labels: dict, domain: str) -> dict[str, Reviewed]:
    extractor = SituationExtractor(domain, False)
    if list(messages) != [row["id"] for row in labels["messages"]]:
        raise ValueError("Source order differs from reviewed cohort")
    return {row["id"]: Reviewed.read(messages[row["id"]], row, extractor) for row in labels["messages"]}

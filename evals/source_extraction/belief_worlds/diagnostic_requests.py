"""Direct class interventions on already enrolled training messages. No storage or agent."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceEgressPermit,
    SourceMessage,
)
from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt, ReviewClient
from memorii.core.semantic_ingestion.context_prompts import _decode
from memorii.core.semantic_ingestion.experiment_candidates import prepare_typing
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_candidates import Discovery
from memorii.core.semantic_ingestion.relationship_prompts import (
    CitationReply,
    Link,
    parse_links,
    parse_types,
    render_relationship,
)
from memorii.core.semantic_ingestion.situation_extraction import SituationExtractor

from .diagnostic_history import Prefix
from .diagnostic_inputs import Reviewed

ARMS = ("E1", "E2", "E3", "E4", "E5", "E6")


@dataclass(frozen=True)
class Result:
    view: ExtractionResult
    discovery: Discovery | None
    details: dict


@dataclass(frozen=True)
class DirectDiagnostic:
    message: SourceMessage
    stage: str
    observation: dict[str, object]
    bind: Callable[[str], Result]
    past: tuple[SourceMessage, ...] = ()

    def check(self) -> None:
        render_relationship(self.stage, self.observation)

    def extract(self, client: ReviewClient, attempt: ReviewAttempt) -> Result | None:
        if self.stage != attempt.stage or attempt.dispatched:
            raise ValueError("A fresh matching attempt is required")
        if self.past:
            expires = datetime.now(UTC) + timedelta(minutes=1)
            permits = [(m, SourceEgressPermit(
                source_id=m.source_id, revision=m.revision, digest=m.digest, scope=m.scope,
                model=client.model, expires_at=expires,
            )) for m in self.past]
            allowed = client.permitted
            model = client.model
            client = replace(client, permitted=lambda: allowed() and all(
                m.scope == self.message.scope and m.observed_at < self.message.observed_at
                and permit.applies(m, model, datetime.now(UTC)) for m, permit in permits
            ))
        result = client.request(attempt, self.observation, self.bind)
        if result is not None:
            validate_source(self.message, result.view)
        return result


def _raw_meanings(review: Reviewed, links: list[Link]) -> dict:
    """Count directed proposals before citation rejection. Never award them strict credit."""
    def meaning(link: Link) -> tuple:
        return (link.subject, link.object, link.predicate.casefold(), link.polarity, link.modality, link.attribution)

    pairs = {(e.subject, e.object) for e in links}
    proposed = {meaning(e) for e in links}
    return {
        "expected": len(review.links),
        "either_direction": sum((e.subject, e.object) in pairs or (e.object, e.subject) in pairs for e in review.links),
        "ordered": sum((e.subject, e.object) in pairs for e in review.links),
        "semantics": sum(meaning(e) in proposed for e in review.links),
    }


def fixed_request(arm: str, review: Reviewed) -> DirectDiagnostic:
    message = review.typed.message
    if arm == "E1":
        batch = prepare_typing(review.untyped, review.untyped.expanded)
        observation = batch.observation()
        if not isinstance(observation["entities"], list) or len(observation["entities"]) != len(review.untyped.slots):
            raise ValueError("Missing type intervention slot")

        def types(answer: str) -> Result:
            return Result(batch.apply(parse_types(answer)), None, {})

        return DirectDiagnostic(message, "types", observation, types)
    if arm in ("E2", "E3"):
        def discover(answer: str) -> Result:
            reply = parse_links(answer)
            discovery = review.typed.bind(reply)
            return Result(discovery.combined, discovery, {"before_binding": _raw_meanings(review, reply.relationships)})

        return DirectDiagnostic(message, "guided", review.discovery_input(pairs=arm == "E3"), discover)
    if arm == "E4":
        def cite(answer: str) -> Result:
            probe = review.bind_citations(CitationReply.model_validate(_decode(answer)))
            return Result(probe.discovery.combined, probe.discovery,
                          {"indices": probe.indices, "qualification": probe.qualification})

        return DirectDiagnostic(message, "cite", review.citation_input(), cite)
    raise ValueError("Invalid fixed intervention")


def history_request(message: SourceMessage, prefix: Prefix, domain: str) -> DirectDiagnostic:
    extractor = SituationExtractor(domain, joint=False)
    observation = extractor.observation(message)
    del observation["vocabulary"]
    observation.update(prefix.query(message))

    def bind(answer: str) -> Result:
        graph = extractor.bind(message, answer)
        return Result(graph.discovery.combined, graph.discovery,
                      {"rejections": graph.rejected, "slots": graph.positions})

    return DirectDiagnostic(message, "with_history", observation, bind, prefix.past)


def evidence(result: Result) -> dict:
    details = {
        **result.details,
        "entities": [e.model_dump(mode="json") for e in result.view.entities],
        "relationships": [e.model_dump(mode="json") for e in result.view.relationships],
    }
    if result.discovery is not None:
        details["binding"] = asdict(result.discovery.catalogue.trace(result.discovery.receipts))
    return details

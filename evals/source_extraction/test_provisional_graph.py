from datetime import UTC, datetime

import pytest
from belief_worlds.provisional import ProvisionalGraph
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    BeliefAssessment,
    EffectiveInterval,
    EntityProposal,
    EntityReference,
    ExtractionResult,
    PriorAssessment,
    ProviderDispatchBounds,
    ReadContext,
    RelationshipProposal,
    SourceDiagnostics,
    SourceEvidence,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.context_review import ReviewDecision


def message(source_id, text, scope="garden"):
    return SourceMessage(source_id=source_id, revision="1", digest="a" * 64, text=text,
                         observed_at=datetime(2026, 1, 1, tzinfo=UTC), scope=scope)


def span(text, quote):
    start = text.index(quote)
    return SourceSpan(start=start, end=start + len(quote), quote=quote)


def result(msg, *, negative=False):
    prior = PriorAssessment(status="insufficient")
    refs = [EntityReference(kind="local", entity_id=f"local:{i}") for i in range(3)]
    entities = tuple(EntityProposal(member_id=str(i), span=span(msg.text, word), proposed_type="novel category",
                                    reference=refs[i], identity="unresolved", existence=prior,
                                    type_assessment=prior, disposition="unresolved")
                     for i, word in enumerate(("Ada", "kite", "Sol")))
    relation = RelationshipProposal(member_id="link", span=span(msg.text, msg.text), subject=refs[0],
                                    predicate="guides", object=refs[1], qualifiers=(),
                                    interval=EffectiveInterval.unknown(), polarity="negative" if negative else "positive",
                                    modality="reported", basis="attributed", qualification="unverified", evidence=(),
                                    assessment=BeliefAssessment(projected_status="insufficient"), disposition="review",
                                    attributed_to=refs[2], attribution_span=entities[2].span)
    evidence = SourceEvidence(occurrence_id=f"evidence:{msg.source_id}", source=SourceReference.from_message(msg),
                              spans=(span(msg.text, msg.text),))
    return ExtractionResult(source=SourceReference.from_message(msg), read_context=ReadContext(scope=msg.scope, status="unavailable"),
                            extractor_policy="trial", entities=entities, relationships=(relation,),
                            source_evidence=(evidence,), outcome="partial", source_diagnostics=SourceDiagnostics(),
                            provider_dispatch_bounds=ProviderDispatchBounds(lower=0, upper=0))


def test_candidates_are_distinct_attributed_and_branch_local():
    a = message("one", "Sol says Ada guides kite")
    b = message("two", "Sol says Ada guides kite")
    query = message("three", "Ada and Ada saw kite")
    graph = ProvisionalGraph("garden", lambda _: True)
    assert graph.advance(a, result(a), (ReviewDecision(member_id="link", verdict="supported"),))["evidence_ids"] == ["evidence:one"]
    branch = graph.fork()
    branch.advance(b, result(b, negative=True), ())
    found = branch.lookup(query)
    ada = [row for row in found if row["surface"] == "Ada"]
    assert len(ada) == 2
    assert len(ada[0]["incoming_spans"]) == 2
    assert {row["beliefs"][0]["polarity"] for row in ada} == {"positive", "negative"}
    assert ada[0]["claims"][0]["attribution"] is not None
    assert graph.export()["evidence_ids"] == ["evidence:one"]
    assert branch.export()["evidence_ids"] == ["evidence:one", "evidence:two"]
    ada[0]["claims"].clear()
    assert branch.lookup(query)[0]["claims"]
    with pytest.raises(ValueError):
        branch.advance(a, result(a), ())


def test_authorization_and_malformed_sources_fail_before_mutation():
    allow = {"one", "two"}
    a = message("one", "Sol says Ada guides kite")
    b = message("two", "Sol says Ada guides kite")
    graph = ProvisionalGraph("garden", lambda m: m.source_id in allow)
    graph.advance(a, result(a), ())
    with pytest.raises(PermissionError):
        graph.lookup(message("two", "Ada", "other"))
    with pytest.raises(ValueError):
        graph.advance(b, result(a), ())
    assert graph.export()["deliveries"] == 1
    allow.remove("one")
    for action in (lambda: graph.lookup(b), graph.export, graph.fork, lambda: graph.advance(b, result(b), ())):
        with pytest.raises(PermissionError):
            action()

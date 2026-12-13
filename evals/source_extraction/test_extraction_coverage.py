"""Isolated replay with arbitrary terms. No use of reviewed business labels."""
from dataclasses import replace
from datetime import timedelta

import pytest
from belief_worlds.candidate_inputs import CandidateInput, Receipt
from belief_worlds.candidate_replay import Prediction
from belief_worlds.extraction_coverage import _budgets, _freeze, _project, _ranks
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityLookupKey,
    EntityReference,
    IdentityCoverage,
    IdentityMatch,
    PriorAssessment,
    PriorProposition,
    SourceReference,
)
from memorii.core.semantic_ingestion.extraction_coverage import (
    InventoryEntry,
    ParticipantSnapshot,
    participant_types,
    review_order,
)
from memorii.core.semantic_ingestion.relationship_pairs import missing_pairs
from test_candidate_replay import _sample
from test_relationship_occurrences import _message, _result


def _prior(case="", language="es"):
    def sample(key, day, origin=None):
        message, base = _sample(key, "órbita_azul", origin=origin, language=language)
        message = message.model_copy(update={"observed_at": message.observed_at + timedelta(days=day)})
        return message, base.model_copy(update={"source": SourceReference.from_message(message)})

    _, first = sample("start", 0)
    _, second = sample("confirmation", 1, "start" if case == "forward" else None)
    if case == "same_origin":
        assert second.source.origin is not None
        origin = second.source.origin.model_copy(update={"origin_id": "start"})
        second = second.model_copy(update={"source": second.source.model_copy(update={"origin": origin})})
    msg, target = sample("current", 2)
    target = target.model_copy(update={"entities": (
        target.entities[0].model_copy(update={"proposed_type": "anillo"}), target.entities[1])})
    created = first.entities[0].model_copy(update={"identity": "new_referent", "disposition": "create"})
    first = first.model_copy(update={"entities": (created,), "relationships": ()})
    evidence = created.evidence
    row = InventoryEntry("Ada", "órbita_azul", evidence[0])
    prior = ParticipantSnapshot(first, (row,), (), ())
    reference = EntityReference(kind="canonical", entity_id="known")
    linked = second.entities[0].model_copy(update={
        "reference": reference, "identity": "linked", "disposition": "link", "identity_evidence": evidence,
    })
    proposal = second.relationships[0].model_copy(update={
        "subject": reference, "qualification": "unverified" if case == "unverified" else "qualified",
        "disposition": "add",
    })
    second = second.model_copy(update={"entities": (linked,), "relationships": (proposal,)})
    match = IdentityMatch(
        entity_id="wrong" if case == "owner" else "known", scope="elsewhere" if case == "scope" else msg.scope,
        matched_identifier="other" if case == "identifier" else "Ada",
        match_kind="alias" if case == "kind" else "identifier", verified=case != "unchecked",
        issuer_namespace="other" if case == "namespace" else None,
        identity_evidence=linked.evidence if case == "evidence" else evidence,
    )
    read = IdentityCoverage(key=EntityLookupKey(name="Ada", proposed_type="órbita_azul"),
                            status="incomplete" if case == "incomplete" else "complete",
                            matches=(match, match) if case == "multiple" else (match,))
    effect = PriorProposition(proposition_id="p", version_id="v", scope=msg.scope,
                              subject_id="alien" if case == "different_endpoint" else "known",
                              predicate=proposal.predicate, object=EntityReference(kind="canonical", entity_id="other"),
                              polarity=proposal.polarity, interval=proposal.interval, evidence=proposal.evidence)
    confirmed = ParticipantSnapshot(second, (row, row) if case == "duplicate" else (row,),
                                    () if case == "no_read" else (read,),
                                    () if case == "no_effect" else ((proposal.member_id, effect),))
    return msg, target, (prior, confirmed)


def _compare(message, target, history, aliases=(), contextual=frozenset()):
    return participant_types(message, target, history, aliases=aliases, contextual=contextual, recovered=False)


@pytest.mark.parametrize("language", ["es", "fr"])
def test_two_prior_dispatches_only_propose_terminology(language):
    message, target, history = _prior(language=language)
    result, suggestions = _compare(message, target, history)
    first = target.entities[0]
    assert suggestions[0].witnesses == ("start", "confirmation")
    assert result.entities == (first.model_copy(update={"proposed_type": "órbita_azul"}), target.entities[1])
    assert result.relationships == target.relationships
    assert first.proposed_type == "anillo" and first.identity == "unresolved"
    assert _compare(message, target, history[:1])[0] == target
    assert _compare(message, target, history, aliases=(first,))[0] == target
    assert _compare(message, target, history, contextual=frozenset({first.member_id}))[0] == target
    disputed = first.model_copy(update={"type_assessment": PriorAssessment(status="disputed")})
    protected = target.model_copy(update={"entities": (disputed, target.entities[1])})
    assert _compare(message, protected, history)[0] == protected
    earlier = message.model_copy(update={"observed_at": message.observed_at - timedelta(days=2)})
    with pytest.raises(ValueError, match="prefix"):
        _compare(earlier, target.model_copy(update={"source": SourceReference.from_message(earlier)}), history)


@pytest.mark.parametrize("case", [
    "forward", "same_origin", "unverified", "owner", "scope", "identifier", "kind", "unchecked",
    "namespace", "evidence", "multiple", "no_read", "no_effect", "different_endpoint", "duplicate", "incomplete",
])
def test_unsupported_terminology_never_changes_any_member(case):
    message, target, history = _prior(case)
    projected, reasons = _compare(message, target, history)
    assert projected == target
    assert not any(r.witnesses for r in reasons)


def test_big_catalogue_caps_disjoint_pages_preserving_first_request():
    message = _message(" ".join(["Q"] * 20))
    raw = _result(message)
    slots = tuple((i, i + 1) for i in range(0, len(message.text), 2))
    order = review_order(message, raw, slots)
    assert order.ranked[:16] == order.distance[:16] == missing_pairs(message, raw, slots)
    assert len(set(order.ranked)) == len(order.ranked) == 128 < order.possible == 190
    assert all(i < j for i, j in order.ranked)
    assert order == review_order(message, raw, slots)
    assert not review_order(message, raw, slots[:1] * 2).ranked
    with pytest.raises(ValueError, match="slot limit"):
        review_order(message, raw, slots * 4)


def test_denominators_keep_duplicates_orientation_and_missing_coordinates():
    message, raw = _sample("one", reversed_roles=True)
    slots = tuple((e.span.start, e.span.end) for e in raw.entities)
    item = CandidateInput(message, raw, raw, False, slots, frozenset(), None, None, True, ())
    order = review_order(message, raw, slots)
    assert order.directions == {(1, 2)}
    base = Prediction(raw, None, order.ranked, order.directions, {"contextual_edits": ()})
    entities = [{"id": i, "mention": {"start": s, "end": e}} for i, (s, e) in enumerate((*slots, (4, 7)))]
    edge = {"subject_id": 0, "predicate": "x", "object_id": 1, "verdict": "reverse_direction_only"}
    case = {"entities": entities, "relationships": [edge, edge, {**edge, "object_id": 2},
                                                      {**edge, "verdict": "missing_endpoint"}]}
    rows = _ranks(item, base, order, case)
    counts = _budgets([order], rows)
    assert [r["index"] for r in rows] == [0, 1, 2]
    assert counts["eligible"] == 2 and counts["baseline"] == {"selected": 2, "no_reviewable_pair": 1}
    assert all(b["hits"] == 2 and b["pairs"] == 1 for b in counts["budgets"])
    unavailable = replace(item, control=None)
    with pytest.raises(ValueError, match="measured control"):
        _project(unavailable, base, ())
    empty = _result(message)
    measured = _project(replace(item, control=empty, slots=()), replace(base, normalized=empty, shortlist=()), ())
    assert measured.suggested == empty


def test_siblings_are_never_requested_as_history():
    branches, base = [], {}
    for key in ("ask", "respond"):
        message, raw = _sample(key)
        slots = tuple((e.span.start, e.span.end) for e in raw.entities)
        branches.append(CandidateInput(message, raw, raw, False, slots, frozenset(), None, None, True, ()))
        order = review_order(message, raw, slots)
        base[key] = Prediction(raw, None, order.ranked, order.directions, {"contextual_edits": ()})
    # No inventories for either sibling are supplied to the history builder.
    trials = _freeze(Receipt(tuple(branches), 0, {}, {}, "unused"), base, [], {})
    assert list(trials) == ["ask", "respond"]
    for trial in trials.values():
        assert trial.suggested == trial.normalized


def test_wrong_language_wrong_case_and_disputed_participant_abstain():
    message, target, history = _prior()
    for row in (replace(history[1].inventory[0], name="ADA"),
                replace(history[1].inventory[0], label="other")):
        changed = (history[0], replace(history[1], inventory=(row,)))
        assert _compare(message, target, changed)[0] == target
    previous = history[1].result
    for update in ({"source": previous.source.model_copy(update={"language": "de"})},
                   {"entities": (previous.entities[0].model_copy(
                       update={"type_assessment": PriorAssessment(status="disputed")}),)}):
        changed = (history[0], replace(history[1], result=previous.model_copy(update=update)))
        assert _compare(message, target, changed)[0] == target

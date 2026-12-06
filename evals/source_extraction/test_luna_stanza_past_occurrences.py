"""Training-only controls for completed event citations and calendar spans."""

from dataclasses import replace

import pytest
from luna_stanza_hybrid import _candidate, normalize_past_occurrences
from test_luna_stanza_citations import _fact, _sentence
from test_luna_stanza_schedule_repairs import ARTICLE, SELECTION

from memorii.core.semantic_ingestion.contracts import ProviderActionState, ProviderMention, ProviderSemanticProposal


def past_example(language, *, hedge=False, deadline=False):
    if language == "en":
        actor, event, date, cue = "Petra Vale", "calibrated the compass", "16 October 2033", "calibrated"
        anchor = f"{'by' if deadline else 'on'} {date}"
        qualifier = "Reportedly, "
    else:
        actor, event, date, cue = "Clara León", "revisó la brújula", "el 16 de octubre de 2033", "revisó"
        anchor = f"para {date}" if deadline else date
        qualifier = "Supuestamente, "
    performed = f"{actor} {event}"
    assertion = f"{performed} {anchor}"
    proposal = ProviderSemanticProposal(mentions=tuple(
        ProviderMention(local_id=identifier, proposed_type=kind, mention_quote=value, mention_context_quote=value)
        for identifier, kind, value in (("actor", "person", actor), ("event", "event", event),
                                        ("date", "time_expression", date))
    ), facts=(_fact("performed_by", "event", "actor", performed, cue),
              _fact("occurred_at", "event", "date", assertion, anchor)), action_states=(
        ProviderActionState(local_id="completed", logical_action_local_id="action", role_bindings=(),
                            action_anchor_quote=event, state_id="completed", state_anchor_quote=cue,
                            assertion_quote=performed),
    ), abstained=False)
    text = f"{qualifier if hedge else ''}{assertion}."
    return {"id": f"past-occurrence-training-{language}", "language": language, "text": text}, proposal


def _syntax(language, text, *, deadline=False):
    if language == "en":
        parts = [("Petra", 3, "nsubj", "PROPN"), ("Vale", 1, "flat", "PROPN"),
                 ("calibrated", 0, "root", "VERB"), ("the", 5, "det", "DET"), ("compass", 3, "obj", "NOUN"),
                 ("by" if deadline else "on", 7, "case", "ADP"), ("16", 3, "obl", "NUM"),
                 ("October", 7, "nmod", "PROPN"),
                 ("2033", 8, "nummod", "NUM"), (".", 3, "punct", "PUNCT")]
    else:
        parts = [("Clara", 3, "nsubj", "PROPN"), ("León", 1, "flat", "PROPN"), ("revisó", 0, "root", "VERB"),
                 ("la", 5, "det", "DET"), ("brújula", 3, "obj", "NOUN"), ("el", 7, "det", "DET"),
                 ("16", 3, "obl", "NUM"), ("de", 9, "case", "ADP"), ("octubre", 7, "nmod", "NOUN"),
                 ("de", 11, "case", "ADP"), ("2033", 9, "nmod", "NUM"), (".", 3, "punct", "PUNCT")]
    sentence = _sentence(text, parts)
    tokens = list(sentence.tokens)
    tokens[2] = replace(tokens[2], features=frozenset({"VerbForm=Fin", "Tense=Past"}))
    if language == "es":
        tokens[5] = replace(tokens[5], features=ARTICLE)
    return (replace(sentence, tokens=tuple(tokens)),)


def _verify_past_repair(note, proposal, sentences):
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    amended, rebound, repairs = normalize_past_occurrences(note, proposal, candidate, sentences, SELECTION)
    actor, event, date = proposal.mentions
    expected_date = date.mention_quote if note["language"] == "en" else date.mention_quote.split(" ", 1)[1]
    evidence = proposal.facts[1].assertion_quote[len(actor.mention_quote) + 1:]
    assert amended.mentions == (actor, event, date.model_copy(update={"mention_quote": expected_date}))
    assert amended.facts == (proposal.facts[0], proposal.facts[1].model_copy(update={"assertion_quote": evidence}))
    assert amended.action_states == proposal.action_states
    assert rebound.proposal == amended and not rebound.rejected_members
    repair, = repairs
    assert repair["repaired_quote"] == evidence and repair["repaired_date"] == expected_date


def verify_past_occurrence_training(analyze):
    for language in ("en", "es"):
        note, proposal = past_example(language)
        _verify_past_repair(note, proposal, analyze(note["text"], language))
        for note, proposal in (past_example(language, hedge=True), past_example(language, deadline=True)):
            candidate = _candidate(note, proposal, SELECTION)
            assert not candidate.rejected_members
            assert normalize_past_occurrences(note, proposal, candidate, analyze(note["text"], language), SELECTION) == (
                proposal, candidate, [],
            )


@pytest.mark.parametrize("language", ["en", "es"])
def test_completed_training_occurrence_retains_performer_and_state(language):
    note, proposal = past_example(language)
    _verify_past_repair(note, proposal, _syntax(language, note["text"]))


@pytest.mark.parametrize("restriction", ["no_performer", "not_completed", "reported", "not_past", "unattached_date", "hedged"])
def test_past_occurrence_does_not_rewrite_unconfirmed_or_ambiguous_claims(restriction):
    note, proposal = past_example("es", hedge=restriction == "hedged")
    plain, _ = past_example("es")
    sentence, = _syntax("es", plain["text"])
    performer, occurrence = proposal.facts
    if restriction == "no_performer":
        proposal = proposal.model_copy(update={"facts": (occurrence,)})
    elif restriction == "not_completed":
        proposal = proposal.model_copy(update={"action_states": ()})
    elif restriction == "reported":
        proposal = proposal.model_copy(update={"facts": (performer, occurrence.model_copy(update={"commitment": "reported"}))})
    elif restriction == "not_past":
        tokens = sentence.tokens
        sentence = replace(sentence, tokens=(*tokens[:2], replace(tokens[2], features=frozenset({"Tense=Fut", "VerbForm=Fin"})),
                                               *tokens[3:]))
    elif restriction == "unattached_date":
        tokens = sentence.tokens
        sentence = replace(sentence, tokens=(*tokens[:6], replace(tokens[6], head=5, relation="nmod"), *tokens[7:]))
    else:
        prefix = len(note["text"]) - len(plain["text"])
        tokens = tuple(replace(token, start=token.start + prefix, end=token.end + prefix) for token in sentence.tokens)
        hedge = replace(tokens[0], id=len(tokens) + 1, relation="advmod", upos="ADV", start=0, end=prefix - 2)
        sentence = replace(sentence, tokens=(hedge, *tokens))
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    assert normalize_past_occurrences(note, proposal, candidate, (sentence,), SELECTION) == (proposal, candidate, [])


def test_past_occurrence_can_shorten_citation_but_keeps_shared_date():
    note, proposal = past_example("es")
    performer, occurrence = proposal.facts
    other = occurrence.model_copy(update={"local_id": "other", "predicate_id": "mentioned_with"})
    proposal = proposal.model_copy(update={"facts": (performer, occurrence, other)})
    candidate = _candidate(note, proposal, SELECTION)
    amended, rebound, repairs = normalize_past_occurrences(note, proposal, candidate, _syntax("es", note["text"]), SELECTION)
    assert amended.facts[-1] == other and amended.mentions == proposal.mentions
    assert not rebound.rejected_members
    repair, = repairs
    assert repair["original_date"] == repair["repaired_date"]


def test_past_occurrence_keeps_deadline_evidence_even_with_the_same_dependencies():
    note, proposal = past_example("en", deadline=True)
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    assert normalize_past_occurrences(note, proposal, candidate, _syntax("en", note["text"], deadline=True), SELECTION) == (
        proposal, candidate, [],
    )


def test_past_occurrence_preserves_date_span_shared_by_another_id():
    note, proposal = past_example("es")
    performer, occurrence = proposal.facts
    alias = proposal.mentions[-1].model_copy(update={"local_id": "date-alias"})
    other = occurrence.model_copy(update={"local_id": "other", "predicate_id": "mentioned_with",
                                           "object": occurrence.object.model_copy(update={"entity_ref": alias.local_id})})
    proposal = proposal.model_copy(update={"mentions": (*proposal.mentions, alias),
                                           "facts": (performer, occurrence, other)})
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    amended, rebound, repairs = normalize_past_occurrences(note, proposal, candidate, _syntax("es", note["text"]), SELECTION)
    assert amended.facts[-1] == other and amended.mentions == proposal.mentions
    assert not rebound.rejected_members
    repair, = repairs
    assert repair["original_date"] == repair["repaired_date"]

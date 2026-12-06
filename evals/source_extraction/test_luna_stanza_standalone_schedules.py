"""Training controls for the standalone schedule date boundary."""

from dataclasses import replace

import pytest
from luna_stanza_hybrid import _candidate, normalize_schedule_evidence
from test_luna_stanza_citations import _fact, _sentence
from test_luna_stanza_schedule_repairs import ARTICLE, SELECTION

from memorii.core.memory_evolution.stanza_native_syntax import NamedSpan
from memorii.core.semantic_ingestion.contracts import ProviderActionState, ProviderMention, ProviderSemanticProposal


def standalone_example(language, *, modal=False):
    if language == "en":
        event, cue, date, preposition = "glass rinse", "may be booked" if modal else "is booked", "the 8th of February 2033", "for"
        state_quote = f"The {event} {cue}"
    else:
        event, cue, date, preposition = "prueba del generador", "podría quedar agendada" if modal else "quedó agendada", "el 14 de junio de 2033", "para"
        state_quote = f"La {event} {cue}"
    anchor = f"{preposition} {date}"
    assertion = f"{state_quote} {anchor}"
    proposal = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="e", proposed_type="event", mention_quote=event, mention_context_quote=event),
        ProviderMention(local_id="d", proposed_type="time_expression", mention_quote=date, mention_context_quote=date),
    ), facts=(_fact("scheduled_for", "e", "d", assertion, anchor),), action_states=(
        ProviderActionState(local_id="p", logical_action_local_id="action", action_anchor_quote=event,
                            role_bindings=(), state_id="planned", state_anchor_quote=cue, assertion_quote=state_quote),
    ), abstained=False)
    return {"id": f"standalone-schedule-training-{language}", "language": language, "text": f"{assertion}."}, proposal


def _hedged_citation_example(language):
    note, proposal = standalone_example(language)
    hedge = "Supposedly, " if language == "en" else "Supuestamente, "
    fact, = proposal.facts
    state, = proposal.action_states
    assertion = fact.assertion_quote[0].lower() + fact.assertion_quote[1:]
    state_quote = state.assertion_quote[0].lower() + state.assertion_quote[1:]
    amended = proposal.model_copy(update={"facts": (fact.model_copy(update={"assertion_quote": assertion}),),
                                         "action_states": (state.model_copy(update={"assertion_quote": state_quote}),)})
    return {**note, "text": f"{hedge}{assertion}."}, amended, hedge


def _with_event_article(proposal):
    event, date = proposal.mentions
    state, = proposal.action_states
    full_event = f"{state.assertion_quote.split()[0]} {event.mention_quote}"
    return proposal.model_copy(update={
        "mentions": (event.model_copy(update={"mention_quote": full_event, "mention_context_quote": full_event}), date),
        "action_states": (state.model_copy(update={"action_anchor_quote": full_event}),),
    })


def _syntax(language, text):
    if language == "en":
        parts = [("The", 3, "det", "DET"), ("glass", 3, "compound", "NOUN"), ("rinse", 5, "nsubj:pass", "NOUN"),
                 ("is", 5, "aux:pass", "AUX"), ("booked", 0, "root", "VERB"), ("for", 8, "case", "ADP"),
                 ("the", 8, "det", "DET"), ("8th", 5, "obl", "ADJ"), ("of", 10, "case", "ADP"),
                 ("February", 8, "nmod", "PROPN"), ("2033", 10, "nummod", "NUM"), (".", 5, "punct", "PUNCT")]
        article = 6
    else:
        parts = [("La", 2, "det", "DET"), ("prueba", 6, "nsubj", "NOUN"), ("del", 4, "case", "ADP"),
                 ("generador", 2, "nmod", "NOUN"), ("quedó", 6, "cop", "AUX"), ("agendada", 0, "root", "ADJ"),
                 ("para", 9, "case", "ADP"), ("el", 9, "det", "DET"), ("14", 6, "obl", "NUM"),
                 ("de", 11, "case", "ADP"), ("junio", 9, "nmod", "NOUN"), ("de", 13, "case", "ADP"),
                 ("2033", 11, "nmod", "NUM"), (".", 6, "punct", "PUNCT")]
        article = 7
    sentence = _sentence(text, parts)
    tokens = list(sentence.tokens)
    tokens[0] = replace(tokens[0], features=ARTICLE)
    tokens[article] = replace(tokens[article], features=ARTICLE)
    if language == "en":
        tokens[article + 1] = replace(tokens[article + 1], features=frozenset({"NumType=Ord"}))
    return (replace(sentence, tokens=tuple(tokens)),)


def verify_standalone_repair(note, proposal, sentences):
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    assert normalize_schedule_evidence(note, proposal, candidate, sentences, SELECTION) == (proposal, candidate, [])
    amended, rebound, repairs = normalize_schedule_evidence(note, proposal, candidate, sentences, SELECTION,
                                                           allow_standalone=True)
    assert amended.facts == proposal.facts and amended.action_states == proposal.action_states
    assert amended.mentions[0] == proposal.mentions[0]
    assert amended.mentions[1].mention_quote == proposal.mentions[1].mention_quote.split(" ", 1)[1]
    assert not rebound.rejected_members and rebound.proposal == amended
    repair, = repairs
    assert repair["standalone"] and repair["original_quote"] == repair["repaired_quote"]


def verify_standalone_training(analyze):
    for language in ("en", "es"):
        note, proposal = standalone_example(language)
        verify_standalone_repair(note, proposal, analyze(note["text"], language))
        modal = standalone_example(language, modal=True)
        hedged_note, hedged_proposal, _ = _hedged_citation_example(language)
        for note, proposal in (modal, (hedged_note, hedged_proposal)):
            candidate = _candidate(note, proposal, SELECTION)
            assert not candidate.rejected_members
            assert normalize_schedule_evidence(note, proposal, candidate, analyze(note["text"], language), SELECTION,
                                               allow_standalone=True) == (proposal, candidate, [])


def verify_event_article_repair(note, proposal, sentences):
    original = _with_event_article(proposal)
    candidate = _candidate(note, original, SELECTION)
    assert not candidate.rejected_members
    date_only, _, _ = normalize_schedule_evidence(note, original, candidate, sentences, SELECTION, allow_standalone=True)
    assert date_only.mentions[0] == original.mentions[0] and date_only.action_states == original.action_states
    amended, rebound, repairs = normalize_schedule_evidence(note, original, candidate, sentences, SELECTION,
                                                           allow_standalone=True, trim_standalone_event_articles=True)
    event = proposal.mentions[0].mention_quote
    assert amended.mentions[0].mention_quote == event and amended.mentions[1] == date_only.mentions[1]
    assert amended.action_states == proposal.action_states
    assert amended.facts == (original.facts[0].model_copy(update={
        "assertion_quote": original.facts[0].assertion_quote.split(" ", 1)[1],
    }),)
    assert rebound.proposal == amended and not rebound.rejected_members
    repair, = repairs
    assert repair["repaired_event"] == event and repair["original_event"] == original.mentions[0].mention_quote


def verify_event_article_training(analyze):
    for language in ("en", "es"):
        note, proposal = standalone_example(language)
        verify_event_article_repair(note, proposal, analyze(note["text"], language))
        for note, proposal in (standalone_example(language, modal=True), _hedged_citation_example(language)[:2]):
            original = _with_event_article(proposal)
            candidate = _candidate(note, original, SELECTION)
            assert not candidate.rejected_members
            assert normalize_schedule_evidence(note, original, candidate, analyze(note["text"], language), SELECTION,
                                               allow_standalone=True, trim_standalone_event_articles=True) == (
                original, candidate, [],
            )


@pytest.mark.parametrize("language", ["en", "es"])
def test_standalone_event_article_rebinds_event_state_and_citation(language):
    note, proposal = standalone_example(language)
    verify_event_article_repair(note, proposal, _syntax(language, note["text"]))


@pytest.mark.parametrize("restriction", ["named_event", "proper_modifier_without_ner", "shared_event", "second_state"])
def test_standalone_event_article_preserves_protected_spans(restriction):
    note, proposal = standalone_example("es")
    proposal = _with_event_article(proposal)
    sentence, = _syntax("es", note["text"])
    schedule, = proposal.facts
    state, = proposal.action_states
    if restriction == "named_event":
        sentence = replace(sentence, names=(NamedSpan(0, len(proposal.mentions[0].mention_quote), "EVENT"),))
    elif restriction == "proper_modifier_without_ner":
        tokens = sentence.tokens
        sentence = replace(sentence, tokens=(*tokens[:3], replace(tokens[3], upos="PROPN"), *tokens[4:]))
    elif restriction == "shared_event":
        other = schedule.model_copy(update={"local_id": "other", "predicate_id": "mentioned_with"})
        proposal = proposal.model_copy(update={"facts": (schedule, other)})
    else:
        other = state.model_copy(update={"local_id": "state-other", "state_id": "reported"})
        proposal = proposal.model_copy(update={"action_states": (state, other)})
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    amended, _, repairs = normalize_schedule_evidence(note, proposal, candidate, (sentence,), SELECTION,
                                                     allow_standalone=True, trim_standalone_event_articles=True)
    assert amended.mentions[0] == proposal.mentions[0]
    assert amended.facts == proposal.facts and amended.action_states == proposal.action_states
    assert not any("repaired_event" in repair for repair in repairs)


@pytest.mark.parametrize("language", ["en", "es"])
def test_standalone_keeps_assertion_and_only_rebinds_date(language):
    note, proposal = standalone_example(language)
    verify_standalone_repair(note, proposal, _syntax(language, note["text"]))


@pytest.mark.parametrize("language", ["en", "es"])
def test_standalone_keeps_date_when_citation_omits_a_hedge(language):
    note, proposal, hedge = _hedged_citation_example(language)
    source, _ = standalone_example(language)
    sentence, = _syntax(language, source["text"])
    tokens = tuple(replace(token, start=token.start + len(hedge), end=token.end + len(hedge))
                   for token in sentence.tokens)
    hedge_token = replace(tokens[0], id=len(tokens) + 1, relation="advmod", upos="ADV", start=0, end=len(hedge) - 2)
    sentences = (replace(sentence, tokens=(hedge_token, *tokens)),)
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    assert normalize_schedule_evidence(note, proposal, candidate, sentences, SELECTION,
                                       allow_standalone=True) == (proposal, candidate, [])


@pytest.mark.parametrize("restriction", ["unconfirmed", "shared_date", "reported", "conditional", "second_event"])
def test_standalone_abstains_on_ambiguous_training_controls(restriction):
    note, proposal = standalone_example("es")
    sentence, = _syntax("es", note["text"])
    fact, = proposal.facts
    if restriction == "unconfirmed":
        proposal = proposal.model_copy(update={"action_states": ()})
    elif restriction == "shared_date":
        other = fact.model_copy(update={"local_id": "other", "predicate_id": "mentioned_with"})
        proposal = proposal.model_copy(update={"facts": (fact, other)})
    elif restriction == "reported":
        proposal = proposal.model_copy(update={"facts": (fact.model_copy(update={"commitment": "reported"}),)})
    elif restriction == "conditional":
        tokens = sentence.tokens
        sentence = replace(sentence, tokens=(*tokens[:4], replace(tokens[4], features=frozenset({"Mood=Cnd"})),
                                             *tokens[5:]))
    else:
        other = ProviderMention(local_id="other", proposed_type="event", mention_quote="generador",
                                mention_context_quote="generador")
        proposal = proposal.model_copy(update={"mentions": (*proposal.mentions, other)})
    candidate = _candidate(note, proposal, SELECTION)
    assert normalize_schedule_evidence(note, proposal, candidate, (sentence,), SELECTION,
                                       allow_standalone=True) == (proposal, candidate, [])

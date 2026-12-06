"""Training-only controls for the optional Stanza evidence repairs."""

from dataclasses import replace

import pytest
from luna_stanza_hybrid import _candidate, normalize_leading_articles, normalize_schedule_evidence
from test_luna_stanza_citations import _fact, _sentence

from memorii.core.semantic_ingestion.contracts import ProviderActionState, ProviderMention, ProviderSemanticProposal

SELECTION = "a" * 64
ARTICLE = frozenset({"Definite=Def", "PronType=Art"})


def training_example(language):
    if language == "en":
        actor, event, date, date_anchor, cue = "Nessa Cole", "inspect the pump", "July 22", "on July 22", "assigns"
        assignment = f"The itinerary {cue} {actor} to {event}"
    else:
        actor, event, date, date_anchor, cue = "Liz Vega", "archivará los recibos", "el 22 de julio", "el 22 de julio", "archivará"
        assignment = f"{actor} {event}"
    text = f"{assignment} {date_anchor}."
    mentions = tuple(ProviderMention(local_id=identifier, mention_quote=quote, mention_context_quote=quote,
                                     proposed_type=type_name)
                     for identifier, quote, type_name in (("actor", actor, "person"), ("event", event, "event"),
                                                          ("date", date, "time_expression")))
    proposal = ProviderSemanticProposal(mentions=mentions, facts=(
        _fact("assigned_to", "event", "actor", assignment, cue),
        _fact("scheduled_for", "event", "date", text[:-1], date_anchor),
    ), action_states=(ProviderActionState(local_id="planned", logical_action_local_id="action", state_id="planned",
                                         action_anchor_quote=event, state_anchor_quote=cue, assertion_quote=assignment,
                                         role_bindings=()),), abstained=False)
    return {"id": f"schedule-training-{language}", "language": language, "text": text}, proposal


def _training_syntax(language, text):
    if language == "en":
        parts = [("The", 2, "det", "DET"), ("itinerary", 3, "nsubj", "NOUN"),
                 ("assigns", 0, "root", "VERB"), ("Nessa", 3, "obj", "PROPN"),
                 ("Cole", 4, "flat", "PROPN"), ("to", 7, "mark", "PART"),
                 ("inspect", 3, "xcomp", "VERB"), ("the", 9, "det", "DET"),
                 ("pump", 7, "obj", "NOUN"), ("on", 11, "case", "ADP"),
                 ("July", 7, "obl", "PROPN"), ("22", 11, "nummod", "NUM"), (".", 3, "punct", "PUNCT")]
        article_index = 0
    else:
        parts = [("Liz", 3, "nsubj", "PROPN"), ("Vega", 1, "flat", "PROPN"),
                 ("archivará", 0, "root", "VERB"), ("los", 5, "det", "DET"),
                 ("recibos", 3, "obj", "NOUN"), ("el", 7, "det", "DET"), ("22", 3, "obl", "NUM"),
                 ("de", 9, "case", "ADP"), ("julio", 7, "nmod", "NOUN"), (".", 3, "punct", "PUNCT")]
        article_index = 5
    sentence = _sentence(text, parts)
    tokens = list(sentence.tokens)
    tokens[article_index] = replace(tokens[article_index], features=ARTICLE)
    return (replace(sentence, tokens=tuple(tokens)),)


def verify_training_repairs(language, note, proposal, sentences):
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    if language == "en":
        unguarded = normalize_leading_articles(note, proposal, candidate, sentences, SELECTION)
        guarded = normalize_leading_articles(note, proposal, candidate, sentences, SELECTION,
                                             protect_assignment_subject=True)
        assert unguarded[0].facts[0].assertion_quote.startswith("itinerary ")
        assert guarded[0].facts[0] == proposal.facts[0]
    amended, rebound, repairs = normalize_schedule_evidence(note, proposal, candidate, sentences, SELECTION)
    expected = "inspect the pump on July 22" if language == "en" else "archivará los recibos el 22 de julio"
    assert amended.facts == (proposal.facts[0], proposal.facts[1].model_copy(update={"assertion_quote": expected}))
    assert amended.mentions[-1].mention_quote == ("July 22" if language == "en" else "22 de julio")
    assert amended.action_states == proposal.action_states
    assert rebound.proposal == amended and not rebound.rejected_members
    assert len(repairs) == 1 and repairs[0]["repaired_quote"] == expected
    if language == "en":
        combined, rebound, _ = normalize_schedule_evidence(note, guarded[0], guarded[1], sentences, SELECTION)
        assert combined.facts == amended.facts and rebound.proposal == combined
        assert not rebound.rejected_members


def verify_training_scope_guards(analyze):
    """Use local syntax to preserve uncertainty even on an overconfident proposal."""
    controls = (("en", "assigns", "may assign", "assign"), ("en", "assigns", "probably assigns", "assigns"),
                ("es", "archivará", "puede archivar", "puede"))
    for language, verb, words, cue in controls:
        original, proposal = training_example(language)
        note = {**original, "text": original["text"].replace(verb, words, 1)}
        assignment, schedule = proposal.facts
        state, = proposal.action_states
        mentions = proposal.mentions
        action = state.action_anchor_quote
        if language == "es":
            actor, event, date = mentions
            action = action.replace("archivará", "archivar")
            mentions = (actor, event.model_copy(update={"mention_quote": action, "mention_context_quote": action}), date)
        offered = proposal.model_copy(update={"facts": (
            assignment.model_copy(update={"assertion_quote": assignment.assertion_quote.replace(verb, words, 1),
                                          "predicate_anchor_quote": cue}),
            schedule.model_copy(update={"assertion_quote": schedule.assertion_quote.replace(verb, words, 1)}),
        ), "mentions": mentions, "action_states": (state.model_copy(update={
            "assertion_quote": state.assertion_quote.replace(verb, words, 1), "state_anchor_quote": cue,
            "action_anchor_quote": action,
        }),)})
        candidate = _candidate(note, offered, SELECTION)
        assert not candidate.rejected_members
        assert normalize_schedule_evidence(note, offered, candidate, analyze(note["text"], language), SELECTION) == (
            offered, candidate, [],
        )


@pytest.mark.parametrize("language", ["en", "es"])
def test_repairs_on_training_example(language):
    note, proposal = training_example(language)
    verify_training_repairs(language, note, proposal, _training_syntax(language, note["text"]))


@pytest.mark.parametrize("restriction", ["reported", "condition", "modal_prefix", "hedged_prefix", "no_assignment",
                                         "no_planned_state", "shared_date"])
def test_schedule_repair_does_not_infer_semantics(restriction):
    note, proposal = training_example("es")
    sentence, = _training_syntax("es", note["text"])
    assignment, schedule = proposal.facts
    if restriction == "reported":
        proposal = proposal.model_copy(update={"facts": (assignment, schedule.model_copy(update={
            "commitment": "reported", "attributed_to_entity_ref": "actor",
        }))})
    elif restriction == "condition":
        sentence = replace(sentence, tokens=(*sentence.tokens[:-1], replace(sentence.tokens[-1], relation="advcl")))
    elif restriction in ("modal_prefix", "hedged_prefix"):
        prefix = replace(sentence.tokens[0], relation="aux" if restriction == "modal_prefix" else "advmod")
        sentence = replace(sentence, tokens=(prefix, *sentence.tokens[1:]))
    elif restriction == "no_assignment":
        proposal = proposal.model_copy(update={"facts": (schedule,)})
    elif restriction == "no_planned_state":
        proposal = proposal.model_copy(update={"action_states": ()})
    else:
        other = _fact("occurred_at", "event", "date", schedule.assertion_quote, schedule.predicate_anchor_quote)
        proposal = proposal.model_copy(update={"facts": (assignment, schedule, other)})
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    amended, rebound, repairs = normalize_schedule_evidence(note, proposal, candidate, (sentence,), SELECTION)
    if restriction == "shared_date":
        assert amended.mentions == proposal.mentions
        assert amended.facts[-1] == proposal.facts[-1]
        assert not rebound.rejected_members and len(repairs) == 1
    else:
        assert (amended, rebound, repairs) == (proposal, candidate, [])

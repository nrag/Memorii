"""Training controls for shortening a performer citation with a fronted date."""

from dataclasses import replace

import pytest
from luna_stanza_hybrid import _candidate, normalize_past_occurrences
from test_luna_stanza_citations import _fact, _sentence
from test_luna_stanza_schedule_repairs import ARTICLE, SELECTION

from memorii.core.semantic_ingestion.contracts import ProviderActionState, ProviderMention, ProviderSemanticProposal


def _training_example(language, *, deadline=False):
    if language == "en":
        actor, date, verb, obj = "Mina Chow", "23 October 2037", "repaired", "the valve"
        prefix = f"{'By' if deadline else 'On'} {date}"
    else:
        actor, date, verb, obj = "Iván Mora", "El 11 de abril de 2034", "aseguró", "el bastidor"
        prefix = f"Para el {date[3:]}" if deadline else date
        if deadline:
            date = date[0].lower() + date[1:]
    event = f"{verb} {obj}"
    performed = f"{actor} {event}"
    assertion = f"{prefix}, {performed}"
    proposal = ProviderSemanticProposal(mentions=tuple(
        ProviderMention(local_id=identifier, proposed_type=kind, mention_quote=value, mention_context_quote=value)
        for identifier, kind, value in (("actor", "person", actor), ("event", "event", event),
                                        ("date", "time_expression", date))
    ), facts=(_fact("performed_by", "event", "actor", assertion, verb),
              _fact("occurred_at", "event", "date", assertion, prefix)), action_states=(
        ProviderActionState(local_id="completed", logical_action_local_id="action", role_bindings=(),
                            action_anchor_quote=event, state_id="completed", state_anchor_quote=verb,
                            assertion_quote=performed),
    ), abstained=False)
    return {"id": f"fronted-performer-training-{language}", "language": language, "text": f"{assertion}."}, proposal


def _syntax(language, text, *, deadline=False):
    if language == "en":
        parts = [("By" if deadline else "On", 2, "case", "ADP"), ("23", 8, "obl", "NUM"),
                 ("October", 2, "nmod", "PROPN"), ("2037", 3, "nummod", "NUM"), (",", 2, "punct", "PUNCT"),
                 ("Mina", 8, "nsubj", "PROPN"), ("Chow", 6, "flat", "PROPN"), ("repaired", 0, "root", "VERB"),
                 ("the", 10, "det", "DET"), ("valve", 8, "obj", "NOUN"), (".", 8, "punct", "PUNCT")]
        article = None
    else:
        parts = [("El", 2, "det", "DET"), ("11", 10, "obl", "NUM"), ("de", 4, "case", "ADP"),
                 ("abril", 2, "nmod", "NOUN"), ("de", 6, "case", "ADP"), ("2034", 4, "nmod", "NUM"),
                 (",", 2, "punct", "PUNCT"), ("Iván", 10, "nsubj", "PROPN"), ("Mora", 8, "flat", "PROPN"),
                 ("aseguró", 0, "root", "VERB"), ("el", 12, "det", "DET"), ("bastidor", 10, "obj", "NOUN"),
                 (".", 10, "punct", "PUNCT")]
        article = 0
    sentence = _sentence(text, parts)
    root = next(token for token in sentence.tokens if token.role == "root")
    tokens = list(sentence.tokens)
    tokens[0] = replace(tokens[0], lemma=tokens[0].lemma.casefold())
    tokens[root.id - 1] = replace(root, features=frozenset({"Tense=Past", "VerbForm=Fin"}))
    if article is not None:
        tokens[article] = replace(tokens[article], features=ARTICLE)
    return (replace(sentence, tokens=tuple(tokens)),)


def _verify_performer_repair(note, proposal, sentences):
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    assert normalize_past_occurrences(note, proposal, candidate, sentences, SELECTION) == (proposal, candidate, [])
    amended, rebound, repairs = normalize_past_occurrences(note, proposal, candidate, sentences, SELECTION,
                                                            trim_fronted_performer_citations=True)
    performer, occurrence = proposal.facts
    state, = proposal.action_states
    assert amended == proposal.model_copy(update={"facts": (
        performer.model_copy(update={"assertion_quote": state.assertion_quote}), occurrence,
    )})
    assert rebound.proposal == amended and not rebound.rejected_members
    repair, = repairs
    assert repair["rule"] == "fronted_performer_date" and repair["repaired_quote"] == state.assertion_quote


def verify_fronted_performer_training(analyze):
    for language in ("en", "es"):
        note, proposal = _training_example(language)
        _verify_performer_repair(note, proposal, analyze(note["text"], language))
        note, proposal = _training_example(language, deadline=True)
        candidate = _candidate(note, proposal, SELECTION)
        assert not candidate.rejected_members
        assert normalize_past_occurrences(note, proposal, candidate, analyze(note["text"], language), SELECTION,
                                          trim_fronted_performer_citations=True) == (proposal, candidate, [])


@pytest.mark.parametrize("language", ["en", "es"])
def test_fronted_performer_training_changes_only_its_citation(language):
    note, proposal = _training_example(language)
    _verify_performer_repair(note, proposal, _syntax(language, note["text"]))


@pytest.mark.parametrize("restriction", ["deadline", "missing_occurrence", "date_anchor", "reported_occurrence"])
def test_fronted_performer_requires_independent_exact_occurrence(restriction):
    deadline = restriction == "deadline"
    note, proposal = _training_example("en", deadline=deadline)
    performer, occurrence = proposal.facts
    if restriction == "missing_occurrence":
        proposal = proposal.model_copy(update={"facts": (performer,)})
    elif restriction == "date_anchor":
        proposal = proposal.model_copy(update={"facts": (
            performer.model_copy(update={"predicate_anchor_quote": proposal.mentions[-1].mention_quote}), occurrence,
        )})
    elif restriction == "reported_occurrence":
        proposal = proposal.model_copy(update={"facts": (performer, occurrence.model_copy(update={"commitment": "reported"}))})
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    assert normalize_past_occurrences(note, proposal, candidate, _syntax("en", note["text"], deadline=deadline), SELECTION,
                                      trim_fronted_performer_citations=True) == (proposal, candidate, [])

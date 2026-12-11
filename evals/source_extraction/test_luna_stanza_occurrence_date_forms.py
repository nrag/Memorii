"""Independent training controls for two Spanish occurrence date forms."""

from dataclasses import replace

import pytest
from luna_stanza_hybrid import _candidate, normalize_past_occurrences
from test_luna_stanza_citations import _fact, _sentence
from test_luna_stanza_schedule_repairs import ARTICLE, SELECTION

from memorii.core.semantic_ingestion.contracts import (
    ProviderActionState,
    ProviderMention,
    ProviderSemanticProposal,
)


def _training_example(form):
    if form == "fronted":
        actor, verb, target = "Marta Díaz", "entregó", "paquete"
        bare_date = "23 de abril de 2038"
        article_date = f"El {bare_date}"
        event = f"{verb} el {target}"
        occurrence = f"{article_date}, {actor} {event}"
        date_mention, date_anchor = article_date, article_date
    else:
        actor, verb, target = "Ana Torres", "instaló", "antena"
        bare_date = "14 de febrero de 2037"
        article_date = f"el {bare_date}"
        event = f"{verb} la {target}"
        date_anchor = f"para {article_date}" if form == "deadline" else article_date
        occurrence = f"{actor} {event} {date_anchor}"
        date_mention = bare_date

    performed = f"{actor} {event}"
    proposal = ProviderSemanticProposal(
        mentions=(
            ProviderMention(local_id="actor", proposed_type="person", mention_quote=actor, mention_context_quote=actor),
            ProviderMention(local_id="event", proposed_type="event", mention_quote=event, mention_context_quote=event),
            ProviderMention(local_id="date", proposed_type="time_expression", mention_quote=date_mention,
                            mention_context_quote=article_date),
            ProviderMention(local_id="object", proposed_type="artifact", mention_quote=target, mention_context_quote=event),
        ),
        facts=(
            _fact("performed_by", "event", "actor", performed, verb),
            _fact("occurred_at", "event", "date", occurrence, date_anchor),
            _fact("target", "event", "object", performed, verb),
        ),
        action_states=(ProviderActionState(
            local_id="completed", logical_action_local_id="action", role_bindings=(),
            action_anchor_quote=event, state_id="completed", state_anchor_quote=verb, assertion_quote=performed,
        ),),
        abstained=False,
    )
    return {"id": f"calendar-article-training-{form}", "language": "es", "text": f"{occurrence}."}, proposal


def _syntax(form, text, *, detach_article=False):
    if form == "fronted":
        parts = [
            ("El", 2, "det", "DET"), ("23", 10, "obl", "NUM"), ("de", 4, "case", "ADP"),
            ("abril", 2, "nmod", "NOUN"), ("de", 6, "case", "ADP"), ("2038", 4, "nmod", "NUM"),
            (",", 10, "punct", "PUNCT"), ("Marta", 10, "nsubj", "PROPN"), ("Díaz", 8, "flat", "PROPN"),
            ("entregó", 0, "root", "VERB"), ("el", 12, "det", "DET"), ("paquete", 10, "obj", "NOUN"),
            (".", 10, "punct", "PUNCT"),
        ]
        article_index = 0
    else:
        deadline = form == "deadline"
        article_index = 6 if deadline else 5
        day = article_index + 2
        parts = [
            ("Ana", 3, "nsubj", "PROPN"), ("Torres", 1, "flat", "PROPN"), ("instaló", 0, "root", "VERB"),
            ("la", 5, "det", "DET"), ("antena", 3, "obj", "NOUN"),
        ]
        if deadline:
            parts.append(("para", day, "case", "ADP"))
        parts.extend([
            ("el", day, "det", "DET"), ("14", 3, "obl", "NUM"), ("de", day + 2, "case", "ADP"),
            ("febrero", day, "nmod", "NOUN"), ("de", day + 4, "case", "ADP"),
            ("2037", day + 2, "nmod", "NUM"), (".", 3, "punct", "PUNCT"),
        ])
    sentence = _sentence(text, parts)
    root = next(token for token in sentence.tokens if token.role == "root")
    tokens = list(sentence.tokens)
    tokens[root.id - 1] = replace(root, features=frozenset({"Tense=Past", "VerbForm=Fin"}))
    article = tokens[article_index]
    tokens[article_index] = replace(article, features=ARTICLE, head=root.id if detach_article else article.head)
    return (replace(sentence, tokens=tuple(tokens)),)


def _assert_no_repair(note, proposal, sentences):
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    assert normalize_past_occurrences(
        note, proposal, candidate, sentences, SELECTION, allow_calendar_article_variants=True,
    ) == (proposal, candidate, [])


def _assert_repair(form, note, proposal, sentences):
    candidate = _candidate(note, proposal, SELECTION)
    assert not candidate.rejected_members
    assert normalize_past_occurrences(note, proposal, candidate, sentences, SELECTION) == (proposal, candidate, [])

    amended, rebound, repairs = normalize_past_occurrences(
        note, proposal, candidate, sentences, SELECTION, allow_calendar_article_variants=True,
    )
    actor, event, date, target = proposal.mentions
    performer, occurrence, target_fact = proposal.facts
    if form == "fronted":
        date_quote = "23 de abril de 2038"
        occurrence_quote = occurrence.assertion_quote
        changed = ("date", "mention")
    else:
        date_quote = date.mention_quote
        occurrence_quote = "instaló la antena el 14 de febrero de 2037"
        changed = ("occurred_at", "occurred_at.assertion")
    assert amended == proposal.model_copy(update={
        "mentions": (actor, event, date.model_copy(update={"mention_quote": date_quote}), target),
        "facts": (performer, occurrence.model_copy(update={"assertion_quote": occurrence_quote}), target_fact),
    })
    assert rebound.proposal == amended and not rebound.rejected_members
    before = {(quote.member_id, quote.field): quote for quote in candidate.quotes}
    after = {(quote.member_id, quote.field): quote for quote in rebound.quotes}
    assert after.keys() == before.keys()
    assert {key for key, quote in after.items() if before[key] != quote} == {changed}
    updated = after[changed]
    assert note["text"][updated.start:updated.end] == updated.quote
    repair, = repairs
    assert repair["original_quote"] == occurrence.assertion_quote
    assert repair["repaired_quote"] == occurrence_quote
    assert note["text"][repair["start"]:repair["end"]] == occurrence_quote
    assert repair["original_date"] == date.mention_quote
    assert repair["repaired_date"] == date_quote


def _shared_date(proposal, *, alias=False):
    _, occurrence, _ = proposal.facts
    date_ref = occurrence.object.entity_ref
    if alias:
        date_ref = "date-alias"
        date = proposal.mentions[2].model_copy(update={"local_id": date_ref})
        proposal = proposal.model_copy(update={"mentions": (*proposal.mentions, date)})
    shared = _fact("mentioned_with", "event", date_ref, occurrence.assertion_quote, occurrence.predicate_anchor_quote)
    return proposal.model_copy(update={"facts": (*proposal.facts, shared)})


def verify_calendar_article_training(analyze):
    """Run the independent positive and negative controls with local Stanza."""
    for form in ("trailing", "fronted"):
        note, proposal = _training_example(form)
        _assert_repair(form, note, proposal, tuple(analyze(note["text"], note["language"])))
    note, proposal = _training_example("deadline")
    _assert_no_repair(note, proposal, analyze(note["text"], note["language"]))
    note, proposal = _training_example("fronted")
    sentences = tuple(analyze(note["text"], note["language"]))
    for alias in (False, True):
        _assert_no_repair(note, _shared_date(proposal, alias=alias), sentences)


@pytest.mark.parametrize("form", ["trailing", "fronted"])
def test_opt_in_repairs_only_the_calendar_article_variant_field(form):
    note, proposal = _training_example(form)
    _assert_repair(form, note, proposal, _syntax(form, note["text"]))


@pytest.mark.parametrize("form", ["trailing", "fronted"])
def test_calendar_article_requires_attachment_to_the_date(form):
    note, proposal = _training_example(form)
    _assert_no_repair(note, proposal, _syntax(form, note["text"], detach_article=True))


def test_calendar_article_does_not_turn_a_deadline_into_an_occurrence():
    note, proposal = _training_example("deadline")
    _assert_no_repair(note, proposal, _syntax("deadline", note["text"]))


@pytest.mark.parametrize("alias", [False, True], ids=["shared-member", "shared-span"])
def test_fronted_calendar_article_preserves_shared_dates(alias):
    note, proposal = _training_example("fronted")
    _assert_no_repair(note, _shared_date(proposal, alias=alias), _syntax("fronted", note["text"]))

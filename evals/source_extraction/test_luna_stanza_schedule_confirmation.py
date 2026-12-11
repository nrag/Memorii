"""Independent bilingual training controls for schedule confirmation citations."""

from dataclasses import replace

import pytest
from luna_stanza_hybrid import _candidate, normalize_schedule_evidence, replay
from memorii.core.semantic_ingestion.contracts import (
    ProviderActionState,
    ProviderMention,
    ProviderSemanticProposal,
)
from test_luna_stanza_citations import _fact, _sentence
from test_luna_stanza_schedule_repairs import (
    ARTICLE,
    SELECTION,
    _training_syntax,
    training_example,
)
from test_luna_stanza_standalone_schedules import _syntax as standalone_syntax
from test_luna_stanza_standalone_schedules import standalone_example

# The four hand-authored training sentences cover a governing verb and a nominal
# confirmation in each language. Their dependencies match the offline Stanza packs.
_TRAINING = {
    ("en", "verb"): ("Luma", "agreed to", "service the turntable", "July 22", "on ", (
        ("Luma", 2, "nsubj", "PROPN"), ("agreed", 0, "root", "VERB"), ("to", 4, "mark", "PART"),
        ("service", 2, "xcomp", "VERB"), ("the", 6, "det", "DET"), ("turntable", 4, "obj", "NOUN"),
        ("on", 9, "case", "ADP"), ("July", 9, "nmod:unmarked", "PROPN"), ("22", 4, "obl", "NUM"),
        (".", 2, "punct", "PUNCT"),
    ), {"agreed": "agree"}),
    ("en", "nominal"): ("Ivo", "has an approved plan to", "varnish the floor", "June 18", "on ", (
        ("Ivo", 2, "nsubj", "PROPN"), ("has", 0, "root", "VERB"), ("an", 5, "det", "DET"),
        ("approved", 5, "amod", "VERB"), ("plan", 2, "obj", "NOUN"), ("to", 7, "mark", "PART"),
        ("varnish", 5, "acl", "VERB"), ("the", 9, "det", "DET"), ("floor", 7, "obj", "NOUN"),
        ("on", 12, "case", "ADP"), ("June", 12, "nmod:unmarked", "PROPN"), ("18", 7, "obl", "NUM"),
        (".", 2, "punct", "PUNCT"),
    ), {"approved": "approve"}),
    ("es", "verb"): ("Rina", "acordó", "calibrar la vitrina", "el 23 de marzo", "", (
        ("Rina", 2, "nsubj", "PROPN"), ("acordó", 0, "root", "VERB"), ("calibrar", 2, "xcomp", "VERB"),
        ("la", 5, "det", "DET"), ("vitrina", 3, "obj", "NOUN"), ("el", 7, "det", "DET"),
        ("23", 3, "obl", "NUM"), ("de", 9, "case", "ADP"), ("marzo", 7, "nmod", "NOUN"),
        (".", 2, "punct", "PUNCT"),
    ), {"acordó": "acordar"}),
    ("es", "nominal"): ("Rina", "tiene una cita confirmada para", "reparar el proyector", "el 23 de marzo", "", (
        ("Rina", 2, "nsubj", "PROPN"), ("tiene", 0, "root", "VERB"), ("una", 4, "det", "DET"),
        ("cita", 2, "obj", "NOUN"), ("confirmada", 4, "amod", "ADJ"), ("para", 7, "mark", "ADP"),
        ("reparar", 5, "advcl", "VERB"), ("el", 9, "det", "DET"), ("proyector", 7, "obj", "NOUN"),
        ("el", 11, "det", "DET"), ("23", 7, "obl", "NUM"), ("de", 13, "case", "ADP"),
        ("marzo", 11, "nmod", "NOUN"), (".", 2, "punct", "PUNCT"),
    ), {"confirmada": "confirmado"}),
}


def _example(language, form):
    actor, cue, action, date, preposition, parts, lemmas = _TRAINING[language, form]
    assignment, anchor = f"{actor} {cue} {action}", f"{preposition}{date}"
    assertion = f"{assignment} {anchor}"
    note = {"id": f"confirmation-training-{language}-{form}", "language": language, "text": f"{assertion}.",
            "expected": {"entities": [], "relationships": []}}
    mentions = tuple(ProviderMention(local_id=identifier, mention_quote=quote, mention_context_quote=quote,
                                     proposed_type=kind)
                     for identifier, quote, kind in (("actor", actor, "person"), ("event", action, "event"),
                                                     ("date", date, "time_expression")))
    proposal = ProviderSemanticProposal(mentions=mentions, facts=(
        _fact("assigned_to", "event", "actor", assignment, cue),
        _fact("scheduled_for", "event", "date", assertion, anchor),
    ), action_states=(ProviderActionState(local_id="planned", logical_action_local_id="action", state_id="planned",
                                         action_anchor_quote=action, state_anchor_quote=cue, assertion_quote=assignment,
                                         role_bindings=()),), abstained=False)
    sentence = _sentence(note["text"], parts)
    date_start = assertion.rindex(date)
    features = {assertion.index(action): frozenset({"VerbForm=Inf"})}
    if language == "es":
        features[date_start] = ARTICLE
    tokens = tuple(replace(token, lemma=lemmas.get(token.lemma, token.lemma),
                           features=features.get(token.start, token.features)) for token in sentence.tokens)
    return note, proposal, replace(sentence, tokens=tokens)


def _verify_protection(note, proposal, sentences):
    candidate = _candidate(note, proposal, SELECTION)
    control, _, _ = normalize_schedule_evidence(note, proposal, candidate, sentences, SELECTION)
    guarded, rebound, repairs = normalize_schedule_evidence(note, proposal, candidate, sentences, SELECTION,
                                                          protect_schedule_confirmation=True)
    assignment, schedule = proposal.facts
    event, date = proposal.mentions[1:]
    assert control.facts[1].assertion_quote == f"{event.mention_quote} {schedule.predicate_anchor_quote}"
    assert guarded.facts == (assignment, schedule)
    assert guarded.action_states == control.action_states == proposal.action_states
    assert guarded.mentions == control.mentions
    assert guarded.mentions[-1].mention_quote == date.mention_quote.removeprefix("el ")
    assert not candidate.rejected_members and not rebound.rejected_members and rebound.proposal == guarded
    if note["language"] == "es":
        repair, = repairs
        assert repair["original_quote"] == repair["repaired_quote"] == schedule.assertion_quote
    else:
        assert not repairs


def verify_training_with_stanza(analyze):
    for language, form in _TRAINING:
        note, proposal, _ = _example(language, form)
        _verify_protection(note, proposal, analyze(note["text"], language))


@pytest.mark.parametrize(("language", "form"), _TRAINING)
def test_preserves_anchored_confirmation_and_safely_rebinds_date(language, form):
    note, proposal, sentence = _example(language, form)
    _verify_protection(note, proposal, (sentence,))


@pytest.mark.parametrize("language", ["en", "es"])
def test_ordinary_assignment_and_standalone_date_repairs_continue(language):
    note, proposal = training_example(language)
    candidate = _candidate(note, proposal, SELECTION)
    args = note, proposal, candidate, _training_syntax(language, note["text"]), SELECTION
    control = normalize_schedule_evidence(*args)
    assert control[2] and control[0].facts[-1] != proposal.facts[-1]
    assert normalize_schedule_evidence(*args, protect_schedule_confirmation=True) == control

    note, proposal = standalone_example(language)
    candidate = _candidate(note, proposal, SELECTION)
    args = note, proposal, candidate, standalone_syntax(language, note["text"]), SELECTION
    control = normalize_schedule_evidence(*args, allow_standalone=True)
    assert control[2] and control[0].mentions[-1] != proposal.mentions[-1]
    assert normalize_schedule_evidence(*args, allow_standalone=True, protect_schedule_confirmation=True) == control


@pytest.mark.parametrize("restriction", ["unanchored", "unrelated_syntax"])
def test_confirmation_must_be_anchored_to_the_event(restriction):
    note, proposal, sentence = _example("en", "nominal")
    if restriction == "unanchored":
        assignment, schedule = proposal.facts
        state, = proposal.action_states
        proposal = proposal.model_copy(update={
            "facts": (assignment.model_copy(update={"predicate_anchor_quote": "has"}), schedule),
            "action_states": (state.model_copy(update={"state_anchor_quote": "has"}),),
        })
    else:
        tokens = tuple(replace(token, head=2, relation="xcomp") if token.lemma == "varnish" else token
                       for token in sentence.tokens)
        sentence = replace(sentence, tokens=tokens)
    candidate = _candidate(note, proposal, SELECTION)
    args = note, proposal, candidate, (sentence,), SELECTION
    control = normalize_schedule_evidence(*args)
    assert not candidate.rejected_members and control[2]
    assert normalize_schedule_evidence(*args, protect_schedule_confirmation=True) == control


def test_replay_confirmation_guard_requires_opt_in():
    note, proposal, sentence = _example("es", "nominal")
    candidate = _candidate(note, proposal, SELECTION)
    baseline = {"selection_digest": SELECTION, "cases": [{
        "id": note["id"], "language": note["language"], "proposal": proposal.model_dump(mode="json"),
        "candidate": candidate.model_dump(mode="json"), "transport_outcome": "accepted",
        "transport_rejected_members": [], "elapsed_ms": 0, "provider_attempts": 1,
    }]}

    class TrainingAnalyzer:
        def analyze(self, text, language):
            assert (text, language) == (note["text"], note["language"])
            return (sentence,)

    control = replay([note], baseline, TrainingAnalyzer(), repair_schedules=True)["cases"][0]
    guarded = replay([note], baseline, TrainingAnalyzer(), repair_schedules=True,
                     protect_schedule_confirmation=True)["cases"][0]
    assert control["proposal"]["facts"][1]["assertion_quote"].startswith("reparar ")
    assert guarded["proposal"]["facts"][1]["assertion_quote"] == proposal.facts[1].assertion_quote
    assert guarded["binding_rejected_members"] == control["binding_rejected_members"] == []

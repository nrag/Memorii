"""Frozen bilingual validation notes and controlled provider payloads.

These notes are supplied to the direct class. Qualification rules are
independent of the named entities, dates, and expected graph outcomes here.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class LanguageNotes:
    language: str
    person: str
    prior_person: str
    reporter: str
    task: str
    event: str
    target: str
    lead: str
    denial: str
    inverse: str
    reported: str
    correction: str
    withdrawal: str
    schedule: str
    relative: str
    completed: str
    planned: str
    lead_anchor: str
    inverse_anchor: str
    schedule_anchor: str
    completion_anchor: str
    plan_anchor: str
    replacement_anchor: str
    withdrawal_anchor: str


NOTES = (
    LanguageNotes(
        "en", "Inez Valdés", "Nerea Solís", "Samira Choi", "T-14", "kiln inspection", "kiln",
        "Inez Valdés (staff E-28) is the lead on task T-14.",
        "Inez Valdés (staff E-28) is not the lead on task T-14.",
        "Task T-14 has Inez Valdés (staff E-28) as its lead.",
        "Samira Choi (staff E-52) reports that Inez Valdés (staff E-28) is the lead on task T-14.",
        "Correction: Inez Valdés (staff E-28) replaces Nerea Solís (staff E-17) as lead on task T-14.",
        "Withdrawal: Inez Valdés (staff E-28) is the lead on task T-14.",
        "The kiln inspection (job K-8) is scheduled for 2027-05-19.",
        "The kiln inspection (job K-8) is scheduled for tomorrow.",
        "Inez Valdés (staff E-28) completed the kiln inspection (job K-8) on the kiln K-3 on 2027-05-16.",
        "Inez Valdés (staff E-28) will perform the kiln inspection (job K-8) on the kiln K-3 on 2027-05-18.",
        "lead", "lead", "scheduled for", "completed", "will perform", "replaces", "Withdrawal",
    ),
    LanguageNotes(
        "es", "Inés Valdés", "Nerea Solís", "Samira Choi", "T-14", "inspección del horno", "horno",
        "Inés Valdés (personal E-28) lidera la tarea T-14.",
        "Inés Valdés (personal E-28) no lidera la tarea T-14.",
        "La tarea T-14 tiene a Inés Valdés (personal E-28) como líder.",
        "Samira Choi (personal E-52) informa que Inés Valdés (personal E-28) lidera la tarea T-14.",
        "Corrección: Inés Valdés (personal E-28) sustituye a Nerea Solís (personal E-17) como líder de la tarea T-14.",
        "Retiro: Inés Valdés (personal E-28) lidera la tarea T-14.",
        "La inspección del horno (trabajo K-8) está prevista para 2027-05-19.",
        "La inspección del horno (trabajo K-8) está prevista para mañana.",
        "Inés Valdés (personal E-28) completó la inspección del horno (trabajo K-8) sobre el horno K-3 el 2027-05-16.",
        "Inés Valdés (personal E-28) realizará la inspección del horno (trabajo K-8) sobre el horno K-3 el 2027-05-18.",
        "lidera", "líder", "prevista para", "completó", "realizará", "sustituye", "Retiro",
    ),
)

SCHEDULE_DAY = "2027-05-19"


def entity(index, quote, category, *, occurrence=1):
    return {
        "id": index, "type": category, "quote": quote, "occurrence": occurrence,
        "state": "none", "state_anchor": None, "state_evidence": None,
    }


def relation(predicate, subject, obj, text, anchor, *, polarity="positive", commitment="asserted", attribution=None):
    return {
        "predicate": predicate, "subject_id": subject, "object_id": obj,
        "evidence": text, "anchor": anchor, "polarity": polarity,
        "commitment": commitment, "attributed_to_id": attribution,
    }


def nested_relation(identifier, predicate, subject, obj, text, anchor):
    return {
        "id": identifier, "label": predicate, "subject_id": str(subject), "object_id": str(obj),
        "assertion_quote": text, "anchor_quote": anchor, "polarity": "positive",
        "commitment": "asserted", "attributed_to_id": None, "temporal_quotes": [],
    }


def envelope(entities=(), relationships=(), *, actions=(), corrections=(), retractions=()):
    return {
        "entities": list(entities), "relationships": list(relationships),
        "action_states": list(actions), "corrections": list(corrections), "retractions": list(retractions),
    }

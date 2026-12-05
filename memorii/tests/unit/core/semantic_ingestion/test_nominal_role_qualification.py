"""The opt-in qualifier needs replayed lexical, role and source evidence."""
from dataclasses import replace

import pytest
from memorii.core.semantic_ingestion.nominal_role_qualification import (
    NominalReading,
    NominalRoleEnrollment,
    NominalRoleEvidence,
    SemanticArgumentEvidence,
    qualifies_nominal_role_fact,
)
from memorii.core.semantic_ingestion.source_literal_qualification import source_relation_evidence
from tests.unit.core.semantic_ingestion.test_source_literal_qualification import _setup


class ReplayingVerifier:
    def __init__(self, approved):
        self.approved = approved

    def verify(self, *, evidence, source, proposal):
        return evidence == self.approved


def _case(**kwargs):
    fact, proposal, lanes, source = _setup(predicate="curator", lemmas=("repair", "repair"), **kwargs)
    relation = source_relation_evidence(fact=fact, proposal=proposal, lane_results=lanes, source=source)
    assert relation is not None
    evidence = NominalRoleEvidence(
        source_id=source.source_id, source_digest=source.source_digest,
        preparation_fingerprint=source.preparation_fingerprint, segment_id=proposal.segment_id,
        predicate_span=fact.predicate_anchor.span, source_lemma="repair", nominal_label="curator",
        source_senses=("sense-a",), nominal_senses=("sense-b", "sense-c"),
        readings=(NominalReading("sense-a", "sense-b", "subject", False),
                  NominalReading("sense-a", "sense-c", "subject", False)),
        semantic_arguments=(SemanticArgumentEvidence("agent", relation.grammatical_subject),
                            SemanticArgumentEvidence("patient", relation.grammatical_object)),
        semantic_analyzer_fingerprint="c" * 64, lexical_resource_fingerprints=("d" * 64,),
    )
    return fact, proposal, lanes, source, evidence


def _check(case, evidence=None, verifier=True):
    fact, proposal, lanes, source, original = case
    return qualifies_nominal_role_fact(fact=fact, proposal=proposal, lane_results=lanes, source=source,
                                      evidence=evidence or original,
                                      enrollment=NominalRoleEnrollment(
                                          ReplayingVerifier(evidence or original),
                                          (evidence or original).semantic_analyzer_fingerprint,
                                          (evidence or original).lexical_resource_fingerprints,
                                      ) if verifier else None)


def test_nominal_role_is_opt_in_and_requires_correct_direction():
    case = _case(reverse=True)
    assert _check(case)
    assert not _check(case, verifier=False)
    assert not _check(_case(reverse=False))
    evidence = case[-1]
    object_readings = tuple(replace(r, role="object") for r in evidence.readings)
    assert not _check(case, replace(evidence, readings=object_readings))
    assert _check(_case(reverse=False), replace(_case(reverse=False)[-1], readings=object_readings))


def test_selected_asset_identity_must_match_evidence():
    fact, proposal, lanes, source, evidence = _case(reverse=True)
    verifier = ReplayingVerifier(evidence)
    for enrollment in (
        NominalRoleEnrollment(verifier, "f" * 64, evidence.lexical_resource_fingerprints),
        NominalRoleEnrollment(verifier, evidence.semantic_analyzer_fingerprint, ("f" * 64,)),
    ):
        assert not qualifies_nominal_role_fact(
            fact=fact, proposal=proposal, lane_results=lanes, source=source,
            evidence=evidence, enrollment=enrollment,
        )


@pytest.mark.parametrize("mutation", [
    {"source_senses": ("sense-a", "sense-extra")},
    {"nominal_senses": ("sense-b",)},
    {"source_lemma": "restore"},
    {"nominal_label": "other"},
    {"semantic_arguments": ()},
    {"semantic_analyzer_fingerprint": ""},
    {"source_digest": "e" * 64},
])
def test_incomplete_disagreeing_or_wrong_source_evidence_is_withheld(mutation):
    case = _case(reverse=True)
    assert not _check(case, replace(case[-1], **mutation))


def test_alternating_and_disagreeing_roles_are_withheld():
    case = _case(reverse=True)
    first, second = case[-1].readings
    assert not _check(case, replace(case[-1], readings=(replace(first, alternating=True), second)))
    assert not _check(case, replace(case[-1], readings=(first, replace(second, role="object"))))


def test_negative_and_reported_scope_do_not_qualify():
    case = _case(reverse=True)
    fact, proposal, lanes, source, evidence = case
    text = "No Lina repaired Orion."
    words = (("No", "DET", 1, "det", (("PronType", "Neg"),)),
             ("Lina", "PROPN", 2, "nsubj", ()), ("repaired", "VERB", -1, "root", ()),
             ("Orion", "PROPN", 2, "obj", ()), (".", "PUNCT", 2, "punct", ()))
    neg = _setup(predicate="curator", reverse=True, lemmas=("repair", "repair"), text=text, words=words)
    assert source_relation_evidence(fact=neg[0], proposal=neg[1], lane_results=neg[2], source=neg[3]) is None
    reported = "According to a report, Lina repaired Orion."
    report_words = (("According", "VERB", 6, "advcl", ()), ("to", "ADP", 3, "case", ()),
                    ("a", "DET", 3, "det", ()), ("report", "NOUN", 0, "obl", ()),
                    (",", "PUNCT", 6, "punct", ()), ("Lina", "PROPN", 6, "nsubj", ()),
                    ("repaired", "VERB", -1, "root", ()), ("Orion", "PROPN", 6, "obj", ()),
                    (".", "PUNCT", 6, "punct", ()))
    rep = _setup(predicate="curator", reverse=True, lemmas=("repair", "repair"), text=reported, words=report_words)
    assert source_relation_evidence(fact=rep[0], proposal=rep[1], lane_results=rep[2], source=rep[3]) is None
    for row in (neg, rep):
        assert not qualifies_nominal_role_fact(fact=row[0], proposal=row[1], lane_results=row[2], source=row[3],
                                               evidence=evidence, enrollment=NominalRoleEnrollment(
                                                   ReplayingVerifier(evidence), evidence.semantic_analyzer_fingerprint,
                                                   evidence.lexical_resource_fingerprints))


def test_versioned_evidence_binds_source_fact_and_selection_and_rejects_mutation():
    from memorii.core.semantic_ingestion.nominal_role_records import NominalRoleEvidenceRecordV1

    fact, proposal, _, _, evidence = _case(reverse=True)
    record = NominalRoleEvidenceRecordV1.create(
        selection_digest="a" * 64, fact=fact, proposal=proposal, evidence=evidence,
    )
    roundtrip = NominalRoleEvidenceRecordV1.model_validate_json(record.model_dump_json())
    assert roundtrip == record
    assert roundtrip.evidence() == evidence
    assert roundtrip.binds(selection_digest="a" * 64, fact=fact, proposal=proposal)
    assert not roundtrip.binds(selection_digest="b" * 64, fact=fact, proposal=proposal)
    changed = record.model_dump(mode="python")
    changed["nominal_label"] = "invented"
    with pytest.raises(ValueError, match="digest"):
        NominalRoleEvidenceRecordV1.model_validate(changed)

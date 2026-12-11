"""Fixture-level tests for candidate-only nominal-role composition."""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path

import pytest

from nominalized_role_prototype import (
    LexicalEntry,
    Lexicon,
    ParseEvidence,
    RelationshipCandidate,
    ScopeEvidence,
    SemanticArgument,
    SemanticRoles,
    SenseEvidence,
    Span,
    assess_nominalized_role,
)
from nominal_lexicon_loader import LanguageIndex, ResourceFile, load_nominalized_role_entries


def _span(text: str, value: str) -> Span:
    start = text.index(value)
    return Span(start, start + len(value))


def _fixture(text: str, language: str, verb: str, lemma: str, source_subject: str, source_object: str,
             label: str, lexical_role: str, *, alternate: bool = False):
    digest = sha256(text.encode()).hexdigest()
    predicate = _span(text, verb)
    subject, obj = _span(text, source_subject), _span(text, source_object)
    parsers = tuple(ParseEvidence(
        source_digest=digest, analyzer_fingerprint=analyzer, language=language, predicate=predicate, lemma=lemma,
        subject=subject, object=obj, voice="active", status="complete",
    ) for analyzer in ("stanza", "spacy"))
    scopes = tuple(ScopeEvidence(source_digest=digest, analyzer_fingerprint=analyzer,
                                 predicate=predicate, status="asserted") for analyzer in ("stanza", "spacy"))
    semantic_roles = SemanticRoles(
        source_digest=digest, analyzer_fingerprint="srl", predicate=predicate, status="complete",
        arguments=(SemanticArgument(role="role-a", span=subject), SemanticArgument(role="role-b", span=obj)),
    )
    sense = SenseEvidence(source_digest=digest, analyzer_fingerprint="wsd", predicate=predicate,
                          source_senses=("sense:verb",), nominal_senses=("sense:noun",),
                          complete_alternatives=True)
    lexical = LexicalEntry(language=language, source_lemma=lemma, source_sense="sense:verb", nominal_label=label,
                           nominal_sense="sense:noun", nominal_role=lexical_role,
                           alternating_subject_object=alternate, resource_fingerprints=("a" * 64, "b" * 64))
    if lexical_role == "SUBJECT":
        candidate = RelationshipCandidate(label=label, predicate=predicate, subject=obj, object=subject)
    else:
        candidate = RelationshipCandidate(label=label, predicate=predicate, subject=subject, object=obj)
    return {"source": text, "candidate": candidate, "lexicon": Lexicon((lexical,)), "parsers": parsers,
            "scopes": scopes, "sense": sense, "semantic_roles": semantic_roles}


@pytest.mark.parametrize(("text", "language", "verb", "lemma"), [
    ("Orion employs Lina.", "en", "employs", "employ"),
    ("Orion emplea a Lina.", "es", "emplea", "emplear"),
    ("Orion emploie Lina.", "fr", "emploie", "employer"),
])
def test_one_data_driven_employee_role_works_for_multiple_configured_languages(text, language, verb, lemma):
    args = _fixture(text, language, verb, lemma, "Orion", "Lina", "employee", "OBJECT")
    assert assess_nominalized_role(**args).status == "supported"
    candidate = args["candidate"]
    args["candidate"] = replace(candidate, subject=candidate.object, object=candidate.subject)
    assert assess_nominalized_role(**args).status == "rejected"


@pytest.mark.parametrize(("label", "role"), [("employer", "SUBJECT"), ("employee", "OBJECT"),
                                            ("previously unseen title", "SUBJECT")])
def test_open_label_and_role_are_data_not_a_product_vocabulary(label, role):
    args = _fixture("Orion employs Lina.", "en", "employs", "employ", "Orion", "Lina", label, role)
    assert assess_nominalized_role(**args).status == "supported"


@pytest.mark.parametrize("status", ("negated", "reported", "hypothetical", "unknown"))
def test_negation_reporting_and_unresolved_scope_never_promote(status):
    args = _fixture("Orion employs Lina.", "en", "employs", "employ", "Orion", "Lina", "employee", "OBJECT")
    args["scopes"] = tuple(replace(scope, status=status) for scope in args["scopes"])
    assert assess_nominalized_role(**args).reason == "scope_not_asserted"


def test_known_subject_object_alternation_never_promotes():
    args = _fixture("Beacon operates Northwind.", "en", "operates", "operate", "Beacon", "Northwind",
                    "operator", "SUBJECT", alternate=True)
    assert assess_nominalized_role(**args).reason == "nominal_role_ambiguous"


def test_missing_wrong_or_ambiguous_synsets_are_unresolved():
    args = _fixture("Orion employs Lina.", "en", "employs", "employ", "Orion", "Lina", "employee", "OBJECT")
    for senses in ((), ("sense:verb", "sense:other"), ("sense:wrong",)):
        assert assess_nominalized_role(**{**args, "sense": replace(args["sense"], source_senses=senses)}).status == "unresolved"
    no_label = replace(args["candidate"], label="repairer")
    assert assess_nominalized_role(**{**args, "candidate": no_label}).reason == "lexical_evidence_unavailable_or_ambiguous"


def test_complete_sense_alternatives_require_unanimous_role_and_full_coverage():
    args = _fixture("Orion employs Lina.", "en", "employs", "employ", "Orion", "Lina", "employee", "OBJECT")
    original, = args["lexicon"].entries
    args["sense"] = replace(args["sense"], nominal_senses=("sense:noun", "sense:second"))
    assert assess_nominalized_role(**args).reason == "lexical_evidence_unavailable_or_ambiguous"
    same_role = replace(original, nominal_sense="sense:second")
    args["lexicon"] = Lexicon((original, same_role))
    assert assess_nominalized_role(**args).status == "supported"
    args["lexicon"] = Lexicon((original, replace(same_role, nominal_role="SUBJECT")))
    assert assess_nominalized_role(**args).reason == "lexical_evidence_disagrees"
    args["lexicon"] = Lexicon((original, same_role))
    args["sense"] = replace(args["sense"], complete_alternatives=False)
    assert assess_nominalized_role(**args).reason == "sense_ambiguous"


def test_mismatched_analyzers_missing_role_and_unavailable_source_fail_closed():
    args = _fixture("Orion employs Lina.", "en", "employs", "employ", "Orion", "Lina", "employee", "OBJECT")
    first, second = args["parsers"]
    for changed in ((first,), (first, replace(second, lemma="repair")), (first, replace(second, status="partial"))):
        assert assess_nominalized_role(**{**args, "parsers": changed}).status == "unresolved"
    role_data = replace(args["semantic_roles"], arguments=args["semantic_roles"].arguments[:1])
    assert assess_nominalized_role(**{**args, "semantic_roles": role_data}).reason == "semantic_roles_ambiguous"
    assert assess_nominalized_role(**{**args, "source": "Other source."}).status != "supported"


def test_non_role_nominal_and_missing_scope_are_unresolved():
    args = _fixture("Orion operates Lina.", "en", "operates", "operate", "Orion", "Lina", "operation", "VERB-NOM")
    assert assess_nominalized_role(**args).reason == "nominal_role_ambiguous"
    assert assess_nominalized_role(**{**args, "scopes": ()}).reason == "scope_evidence_unavailable"


def test_real_resources_preserve_synset_and_nominal_roles_without_embedding_lexical_data():
    location = os.environ.get("MEMORII_TEST_NOMINAL_LEXICON_ROOT")
    if location is None:
        pytest.skip("requires separately provided public lexical resource archives")
    root = Path(location)
    wn = ResourceFile(root / "wordnet.zip", "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59")
    omw = ResourceFile(root / "omw-1.4.zip", "3b941e664852f3297b6040236626065796a2aaf7d7f9eec8779a3beaa1096c2d")
    nomlex = ResourceFile(root / "NOMLEX-plus-clean.1.0", "1abb611d3e78f046b9601181d38b7214618cb1b38e6b024bdfffe4057575f224")
    en = LanguageIndex(language="en", kind="wordnet_direct")
    es = LanguageIndex(language="es", kind="omw_synset", omw_member="omw-1.4/mcr/wn-data-spa.tab")
    fr = LanguageIndex(language="fr", kind="omw_synset", omw_member="omw-1.4/fra/wn-data-fra.tab")

    def load(pack, lemma, label):
        return load_nominalized_role_entries(
            wordnet=wn, omw=omw, nomlex=nomlex, source_pack=pack, target_pack=en,
            source_lemma=lemma, nominal_label=label,
        ).entries

    employee = load(en, "employ", "employee")
    employer = load(en, "employ", "employer")
    assert employee and {entry.nominal_role for entry in employee} == {"OBJECT"}
    assert employer and {entry.nominal_role for entry in employer} == {"SUBJECT"}
    assert {entry.nominal_role for entry in load(es, "emplear", "employee")} == {"OBJECT"}
    assert {entry.nominal_role for entry in load(fr, "employer", "employee")} == {"OBJECT"}
    assert load(en, "inspect", "repairer") == ()
    operate = load(en, "operate", "operator")
    assert operate and all(entry.alternating_subject_object for entry in operate)
    owner = load(en, "own", "owner")
    assert {entry.source_sense for entry in owner} == {"02204692"}
    assert {entry.nominal_sense for entry in owner} == {"10388924", "10389398"}
    args = _fixture("Lina owns Orion.", "en", "owns", "own", "Lina", "Orion", "owner", "SUBJECT")
    args["lexicon"] = Lexicon(owner)
    args["sense"] = replace(args["sense"], source_senses=("02204692",),
                            nominal_senses=("10388924", "10389398"))
    assert assess_nominalized_role(**args).status == "supported"
    reversed_candidate = replace(args["candidate"], subject=args["candidate"].object,
                                 object=args["candidate"].subject)
    assert assess_nominalized_role(**{**args, "candidate": reversed_candidate}).status == "rejected"
    with pytest.raises(ValueError, match="digest"):
        load_nominalized_role_entries(
            wordnet=ResourceFile(wn.path, "0" * 64), omw=omw, nomlex=nomlex,
            source_pack=en, target_pack=en, source_lemma="employ", nominal_label="employee",
        )

from __future__ import annotations

import pytest
from memorii.core.memory_evolution import EnglishRuleMemoryExtractor, SourceObservation, extract_source_graph
from memorii.core.memory_evolution.language_support import ExtractionLanguageRegistry, RuleFactCandidate
from memorii.core.memory_evolution.language_support.english import EnglishExtractionCapabilities
from memorii.core.memory_evolution.source_graph import SourceGraphProposal
from memorii.domain.enums import SourceModality, SourceType


def _source(text: str, language: str = "en", *, modality: SourceModality = SourceModality.ASSERTION) -> SourceObservation:
    return SourceObservation(source_id="note", text=text, source_type=SourceType.USER, language=language, modality=modality)


def _edges(proposal: SourceGraphProposal) -> set[tuple[str, str, str]]:
    names = {entity.id: entity.mention.text for entity in proposal.entities}
    return {(edge.predicate, names[edge.subject_id], names[edge.object_id]) for edge in proposal.relationships}


def test_inverted_spanish_assignment_binds_a_distinct_actor_and_event() -> None:
    source = _source("De la llamada al proveedor se encargará Abril Reyes.", "es-MX")
    proposal = extract_source_graph(source)

    assert _edges(proposal) == {("assigned_to", "llamada al proveedor", "Abril Reyes")}
    assert {(node.type, node.state) for node in proposal.entities} == {("person", None), ("event", "planned")}
    for entity in proposal.entities:
        span = entity.mention
        assert source.text[span.start:span.end] == span.text


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Noah Reed does not own the Maple Intake project.", "en"),
        ("Noah Reed no es el responsable del proyecto Maple Intake.", "es"),
        ("If funding arrives, Noor Reed would take ownership of the Maple Intake project.", "en"),
        ("Noor Reed quedaría al frente del proyecto Maple Intake solo si se aprobara el presupuesto.", "es"),
        ("‘We are discussing possibilities. Noah Reed owns the Maple Intake project.’", "en"),
        ("'We are discussing possibilities. Noah Reed owns the Maple Intake project.'", "en"),
        ("«Se discutieron posibilidades. Noor Reed es responsable del proyecto Maple Intake».", "es"),
        ("Noah Reed owns the Maple Intake project?", "en"),
        ("¿El proyecto Maple Intake está a cargo de Noah Reed", "es"),
        ("Según el informe:\nEl proyecto Maple Intake está a cargo de Noah Reed.", "es"),
        ("According to the report; Noah Reed owns the Maple Intake project.", "en"),
        ("If they approve the change; Noah Reed owns the Maple Intake project.", "en"),
        ("Example:\nNoah Reed owns the Maple Intake project.", "en"),
        ("Noah Reed owns the Maple Intake project; no, that is incorrect.", "en"),
    ],
)
def test_scope_cues_suppress_affirmative_edges(text: str, language: str) -> None:
    proposal = extract_source_graph(_source(text, language))
    assert proposal.relationships == ()


def test_a_negated_sentence_does_not_suppress_the_next_independent_assertion() -> None:
    proposal = extract_source_graph(_source(
        "Noah Reed does not own the Maple Intake project. Sam Lane owns the Nova Hill project."
    ))
    assert _edges(proposal) == {("owner", "Nova Hill", "Sam Lane")}


def test_source_modality_has_priority_over_a_matching_frame() -> None:
    proposal = extract_source_graph(_source(
        "Noah Reed owns the Maple Intake project.", modality=SourceModality.THIRD_PARTY_CLAIM,
    ))
    assert proposal.entities
    assert proposal.relationships == ()


@pytest.mark.parametrize("text", [
    "Ana Pérez revisará el informe y Beatriz Soto enviará la versión mañana.",
    "Ana Pérez llamó al proveedor Meridian Supply y Beatriz Soto.",
])
def test_coordinated_spanish_clauses_are_not_emitted_as_one_action(text: str) -> None:
    proposal = extract_source_graph(_source(
        text, "es",
    ))
    assert all(entity.type != "event" for entity in proposal.entities)
    assert proposal.relationships == ()


def test_existing_rule_bridge_does_not_promote_attributed_ownership_across_a_line_break() -> None:
    source = _source("According to the report:\nSam Lane owns the Nova Hill project.")
    assert EnglishRuleMemoryExtractor().extract([source]).claims == []


def test_repeated_names_remain_distinct_and_time_attaches_to_the_correct_event() -> None:
    proposal = extract_source_graph(_source(
        "The Larch project is due on 6 April 2027. The Larch service is operated by the West team."
    ))
    assert {entity.type for entity in proposal.entities if entity.mention.text == "Larch"} == {"project", "service"}
    assert _edges(proposal) == {("deadline", "Larch", "6 April 2027"), ("operator", "Larch", "West")}
    kinds = {entity.id: entity.type for entity in proposal.entities}
    assert {edge.predicate: kinds[edge.subject_id] for edge in proposal.relationships} == {
        "deadline": "project", "operator": "service",
    }


def test_impossible_iso_date_is_withheld() -> None:
    proposal = extract_source_graph(_source("The Larkspur project is due on 2027-02-30."))
    assert all(entity.type != "time_expression" for entity in proposal.entities)
    assert proposal.relationships == ()


def test_unknown_language_abstains_without_a_provider_fallback() -> None:
    proposal = extract_source_graph(_source("Noah Reed owns the Maple Intake project.", "fr-CA"))
    assert proposal.status == "unsupported_language"
    assert proposal.entities == proposal.relationships == ()


def test_existing_rule_extractor_grounds_new_explicit_project_owner() -> None:
    source = _source("Sam Lane owns the Nova Hill project.")
    result = EnglishRuleMemoryExtractor().extract([source])
    names = {entity.entity_id: entity.mention_text for entity in result.entities}
    assert len(result.claims) == 1
    claim = result.claims[0]
    assert names[claim.claim_key.subject_entity_id] == "Nova Hill"
    assert claim.object_value == "Sam Lane"
    assert claim.evidence_spans[0].quote == "Sam Lane owns the Nova Hill project"


@pytest.mark.parametrize("text", [
    "The owner of the Nova Hill project is Sam Lane. Nova Hill owner is Sam Lane.",
    "Nova Hill owner is Sam Lane. The owner of the Nova Hill project is Sam Lane.",
    "The owner of the Nova Hill project is Sam Lane. Sam Lane owns the Nova Hill project.",
])
def test_rephrased_ownership_keeps_one_grounded_claim(text: str) -> None:
    result = EnglishRuleMemoryExtractor().extract([_source(text)])
    assert [claim.object_value for claim in result.claims] == ["Sam Lane"]


def test_existing_rule_extractor_preserves_custom_language_registry_candidate_policy() -> None:
    class NoCandidates(EnglishExtractionCapabilities):
        def rule_fact_candidates(self, text: str) -> tuple[RuleFactCandidate, ...]:
            return ()

    extractor = EnglishRuleMemoryExtractor(language_registry=ExtractionLanguageRegistry((NoCandidates(),)))
    assert extractor.extract([_source("Sam Lane owns the Nova Hill project.")]).claims == []

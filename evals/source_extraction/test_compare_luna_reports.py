"""Compare affirmative and scoped predictions with one exact graph scorer."""

from compare_luna_reports import _compare_case, _prototype_graph
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject, ProviderFact, ProviderMention, ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import create_stanza_only_candidate
from stanza_runtime_class_evals import candidate_graph


def test_confirmed_denial_is_visible_in_strict_score_and_separate_in_projection():
    source = "Mira mentors Eli and does not mentor Sol."
    citation = "Mira mentors Eli"
    names = ("Mira", "Eli", "Sol")

    def span(text):
        start = source.index(text)
        return {"text": text, "start": start, "end": start + len(text)}

    graph = _prototype_graph({"id": "mentoring", "graph": {
        "entities": [{"id": name, "type": "person", "mention": span(name)} for name in names],
        "relationships": [{"predicate": "mentors", "subject_id": "Mira", "object_id": "Eli",
                           "evidence": span(citation)}],
    }}, source)
    positive = ProviderFact(local_id="positive", predicate_id="mentors", subject_entity_ref="Mira",
        object=ProviderEntityObject(entity_ref="Eli"), assertion_quote=citation, predicate_anchor_quote="mentors",
        polarity="positive", commitment="asserted")
    negative = ProviderFact(local_id="negative", predicate_id="mentors", subject_entity_ref="Mira",
        object=ProviderEntityObject(entity_ref="Sol"), assertion_quote=source, predicate_anchor_quote="does not mentor",
        polarity="negative", commitment="asserted")
    proposal = ProviderSemanticProposal(mentions=tuple(ProviderMention(local_id=name, mention_quote=name,
        mention_context_quote=source, proposed_type="person") for name in names),
        facts=(positive, negative), abstained=False)
    candidate = create_stanza_only_candidate(source_id="mentoring", source_digest="a" * 64, source_text=source,
        source_start=0, source_end=len(source), language="en", selection_digest="b" * 64, origin="luna",
        proposal=proposal)
    assert not candidate.rejected_members
    assert _compare_case(graph, graph, available=True, rejected=False)["scored_graph_exact"]
    actual = candidate_graph(candidate)
    score = _compare_case(graph, actual, available=True, rejected=False)
    assert score["matched_exact_citations"] == score["extra_directed_edges"] == 1
    assert not score["scored_graph_exact"] and score["affirmative_projection_exact"]
    assert not _compare_case(graph, actual, available=True, rejected=True)["affirmative_projection_exact"]

"""Compare direct extractor proposals with reviewed message annotations."""

from collections import Counter, defaultdict

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityReference,
    ExtractionResult,
    SourceMessage,
    SourceReference,
    SourceSpan,
)


def _span(span: dict) -> SourceSpan:
    return SourceSpan(start=span["start"], end=span["end"], quote=span["text"])


def _score_message(labels: dict, message: SourceMessage, result: ExtractionResult) -> dict:
    if result.source != SourceReference.from_message(message) or labels["text_sha256"] != message.digest:
        raise ValueError(f"Reviewed labels and extractor result must bind to {message.source_id}")

    expected = labels["expected"]
    mentions = {entity["id"]: _span(entity["mention"]) for entity in expected["entities"]}
    actual_types = defaultdict(set)
    references = defaultdict(set)
    for entity in result.entities:
        if message.text[entity.span.start:entity.span.end] != entity.span.quote:
            raise ValueError(f"Extractor returned an inexact entity span for {message.source_id}")
        actual_types[entity.span].add(entity.proposed_type.casefold() if entity.proposed_type else None)
        if entity.reference is not None:
            references[entity.span].add(entity.reference)

    entities = []
    for entity in expected["entities"]:
        span = mentions[entity["id"]]
        types = actual_types.get(span, set())
        if entity["type"].casefold() in types:
            verdict = "matched"
        elif types:
            verdict = "wrong_or_missing_type"
        elif any(span.start < actual.end and actual.start < span.end for actual in actual_types):
            verdict = "overlapping_span"
        else:
            verdict = "missing_span"
        entities.append({"id": entity["id"], "mention": entity["mention"], "expected_type": entity["type"],
                         "actual_types": sorted(types - {None}), "verdict": verdict})

    edges = defaultdict(list)
    for proposal in result.relationships:
        if isinstance(proposal.object, EntityReference):
            edges[proposal.subject, proposal.object].append(proposal)

    relationships = []
    for edge in expected["relationships"]:
        subject_span, object_span = mentions[edge["subject_id"]], mentions[edge["object_id"]]
        subjects, objects = references.get(subject_span, set()), references.get(object_span, set())
        start, end = min(subject_span.start, object_span.start), max(subject_span.end, object_span.end)
        candidates = [
            proposal for subject in subjects for target in objects for proposal in edges.get((subject, target), ())
            if proposal.span.start <= start and end <= proposal.span.end
        ]
        attribution = mentions[edge["attributed_to_id"]] if "attributed_to_id" in edge else None
        semantic_matches = [proposal for proposal in candidates
                            if (proposal.predicate.casefold(), proposal.modality, proposal.polarity,
                                proposal.attribution_span) == (edge["predicate"].casefold(),
                                edge.get("commitment", "asserted"), edge.get("polarity", "positive"), attribution)]
        citation = _span(edge["evidence"])
        exact = [proposal for proposal in semantic_matches if any(
            (proof.span, proof.source_id, proof.scope, proof.revision, proof.digest)
            == (citation, message.source_id, message.scope, message.revision, message.digest)
            for proof in proposal.evidence
        )]
        if exact:
            verdict = "matched"
        elif semantic_matches:
            verdict = "citation_differs"
        elif candidates:
            verdict = "semantics_differ"
        elif not subjects or not objects:
            verdict = "missing_endpoint"
        elif any(proposal.span.start <= start and end <= proposal.span.end
                 and proposal.predicate.casefold() == edge["predicate"].casefold()
                 for subject in subjects for target in objects for proposal in edges.get((target, subject), ())):
            verdict = "reverse_direction_only"
        else:
            verdict = "missing_relationship"
        relationships.append({"subject_id": edge["subject_id"], "predicate": edge["predicate"],
                              "object_id": edge["object_id"], "evidence": edge["evidence"], "verdict": verdict,
                              "actual_predicates": sorted({proposal.predicate for proposal in candidates}),
                              "qualifications": sorted({proposal.qualification for proposal in semantic_matches}),
                              "exact_citation_qualified": any(proposal.qualification == "qualified" for proposal in exact)})

    return {"entities": entities, "relationships": relationships,
            "tasks_expected": len(labels.get("tasks", ())), "properties_expected": len(expected.get("properties", ())),
            "produced_entity_mentions": len(actual_types),
            "produced_entity_relationships": sum(map(len, edges.values()))}


def score_reviewed_extraction(
    review: dict, messages: dict[str, SourceMessage], results: dict[str, ExtractionResult],
) -> dict:
    """Report strict proposal coverage and keep qualification separate from extraction."""
    labels = review["messages"]
    if [row["id"] for row in labels] != list(messages) or results.keys() != messages.keys():
        raise ValueError("Reviewed extraction requires exactly one result for each reviewed source in order")
    cases = {row["id"]: _score_message(row, messages[row["id"]], results[row["id"]]) for row in labels}
    entities = Counter(item["verdict"] for case in cases.values() for item in case["entities"])
    relationships = Counter(item["verdict"] for case in cases.values() for item in case["relationships"])
    return {
        "entities": {"expected": entities.total(), "exact_span_and_type": entities["matched"],
                     "exact_span": entities["matched"] + entities["wrong_or_missing_type"],
                     "verdicts": dict(entities)},
        "relationships": {"expected": relationships.total(), "exact_citation": relationships["matched"],
                          "exact_direction_and_semantics": relationships["matched"] + relationships["citation_differs"],
                          "exact_citation_and_qualified": sum(item["exact_citation_qualified"]
                              for case in cases.values() for item in case["relationships"]),
                          "verdicts": dict(relationships)},
        "tasks": {"expected": sum(case["tasks_expected"] for case in cases.values()),
                  "scoring": "unavailable_without_typed_task_proposals"},
        "properties": {"expected": sum(case["properties_expected"] for case in cases.values()),
                       "scoring": "not_evaluated"},
        "cases": cases,
    }

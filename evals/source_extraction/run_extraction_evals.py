"""Evaluate installed Hermes extraction against the frozen 50-note graph corpus."""

from __future__ import annotations

import argparse
import getpass
import json
import multiprocessing
import os
import shutil
import sys
import sysconfig
import tempfile
import time
import warnings
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import entry_points
from importlib.util import find_spec
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Literal

from memorii.core.memory_evolution.source_graph import SourceGraphSpan
from memorii.core.semantic_ingestion.contracts import (
    BootstrapProposalActionStateV3,
    BootstrapProposalCorrectionV3,
    BootstrapProposalFactV3,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaResponsesSdkError,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    RECOVERY_DISPATCH_PROGRESS_FIELD,
    LunaRecoveryDispatchBatch,
    validate_luna_recovery_publication,
)
from memorii.core.semantic_ingestion.luna_stanza_profile import (
    DEFAULT_LUNA_MODEL,
    LunaStanzaAssetInventory,
    LunaStanzaSpanishAssetInventory,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import (
    ProjectAssertionDispatchRecorder,
)
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    authorize_local_luna_stanza,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

if os.environ.get("MEMORII_REQUIRE_INSTALLED") == "1":
    spec = find_spec("memorii")
    allowed = {Path(sysconfig.get_path(name)).resolve() for name in ("purelib", "platlib")}
    origin = Path(spec.origin).resolve() if spec is not None and spec.origin is not None else None
    if origin is None or not any(root in origin.parents for root in allowed):
        raise RuntimeError("evaluation requires memorii from the installed Python package")

LABELS = Path(__file__).with_name("labels.jsonl")
LABELS_SHA256 = "37d0ef86000a8cab35d9ca04c2b1895fde3b18020cf03d0bb4d1551a6a94c8f5"
PREDICATES = {"project_owner": "owner", "project_deadline": "deadline", "project_status": "status"}
ENTITY_TYPE_ALIASES = {"ProjectId": "project", "PersonName": "person", "TimeExpression": "time_expression"}


class LabeledEntity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(min_length=1)
    type: str = Field(min_length=1)
    mention: SourceGraphSpan
    state: str | None = None


class LabeledRelationship(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    predicate: str = Field(min_length=1)
    subject_id: str = Field(min_length=1)
    object_id: str = Field(min_length=1)
    evidence: SourceGraphSpan
    polarity: Literal["positive", "negative"] = "positive"
    commitment: Literal["asserted", "believed", "reported", "quoted", "questioned", "instructed", "hypothetical"] = "asserted"
    attributed_to_id: str | None = None


class LabeledGraph(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    entities: tuple[LabeledEntity, ...]
    relationships: tuple[LabeledRelationship, ...]


class LabeledNote(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str
    split: str = Field(min_length=1)
    language: str = Field(min_length=1)
    text: str
    expected: LabeledGraph

    @model_validator(mode="after")
    def validate_expected_graph(self):
        entities = {entity.id: entity for entity in self.expected.entities}
        if len(entities) != len(self.expected.entities):
            raise ValueError("Expected graph entity identifiers must be unique")
        for entity in self.expected.entities:
            span = entity.mention
            if self.text[span.start:span.end] != span.text:
                raise ValueError("Expected entity mention must match the source")
        for edge in self.expected.relationships:
            span = edge.evidence
            if self.text[span.start:span.end] != span.text:
                raise ValueError("Expected relationship evidence must match the source")
            if edge.subject_id not in entities or edge.object_id not in entities:
                raise ValueError("Expected relationship endpoints must exist")
            if edge.attributed_to_id is not None and edge.attributed_to_id not in entities:
                raise ValueError("Expected relationship attribution must exist")
            if any(
                entity.mention.start < span.start or entity.mention.end > span.end
                for entity in (entities[edge.subject_id], entities[edge.object_id])
            ):
                raise ValueError("Expected relationship evidence must cover its endpoints")
        return self


class Edge(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    predicate: str
    subject: SourceGraphSpan
    object: SourceGraphSpan
    citation: SourceGraphSpan
    polarity: str = "positive"
    commitment: str = "asserted"
    attributed_to: SourceGraphSpan | None = None

    def direction(self) -> tuple[str, SourceGraphSpan, SourceGraphSpan, str, str, SourceGraphSpan | None]:
        return self.predicate, self.subject, self.object, self.polarity, self.commitment, self.attributed_to


def gold_edges(note: LabeledNote) -> frozenset[Edge]:
    entities = {entity.id: entity.mention for entity in note.expected.entities}
    return frozenset(
        Edge(predicate=edge.predicate, subject=entities[edge.subject_id], object=entities[edge.object_id],
             citation=edge.evidence, polarity=edge.polarity, commitment=edge.commitment,
             attributed_to=entities[edge.attributed_to_id] if edge.attributed_to_id else None)
        for edge in note.expected.relationships
    )


def load_labeled_notes(
    *, dataset: Path | None = None, dataset_sha256: str | None = None,
    default_labels: Path | None = None, default_sha256: str | None = None,
) -> tuple[list[LabeledNote], str]:
    if (dataset is None) != (dataset_sha256 is None):
        raise ValueError("An alternate dataset and its SHA-256 must be supplied together")
    raw = (dataset if dataset is not None else default_labels or LABELS).read_bytes()
    expected_digest = dataset_sha256 if dataset_sha256 is not None else default_sha256 or LABELS_SHA256
    actual_digest = sha256(raw).hexdigest()
    if actual_digest != expected_digest:
        raise ValueError("Extraction labels do not match the expected dataset digest")
    notes = [LabeledNote.model_validate_json(line) for line in raw.splitlines()]
    if not notes or len({note.id for note in notes}) != len(notes) or (dataset is None and len(notes) != 50):
        raise ValueError("Extraction dataset must contain unique notes; the frozen dataset must contain 50")
    return notes, actual_digest


def _span(quote: str, start: int, end: int) -> SourceGraphSpan:
    return SourceGraphSpan(text=quote, start=start, end=end)


def _evidence_span(evidence) -> SourceGraphSpan:
    span = evidence.span.projection_span
    return _span(evidence.quote, span.start, span.end)


def _mention_span(mention) -> SourceGraphSpan:
    span = mention.mention_span.projection_span
    return _span(mention.mention_quote, span.start, span.end)


def _literal_source_span(fact) -> tuple[SourceGraphSpan | None, str | None]:
    value = fact.object.value.canonical_value
    source = fact.assertion.quote
    position = source.find(value)
    if position < 0:
        return None, "literal_absent_from_assertion"
    if source.find(value, position + 1) >= 0:
        return None, "ambiguous_literal_span"
    # The normalized literal has no evidence span of its own. A matching
    # substring alone does not establish which clause or value was grounded.
    return None, "literal_source_span_unbound"


def _proposal_edges(payload, *, unscored_literals: list[dict], unscored_operations: list[dict] | None = None,
                    qualified_date_records: dict | None = None) -> set[Edge]:
    edges = set()
    for proposal in payload.normalized_proposals:
        mentions = {mention.mention_digest: mention for mention in proposal.mentions}
        for member in proposal.operation_members:
            if isinstance(member, BootstrapProposalActionStateV3):
                if unscored_operations is not None:
                    unscored_operations.append({"kind": "action_state", "reason": "assertion_scope_and_role_citation_unverified"})
                action = _evidence_span(member.action_anchor)
                citation = _evidence_span(member.assertion)
                for binding in member.role_bindings:
                    predicate = binding.role_id
                    for participant in binding.participants:
                        edges.add(Edge(
                            predicate=predicate, subject=action,
                            object=_mention_span(mentions[participant.mention_digest]), citation=citation,
                            commitment="unverified",
                        ))
                for qualifier in member.temporal_qualifiers:
                    edges.add(Edge(
                        predicate="temporal_qualifier", subject=action, object=_evidence_span(qualifier),
                        citation=citation, commitment="unverified",
                    ))
                continue
            if isinstance(member, BootstrapProposalCorrectionV3) and unscored_operations is not None:
                unscored_operations.append({"kind": "correction", "reason": "corrected_target_not_scored"})
            fact = member.replacement_fact if isinstance(member, BootstrapProposalCorrectionV3) else member
            if not isinstance(fact, BootstrapProposalFactV3):
                if unscored_operations is not None:
                    unscored_operations.append({"kind": member.kind, "reason": "operation_not_scored"})
                continue
            predicate = PREDICATES.get(fact.predicate_id, fact.predicate_id)
            subject = mentions[fact.subject_mention_digest]
            subject_span = subject.mention_span.projection_span
            if fact.object.kind == "entity":
                value = mentions[fact.object.mention_digest]
                value_span = _mention_span(value)
            else:
                # A unique text match is not proof. Only a separately qualified
                # record may supply the date's exact retained source span.
                record = (qualified_date_records or {}).get((proposal.proposal_digest, fact.fact_digest))
                if record is None:
                    value_span, reason = _literal_source_span(fact)
                else:
                    from memorii.core.semantic_ingestion.source_literal_date_role import (
                        SourceLiteralDateRoleEvidenceV2,
                    )
                    from memorii.core.semantic_ingestion.source_nominal_date_observation import (
                        NominalDateEvidenceV1,
                    )

                    if not isinstance(record, (SourceLiteralDateRoleEvidenceV2, NominalDateEvidenceV1)):
                        raise ValueError("qualified date evidence does not match its proposed fact")
                    try:
                        record = type(record).model_validate(record.model_dump(mode="python"))
                    except ValueError as exc:
                        raise ValueError("qualified date evidence does not match its proposed fact") from exc
                    source_binding = record.observation if isinstance(record, NominalDateEvidenceV1) else record
                    if ((record.proposal_digest, record.fact_digest, source_binding.source_id, source_binding.source_digest,
                                source_binding.preparation_fingerprint, source_binding.segment_id) != (
                                proposal.proposal_digest, fact.fact_digest, proposal.source_id, proposal.source_digest,
                                proposal.preparation_fingerprint, proposal.segment_id)
                            or record.literal_evidence.quote != fact.object.value.canonical_value):
                        raise ValueError("qualified date evidence does not match its proposed fact")
                    span = record.literal_evidence.span.projection_span
                    assertion = fact.assertion.span.projection_span
                    start = span.start - assertion.start
                    end = span.end - assertion.start
                    date_reference = record.literal_evidence.span
                    assertion_reference = fact.assertion.span
                    if ((date_reference.source_id, date_reference.projection_digest,
                         date_reference.projection_segment_id, date_reference.retained_text_artifact) != (
                            assertion_reference.source_id, assertion_reference.projection_digest,
                            assertion_reference.projection_segment_id, assertion_reference.retained_text_artifact)
                            or start < 0 or end > assertion.end - assertion.start
                            or fact.assertion.quote[start:end] != record.literal_evidence.quote):
                        raise ValueError("qualified date evidence does not match its proposed fact")
                    if isinstance(record, NominalDateEvidenceV1):
                        observation = record.observation
                        anchor = fact.predicate_anchor.span.projection_span
                        if ((span.start, span.end) != observation.date_span
                                or (assertion.start, assertion.end) != observation.assertion_span
                                or (subject_span.start, subject_span.end) != observation.subject_span
                                or (anchor.start, anchor.end) != observation.predicate_span
                                or fact.predicate_id.casefold() != observation.predicate
                                or record.literal_evidence.quote != observation.date):
                            raise ValueError("qualified date evidence does not match its proposed fact")
                    value_span = _span(record.literal_evidence.quote, span.start, span.end)
                    reason = None
                if value_span is None:
                    unscored_literals.append({
                        "predicate": predicate,
                        "subject": _span(subject.mention_quote, subject_span.start, subject_span.end).model_dump(mode="json"),
                        "canonical_value": fact.object.value.canonical_value,
                        "literal_type": getattr(fact.object.value.literal_type, "value", fact.object.value.literal_type),
                        "assertion": _evidence_span(fact.assertion).model_dump(mode="json"),
                        "reason": reason,
                    })
                    continue
            evidence_span = fact.assertion.span.projection_span
            edges.add(Edge(
                predicate=predicate,
                subject=_span(subject.mention_quote, subject_span.start, subject_span.end),
                object=value_span,
                citation=_span(fact.assertion.quote, evidence_span.start, evidence_span.end),
                polarity=fact.polarity, commitment=fact.commitment,
                attributed_to=(
                    _mention_span(mentions[fact.attributed_to_mention_digest])
                    if fact.attributed_to_mention_digest is not None else None
                ),
            ))
    return edges


def _proposal_entities(payload) -> set[tuple[str, SourceGraphSpan]]:
    entities = set()
    for proposal in payload.normalized_proposals:
        for mention in proposal.mentions:
            kind = (
                ENTITY_TYPE_ALIASES.get(mention.proposed_type, mention.proposed_type.casefold())
                if mention.proposed_type is not None else "unknown"
            )
            entities.add((kind, _mention_span(mention)))
        for member in proposal.operation_members:
            if isinstance(member, BootstrapProposalActionStateV3):
                entities.add(("event", _evidence_span(member.action_anchor)))
                entities.update(("time_expression", _evidence_span(item)) for item in member.temporal_qualifiers)
            else:
                fact = member.replacement_fact if isinstance(member, BootstrapProposalCorrectionV3) else member
                if isinstance(fact, BootstrapProposalFactV3):
                    entities.update(("time_expression", _evidence_span(item)) for item in fact.temporal_qualifiers)
                    if fact.object.kind == "literal":
                        literal_type = fact.object.value.literal_type
                        if getattr(literal_type, "value", literal_type) == "local_date":
                            literal_span, _ = _literal_source_span(fact)
                            if literal_span is not None:
                                entities.add(("time_expression", literal_span))
    return entities


def _proposal_event_states(payload) -> set[tuple[SourceGraphSpan, str]]:
    return {
        (_evidence_span(member.action_anchor), member.state_id)
        for proposal in payload.normalized_proposals
        for member in proposal.operation_members
        if isinstance(member, BootstrapProposalActionStateV3)
    }


def _has_selected_event_publication(index: dict) -> bool:
    """Both versions are read through the same scoped production endpoint."""
    return any(key in index for key in ("event_state_publication_digest_v1", "event_state_publication_digest_v2"))


def _scoped_event_states(read_result) -> set[tuple[SourceGraphSpan, str]]:
    """Score E2E states only from a successful protected production read."""
    if read_result is None or read_result.status != "ok":
        return set()
    return {(SourceGraphSpan(text=item.event.quote, start=item.event.start, end=item.event.end), item.state)
            for item in read_result.states}


def _maximum_matches(predicted: set[Edge] | frozenset[Edge], expected: frozenset[Edge], matches) -> int:
    """Count one-to-one matches so one broad prediction cannot cover multiple labels."""
    actual = sorted(predicted, key=lambda edge: (edge.predicate, edge.subject.start, edge.object.start))
    gold = sorted(expected, key=lambda edge: (edge.predicate, edge.subject.start, edge.object.start))
    assigned: dict[int, int] = {}

    def assign(index: int, visited: set[int]) -> bool:
        for target, candidate in enumerate(gold):
            if target in visited or not matches(actual[index], candidate):
                continue
            visited.add(target)
            if target not in assigned or assign(assigned[target], visited):
                assigned[target] = index
                return True
        return False

    return sum(assign(index, set()) for index in range(len(actual)))


def _diagnostic_matches(predicted: set[Edge] | frozenset[Edge], expected: frozenset[Edge]) -> tuple[int, int]:
    def contains(actual: SourceGraphSpan, gold: SourceGraphSpan) -> bool:
        return actual.start <= gold.start and gold.end <= actual.end

    return (
        _maximum_matches(predicted, expected, lambda actual, gold: (
            actual.predicate == gold.predicate
            and (actual.polarity, actual.commitment, actual.attributed_to)
            == (gold.polarity, gold.commitment, gold.attributed_to)
            and contains(actual.subject, gold.subject)
            and contains(actual.object, gold.object)
        )),
        _maximum_matches(predicted, expected, lambda actual, gold: (
            actual.predicate == gold.predicate and actual.citation == gold.citation
            and (actual.polarity, actual.commitment, actual.attributed_to)
            == (gold.polarity, gold.commitment, gold.attributed_to)
        )),
    )


def _typed_matches(predicted: set[Edge], predicted_entities: set[tuple[str, SourceGraphSpan]], note: LabeledNote) -> tuple[int, int]:
    entities = {entity.id: entity for entity in note.expected.entities}
    required: dict[Edge, set[tuple[str, str]]] = {}
    for relation in note.expected.relationships:
        subject = entities[relation.subject_id]
        obj = entities[relation.object_id]
        gold = Edge(
            predicate=relation.predicate, subject=subject.mention, object=obj.mention,
            citation=relation.evidence, polarity=relation.polarity, commitment=relation.commitment,
            attributed_to=entities[relation.attributed_to_id].mention if relation.attributed_to_id else None,
        )
        required.setdefault(gold, set()).add((subject.type, obj.type))
    types: dict[SourceGraphSpan, set[str]] = {}
    for kind, span in predicted_entities:
        types.setdefault(span, set()).add(kind)

    def compatible(actual: Edge, gold: Edge) -> bool:
        return any(
            subject in types.get(actual.subject, set()) and obj in types.get(actual.object, set())
            for subject, obj in required[gold]
        )

    expected = frozenset(required)
    return (
        _maximum_matches(predicted, expected, lambda actual, gold: (
            actual.direction() == gold.direction() and compatible(actual, gold)
        )),
        _maximum_matches(predicted, expected, lambda actual, gold: actual == gold and compatible(actual, gold)),
    )


def _summary(rows: list[dict]) -> dict:
    def score(group: list[dict]) -> dict:
        expected = sum(row["expected_edges"] for row in group)
        unscored_literals = sum(len(row.get("unscored_literal_edges", ())) for row in group)
        unscored_operations = sum(len(row.get("unscored_operations", ())) for row in group)
        unscored_action_evidence = any(
            item.get("reason") == "assertion_scope_and_role_citation_unverified"
            for row in group for item in row.get("unscored_operations", ())
        )
        proposed = sum(len(row["proposed_edges"]) for row in group) + unscored_literals
        matched = sum(row["matched_directed_edges"] for row in group)
        citations = sum(row["matched_exact_citations"] for row in group)
        expected_entities = sum(row["expected_entities"] for row in group)
        unscored_temporal_entities = sum(
            1 for row in group for item in row.get("unscored_literal_edges", ())
            if item.get("literal_type") in {"date", "local_date"}
        )
        proposed_entities = sum(len(row["proposed_entities"]) for row in group) + unscored_temporal_entities
        matched_entities = sum(row["matched_entities"] for row in group)
        known_attempts = sum(row.get("provider_attempts_confirmed", 0) if row.get("attempt_count_uncertain", False)
                             else row["provider_attempts"] for row in group)
        started_attempts = sum(row["provider_attempts"] for row in group)
        attempts_uncertain = any(row.get("attempt_count_uncertain", False) for row in group)
        result = {
            "notes": len(group), "expected_edges": expected, "proposed_edges": proposed,
            "unscored_literal_edges": unscored_literals,
            "unscored_operations": unscored_operations,
            "operation_correctness": None if unscored_operations else "not_evaluated",
            "unscored_temporal_entities": unscored_temporal_entities,
            "expected_entities": expected_entities, "proposed_entities": proposed_entities,
            "entity_type_metrics_scope": ("unverified_proposal_suggestions" if group and all(
                row.get("entity_type_evidence") == "unverified_proposal_suggestions" for row in group)
                else "proposal_level"),
            "matched_entities": matched_entities,
            "entity_precision": (
                matched_entities / proposed_entities if proposed_entities and not unscored_temporal_entities else None
            ),
            "entity_precision_conservative": matched_entities / proposed_entities if proposed_entities else None,
            "entity_count_uncertain": bool(unscored_temporal_entities),
            "entity_recall": matched_entities / expected_entities if expected_entities else None,
            "committed_claims": sum(row["new_committed_claims"] for row in group),
            "edge_metrics_scope": "normalized_proposals_not_committed_readback",
            "provider_attempts": None if attempts_uncertain else started_attempts,
            "provider_attempts_lower_bound": known_attempts,
            "provider_attempts_upper_bound": started_attempts,
            "directed_edges_matched": matched,
            "directed_precision": matched / proposed if proposed and not unscored_action_evidence else None,
            "directed_precision_conservative": matched / proposed if proposed else None,
            "directed_precision_scope": "relationship edges only; unscored operations are reported separately",
            "directed_recall": matched / expected if expected else None,
            "directed_recall_is_lower_bound": unscored_action_evidence,
            "exact_citations_matched": citations,
            "exact_citation_precision": citations / proposed if proposed and not unscored_action_evidence else None,
            "exact_citation_recall": citations / expected if expected else None,
            "exact_citation_recall_is_lower_bound": unscored_action_evidence,
            "endpoint_containment_matches": sum(row.get("endpoint_containment_matches", 0) for row in group),
            "independent_exact_citation_matches": sum(row.get("independent_exact_citation_matches", 0) for row in group),
            "outcomes": dict(Counter(row["origin"] for row in group)),
        }
        if group and all("expected_event_states" in row for row in group):
            expected_states = sum(row["expected_event_states"] for row in group)
            proposed_states = sum(len(row["proposed_event_states"]) for row in group)
            matched_states = sum(row["matched_event_states"] for row in group)
            result.update({
                "expected_event_states": expected_states, "proposed_event_states": proposed_states,
                "matched_event_states": matched_states,
                "event_state_precision": (matched_states / proposed_states
                                          if proposed_states and not unscored_action_evidence else None),
                "event_state_recall": (matched_states / expected_states
                                       if expected_states and not unscored_action_evidence else None),
                "event_state_matches_scope_unverified": unscored_action_evidence,
            })
        if group and all("expected_source_mention_spans" in row for row in group):
            expected_mentions = sum(row["expected_source_mention_spans"] for row in group)
            proposed_mentions = sum(len(row["validated_source_mentions"]) for row in group)
            matched_mentions = sum(row["matched_source_mention_spans"] for row in group)
            result.update({"expected_source_mention_spans": expected_mentions,
                "validated_source_mention_spans": proposed_mentions, "matched_source_mention_spans": matched_mentions,
                "source_mention_span_precision": matched_mentions / proposed_mentions if proposed_mentions else None,
                "source_mention_span_recall": matched_mentions / expected_mentions if expected_mentions else None,
                "source_mention_type_status": "unverified_suggestions"})
        if group and all("validated_source_syntax" in row for row in group):
            expected_spans = sum(row["expected_source_syntax_spans"] for row in group)
            proposed_spans = sum(len({(item["quote"], item["start"], item["end"])
                                      for item in row["validated_source_syntax"]}) for row in group)
            matched_spans = sum(row["matched_source_syntax_spans"] for row in group)
            result.update({"expected_source_syntax_spans": expected_spans,
                "validated_source_syntax_spans": proposed_spans, "matched_source_syntax_spans": matched_spans,
                "source_syntax_span_precision": matched_spans / proposed_spans if proposed_spans else None,
                "source_syntax_span_recall": matched_spans / expected_spans if expected_spans else None,
                "source_syntax_semantic_status": "unverified"})
        if group and all("matched_typed_edges" in row for row in group):
            typed_edges = sum(row["matched_typed_edges"] for row in group)
            typed_citations = sum(row["matched_typed_citations"] for row in group)
            result.update({
                "typed_edges_matched": typed_edges,
                "typed_edge_metrics_scope": "proposal_edges_and_proposal_type_suggestions",
                "typed_edge_type_evidence": result["entity_type_metrics_scope"],
                "typed_edge_precision": typed_edges / proposed if proposed and not unscored_action_evidence else None,
                "typed_edge_recall": typed_edges / expected if expected else None,
                "typed_edge_recall_is_lower_bound": unscored_action_evidence,
                "typed_citations_matched": typed_citations,
                "typed_citation_precision": typed_citations / proposed if proposed and not unscored_action_evidence else None,
                "typed_citation_recall": typed_citations / expected if expected else None,
                "typed_citation_recall_is_lower_bound": unscored_action_evidence,
            })
        return result
    return {
        "all": score(rows),
        "by_language": {language: score([row for row in rows if row["language"] == language])
                        for language in sorted({row["language"] for row in rows})},
    }


def _stage_assets(source: Path, destination: Path) -> None:
    inventories = (LunaStanzaAssetInventory.pinned(), LunaStanzaSpanishAssetInventory.pinned())
    for item in (item for inventory in inventories for item in inventory.files):
        target = destination / item.path
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(source / item.path, target)
        except OSError:
            shutil.copyfile(source / item.path, target)


def _stage_open_profile(*, config_path: Path, assets: Path, home: Path, model: str):
    """Enroll explicit model assets; corpus labels never select a language pack."""
    from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
        OpenGraphAsset,
        OpenGraphLanguagePair,
    )
    from memorii.integrations.hermes_local_authority import (
        select_local_open_graph_profile_v2,
    )

    config = json.loads(config_path.read_text(encoding="utf-8"))
    expected = {"language_model", "language_runtime_version", "minimum_probability_ppm",
                "minimum_margin_ppm", "language_pairs"}
    if not isinstance(config, dict) or set(config) != expected:
        raise ValueError("open profile configuration must specify the detector, thresholds, and language pairs")
    detector = OpenGraphAsset.model_validate(config["language_model"])
    pairs = tuple(OpenGraphLanguagePair.model_validate(item) for item in config["language_pairs"])
    if not pairs or len({pair.language for pair in pairs}) != len(pairs):
        raise ValueError("open profile requires distinct configured language pairs")
    destination = home / "memorii" / "open-graph-assets"
    members = (detector, *(item for pair in pairs for pack in (pair.stanza, pair.spacy) for item in pack.assets))
    root = assets.resolve(strict=True)
    for item in members:
        source = root / item.relative_path
        resolved = source.resolve(strict=True)
        if source.is_symlink() or root not in resolved.parents or not resolved.is_file():
            raise ValueError("open profile asset must be a regular file under its configured root")
        target = destination / item.relative_path
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(resolved, target)
        except OSError:
            shutil.copyfile(resolved, target)
    return select_local_open_graph_profile_v2(
        hermes_home=home, model=model,
        model_release_sha256=sha256(("extraction-evaluation:" + model).encode()).hexdigest(),
        language_model=detector, language_runtime_version=config["language_runtime_version"],
        minimum_probability_ppm=config["minimum_probability_ppm"],
        minimum_margin_ppm=config["minimum_margin_ppm"], language_pairs=pairs,
    )


def _stage_nominal_profile(*, config_path: Path, assets: Path, home: Path):
    """Enroll an operator-supplied capability using the production local authority."""
    from memorii.core.semantic_ingestion.nominal_role_profile import (
        NominalCapabilityConfigV1,
    )
    from memorii.integrations.hermes_local_authority import (
        select_local_nominal_capability,
    )

    config = NominalCapabilityConfigV1.model_validate_json(config_path.read_bytes())
    root = assets.resolve(strict=True)
    destination = home / "memorii" / "open-graph-assets"
    relative_model = Path(config.role_model_relative_path)
    if relative_model.is_absolute() or any(part in {".", ".."} for part in relative_model.parts):
        raise ValueError("nominal role model path must be relative to the asset root")
    role_root = root / relative_model
    if (role_root.is_symlink() or not role_root.is_dir() or root not in role_root.resolve(strict=True).parents
            or role_root.resolve() != role_root):
        raise ValueError("nominal role model must be a directory beneath the asset root")
    paths = [root / item.relative_path for item in (config.wordnet, config.multilingual, config.nomlex)]
    paths.extend(path for path in role_root.rglob("*") if path.is_file() or path.is_symlink())
    for source in paths:
        resolved = source.resolve(strict=True)
        if source.is_symlink() or root not in resolved.parents or resolved != source or not resolved.is_file():
            raise ValueError("nominal assets must be regular files beneath the asset root")
        target = destination / source.relative_to(root)
        if target.is_symlink():
            raise ValueError("nominal destination cannot be a symlink")
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(resolved, target)
        except OSError:
            shutil.copyfile(resolved, target)
    return select_local_nominal_capability(hermes_home=home, config=config)


def _stage_event_state_profile(*, config_path: Path, home: Path, base_selection):
    """Select caller-provided language data against the installed analyzer manifests."""
    from memorii.core.semantic_ingestion.source_event_capability import (
        EventLanguagePack,
    )
    from memorii.integrations.hermes_local_authority import (
        select_local_event_state_capability,
    )

    config = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or set(config) != {"language_packs"} or not isinstance(config["language_packs"], list):
        raise ValueError("event state config must contain a language_packs list")
    packs = []
    for value in config["language_packs"]:
        if not isinstance(value, dict) or set(value) != {"language", "stanza", "spacy"}:
            raise ValueError("event state pack requires language and two analyzer policies")
        pairs = tuple(pair for pair in base_selection.language_pairs if pair.language == value["language"])
        if len(pairs) != 1:
            raise ValueError("event state language must be selected in the base profile")
        lanes = {}
        for name in ("stanza", "spacy"):
            policy = value[name]
            if not isinstance(policy, dict) or {"analyzer_manifest_digest", "analyzer_fingerprint"} & set(policy):
                raise ValueError("event state policy analyzer identities come from the selected base")
            manifest = getattr(pairs[0], name).manifest().contract()
            lanes[name] = {**policy, "analyzer_manifest_digest": manifest.manifest_digest,
                           "analyzer_fingerprint": manifest.analyzer_fingerprint}
        packs.append(EventLanguagePack.model_validate_json(json.dumps({"language": value["language"], **lanes})))
    return select_local_event_state_capability(hermes_home=home, language_packs=tuple(packs))


def _stage_source_syntax_profile(*, config_path: Path, home: Path):
    from memorii.core.semantic_ingestion.source_syntax_observation import (
        SourceSyntaxPackV1,
    )
    from memorii.integrations.hermes_local_authority import (
        select_local_source_syntax_capability,
    )

    value = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or set(value) != {"language_packs"} or not isinstance(value["language_packs"], list):
        raise ValueError("source syntax config must contain language_packs")
    fields = ("stanza_phrase_head_upos", "spacy_phrase_head_upos", "stanza_subtree_relations", "shared_token_upos")
    packs = []
    for entry in value["language_packs"]:
        if (not isinstance(entry, dict) or set(entry) != {"language", *fields}
                or any(not isinstance(entry[field], list) or any(not isinstance(item, str) for item in entry[field])
                       for field in fields)):
            raise ValueError("source syntax pack requires language and syntax inventories")
        packs.append(SourceSyntaxPackV1.create(language=entry["language"],
            **{field: tuple(entry[field]) for field in fields}))
    return select_local_source_syntax_capability(hermes_home=home, language_packs=tuple(packs))


def _stage_source_literal_date_profile(*, config_path: Path, home: Path):
    """Select the same explicit V2 language-pack evidence used by the host."""
    from memorii.core.semantic_ingestion.source_literal_date_role import (
        SourceDateRoleLanePolicyV1,
        SourceDateRolePackV1,
    )
    from memorii.integrations.hermes_local_authority import (
        select_local_source_literal_date_capability,
    )

    value = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or set(value) != {"language_packs"} or not isinstance(value["language_packs"], list):
        raise ValueError("source date config must contain language_packs")
    packs = []
    for entry in value["language_packs"]:
        if not isinstance(entry, dict) or set(entry) != {"language", "stanza", "spacy"}:
            raise ValueError("source date pack requires language, stanza and spacy")
        lanes = {name: SourceDateRoleLanePolicyV1.model_validate_json(json.dumps(entry[name]))
                 for name in ("stanza", "spacy")}
        packs.append(SourceDateRolePackV1.create(language=entry["language"], **lanes))
    return select_local_source_literal_date_capability(hermes_home=home, language_packs=tuple(packs))


def _stage_source_nominal_date_profile(*, config_path: Path, home: Path):
    """Select explicit generic noun/date language data using the installed host."""
    from memorii.core.semantic_ingestion.source_nominal_date_observation import (
        NominalDateLanePolicyV1,
        NominalDatePackV1,
    )
    from memorii.integrations.hermes_local_authority import (
        select_local_source_nominal_date_capability,
    )

    value = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or set(value) != {"language_packs"} or not isinstance(value["language_packs"], list):
        raise ValueError("nominal date config must contain language_packs")
    packs = []
    for entry in value["language_packs"]:
        if not isinstance(entry, dict) or set(entry) != {"language", "stanza", "spacy"}:
            raise ValueError("nominal date pack requires language, stanza and spacy")
        lanes = {name: NominalDateLanePolicyV1.model_validate_json(json.dumps(entry[name])) for name in ("stanza", "spacy")}
        packs.append(NominalDatePackV1.create(language=entry["language"], **lanes))
    return select_local_source_nominal_date_capability(hermes_home=home, language_packs=tuple(packs))


def _stage_source_clause_profile(*, config_path: Path, home: Path):
    from memorii.core.semantic_ingestion.source_clause_evidence import (
        SourceClauseLanePolicyV1,
        SourceClausePackV1,
    )
    from memorii.integrations.hermes_local_authority import (
        select_local_source_clause_capability,
    )

    value = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or set(value) != {"language_packs"} or not isinstance(value["language_packs"], list):
        raise ValueError("source clause config must contain language_packs")
    packs = []
    for entry in value["language_packs"]:
        if not isinstance(entry, dict) or set(entry) != {"language", "stanza", "spacy"}:
            raise ValueError("source clause pack requires language, stanza and spacy")
        lanes = {name: SourceClauseLanePolicyV1.model_validate_json(json.dumps(entry[name])) for name in ("stanza", "spacy")}
        packs.append(SourceClausePackV1.create(language=entry["language"], **lanes))
    return select_local_source_clause_capability(hermes_home=home, language_packs=tuple(packs))


def _stage_sentence_profile(*, assets: Path, policy_path: Path, home: Path, base_selection):
    """Stage explicit local sentence assets and enroll the installed capability."""
    from memorii.integrations.hermes_local_authority import (
        select_local_model_sentence_profile,
    )

    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    fields = {"split_threshold_ppm", "uncertainty_floor_ppm", "max_parent_characters", "max_sentence_characters"}
    if not isinstance(policy, dict) or set(policy) != fields or any(type(value) is not int for value in policy.values()):
        raise ValueError("sentence policy must provide the four integer thresholds and limits")
    source_root = assets.resolve(strict=True)
    destination = home / "memorii" / "open-graph-assets" / "sentence"
    for name in ("model", "tokenizer"):
        source_dir = source_root / name
        if source_dir.is_symlink() or not source_dir.is_dir():
            raise ValueError("sentence assets must contain model and tokenizer directories")
        for source in sorted(source_dir.rglob("*")):
            if source.is_symlink():
                raise ValueError("sentence assets cannot contain symlinks")
            if not source.is_file():
                continue
            target = destination / name / source.relative_to(source_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(source, target)
            except OSError:
                shutil.copyfile(source, target)
    return select_local_model_sentence_profile(
        hermes_home=home, base_selection=base_selection, model_directory="sentence/model",
        tokenizer_directory="sentence/tokenizer", **policy,
    )


def _scoped_read_edges(*, text: str, claims: tuple) -> tuple[set[Edge], list[dict]]:
    """Score exact source-bound spans, including verified repeated mentions."""
    edges, unresolved = set(), []
    for claim in claims:
        if not 0 <= claim.quote_start < claim.quote_end <= len(text):
            raise ValueError("scoped read returned a citation outside the source")
        citation = text[claim.quote_start:claim.quote_end]
        if citation != claim.quote:
            raise ValueError("scoped read returned a citation outside the source")
        spans = []
        for entity in (claim.subject, claim.object):
            is_literal = getattr(entity, "kind", None) == "literal"
            mention = entity.quote if is_literal else entity.mention
            start = entity.start if is_literal else getattr(entity, "mention_start", None)
            end = entity.end if is_literal else getattr(entity, "mention_end", None)
            if start is None and end is None:
                # Older readers did not return endpoint offsets; their unique
                # source substring can still be scored without guessing.
                if not mention or citation.count(mention) != 1:
                    spans = []
                    break
                start = claim.quote_start + citation.index(mention)
                end = start + len(mention)
            if (
                type(start) is not int or type(end) is not int
                or not claim.quote_start <= start < end <= claim.quote_end
                or text[start:end] != mention
            ):
                raise ValueError("scoped read returned an endpoint outside the source citation")
            spans.append(_span(mention, start, end))
        if not spans:
            unresolved.append({"claim_id": claim.claim_id, "reason": "entity_span_not_unique_in_citation"})
            continue
        edges.add(Edge(predicate=claim.predicate, subject=spans[0], object=spans[1],
                       citation=_span(citation, claim.quote_start, claim.quote_end)))
    return edges, unresolved


def _write_incremental_report(output: Path, report: dict) -> None:
    """Keep the last complete report if evaluation stops during a later write."""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(report, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _offline_sdk() -> ModuleType:
    module = ModuleType("openai")

    def create(**_kwargs):
        raise LunaResponsesSdkError("controlled retryable failure", status_code=503)

    def client(**kwargs):
        if kwargs["max_retries"] != 0:
            raise ValueError("Production SDK retries must be disabled")
        return SimpleNamespace(responses=SimpleNamespace(create=create))

    module.OpenAI = client
    module.OpenAIError = LunaResponsesSdkError
    return module


def _preparation_unresolved(*, errors, plane, store, found, attempt_count):
    """Recognize a typed, still-pending preparation outcome for this exact work."""
    from memorii.core.memory_evolution.admission import source_admission_source_digest
    from memorii.core.memory_evolution.atomic_store import (
        PreplanningStoreError,
        _control_from_record,
    )
    from memorii.core.semantic_ingestion.model_source_preparation import (
        ModelSentenceSelectionError,
    )
    from memorii.core.semantic_ingestion.source_preparation import (
        DetectedLanguageSelectionError,
    )

    if len(errors) != 1 or found or attempt_count:
        return None
    error, work = errors[0]
    if not isinstance(error, DetectedLanguageSelectionError | ModelSentenceSelectionError):
        return None
    admission = work.admitted.normalization_inputs.source_admissions[0]
    source = plane.get_record(admission.source_id)
    if (source is None or source.source_kind != "semantic_ingestion_source"
            or source_admission_source_digest(source) != admission.source_digest):
        return None
    try:
        control = _control_from_record(store._required_control_record(admission.operation_fence_binding))
        if control.state not in {"preplanning", "planned"}:
            return None
    except PreplanningStoreError:
        return None
    return {"kind": "language" if isinstance(error, DetectedLanguageSelectionError) else "sentence",
            "status": error.status, "source_id": admission.source_id,
            "operation_id": admission.operation_fence_binding.operation_id,
            "terminal": False}


def _capture_worker_process(process, errors):
    """Observe worker failures without changing Hermes recovery behavior."""
    def capture(work):
        try:
            return process(work)
        except Exception as error:
            errors.append((error, work))
            raise

    return capture


def evaluate(
    *, mode: str, assets: Path, output: Path, limit: int | None, key: str | None,
    model: str = DEFAULT_LUNA_MODEL, dataset: Path | None = None, dataset_sha256: str | None = None,
    open_profile_config: Path | None = None,
    nominal_config: Path | None = None,
    event_state_config: Path | None = None,
    event_facts: bool = False,
    source_mentions: bool = False,
    source_syntax_config: Path | None = None,
    source_clause_config: Path | None = None,
    source_literal_dates: bool = False,
    source_literal_date_config: Path | None = None,
    source_nominal_date_config: Path | None = None,
    sentence_assets: Path | None = None, sentence_policy: Path | None = None,
    partial_sources: bool = False,
    case_index: int | None = None, attempt_log: Path | None = None,
    case_timeout: int = 600,
) -> dict:
    if case_timeout < 1:
        raise ValueError("case timeout must be positive")
    if nominal_config is not None and open_profile_config is None:
        raise ValueError("nominal capability requires the open graph profile")
    if event_state_config is not None and open_profile_config is None:
        raise ValueError("event state capability requires the open graph profile")
    if event_facts and event_state_config is None:
        raise ValueError("event facts require selected source event packs")
    if source_mentions and open_profile_config is None:
        raise ValueError("source mention capability requires the open graph profile")
    if source_clause_config is not None and open_profile_config is None:
        raise ValueError("source clause capability requires the open graph profile")
    if source_syntax_config is not None and (open_profile_config is None or not source_mentions):
        raise ValueError("source syntax requires the open graph profile and source mentions")
    if source_literal_dates and (open_profile_config is None or source_literal_date_config is None):
        raise ValueError("source literal dates require the open graph profile and a V2 role-pack config")
    if not source_literal_dates and source_literal_date_config is not None:
        raise ValueError("source date role-pack config requires source literal dates")
    if source_nominal_date_config is not None and not source_literal_dates:
        raise ValueError("nominal date config requires the selected source literal date path")
    if (sentence_assets is None) != (sentence_policy is None) or (sentence_assets is not None and open_profile_config is None):
        raise ValueError("sentence assets and policy require the open graph profile and each other")
    if partial_sources and (sentence_assets is None or sentence_policy is None):
        raise ValueError("partial sources require an explicitly selected sentence profile")
    notes, corpus_digest = load_labeled_notes(dataset=dataset, dataset_sha256=dataset_sha256)
    total_notes = len(notes)
    if case_index is not None:
        if case_index < 0 or case_index >= total_notes:
            raise ValueError("case index is outside the dataset")
        notes = [notes[case_index]]
    elif limit is not None:
        if limit < 1:
            raise ValueError("limit must be positive")
        notes = notes[:limit]
    rows: list[dict] = []
    previous_sdk = sys.modules.get("openai")
    previous_key = os.environ.get("OPENAI_API_KEY")
    if mode == "fallback":
        sys.modules["openai"] = _offline_sdk()
        os.environ["OPENAI_API_KEY"] = "controlled-evaluation"
    else:
        if not key:
            raise ValueError("A live Luna key is required")
        os.environ["OPENAI_API_KEY"] = key

    attempts = []
    attempt_diagnostics = []
    original_begin = ProjectAssertionDispatchRecorder.begin
    original_finish = ProjectAssertionDispatchRecorder.finish

    def record_begin(recorder, request, *, model):
        attempts.append((request.segment.source_id, model))
        if attempt_log is not None:
            with attempt_log.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"source_id": request.segment.source_id, "model": model}) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
        return original_begin(recorder, request, model=model)

    def record_finish(recorder, ordinal, **kwargs):
        original_finish(recorder, ordinal, **kwargs)
        attempt = recorder.attempts()[ordinal - 1]
        attempt_diagnostics.append({
            "provider_status": attempt.provider_status.value,
            "semantic_validation": attempt.semantic_validation,
            "failure_code": attempt.failure_code.value if attempt.failure_code is not None else None,
        })

    ProjectAssertionDispatchRecorder.begin = record_begin
    ProjectAssertionDispatchRecorder.finish = record_finish
    try:
        for index, note in enumerate(notes):
            started = time.perf_counter()
            deadline = time.monotonic() + case_timeout

            def remaining_timeout(*, deadline=deadline):
                return max(0.01, deadline - time.monotonic())
            previous_attempts = len(attempts)
            previous_diagnostics = len(attempt_diagnostics)
            predicted: set[Edge] = set()
            unscored_literal_edges: list[dict] = []
            unscored_operations: list[dict] = []
            predicted_entities: set[tuple[str, SourceGraphSpan]] = set()
            predicted_event_states: set[tuple[SourceGraphSpan, str]] = set()
            event_state_evidence = "not_read"
            committed_count = 0
            outcomes: list[str] = []
            origin = "unavailable"
            failure = None
            open_selection_digest = None
            nominal_selection_digest = None
            event_state_selection_digest = None
            mention_selection_digest = None
            validated_mentions = []
            validated_syntax = []
            with tempfile.TemporaryDirectory(prefix="memorii-extraction-eval-") as directory:
                home = Path(directory)
                authorize_local_level2(hermes_home=home)
                if open_profile_config is None:
                    _stage_assets(assets, home / "memorii" / "luna-stanza-assets")
                    authorize_local_luna_stanza(
                        hermes_home=home, model=model,
                        model_release_sha256=sha256(("extraction-evaluation:" + model).encode()).hexdigest(),
                        spanish_stanza_assets=LunaStanzaSpanishAssetInventory.pinned(),
                    )
                else:
                    selection = _stage_open_profile(config_path=open_profile_config, assets=assets, home=home, model=model)
                    open_selection_digest = selection.selection_digest
                    if nominal_config is not None:
                        nominal_selection = _stage_nominal_profile(config_path=nominal_config, assets=assets, home=home)
                        nominal_selection_digest = nominal_selection.selection_digest
                    if event_state_config is not None:
                        event_selection = _stage_event_state_profile(config_path=event_state_config, home=home,
                                                                      base_selection=selection)
                        event_state_selection_digest = event_selection.selection_digest
                    if source_mentions:
                        from memorii.integrations.hermes_local_authority import (
                            select_local_source_mention_capability,
                        )

                        mention_selection = select_local_source_mention_capability(hermes_home=home)
                        mention_selection_digest = mention_selection.selection_digest
                    if source_syntax_config is not None:
                        _stage_source_syntax_profile(config_path=source_syntax_config, home=home)
                    if source_clause_config is not None:
                        _stage_source_clause_profile(config_path=source_clause_config, home=home)
                    if source_literal_dates:
                        assert source_literal_date_config is not None
                        _stage_source_literal_date_profile(config_path=source_literal_date_config, home=home)
                    if source_nominal_date_config is not None:
                        _stage_source_nominal_date_profile(config_path=source_nominal_date_config, home=home)
                    if sentence_assets is not None and sentence_policy is not None:
                        _stage_sentence_profile(assets=sentence_assets, policy_path=sentence_policy,
                                                home=home, base_selection=selection)
                factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
                context = SimpleNamespace(
                    storage_root=home / "memorii", hermes_home=home, session_id="session:extraction-eval",
                    user_id="user:eval", agent_identity="profile:primary", platform="cli",
                    agent_context="primary", agent_workspace="hermes", parent_session_id=None,
                )
                factory_options = {"enable_ontology_observer": False}
                if nominal_config is not None:
                    factory_options["enable_experimental_nominal"] = True
                if event_state_config is not None:
                    factory_options["enable_experimental_event_state"] = True
                if event_facts:
                    factory_options["enable_experimental_event_facts"] = True
                if source_mentions:
                    factory_options["enable_experimental_source_mentions"] = True
                if source_syntax_config is not None:
                    factory_options["enable_experimental_source_syntax"] = True
                if source_clause_config is not None:
                    factory_options["enable_experimental_source_clauses"] = True
                if source_literal_dates:
                    factory_options["enable_experimental_source_literal_dates"] = True
                if source_nominal_date_config is not None:
                    factory_options["enable_experimental_source_nominal_dates"] = True
                if partial_sources:
                    factory_options["enable_experimental_partial_sources"] = True
                binding = factory.load()(context, **factory_options)
                runtime = binding.completed_turn_runtime
                if runtime is None:
                    raise RuntimeError("Installed Hermes extraction runtime is unavailable")
                runtime.wait_for_idle(timeout=remaining_timeout())
                process = runtime._process
                errors: list[tuple[Exception, object]] = []

                runtime._process = _capture_worker_process(process, errors)
                scoped_read = None
                scoped_edges: set[Edge] = set()
                scoped_unresolved: list[dict] = []
                wait_failure = None
                try:
                    runtime.sync_completed_turn(
                        user_content=note.text, assistant_content="Understood.",
                        messages=[
                            {"role": "user", "content": note.text, "timestamp": "2026-09-24T20:00:00Z"},
                            {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"},
                        ],
                        session_id=f"session:extraction-eval:{index}",
                        authenticated_author_id=binding.absent_author_id, received_at=datetime.now(UTC),
                    )
                    try:
                        runtime.wait_for_idle(timeout=remaining_timeout())
                    except RuntimeError as error:
                        wait_failure = error
                    plane = binding.service._memory_plane
                    store = binding.service._semantic_atomic_store
                    indexes = [r.content for r in plane.list_records(
                        source_kind="semantic_ingestion_bootstrap_v3_recovery_index"
                    )]
                    found = [item for item in indexes if item.get("state") == "found"]
                    active_errors = ([] if wait_failure is None else
                                     [(error, work) for error, work in errors if error is wait_failure.__cause__])
                    unresolved = _preparation_unresolved(
                        errors=active_errors, plane=plane, store=store, found=found,
                        attempt_count=len(attempts) - previous_attempts,
                    )
                    if wait_failure is not None:
                        if unresolved is None:
                            recorded_error = wait_failure.__cause__ or wait_failure
                            failure = f"{type(recorded_error).__name__}: {recorded_error}"
                        else:
                            origin = "preparation_unresolved"
                    if len(found) == 1:
                        retained = store.reload_bootstrap_recovery_replay_v3(
                            recovery_key_digest=found[0]["recovery_key_digest"],
                        )
                        if retained is None:
                            raise RuntimeError(f"{note.id}: normalization could not be reloaded")
                        payload = retained.source_normalization_request.proposal_run.proposal_payload
                        progress = validate_luna_recovery_publication(
                            found[0].get(RECOVERY_DISPATCH_PROGRESS_FIELD), payload,
                        )
                        if progress is None:
                            raise RuntimeError(f"{note.id}: producer provenance is absent")
                        segments = progress.segments if isinstance(progress, LunaRecoveryDispatchBatch) else (progress,)
                        if any(segment.proposal is None for segment in segments):
                            raise RuntimeError(f"{note.id}: segment producer provenance is absent")
                        origins = {segment.proposal.origin for segment in segments if segment.proposal is not None}
                        origin = next(iter(origins)) if len(origins) == 1 else "mixed"
                        outcomes = [state for segment in segments for state in segment.dispatches]
                        predicted = _proposal_edges(
                            payload, unscored_literals=unscored_literal_edges, unscored_operations=unscored_operations,
                        )
                        predicted_entities = _proposal_entities(payload)
                        if source_mentions and "mention_publication_digest_v1" in found[0]:
                            from memorii.core.semantic_ingestion.source_mention_read import (
                                SourceMentionReadRequest,
                            )

                            mention_read = runtime.read_source_mentions(
                                request=SourceMentionReadRequest(recovery_key_digest=found[0]["recovery_key_digest"]),
                                session_id=f"session:extraction-eval:{index}",
                                authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
                            if mention_read.status != "ok":
                                failure = "source_mention_scoped_read_unavailable"
                            else:
                                validated_mentions = [item.model_dump(mode="json") for item in mention_read.mentions]
                        if source_syntax_config is not None and "syntax_publication_digest_v1" in found[0]:
                            from memorii.core.semantic_ingestion.source_syntax_read import (
                                SourceSyntaxReadRequest,
                            )

                            syntax_read = runtime.read_source_syntax(
                                request=SourceSyntaxReadRequest(recovery_key_digest=found[0]["recovery_key_digest"]),
                                session_id=f"session:extraction-eval:{index}",
                                authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
                            if syntax_read.status != "ok":
                                failure = "source_syntax_scoped_read_unavailable"
                            else:
                                validated_syntax = [item.model_dump(mode="json") for item in syntax_read.observations]
                        if event_state_config is not None and _has_selected_event_publication(found[0]):
                            from memorii.core.semantic_ingestion.source_event_state_read import (
                                SourceEventStateReadRequest,
                            )

                            state_read = runtime.read_source_event_states(
                                request=SourceEventStateReadRequest(recovery_key_digest=found[0]["recovery_key_digest"]),
                                session_id=f"session:extraction-eval:{index}",
                                authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC),
                            )
                            if state_read.status != "ok":
                                failure = "event_state_scoped_read_unavailable"
                            else:
                                predicted_event_states = _scoped_event_states(state_read)
                                event_state_evidence = "protected_read"
                    elif wait_failure is None:
                        failure = f"Expected one completed normalization, found {len(found)}"
                    committed_count = sum(
                        row.record_kind == "claim_assertion"
                        for row in store.semantic_replay_state().materialized_records
                    )
                    if open_profile_config is not None:
                        from memorii.core.provider.open_graph_read import (
                            OpenGraphReadRequest,
                        )
                        result = runtime.read_open_graph(
                            request=OpenGraphReadRequest(limit=100), session_id=f"session:extraction-eval:{index}",
                            authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC),
                        )
                        scoped_read = result.model_dump(mode="json")
                        if result.status != "ok":
                            failure = f"scoped_read_{result.status}"
                        else:
                            scoped_edges, scoped_unresolved = _scoped_read_edges(text=note.text, claims=result.claims)
                finally:
                    try:
                        runtime.close(timeout=remaining_timeout())
                    except RuntimeError as close_error:
                        if wait_failure is None or close_error.__cause__ is not wait_failure.__cause__:
                            raise
            expected = gold_edges(note)
            expected_event_states = {
                (entity.mention, entity.state)
                for entity in note.expected.entities if entity.state is not None
            }
            containment_matches, citation_matches = _diagnostic_matches(predicted, expected)
            typed_edges, typed_citations = _typed_matches(predicted, predicted_entities, note)
            row = {
                "id": note.id, "language": note.language, "origin": origin,
                "provider_attempts": len(attempts) - previous_attempts,
                "provider_attempts_confirmed": len(attempt_diagnostics) - previous_diagnostics,
                "attempt_count_uncertain": len(attempts) - previous_attempts != len(attempt_diagnostics) - previous_diagnostics,
                "expected_edges": len(expected),
                "expected_entities": len(note.expected.entities),
                "matched_entities": len(predicted_entities & {
                    (entity.type, entity.mention) for entity in note.expected.entities
                }),
                **({"validated_source_mentions": validated_mentions,
                    "expected_source_mention_spans": len({(item.mention.text, item.mention.start, item.mention.end)
                                                          for item in note.expected.entities}),
                    "matched_source_mention_spans": len({(item["quote"], item["start"], item["end"])
                        for item in validated_mentions} & {(item.mention.text, item.mention.start, item.mention.end)
                                                           for item in note.expected.entities})} if source_mentions else {}),
                **({"validated_source_syntax": validated_syntax,
                    "expected_source_syntax_spans": len({(item.mention.text, item.mention.start, item.mention.end)
                                                         for item in note.expected.entities}),
                    "matched_source_syntax_spans": len({(item["quote"], item["start"], item["end"])
                        for item in validated_syntax} & {(item.mention.text, item.mention.start, item.mention.end)
                                                         for item in note.expected.entities})} if source_syntax_config else {}),
                "expected_event_states": len(expected_event_states),
                "event_state_evidence": event_state_evidence,
                "matched_event_states": len(predicted_event_states & expected_event_states),
                "proposed_event_states": [
                    {"mention": span.model_dump(mode="json"), "state": state}
                    for span, state in sorted(predicted_event_states, key=lambda value: (value[0].start, value[1]))
                ],
                "proposed_entities": [
                    {"type": kind, "mention": span.model_dump(mode="json")}
                    for kind, span in sorted(predicted_entities, key=lambda value: (value[1].start, value[0]))
                ],
                "entity_type_evidence": ("unverified_proposal_suggestions" if open_profile_config else "project_profile"),
                "matched_directed_edges": len({edge.direction() for edge in predicted} & {
                    edge.direction() for edge in expected
                }),
                "matched_exact_citations": len(predicted & expected),
                "matched_typed_edges": typed_edges, "matched_typed_citations": typed_citations,
                "edge_metrics_scope": "normalized_proposals_not_committed_readback",
                "typed_edge_metrics_scope": "proposal_edges_and_proposal_type_suggestions",
                "endpoint_containment_matches": containment_matches,
                "independent_exact_citation_matches": citation_matches,
                "proposed_edges": [edge.model_dump(mode="json") for edge in sorted(
                    predicted, key=lambda edge: (edge.predicate, edge.subject.start, edge.object.start)
                )],
                "unscored_literal_edges": unscored_literal_edges, "unscored_operations": unscored_operations,
                "new_committed_claims": committed_count, "elapsed_seconds": time.perf_counter() - started,
                "dispatch_outcomes": outcomes, "provider_diagnostics": attempt_diagnostics[previous_diagnostics:],
                "failure": failure,
                "preparation_unresolved": unresolved,
                "open_selection_digest": open_selection_digest,
                "nominal_selection_digest": nominal_selection_digest,
                "event_state_selection_digest": event_state_selection_digest,
                "source_mention_selection_digest": mention_selection_digest,
                "scoped_read": scoped_read, "scoped_read_unresolved": scoped_unresolved,
                "scoped_read_matched_directed_edges": len({edge.direction() for edge in scoped_edges} & {
                    edge.direction() for edge in expected
                }),
                "scoped_read_matched_exact_citations": len(scoped_edges & expected),
            }
            rows.append(row)
            failed_cases = sum(bool(item.get("failure")) for item in rows)
            known_calls = sum(item["provider_attempts_confirmed"] for item in rows)
            calls_uncertain = any(item["attempt_count_uncertain"] for item in rows)
            output.write_text(json.dumps({
                "mode": mode, "complete": len(rows) == total_notes and not failed_cases,
                "all_cases_attempted": len(rows) == len(notes), "failed_cases": failed_cases,
                "preparation_unresolved_cases": sum(item.get("preparation_unresolved") is not None for item in rows),
                "selected_cases_completed": len(rows) == len(notes) and not failed_cases,
                "corpus_sha256": corpus_digest,
                "model": model,
                "profile": ("Selected open graph V2" if open_profile_config else "Project assertions V1")
                           + " with an evaluation-only model release binding",
                "open_profile_config_sha256": (sha256(open_profile_config.read_bytes()).hexdigest()
                                                if open_profile_config else None),
                "nominal_config_sha256": sha256(nominal_config.read_bytes()).hexdigest() if nominal_config else None,
                "event_state_config_sha256": sha256(event_state_config.read_bytes()).hexdigest() if event_state_config else None,
                "event_facts_selected": event_facts,
                "source_syntax_config_sha256": sha256(source_syntax_config.read_bytes()).hexdigest() if source_syntax_config else None,
                "source_clause_config_sha256": sha256(source_clause_config.read_bytes()).hexdigest() if source_clause_config else None,
                "source_literal_dates_selected": source_literal_dates,
                "partial_sources_selected": partial_sources,
                "source_literal_date_config_sha256": sha256(source_literal_date_config.read_bytes()).hexdigest() if source_literal_date_config else None,
                "source_nominal_date_config_sha256": sha256(source_nominal_date_config.read_bytes()).hexdigest() if source_nominal_date_config else None,
                "sentence_policy_sha256": (sha256(sentence_policy.read_bytes()).hexdigest()
                                           if sentence_policy is not None else None),
                "live_provider_calls": (None if calls_uncertain else len(attempts)) if mode == "live" else 0,
                "scripted_provider_calls": (None if calls_uncertain else len(attempts)) if mode == "fallback" else 0,
                "provider_calls_lower_bound": known_calls, "provider_calls_upper_bound": len(attempts),
                "scoring": "Proposal-level edges and type suggestions; committed scoped readback is reported separately.",
                "scoped_read_summary": ({
                    "type_metrics_scope": "not_scored",
                    "ok_notes": sum(row["scoped_read"] is not None and row["scoped_read"]["status"] == "ok" for row in rows),
                    "claims": sum(len(row["scoped_read"]["claims"]) for row in rows if row["scoped_read"] is not None),
                    "matched_directed_edges": sum(row["scoped_read_matched_directed_edges"] for row in rows),
                    "matched_exact_citations": sum(row["scoped_read_matched_exact_citations"] for row in rows),
                    "unresolved_entity_spans": sum(len(row["scoped_read_unresolved"]) for row in rows),
                } if open_profile_config else None),
                "summary": _summary(rows), "cases": rows,
            }, indent=2) + "\n", encoding="utf-8")
            print(f"{len(rows)}/{len(notes)} {note.id}: {origin}, {committed_count} claims", flush=True)
    finally:
        ProjectAssertionDispatchRecorder.begin = original_begin
        ProjectAssertionDispatchRecorder.finish = original_finish
        if mode == "fallback":
            if previous_sdk is None:
                sys.modules.pop("openai", None)
            else:
                sys.modules["openai"] = previous_sdk
        if previous_key is None:
            os.environ.pop("OPENAI_API_KEY", None)
        else:
            os.environ["OPENAI_API_KEY"] = previous_key
    return json.loads(output.read_text(encoding="utf-8"))


def evaluate_isolated(
    *, mode: str, assets: Path, output: Path, limit: int | None, key: str | None,
    model: str, dataset: Path | None, dataset_sha256: str | None, open_profile_config: Path,
    sentence_assets: Path | None = None, sentence_policy: Path | None = None,
    nominal_config: Path | None = None,
    event_state_config: Path | None = None,
    event_facts: bool = False,
    source_mentions: bool = False,
    source_syntax_config: Path | None = None,
    source_clause_config: Path | None = None,
    source_literal_dates: bool = False,
    source_literal_date_config: Path | None = None,
    source_nominal_date_config: Path | None = None,
    partial_sources: bool = False,
    case_timeout: int = 600,
) -> dict:
    """Reclaim parser/model memory after each note while preserving partial results."""
    if case_timeout < 1:
        raise ValueError("case timeout must be positive")
    if partial_sources and (sentence_assets is None or sentence_policy is None):
        raise ValueError("partial sources require an explicitly selected sentence profile")
    notes, corpus_digest = load_labeled_notes(dataset=dataset, dataset_sha256=dataset_sha256)
    total = len(notes)
    selected = notes[:limit] if limit is not None else notes
    rows: list[dict] = []
    context = multiprocessing.get_context("fork")
    with tempfile.TemporaryDirectory(prefix="memorii-open-eval-cases-") as directory:
        root = Path(directory)
        for index, note in enumerate(selected):
            case_output = root / f"case-{index}.json"
            attempt_log = root / f"attempts-{index}.jsonl"
            worker = context.Process(target=evaluate, kwargs={
                "mode": mode, "assets": assets, "output": case_output, "limit": None, "key": key,
                "model": model, "dataset": dataset, "dataset_sha256": dataset_sha256,
                "open_profile_config": open_profile_config, "case_index": index, "attempt_log": attempt_log,
                "sentence_assets": sentence_assets, "sentence_policy": sentence_policy,
                "nominal_config": nominal_config,
                "event_state_config": event_state_config,
                "event_facts": event_facts,
                "source_mentions": source_mentions,
                "source_syntax_config": source_syntax_config,
                "source_clause_config": source_clause_config,
                "source_literal_dates": source_literal_dates,
                "source_literal_date_config": source_literal_date_config,
                "source_nominal_date_config": source_nominal_date_config,
                "partial_sources": partial_sources,
                "case_timeout": case_timeout,
            })
            worker.start()
            worker.join(timeout=case_timeout)
            timed_out = worker.is_alive()
            if timed_out:
                worker.terminate()
                worker.join(timeout=10)
                if worker.is_alive():
                    worker.kill()
                    worker.join()
            attempts = len(attempt_log.read_text(encoding="utf-8").splitlines()) if attempt_log.exists() else 0
            if worker.exitcode == 0 and case_output.is_file():
                case_report = json.loads(case_output.read_text(encoding="utf-8"))
                row, = case_report["cases"]
                if row["provider_attempts"] != attempts:
                    raise RuntimeError("per-case provider attempt journal does not match completed evaluation")
                row.setdefault("attempt_count_uncertain", False)
            else:
                row = {
                    "id": note.id, "language": note.language, "origin": "case_process_failed",
                    "provider_attempts": attempts, "expected_edges": len(note.expected.relationships),
                    "expected_entities": len(note.expected.entities), "matched_entities": 0,
                    "expected_event_states": sum(item.state is not None for item in note.expected.entities),
                    "matched_event_states": 0, "proposed_event_states": [], "matched_directed_edges": 0,
                    "matched_exact_citations": 0, "matched_typed_edges": 0, "matched_typed_citations": 0,
                    "endpoint_containment_matches": 0, "independent_exact_citation_matches": 0,
                    "proposed_edges": [], "proposed_entities": [], "unscored_literal_edges": [],
                    "unscored_operations": [], "new_committed_claims": 0, "elapsed_seconds": None,
                    "dispatch_outcomes": [], "provider_diagnostics": [],
                    "failure": (f"case process exceeded {case_timeout} seconds" if timed_out else
                                f"case process exited {worker.exitcode}") + "; started dispatches retained",
                    "attempt_count_uncertain": attempts > 0,
                    "scoped_read": None, "scoped_read_unresolved": [],
                    "scoped_read_matched_directed_edges": 0, "scoped_read_matched_exact_citations": 0,
                    **({"validated_source_mentions": [], "matched_source_mention_spans": 0,
                        "expected_source_mention_spans": len({(item.mention.text, item.mention.start, item.mention.end)
                                                              for item in note.expected.entities})} if source_mentions else {}),
                    **({"validated_source_syntax": [], "matched_source_syntax_spans": 0,
                        "expected_source_syntax_spans": len({(item.mention.text, item.mention.start, item.mention.end)
                                                             for item in note.expected.entities})} if source_syntax_config else {}),
                }
            rows.append(row)
            failed_cases = sum(item["origin"] == "case_process_failed" or bool(item.get("failure")) for item in rows)
            known_calls = sum(item.get("provider_attempts_confirmed", 0) if item["attempt_count_uncertain"]
                              else item["provider_attempts"] for item in rows)
            started_calls = sum(item["provider_attempts"] for item in rows)
            calls_uncertain = any(item["attempt_count_uncertain"] for item in rows)
            report = {
                "level": "e2e", "mode": mode, "complete": len(rows) == total and not failed_cases,
                "all_cases_attempted": len(rows) == len(selected), "failed_cases": failed_cases,
                "preparation_unresolved_cases": sum(item.get("preparation_unresolved") is not None for item in rows),
                "selected_cases_completed": len(rows) == len(selected) and not failed_cases, "corpus_sha256": corpus_digest,
                "model": model, "profile": "Selected open graph V2 with an evaluation-only model release binding",
                "nominal_config_sha256": sha256(nominal_config.read_bytes()).hexdigest() if nominal_config else None,
                "event_state_config_sha256": sha256(event_state_config.read_bytes()).hexdigest() if event_state_config else None,
                "event_facts_selected": event_facts,
                "source_syntax_config_sha256": sha256(source_syntax_config.read_bytes()).hexdigest() if source_syntax_config else None,
                "source_clause_config_sha256": sha256(source_clause_config.read_bytes()).hexdigest() if source_clause_config else None,
                "source_literal_dates_selected": source_literal_dates,
                "partial_sources_selected": partial_sources,
                "source_literal_date_config_sha256": sha256(source_literal_date_config.read_bytes()).hexdigest() if source_literal_date_config else None,
                "source_nominal_date_config_sha256": sha256(source_nominal_date_config.read_bytes()).hexdigest() if source_nominal_date_config else None,
                "open_profile_config_sha256": sha256(open_profile_config.read_bytes()).hexdigest(),
                "sentence_policy_sha256": (sha256(sentence_policy.read_bytes()).hexdigest()
                                           if sentence_policy is not None else None),
                "execution": "Fresh process per note; failed cases retain the count of dispatches started.",
                "attempt_accounting": "On failed processes, a started dispatch may have ended before a provider call; the count is an upper bound.",
                "live_provider_calls": (None if calls_uncertain else started_calls) if mode == "live" else 0,
                "scripted_provider_calls": (None if calls_uncertain else started_calls) if mode == "fallback" else 0,
                "provider_calls_lower_bound": known_calls,
                "provider_calls_upper_bound": started_calls,
                "scoring": "Proposal-level edges and type suggestions; committed scoped readback is reported separately.",
                "scoped_read_summary": {
                    "type_metrics_scope": "not_scored",
                    "ok_notes": sum(item["scoped_read"] is not None and item["scoped_read"]["status"] == "ok" for item in rows),
                    "claims": sum(len(item["scoped_read"]["claims"]) for item in rows if item["scoped_read"] is not None),
                    "matched_directed_edges": sum(item["scoped_read_matched_directed_edges"] for item in rows),
                    "matched_exact_citations": sum(item["scoped_read_matched_exact_citations"] for item in rows),
                    "unresolved_entity_spans": sum(len(item["scoped_read_unresolved"]) for item in rows),
                },
                "summary": _summary(rows), "cases": rows,
            }
            _write_incremental_report(output, report)
            print(f"{len(rows)}/{len(selected)} {note.id}: {row['origin']}, {row['new_committed_claims']} claims", flush=True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("live", "fallback"))
    parser.add_argument("--assets", required=True, type=Path, help="Directory containing pinned English Stanza assets")
    parser.add_argument("--output", required=True, type=Path, help="New JSON result file")
    parser.add_argument("--limit", type=int, help="Run an initial subset for debugging")
    parser.add_argument("--model", default=os.environ.get("MEMORII_EXTRACTION_MODEL", DEFAULT_LUNA_MODEL))
    parser.add_argument("--dataset", type=Path, help="Alternate labeled JSONL dataset")
    parser.add_argument("--dataset-sha256", help="Required SHA-256 of an alternate dataset")
    parser.add_argument("--open-profile-config", type=Path, help="Configured V2 detector and paired analyzer inventories")
    parser.add_argument("--nominal-config", type=Path, help="Explicitly enroll the experimental nominal capability")
    parser.add_argument("--event-state-config", type=Path, help="Explicitly select source-event language packs")
    parser.add_argument("--event-facts", action="store_true", help="Select event/participant graph facts")
    parser.add_argument("--source-mentions", action="store_true", help="Explicitly select source-bound named mentions")
    parser.add_argument("--source-syntax-config", type=Path, help="Explicitly select source syntax language packs")
    parser.add_argument("--source-clause-config", type=Path, help="Explicitly select experimental coordinated-clause language packs")
    parser.add_argument("--source-literal-dates", action="store_true", help="Select the experimental exact ISO date path")
    parser.add_argument("--source-literal-date-config", type=Path, help="Explicit V2 source date language packs")
    parser.add_argument("--source-nominal-date-config", type=Path, help="Explicit noun/date language packs")
    parser.add_argument("--sentence-assets", type=Path, help="Local sentence model and tokenizer directories")
    parser.add_argument("--sentence-policy", type=Path, help="Explicit model sentence thresholds and limits JSON")
    parser.add_argument("--partial-sources", action="store_true", help="Select experimental partial sentence preparation")
    parser.add_argument("--project-profile", action="store_true", help="Explicitly select the legacy project profile")
    parser.add_argument("--isolate-cases", action="store_true", help="Use a fresh process per open-profile note")
    parser.add_argument("--case-timeout", type=int, default=600, help="Isolated case time limit in seconds (default: 600)")
    args = parser.parse_args()
    if args.nominal_config is not None and args.open_profile_config is None:
        parser.error("--nominal-config requires --open-profile-config")
    if args.event_state_config is not None and args.open_profile_config is None:
        parser.error("--event-state-config requires --open-profile-config")
    if args.event_facts and args.event_state_config is None:
        parser.error("--event-facts requires --event-state-config")
    if args.source_mentions and args.open_profile_config is None:
        parser.error("--source-mentions requires --open-profile-config")
    if args.source_clause_config is not None and args.open_profile_config is None:
        parser.error("--source-clause-config requires --open-profile-config")
    if args.source_syntax_config is not None and (args.open_profile_config is None or not args.source_mentions):
        parser.error("--source-syntax-config requires --open-profile-config and --source-mentions")
    if args.source_literal_dates != (args.source_literal_date_config is not None) or (args.source_literal_dates and args.open_profile_config is None):
        parser.error("--source-literal-dates requires --open-profile-config and --source-literal-date-config")
    if args.source_nominal_date_config is not None and not args.source_literal_dates:
        parser.error("--source-nominal-date-config requires --source-literal-dates")
    if args.limit is not None and args.limit < 1:
        parser.error("limit must be positive")
    if args.case_timeout < 1:
        parser.error("case timeout must be positive")
    if (args.dataset is None) != (args.dataset_sha256 is None):
        parser.error("dataset and dataset-sha256 must be supplied together")
    if args.project_profile == (args.open_profile_config is not None):
        parser.error("supply --open-profile-config for V2, or explicitly select --project-profile")
    if (args.sentence_assets is None) != (args.sentence_policy is None) or (
        args.sentence_assets is not None and args.open_profile_config is None
    ):
        parser.error("sentence assets and policy must be supplied together with the open profile")
    if args.partial_sources and (args.sentence_assets is None or args.sentence_policy is None):
        parser.error("--partial-sources requires the sentence profile")
    if args.output.exists():
        parser.error("output file already exists")
    if not args.output.parent.is_dir():
        parser.error("output directory must exist")
    key = None
    if args.mode == "live":
        if not sys.stdin.isatty():
            parser.error("live mode requires a Terminal for hidden API key input")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                key = getpass.getpass("OpenAI API key (input hidden): ").strip()
            except (getpass.GetPassWarning, EOFError):
                parser.error("hidden key entry is unavailable; open a Terminal and try again")
        if not key:
            parser.error("an API key is required")
    if args.isolate_cases:
        if args.open_profile_config is None:
            parser.error("case isolation requires the open profile")
        report = evaluate_isolated(mode=args.mode, assets=args.assets, output=args.output, limit=args.limit, key=key,
                                   model=args.model, dataset=args.dataset, dataset_sha256=args.dataset_sha256,
                                   open_profile_config=args.open_profile_config, sentence_assets=args.sentence_assets,
                                   sentence_policy=args.sentence_policy, nominal_config=args.nominal_config,
                                   event_state_config=args.event_state_config,
                                   event_facts=args.event_facts,
                                   source_mentions=args.source_mentions,
                                   source_syntax_config=args.source_syntax_config,
                                   source_clause_config=args.source_clause_config,
                                   source_literal_dates=args.source_literal_dates,
                                   source_literal_date_config=args.source_literal_date_config,
                                   source_nominal_date_config=args.source_nominal_date_config,
                                   partial_sources=args.partial_sources,
                                   case_timeout=args.case_timeout)
    else:
        report = evaluate(mode=args.mode, assets=args.assets, output=args.output, limit=args.limit, key=key, model=args.model,
                          dataset=args.dataset, dataset_sha256=args.dataset_sha256,
                          open_profile_config=args.open_profile_config, sentence_assets=args.sentence_assets,
                          sentence_policy=args.sentence_policy, nominal_config=args.nominal_config,
                          event_state_config=args.event_state_config,
                          event_facts=args.event_facts,
                          source_mentions=args.source_mentions,
                          source_syntax_config=args.source_syntax_config,
                                   source_clause_config=args.source_clause_config,
                          source_literal_dates=args.source_literal_dates,
                                   source_literal_date_config=args.source_literal_date_config,
                          source_nominal_date_config=args.source_nominal_date_config,
                          partial_sources=args.partial_sources,
                          case_timeout=args.case_timeout)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()

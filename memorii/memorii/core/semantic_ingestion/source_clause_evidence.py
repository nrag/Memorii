"""Experimental independently checked source-literal coordinated clauses.

This module produces evidence only. It is not enrolled for publication.
"""
from __future__ import annotations

from typing import Literal, Self
from unicodedata import category, name, normalize

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    PreparedSource,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_literal_qualification import _contains, _source_matches
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection, observe_source_mentions


class SourceClauseLanePolicyV1(BaseModel):
    subject_dependencies: tuple[str, ...] = Field(min_length=1)
    object_dependencies: tuple[str, ...] = Field(min_length=1)
    argument_dependencies: tuple[str, ...] = Field(min_length=1)
    coordination_dependencies: tuple[str, ...] = Field(min_length=1)
    coordinator_dependencies: tuple[str, ...] = Field(min_length=1)
    coordinator_lemmas: tuple[str, ...] = Field(min_length=1)
    forbidden_lemmas: tuple[str, ...] = Field(min_length=1)
    forbidden_features: tuple[tuple[str, str], ...] = Field(min_length=1)
    terminal_punctuation: tuple[str, ...] = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def canonical(self) -> Self:
        fields = (self.subject_dependencies, self.object_dependencies, self.argument_dependencies,
                  self.coordination_dependencies, self.coordinator_dependencies, self.coordinator_lemmas,
                  self.forbidden_lemmas, self.forbidden_features, self.terminal_punctuation)
        if any(values != tuple(sorted(set(values))) or any(not value for value in values) for values in fields):
            raise ValueError("clause policy data must be nonempty, sorted and unique")
        if (set(self.subject_dependencies) & set(self.object_dependencies)
                or not {("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")}.issubset(self.forbidden_features)
                or any(normalize("NFC", word).casefold() != word for word in (*self.coordinator_lemmas, *self.forbidden_lemmas))):
            raise ValueError("clause roles and scope policy are invalid")
        if any(any(char.isalnum() or char in "\"'`" or category(char) in {"Pi", "Pf"}
                       or "QUESTION MARK" in name(char, "") for char in mark)
               for mark in self.terminal_punctuation):
            raise ValueError("clause punctuation cannot admit questions or quotes")
        return self


class SourceClausePackV1(_ContentAddressedContract):
    schema_version: Literal[1]
    language: str = Field(min_length=1)
    stanza: SourceClauseLanePolicyV1
    spacy: SourceClauseLanePolicyV1
    pack_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-clause-pack.v1"
    _digest_field = "pack_digest"

    @classmethod
    def create(cls, **values: object) -> SourceClausePackV1:
        return super().create(schema_version=1, **values)


class SourceClauseEvidenceV1(_ContentAddressedContract):
    schema_version: Literal[1]
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_id: str = Field(min_length=1)
    proposal_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    fact_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    raw_bundle_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    pack_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-clause-evidence.v1"
    _digest_field = "evidence_digest"

    @classmethod
    def create(cls, **values: object) -> SourceClauseEvidenceV1:
        return super().create(schema_version=1, **values)


def qualify_source_clause(*, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    selection: MentionAnalyzerSelection, bundle: RawAnalysisBundleV1, pack: SourceClausePackV1,
) -> SourceClauseEvidenceV1 | None:
    """Accept one explicit positive conjunct only when both raw parsers agree."""
    try:
        fact = BootstrapProposalFactV3.model_validate(fact.model_dump(mode="python"))
        proposal = BootstrapNormalizedProposalV3.model_validate(proposal.model_dump(mode="python"))
        pack = SourceClausePackV1.model_validate(pack.model_dump(mode="python"))
    except (AttributeError, TypeError, ValueError):
        return None
    if (fact not in proposal.operation_members or fact.object.kind != "entity" or fact.polarity != "positive"
            or fact.commitment != "asserted" or fact.attributed_to_mention_digest is not None or fact.temporal_qualifiers
            or (selection.source_id, selection.source_digest, selection.preparation_fingerprint, selection.segment_id)
            != (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint, proposal.segment_id)
            or observe_source_mentions(source=source, bundle=bundle, selection=selection).status != "complete"):
        return None
    mentions = {item.mention_digest: item for item in proposal.mentions}
    subject = mentions.get(fact.subject_mention_digest)
    obj = mentions.get(fact.object.mention_digest)
    segments = tuple(item for item in source.segments if item.segment_id == proposal.segment_id)
    if subject is None or obj is None or subject == obj or len(segments) != 1:
        return None
    text, segment = source.semantic_text, segments[0]
    for span, quote in ((subject.mention_span, subject.mention_quote), (obj.mention_span, obj.mention_quote),
                        (fact.assertion.span, fact.assertion.quote), (fact.predicate_anchor.span, fact.predicate_anchor.quote)):
        if (not _source_matches(span, text, quote) or not _contains(fact.assertion.span, span)
                or not segment.owned_projection_span.start <= span.projection_span.start < span.projection_span.end
                   <= segment.owned_projection_span.end):
            return None
    if any(char in "\"'`" or category(char) in {"Pi", "Pf"} or "QUESTION MARK" in name(char, "")
           for char in text[segment.owned_projection_span.start:segment.owned_projection_span.end]):
        return None
    lanes = {item.lane: item for item in lane_results if item.segment_id == proposal.segment_id
             and item.lane in {"stanza", "spacy"}}
    if len(lanes) != 2 or sum(item.segment_id == proposal.segment_id and item.lane in {"stanza", "spacy"}
                              for item in lane_results) != 2:
        return None
    for lane_name, policy, raw in (("stanza", pack.stanza, bundle.stanza), ("spacy", pack.spacy, bundle.spacy)):
        lane = lanes[lane_name]
        payload = lane.lane_payload
        if (lane.bootstrap_analysis_provenance != proposal.bootstrap_analysis_provenance
                or lane_name == "stanza" and not isinstance(payload, BootstrapStanzaLanePayloadV3)
                or lane_name == "spacy" and not isinstance(payload, BootstrapSpacyLanePayloadV3)):
            return None
        assert isinstance(payload, BootstrapStanzaLanePayloadV3 | BootstrapSpacyLanePayloadV3)
        analysis = raw.analysis
        excluded = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
        if (analysis.language != pack.language or analysis.status != "complete"
                or analysis.model_dump(mode="python", exclude=excluded)
                != payload.analysis.model_dump(mode="python", exclude=excluded)):
            return None
        tokens = analysis.tokens
        by_id = {item.token_id: item for item in tokens}
        arcs = tuple(item for item in analysis.dependencies if not item.enhanced)
        parents = {item.dependent_token_id: item for item in arcs}
        roots = tuple(item for item in arcs if item.governor_token_id is None)
        if (not tokens or len(by_id) != len(tokens) or len(arcs) != len(tokens)
                or set(parents) != set(by_id) or len(roots) != 1
                or len({item.sentence_index for item in tokens}) != 1):
            return None
        cursor = segment.owned_projection_span.start
        for token in tokens:
            token_span = token.source_span
            projected = token_span.projection_span
            assertion_span = fact.assertion.span
            if (projected.start < cursor or projected.end > segment.owned_projection_span.end
                    or any(not char.isspace() for char in text[cursor:projected.start])
                    or token_span.source_id != source.source_id
                    or token_span.projection_digest != assertion_span.projection_digest
                    or token_span.projection_segment_id != assertion_span.projection_segment_id
                    or token_span.retained_text_artifact != assertion_span.retained_text_artifact
                    or token_span.text_mapping_proof != assertion_span.text_mapping_proof):
                return None
            cursor = projected.end
            visited = set()
            current = token.token_id
            while current is not None:
                if current in visited or current not in parents:
                    return None
                visited.add(current)
                current = parents[current].governor_token_id
            if roots[0].dependent_token_id not in visited or not _source_matches(token.source_span, text, token.surface_text):
                return None
        if any(not char.isspace() for char in text[cursor:segment.owned_projection_span.end]):
            return None
        root_id = roots[0].dependent_token_id
        heads = {root_id}
        pending = [root_id]
        while pending:
            parent = pending.pop()
            children = tuple(item.dependent_token_id for item in arcs if item.governor_token_id == parent
                             and item.relation in policy.coordination_dependencies)
            if any(child in heads for child in children):
                return None
            heads.update(children)
            pending.extend(children)
        if len(heads) < 2 or any(by_id[item].upos != "VERB" for item in heads):
            return None
        coordinators = tuple(item for item in arcs if item.governor_token_id in heads
                             and item.relation in policy.coordinator_dependencies)
        if (len(coordinators) != len(heads) - 1 or any(
                normalize("NFC", by_id[item.dependent_token_id].lemma).casefold() not in policy.coordinator_lemmas
                for item in coordinators)):
            return None
        ordered_heads = sorted((by_id[item] for item in heads), key=lambda item: item.source_span.projection_span.start)
        marker_starts = tuple(by_id[item.dependent_token_id].source_span.projection_span.start for item in coordinators)
        if any(sum(left.source_span.projection_span.end <= marker < right.source_span.projection_span.start
                   for marker in marker_starts) != 1 for left, right in zip(ordered_heads, ordered_heads[1:])):
            return None
        matches = tuple(item for item in heads if by_id[item].source_span.projection_span == fact.predicate_anchor.span.projection_span)
        if len(matches) != 1:
            return None
        target = matches[0]
        # Parent-scoped negation can cover a following conjunct. Do not infer
        # independence in that direction; a later negative sibling is safe.
        ancestor = parents[target].governor_token_id
        while target != root_id and ancestor is not None:
            if ancestor not in heads:
                return None
            ancestor_tokens = [token for token in tokens if token.token_id == ancestor
                               or parents[token.token_id].governor_token_id == ancestor]
            if any(normalize("NFC", token.lemma).casefold() in policy.forbidden_lemmas
                   or any((f.name, f.value) in policy.forbidden_features for f in token.morphological_features)
                   for token in ancestor_tokens):
                return None
            ancestor = parents[ancestor].governor_token_id
        direct = tuple(item for item in arcs if item.governor_token_id == target)
        subjects = tuple(item for item in direct if item.relation in policy.subject_dependencies)
        objects = tuple(item for item in direct if item.relation in policy.object_dependencies)
        if len(subjects) != 1 or len(objects) != 1:
            return None
        permitted = set(policy.subject_dependencies) | set(policy.object_dependencies) | set(policy.coordination_dependencies) | set(policy.coordinator_dependencies)
        if any(item.relation not in permitted and by_id[item.dependent_token_id].surface_text not in policy.terminal_punctuation for item in direct):
            return None
        def subtree(head: str, *, arcs=arcs, policy=policy):
            pending, found = [head], set()
            while pending:
                node = pending.pop()
                if node in found:
                    return None
                found.add(node)
                for arc in arcs:
                    if arc.governor_token_id == node:
                        if arc.relation not in policy.argument_dependencies:
                            return None
                        pending.append(arc.dependent_token_id)
            return found
        subject_ids, object_ids = subtree(subjects[0].dependent_token_id), subtree(objects[0].dependent_token_id)
        if subject_ids is None or object_ids is None or subject_ids & object_ids:
            return None
        if (not _contains(subject.mention_span, by_id[subjects[0].dependent_token_id].source_span)
                or not _contains(obj.mention_span, by_id[objects[0].dependent_token_id].source_span)):
            return None
        for ids, mention in ((subject_ids, subject), (object_ids, obj)):
            bounds = (min(by_id[item].source_span.projection_span.start for item in ids),
                      max(by_id[item].source_span.projection_span.end for item in ids))
            if bounds != (mention.mention_span.projection_span.start, mention.mention_span.projection_span.end):
                return None
        scoped = subject_ids | object_ids | {target}
        for token in (by_id[item] for item in scoped):
            if (normalize("NFC", token.lemma).casefold() in policy.forbidden_lemmas
                    or any((feature.name, feature.value) in policy.forbidden_features
                           or feature.name == "Voice" and feature.value == "Pass"
                           or feature.name == "Mood" and feature.value != "Ind" for feature in token.morphological_features)):
                return None
        ordered = sorted((by_id[item] for item in scoped), key=lambda item: item.source_span.projection_span.start)
        start, end = ordered[0].source_span.projection_span.start, ordered[-1].source_span.projection_span.end
        if ((start, end) != (fact.assertion.span.projection_span.start, fact.assertion.span.projection_span.end)
                or any(token.token_id not in scoped and start <= token.source_span.projection_span.start < end for token in tokens)):
            return None
        predicate = normalize("NFC", fact.predicate_id).casefold()
        if predicate != normalize("NFC", fact.predicate_anchor.quote).casefold():
            return None
    return SourceClauseEvidenceV1.create(selection_digest=selection.capability_digest, source_id=proposal.source_id,
        source_digest=proposal.source_digest, preparation_fingerprint=proposal.preparation_fingerprint,
        segment_id=proposal.segment_id, proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest,
        raw_bundle_digest=bundle.bundle_digest, pack_digest=pack.pack_digest)


def encode_source_clause_evidence(value: SourceClauseEvidenceV1) -> bytes:
    checked = SourceClauseEvidenceV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "source_clause_evidence", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_source_clause_evidence(raw: bytes) -> SourceClauseEvidenceV1:
    envelope = decode_typed_value(raw, max_nodes=10_000, max_depth=48)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "source_clause_evidence" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid source clause evidence envelope")
    value = SourceClauseEvidenceV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_source_clause_evidence(value) != raw:
        raise ValueError("noncanonical source clause evidence")
    return value

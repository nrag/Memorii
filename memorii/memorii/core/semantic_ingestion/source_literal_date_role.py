"""Pack-selected, source-bound raw analyzer evidence for an exact ISO date.

This is qualification evidence, not authority to publish. Each lane must
independently prove the same predicate, subject and date source spans.
"""
from __future__ import annotations

from hashlib import sha256
from typing import Literal, Self
from unicodedata import category, name, normalize

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalEvidenceItemV3,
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
from memorii.core.semantic_ingestion.source_literal_date_evidence import is_exact_iso_date
from memorii.core.semantic_ingestion.source_literal_qualification import _contains, _source_matches
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection, observe_source_mentions


class SourceDateRoleLanePolicyV1(BaseModel):
    """Source syntax and scope data supplied for one analyzer in a language pack."""
    subject_dependencies: tuple[str, ...] = Field(min_length=1)
    date_dependencies: tuple[str, ...] = Field(min_length=1)
    subtree_dependencies: tuple[str, ...] = Field(min_length=1)
    allowed_dependencies: tuple[str, ...] = Field(min_length=1)
    forbidden_lemmas: tuple[str, ...] = Field(min_length=1)
    forbidden_features: tuple[tuple[str, str], ...] = Field(min_length=1)
    terminal_punctuation: tuple[str, ...] = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _canonical(self) -> Self:
        inventories = (self.subject_dependencies, self.date_dependencies, self.subtree_dependencies,
                       self.allowed_dependencies, self.forbidden_lemmas, self.forbidden_features,
                       self.terminal_punctuation)
        if any(value != tuple(sorted(set(value))) or any(not item for item in value) for value in inventories):
            raise ValueError("source date role policies require sorted unique nonempty data")
        if any(normalize("NFC", lemma).casefold() != lemma for lemma in self.forbidden_lemmas):
            raise ValueError("source date role scope lemmas must be normalized")
        if any(not name or not value for name, value in self.forbidden_features):
            raise ValueError("source date role scope features must be complete")
        if not {("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")}.issubset(self.forbidden_features):
            raise ValueError("source date role scope must withhold conditional and negative morphology")
        if any(any(char.isalnum() or char in "\"'`" or category(char) in {"Pi", "Pf"}
                       or "QUESTION MARK" in name(char, "") for char in mark)
               for mark in self.terminal_punctuation):
            raise ValueError("source date terminal punctuation cannot admit questions or quotes")
        if set(self.subject_dependencies) & set(self.date_dependencies):
            raise ValueError("source date and subject roles must be distinct")
        return self


class SourceDateRolePackV1(_ContentAddressedContract):
    schema_version: Literal[1]
    language: str = Field(min_length=1)
    stanza: SourceDateRoleLanePolicyV1
    spacy: SourceDateRoleLanePolicyV1
    pack_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-date-role-pack.v1"
    _digest_field = "pack_digest"

    @classmethod
    def create(cls, **values: object) -> SourceDateRolePackV1:
        return super().create(schema_version=1, **values)


class SourceLiteralDateSelectionV2(_ContentAddressedContract):
    """A separate selected release for explicit multilingual date-role packs."""
    schema_version: Literal[2]
    base_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    component_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    language_packs: tuple[SourceDateRolePackV1, ...] = Field(min_length=1)
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-literal-date-selection.v2"
    _digest_field = "selection_digest"

    @classmethod
    def create(cls, **values: object) -> SourceLiteralDateSelectionV2:
        return super().create(schema_version=2, **values)

    @model_validator(mode="after")
    def _languages(self) -> Self:
        values = tuple(item.language for item in self.language_packs)
        if values != tuple(sorted(set(values))):
            raise ValueError("source date role language packs must be distinct and sorted")
        return self

    def verify_base(self, base_selection_digest: str) -> None:
        from memorii.core.semantic_ingestion.source_literal_date_overlay import source_literal_date_component_fingerprint

        checked = type(self).model_validate(self.model_dump(mode="python"))
        if (checked.base_selection_digest != base_selection_digest
                or checked.component_fingerprint != source_literal_date_component_fingerprint()):
            raise ValueError("source date role selection differs from its installed base or code")


class SourceLiteralDateRoleEvidenceV2(_ContentAddressedContract):
    schema_version: Literal[2]
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_id: str = Field(min_length=1)
    raw_bundle_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    pack_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    proposal_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    fact_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    literal_evidence: BootstrapProposalEvidenceItemV3
    evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-literal-date-role-evidence.v2"
    _digest_field = "evidence_digest"

    @classmethod
    def create(cls, **values: object) -> SourceLiteralDateRoleEvidenceV2:
        return super().create(schema_version=2, **values)


def qualify_source_literal_date_role(
    *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    literal_evidence: BootstrapProposalEvidenceItemV3, lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    selection: MentionAnalyzerSelection, bundle: RawAnalysisBundleV1, pack: SourceDateRolePackV1,
) -> SourceLiteralDateRoleEvidenceV2 | None:
    """Use two complete raw parses and explicit pack roles; never infer date meaning."""
    try:
        fact = BootstrapProposalFactV3.model_validate(fact.model_dump(mode="python"))
        proposal = BootstrapNormalizedProposalV3.model_validate(proposal.model_dump(mode="python"))
        literal_evidence = BootstrapProposalEvidenceItemV3.model_validate(literal_evidence.model_dump(mode="python"))
        pack = SourceDateRolePackV1.model_validate(pack.model_dump(mode="python"))
    except (AttributeError, TypeError, ValueError):
        return None
    if (fact not in proposal.operation_members or fact.object.kind != "literal"
            or fact.object.value.literal_type.value not in {"date", "local_date"} or fact.object.value.unit is not None
            or not is_exact_iso_date(fact.object.value.canonical_value)
            or literal_evidence.quote != fact.object.value.canonical_value
            or fact.polarity != "positive" or fact.commitment != "asserted"
            or fact.attributed_to_mention_digest is not None or fact.temporal_qualifiers
            or (selection.source_id, selection.source_digest, selection.preparation_fingerprint, selection.segment_id)
            != (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint, proposal.segment_id)
            or observe_source_mentions(source=source, bundle=bundle, selection=selection).status != "complete"):
        return None
    text = source.semantic_text
    subjects = tuple(item for item in proposal.mentions if item.mention_digest == fact.subject_mention_digest)
    segments = tuple(item for item in source.segments if item.segment_id == proposal.segment_id)
    if len(subjects) != 1 or len(segments) != 1:
        return None
    subject, segment = subjects[0], segments[0]
    spans = ((subject.mention_span, subject.mention_quote), (literal_evidence.span, literal_evidence.quote),
             (fact.assertion.span, fact.assertion.quote), (fact.predicate_anchor.span, fact.predicate_anchor.quote))
    if any(not _source_matches(span, text, quote) or not _contains(fact.assertion.span, span)
           or not segment.owned_projection_span.start <= span.projection_span.start < span.projection_span.end
              <= segment.owned_projection_span.end for span, quote in spans):
        return None
    subject_span = subject.mention_span.projection_span
    date_span = literal_evidence.span.projection_span
    predicate_span = fact.predicate_anchor.span.projection_span
    if (subject_span.start < date_span.end and date_span.start < subject_span.end
            or predicate_span.start < date_span.end and date_span.start < predicate_span.end
            or predicate_span.start < subject_span.end and subject_span.start < predicate_span.end):
        return None
    lanes = {item.lane: item for item in lane_results if item.segment_id == proposal.segment_id
             and item.lane in {"stanza", "spacy"}}
    if len(lanes) != 2 or len(tuple(item for item in lane_results if item.segment_id == proposal.segment_id
                                    and item.lane in {"stanza", "spacy"})) != 2:
        return None
    lemma_values = []
    for name, policy, raw in (("stanza", pack.stanza, bundle.stanza), ("spacy", pack.spacy, bundle.spacy)):
        lane = lanes.get(name)
        if lane is None or lane.bootstrap_analysis_provenance != proposal.bootstrap_analysis_provenance:
            return None
        payload = lane.lane_payload
        if (name == "stanza" and not isinstance(payload, BootstrapStanzaLanePayloadV3)
                or name == "spacy" and not isinstance(payload, BootstrapSpacyLanePayloadV3)):
            return None
        assert isinstance(payload, BootstrapStanzaLanePayloadV3 | BootstrapSpacyLanePayloadV3)
        analysis = raw.analysis
        excluded = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
        if (analysis.language != pack.language or analysis.analyzer_fingerprint != payload.analyzer_fingerprint
                or analysis.model_dump(mode="python", exclude=excluded)
                != payload.analysis.model_dump(mode="python", exclude=excluded)):
            return None
        tokens = analysis.tokens
        arcs = tuple(arc for arc in analysis.dependencies if not arc.enhanced)
        by_id = {token.token_id: token for token in tokens}
        if (not tokens or len({token.sentence_index for token in tokens}) != 1 or len(by_id) != len(tokens)
                or len(arcs) != len(tokens) or len({arc.dependent_token_id for arc in arcs}) != len(tokens)
                or any(arc.relation not in policy.allowed_dependencies for arc in arcs)):
            return None
        arc_by_id = {arc.dependent_token_id: arc for arc in arcs}
        roots = tuple(arc for arc in arcs if arc.governor_token_id is None)
        if len(roots) != 1 or set(arc_by_id) != set(by_id):
            return None
        for token_id in by_id:
            visited: set[str] = set()
            current: str | None = token_id
            while current is not None:
                if current in visited or current not in arc_by_id:
                    return None
                visited.add(current)
                current = arc_by_id[current].governor_token_id
            if roots[0].dependent_token_id not in visited:
                return None
        root = by_id[roots[0].dependent_token_id]
        if (root.upos != "VERB" or root.source_span.projection_span != fact.predicate_anchor.span.projection_span
                or root.surface_text != fact.predicate_anchor.quote
                or any(feature.name == "Mood" and feature.value != "Ind"
                       or feature.name == "Voice" and feature.value == "Pass"
                       for feature in root.morphological_features)):
            return None
        subject_arcs = tuple(arc for arc in arcs if arc.governor_token_id == root.token_id
                             and arc.relation in policy.subject_dependencies)
        date_arcs = tuple(arc for arc in arcs if arc.governor_token_id == root.token_id
                          and arc.relation in policy.date_dependencies)
        if len(subject_arcs) != 1 or len(date_arcs) != 1:
            return None
        def subtree(head: str) -> set[str] | None:
            visited, pending = {head}, [head]
            while pending:
                parent = pending.pop()
                for arc in arcs:
                    if arc.governor_token_id == parent:
                        if arc.dependent_token_id in visited or arc.relation not in policy.subtree_dependencies:
                            return None
                        visited.add(arc.dependent_token_id)
                        pending.append(arc.dependent_token_id)
            return visited
        subject_ids = subtree(subject_arcs[0].dependent_token_id)
        date_ids = subtree(date_arcs[0].dependent_token_id)
        if subject_ids is None or date_ids is None or subject_ids & date_ids:
            return None
        date_tokens = tuple(token for token in tokens if token.token_id in date_ids)
        if (not date_tokens or date_tokens[0].source_span.projection_span.start != literal_evidence.span.projection_span.start
                or date_tokens[-1].source_span.projection_span.end != literal_evidence.span.projection_span.end
                or any(token.upos in {"VERB", "AUX"} for token in date_tokens)
                or any(token.token_id not in date_ids and literal_evidence.span.projection_span.start
                       <= token.source_span.projection_span.start < literal_evidence.span.projection_span.end
                       for token in tokens)
                or not _contains(subject.mention_span, by_id[subject_arcs[0].dependent_token_id].source_span)):
            return None
        covered = subject_ids | date_ids | {root.token_id}
        previous = segment.owned_projection_span.start
        for token in tokens:
            span = token.source_span.projection_span
            if (span.start < previous or not segment.owned_projection_span.start <= span.start < span.end
                    <= segment.owned_projection_span.end or text[span.start:span.end] != token.surface_text
                    or sha256(token.surface_text.encode()).hexdigest() != span.substring_digest
                    or token.source_span.source_id != source.source_id
                    or token.source_span.projection_digest != fact.assertion.span.projection_digest
                    or token.source_span.projection_segment_id != fact.assertion.span.projection_segment_id
                    or token.source_span.retained_text_artifact != fact.assertion.span.retained_text_artifact
                    or token.source_span.text_mapping_proof != fact.assertion.span.text_mapping_proof
                    or normalize("NFC", token.lemma).casefold() in policy.forbidden_lemmas
                    or any((feature.name, feature.value) in policy.forbidden_features for feature in token.morphological_features)):
                return None
            if any(not char.isspace() for char in text[previous:span.start]):
                return None
            if token.token_id not in covered and (token.upos != "PUNCT" or token.surface_text not in policy.terminal_punctuation
                    or token is not tokens[-1] or span.start < fact.assertion.span.projection_span.end
                    and span.end != fact.assertion.span.projection_span.end):
                return None
            previous = span.end
        if any(not char.isspace() for char in text[previous:segment.owned_projection_span.end]):
            return None
        lemma_values.append(normalize("NFC", root.lemma).casefold())
    predicate = normalize("NFC", fact.predicate_id).casefold()
    if predicate != normalize("NFC", fact.predicate_anchor.quote).casefold() and (
            not predicate or tuple(lemma_values) != (predicate, predicate)):
        return None
    return SourceLiteralDateRoleEvidenceV2.create(selection_digest=selection.capability_digest,
        source_id=proposal.source_id, source_digest=proposal.source_digest,
        preparation_fingerprint=proposal.preparation_fingerprint, segment_id=proposal.segment_id,
        raw_bundle_digest=bundle.bundle_digest, pack_digest=pack.pack_digest, proposal_digest=proposal.proposal_digest,
        fact_digest=fact.fact_digest, literal_evidence=literal_evidence)


def verify_source_literal_date_role(*, evidence: SourceLiteralDateRoleEvidenceV2, fact: BootstrapProposalFactV3,
    proposal: BootstrapNormalizedProposalV3, lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    selection: MentionAnalyzerSelection, bundle: RawAnalysisBundleV1, pack: SourceDateRolePackV1) -> bool:
    try:
        checked = SourceLiteralDateRoleEvidenceV2.model_validate(evidence.model_dump(mode="python"))
        rebuilt = qualify_source_literal_date_role(fact=fact, proposal=proposal, literal_evidence=checked.literal_evidence,
            lane_results=lane_results, source=source, selection=selection, bundle=bundle, pack=pack)
    except (AttributeError, TypeError, ValueError):
        return False
    return rebuilt == checked


def encode_source_literal_date_role(value: SourceLiteralDateRoleEvidenceV2) -> bytes:
    checked = SourceLiteralDateRoleEvidenceV2.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.source-literal-date-role-evidence-codec.v2",
                               "payload": canonical_contract_value(checked)})


def decode_source_literal_date_role(raw: bytes) -> SourceLiteralDateRoleEvidenceV2:
    envelope = decode_typed_value(raw)
    if (not isinstance(envelope, dict) or set(envelope) != {"schema", "payload"}
            or envelope["schema"] != "memorii.semantic-ingestion.source-literal-date-role-evidence-codec.v2"):
        raise ValueError("invalid source date role evidence envelope")
    value = SourceLiteralDateRoleEvidenceV2.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_source_literal_date_role(value) != raw:
        raise ValueError("noncanonical source date role evidence")
    return value

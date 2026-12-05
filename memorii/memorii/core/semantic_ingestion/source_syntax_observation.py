"""Opt-in source token and phrase observations from independent parser evidence.

These observations do not assert entity identity, event occurrence, temporal
meaning, or type. Publication requires a separate selected writer and replay.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.semantic_ingestion.contracts import PreparedSource, SourceSpanReference, _ContentAddressedContract
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection, observe_source_mentions


class SourceSyntaxPackV1(_ContentAddressedContract):
    """Language-specific syntax inventory; no semantic vocabulary is assumed."""
    schema_version: Literal[1]
    language: str = Field(min_length=1)
    stanza_phrase_head_upos: tuple[str, ...]
    spacy_phrase_head_upos: tuple[str, ...]
    stanza_subtree_relations: tuple[str, ...]
    shared_token_upos: tuple[str, ...]
    pack_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-syntax-pack.v1"
    _digest_field = "pack_digest"

    @classmethod
    def create(cls, **values: object) -> SourceSyntaxPackV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def validate_inventory(self) -> Self:
        for values in (self.stanza_phrase_head_upos, self.spacy_phrase_head_upos,
                       self.stanza_subtree_relations, self.shared_token_upos):
            if values != tuple(sorted(set(values))) or any(not value for value in values):
                raise ValueError("syntax pack inventories must be unique and sorted")
        if bool(self.stanza_phrase_head_upos) != bool(self.spacy_phrase_head_upos):
            raise ValueError("phrase observation requires head inventories for both analyzers")
        return self


class SourceSyntaxObservationV1(_ContentAddressedContract):
    """An exact source span with syntax evidence, never a semantic type fact."""
    schema_version: Literal[1]
    kind: Literal["shared_token", "stanza_subtree_spacy_noun_phrase"]
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    raw_bundle_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    pack_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_span: SourceSpanReference
    quote: str = Field(min_length=1)
    stanza_token_ids: tuple[str, ...]
    stanza_head_token_id: str
    spacy_token_ids: tuple[str, ...]
    spacy_head_token_id: str
    spacy_mention_digest: str | None
    stanza_head_upos: str = Field(min_length=1)
    spacy_head_upos: str = Field(min_length=1)
    observation_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-syntax-observation.v1"
    _digest_field = "observation_digest"

    @classmethod
    def create(cls, **values: object) -> SourceSyntaxObservationV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def validate_evidence(self) -> Self:
        span = self.source_span.projection_span
        if (len(self.quote) != span.end - span.start
                or sha256(self.quote.encode()).hexdigest() != span.substring_digest
                or not self.stanza_token_ids or not self.spacy_token_ids
                or len(set(self.stanza_token_ids)) != len(self.stanza_token_ids)
                or len(set(self.spacy_token_ids)) != len(self.spacy_token_ids)
                or self.stanza_head_token_id not in self.stanza_token_ids
                or self.spacy_head_token_id not in self.spacy_token_ids
                or (self.kind == "shared_token") != (self.spacy_mention_digest is None)):
            raise ValueError("source syntax observation has invalid evidence")
        return self


@dataclass(frozen=True)
class SourceSyntaxObservationResult:
    status: Literal["complete", "unavailable"]
    observations: tuple[SourceSyntaxObservationV1, ...] = ()


def observe_source_syntax(
    *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, selection: MentionAnalyzerSelection, pack: SourceSyntaxPackV1,
) -> SourceSyntaxObservationResult:
    """Match source tokens and pack-selected Stanza subtrees to spaCy noun chunks."""
    unavailable = SourceSyntaxObservationResult("unavailable")
    if observe_source_mentions(source=source, bundle=bundle, selection=selection).status != "complete":
        return unavailable
    try:
        pack = SourceSyntaxPackV1.model_validate(pack.model_dump(mode="python"))
    except (TypeError, ValueError):
        return unavailable
    stanza, spacy = bundle.stanza.analysis, bundle.spacy.analysis
    if stanza.language != pack.language or spacy.language != pack.language:
        return unavailable
    segment, = (item for item in source.segments if item.segment_id == selection.segment_id)
    parent, = (item for item in source.semantic_text_projection.segments
               if item.segment_id == segment.parent_projection_segment_id)
    text = source.semantic_text
    for analysis in (stanza, spacy):
        for token in analysis.tokens:
            ref, span = token.source_span, token.source_span.projection_span
            if (ref.source_id != source.source_id or ref.projection_digest != source.semantic_text_projection.projection_digest
                    or ref.projection_segment_id != parent.segment_id or ref.text_mapping_proof != parent.text_mapping_proof
                    or ref.retained_text_artifact != source.semantic_text_projection.retained_text_artifact
                    or not segment.owned_projection_span.start <= span.start < span.end <= segment.owned_projection_span.end
                    or text[span.start:span.end] != token.surface_text
                    or sha256(token.surface_text.encode()).hexdigest() != span.substring_digest):
                return unavailable
    def coordinates(token):
        return token.source_span.projection_span.start, token.source_span.projection_span.end
    first_tokens = tuple(item for item in stanza.tokens if item.upos in pack.shared_token_upos)
    second_tokens = tuple(item for item in spacy.tokens if item.upos in pack.shared_token_upos)
    first = {coordinates(item): item for item in first_tokens}
    second = {coordinates(item): item for item in second_tokens}
    if len(first) != len(first_tokens) or len(second) != len(second_tokens):
        return unavailable
    observations = []
    for key in sorted(first.keys() & second.keys()):
        left, right = first[key], second[key]
        observations.append(SourceSyntaxObservationV1.create(kind="shared_token", selection_digest=selection.selection_digest,
            raw_bundle_digest=bundle.bundle_digest, pack_digest=pack.pack_digest, source_span=left.source_span,
            quote=text[slice(*key)], stanza_token_ids=(left.token_id,), stanza_head_token_id=left.token_id,
            spacy_token_ids=(right.token_id,), spacy_head_token_id=right.token_id, spacy_mention_digest=None,
            stanza_head_upos=left.upos, spacy_head_upos=right.upos))
    basic = tuple(arc for arc in stanza.dependencies if not arc.enhanced)
    for mention in spacy.mentions:
        if mention.kind != "noun_phrase":
            continue
        spacy_tokens = {token.token_id: token for token in spacy.tokens}
        spacy_head = spacy_tokens[mention.head_token_id]
        if spacy_head.upos not in pack.spacy_phrase_head_upos:
            continue
        target = mention.source_span.projection_span
        chunk_tokens = tuple(spacy_tokens[token_id] for token_id in mention.token_ids)
        chunk_spans = tuple(coordinates(token) for token in chunk_tokens)
        if (mention.source_span.source_id != source.source_id
                or mention.source_span.projection_digest != source.semantic_text_projection.projection_digest
                or mention.source_span.projection_segment_id != parent.segment_id
                or mention.source_span.text_mapping_proof != parent.text_mapping_proof
                or mention.source_span.retained_text_artifact != source.semantic_text_projection.retained_text_artifact
                or not segment.owned_projection_span.start <= target.start < target.end <= segment.owned_projection_span.end
                or sha256(text[target.start:target.end].encode()).hexdigest() != target.substring_digest
                or not chunk_spans or chunk_spans[0][0] != target.start or chunk_spans[-1][1] != target.end
                or any(any(not char.isspace() for char in text[a[1]:b[0]])
                       for a, b in zip(chunk_spans, chunk_spans[1:], strict=False))
                or any(token.token_id not in mention.token_ids and target.start <= coordinates(token)[0] < target.end
                       for token in spacy.tokens)):
            return unavailable
        matches = []
        for head in stanza.tokens:
            if head.upos not in pack.stanza_phrase_head_upos:
                continue
            selected = {head.token_id}
            pending = [head.token_id]
            while pending:
                parent_id = pending.pop()
                for arc in basic:
                    if (arc.governor_token_id == parent_id and arc.relation in pack.stanza_subtree_relations
                            and arc.dependent_token_id not in selected):
                        selected.add(arc.dependent_token_id)
                        pending.append(arc.dependent_token_id)
            tokens = tuple(token for token in stanza.tokens if token.token_id in selected)
            if not tokens:
                continue
            spans = tuple(coordinates(token) for token in tokens)
            if (spans[0][0] != target.start or spans[-1][1] != target.end
                    or any(any(not char.isspace() for char in text[a[1]:b[0]]) for a, b in zip(spans, spans[1:], strict=False))
                    or any(token.token_id not in selected and target.start <= coordinates(token)[0] < target.end
                           for token in stanza.tokens)):
                continue
            matches.append((head, tokens))
        if len(matches) != 1:
            continue
        head, tokens = matches[0]
        observations.append(SourceSyntaxObservationV1.create(kind="stanza_subtree_spacy_noun_phrase",
            selection_digest=selection.selection_digest, raw_bundle_digest=bundle.bundle_digest, pack_digest=pack.pack_digest,
            source_span=mention.source_span, quote=text[target.start:target.end],
            stanza_token_ids=tuple(token.token_id for token in tokens), stanza_head_token_id=head.token_id,
            spacy_token_ids=mention.token_ids, spacy_head_token_id=spacy_head.token_id,
            spacy_mention_digest=mention.mention_digest, stanza_head_upos=head.upos, spacy_head_upos=spacy_head.upos))
    return SourceSyntaxObservationResult("complete", tuple(sorted(observations, key=lambda item: (
        item.source_span.projection_span.start, item.source_span.projection_span.end, item.kind, item.observation_digest))))


def verify_source_syntax_observation(
    *, observation: SourceSyntaxObservationV1,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, selection: MentionAnalyzerSelection, pack: SourceSyntaxPackV1,
) -> bool:
    """Recompute the record from authenticated, independently replayed inputs.

    A retained bundle alone is not authority. The caller must independently
    authenticate the selection and source and recapture the selected analyzers.
    """
    try:
        checked = SourceSyntaxObservationV1.model_validate(observation.model_dump(mode="python"))
    except (AttributeError, TypeError, ValueError):
        return False
    result = observe_source_syntax(source=source, bundle=bundle, selection=selection, pack=pack)
    return result.status == "complete" and checked in result.observations


def encode_source_syntax_observation(observation: SourceSyntaxObservationV1) -> bytes:
    from memorii.core.memory_evolution.ingestion_contracts import encode_typed_value
    from memorii.core.semantic_ingestion.contracts import canonical_contract_value

    checked = SourceSyntaxObservationV1.model_validate(observation.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.source-syntax-observation-codec.v1",
                               "payload": canonical_contract_value(checked)})


def decode_source_syntax_observation(payload: bytes) -> SourceSyntaxObservationV1:
    from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value
    from memorii.core.semantic_ingestion.contracts import restore_closed_wire_enums

    value = decode_typed_value(payload)
    if (not isinstance(value, dict) or set(value) != {"schema", "payload"}
            or value["schema"] != "memorii.semantic-ingestion.source-syntax-observation-codec.v1"):
        raise ValueError("invalid source syntax observation envelope")
    observation = SourceSyntaxObservationV1.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_source_syntax_observation(observation) != payload:
        raise ValueError("noncanonical source syntax observation")
    return observation

"""Source-bound, unverified Luna or Stanza proposals without a second parser.

This artifact is candidate evidence, not authorization to publish graph truth.
The host must bind its source and optional Stanza analysis to authenticated
admission before persisting it, and any promotion still needs a semantic policy.
"""

from __future__ import annotations

from hashlib import sha256
from typing import TYPE_CHECKING, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderSemanticProposal,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateBatch


class StanzaOnlyTokenV1(BaseModel):
    sentence: int = Field(ge=0)
    token_id: int = Field(gt=0)
    head: int = Field(ge=0)
    relation: str = Field(min_length=1)
    lemma: str
    upos: str = Field(min_length=1)
    features: tuple[str, ...]
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _bounds(self) -> Self:
        if self.end - self.start != len(self.quote) or self.features != tuple(sorted(set(self.features))):
            raise ValueError("Stanza token evidence is not canonical")
        return self


class StanzaOnlyNameV1(BaseModel):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1)
    raw_label: str
    sentence_start: int = Field(ge=0)
    sentence_end: int = Field(gt=0)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _bounds(self) -> Self:
        if (not self.sentence_start <= self.start < self.end <= self.sentence_end
                or self.end - self.start != len(self.quote)):
            raise ValueError("Stanza named span is outside its sentence")
        return self


class StanzaOnlyAnalysisV1(_ContentAddressedContract):
    schema_version: Literal[1]
    language: str = Field(min_length=1, max_length=64)
    source_text_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    analyzer_manifest_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    analyzer_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    tokens: tuple[StanzaOnlyTokenV1, ...]
    names: tuple[StanzaOnlyNameV1, ...]
    analysis_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.stanza-only-analysis.v1"
    _digest_field = "analysis_digest"


def stanza_only_analysis_from_batch(*, batch: StanzaCandidateBatch, source_text: str,
    source_start: int, source_end: int, analyzer_manifest_digest: str,
) -> StanzaOnlyAnalysisV1:
    """Preserve real parser data; enrollment must authenticate its manifest."""
    if (not 0 <= source_start < source_end <= len(source_text)
            or batch.source_digest != sha256(source_text[source_start:source_end].encode("utf-8")).hexdigest()):
        raise ValueError("Stanza batch is not bound to the selected source range")
    tokens = []
    for index, sentence in enumerate(batch.sentences):
        for token in sentence.tokens:
            start, end = source_start + token.start, source_start + token.end
            if not source_start <= start < end <= source_end:
                raise ValueError("Stanza token is outside its selected source range")
            tokens.append(StanzaOnlyTokenV1(sentence=index, token_id=token.id, head=token.head,
                relation=token.relation, lemma=token.lemma, upos=token.upos,
                features=tuple(sorted(token.features)), start=start, end=end, quote=source_text[start:end]))
    names = tuple(StanzaOnlyNameV1(start=source_start + name.start, end=source_start + name.end, quote=name.quote,
        raw_label=name.raw_label, sentence_start=source_start + name.sentence_start,
        sentence_end=source_start + name.sentence_end) for name in batch.names)
    if any(source_text[name.start:name.end] != name.quote for name in names):
        raise ValueError("Stanza name does not match its selected source")
    return StanzaOnlyAnalysisV1.create(schema_version=1, language=batch.language,
        source_text_digest=batch.source_digest, analyzer_manifest_digest=analyzer_manifest_digest,
        analyzer_fingerprint=batch.analyzer_fingerprint, tokens=tuple(tokens), names=names)


class StanzaCandidateQuoteV1(BaseModel):
    """An exact quote in the authenticated source, not an inferred value."""

    member_id: str = Field(min_length=1)
    field: str = Field(min_length=1)
    ordinal: int = Field(ge=0)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _coordinates(self) -> Self:
        if self.end <= self.start or self.end - self.start != len(self.quote):
            raise ValueError("candidate quote coordinates differ from its text")
        return self


class StanzaOnlyCandidateV1(_ContentAddressedContract):
    """Generic proposal and quotes; semantic meanings and types are unverified."""

    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_text_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_start: int = Field(ge=0)
    source_end: int = Field(gt=0)
    language: str = Field(min_length=1, max_length=64)
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    origin: Literal["luna", "stanza"]
    proposal: ProviderSemanticProposal
    stanza_analysis: StanzaOnlyAnalysisV1 | None
    quotes: tuple[StanzaCandidateQuoteV1, ...]
    rejected_members: tuple[str, ...]
    semantic_status: Literal["unverified"] = "unverified"
    candidate_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.stanza-only-candidate.v1"
    _digest_field = "candidate_digest"

    @model_validator(mode="after")
    def _binding(self) -> Self:
        if self.source_end <= self.source_start:
            raise ValueError("candidate source range is empty")
        if self.origin == "stanza" and self.stanza_analysis is None:
            raise ValueError("Stanza candidates require real analyzer evidence")
        if self.stanza_analysis is not None and self.stanza_analysis.language != self.language:
            raise ValueError("candidate analyzer evidence belongs to a different language")
        if any(not self.source_start <= q.start < q.end <= self.source_end for q in self.quotes):
            raise ValueError("candidate quote is outside its selected source")
        if len(set(self.rejected_members)) != len(self.rejected_members):
            raise ValueError("duplicate rejected candidate member")
        return self


def _unique(text: str, quote: str, start: int, end: int) -> tuple[int, int]:
    position = text.find(quote, start, end)
    if position < 0 or text.find(quote, position + 1, end) >= 0:
        raise ValueError("candidate quote is absent or ambiguous in its source context")
    return position, position + len(quote)


def create_stanza_only_candidate(*, source_id: str, source_digest: str, source_text: str,
    source_start: int, source_end: int, language: str, selection_digest: str,
    origin: Literal["luna", "stanza"], proposal: ProviderSemanticProposal,
    stanza_analysis: StanzaOnlyAnalysisV1 | None = None,
) -> StanzaOnlyCandidateV1:
    """Bind exact quotes and keep unresolved semantic members as candidates."""
    if not 0 <= source_start < source_end <= len(source_text):
        raise ValueError("candidate source range is invalid")
    checked = ProviderSemanticProposal.model_validate(proposal.model_dump(mode="python"))
    quotes: list[StanzaCandidateQuoteV1] = []
    rejected: list[str] = []
    mention_spans: dict[str, tuple[int, int]] = {}
    mentions = []

    def quote(member_id: str, field: str, value: str, start: int, end: int, ordinal: int = 0) -> tuple[int, int]:
        first, last = _unique(source_text, value, start, end)
        quotes.append(StanzaCandidateQuoteV1(member_id=member_id, field=field, ordinal=ordinal,
                                             start=first, end=last, quote=value))
        return first, last

    for mention in checked.mentions:
        checkpoint = len(quotes)
        try:
            selected_names = tuple(name for name in stanza_analysis.names
                if mention.local_id == f"mention:{name.start - source_start}:{name.end - source_start}"
                and mention.mention_quote == name.quote
                and mention.mention_context_quote == source_text[name.sentence_start:name.sentence_end]
                and mention.proposed_type == (name.raw_label or None)) if origin == "stanza" and stanza_analysis else ()
            if selected_names:
                if len(selected_names) != 1:
                    raise ValueError("Stanza mention does not identify one named span")
                name, = selected_names
                quotes.extend((
                    StanzaCandidateQuoteV1(member_id=mention.local_id, field="mention_context", ordinal=0,
                        start=name.sentence_start, end=name.sentence_end, quote=mention.mention_context_quote),
                    StanzaCandidateQuoteV1(member_id=mention.local_id, field="mention", ordinal=0,
                        start=name.start, end=name.end, quote=name.quote),
                ))
                mention_spans[mention.local_id] = name.start, name.end
            else:
                if origin == "stanza":
                    # A derived mention remains an unverified suggestion. Its
                    # coordinates must identify complete native tokens in one
                    # retained sentence; raw NER evidence remains separate.
                    parts = mention.local_id.split(":")
                    if (stanza_analysis is None or len(parts) != 3 or parts[0] != "mention"
                            or not parts[1].isdigit() or not parts[2].isdigit()):
                        raise ValueError("Stanza mention has no matching native span")
                    relative_start, relative_end = int(parts[1]), int(parts[2])
                    first, last = source_start + relative_start, source_start + relative_end
                    if (parts[1] != str(relative_start) or parts[2] != str(relative_end)
                            or not source_start <= first < last <= source_end
                            or source_text[first:last] != mention.mention_quote):
                        raise ValueError("Stanza mention offsets do not match the source")
                    sentence_ids = {token.sentence for token in stanza_analysis.tokens if token.start == first}
                    matching_sentences = []
                    for sentence_id in sentence_ids:
                        sentence = tuple(token for token in stanza_analysis.tokens if token.sentence == sentence_id)
                        covered = tuple(token for token in sentence if first <= token.start and token.end <= last)
                        if (covered and covered[0].start == first and covered[-1].end == last
                                and not any(token.start < first < token.end or token.start < last < token.end
                                            for token in sentence)):
                            sentence_start = min(token.start for token in sentence)
                            sentence_end = max(token.end for token in sentence)
                            if source_text[sentence_start:sentence_end] == mention.mention_context_quote:
                                matching_sentences.append((sentence_start, sentence_end))
                    if len(matching_sentences) != 1:
                        raise ValueError("Stanza mention does not bind one native token span")
                    sentence_start, sentence_end = matching_sentences[0]
                    quotes.extend((
                        StanzaCandidateQuoteV1(member_id=mention.local_id, field="mention_context", ordinal=0,
                            start=sentence_start, end=sentence_end, quote=mention.mention_context_quote),
                        StanzaCandidateQuoteV1(member_id=mention.local_id, field="mention", ordinal=0,
                            start=first, end=last, quote=mention.mention_quote),
                    ))
                    mention_spans[mention.local_id] = first, last
                    mentions.append(mention)
                    continue
                start, end = quote(mention.local_id, "mention_context", mention.mention_context_quote,
                                   source_start, source_end)
                mention_spans[mention.local_id] = quote(mention.local_id, "mention", mention.mention_quote, start, end)
            mentions.append(mention)
        except ValueError:
            del quotes[checkpoint:]
            rejected.append(mention.local_id)

    def fact_evidence(fact: ProviderFact, *, parent_id: str | None = None,
                      bounds: tuple[int, int] | None = None) -> None:
        member_id = parent_id or fact.local_id
        start, end = quote(member_id, f"{fact.local_id}.assertion", fact.assertion_quote,
                           *(bounds or (source_start, source_end)))
        quote(member_id, f"{fact.local_id}.predicate", fact.predicate_anchor_quote, start, end)
        references = [fact.subject_entity_ref]
        if isinstance(fact.object, ProviderEntityObject):
            references.append(fact.object.entity_ref)
        else:
            # The existing literal object has no separate source-quote field.
            # Retain it only when its canonical value is source-exact; inferred
            # normalization needs a separately bound typed value contract.
            quote(member_id, f"{fact.local_id}.literal", fact.object.canonical_value, start, end)
        if fact.attributed_to_entity_ref is not None:
            references.append(fact.attributed_to_entity_ref)
        for ref in references:
            span = mention_spans.get(ref)
            if span is None or not start <= span[0] < span[1] <= end:
                raise ValueError("fact participant is not source-bound inside its assertion")
        for index, value in enumerate(fact.temporal_qualifier_quotes):
            quote(member_id, f"{fact.local_id}.temporal", value, start, end, index)

    facts = []
    for fact in checked.facts:
        checkpoint = len(quotes)
        try:
            fact_evidence(fact)
            facts.append(fact)
        except ValueError:
            del quotes[checkpoint:]
            rejected.append(fact.local_id)

    actions = []
    for action in checked.action_states:
        checkpoint = len(quotes)
        try:
            start, end = quote(action.local_id, "assertion", action.assertion_quote, source_start, source_end)
            quote(action.local_id, "action", action.action_anchor_quote, start, end)
            quote(action.local_id, "state", action.state_anchor_quote, start, end)
            if action.execution_branch_anchor_quote is not None:
                quote(action.local_id, "branch", action.execution_branch_anchor_quote, start, end)
            for index, value in enumerate(action.temporal_qualifier_quotes):
                quote(action.local_id, "temporal", value, start, end, index)
            for role in action.role_bindings:
                if len(role.entity_refs) != len(role.grounding_quotes):
                    raise ValueError("action role requires paired references and grounding")
                for index, (ref, grounding) in enumerate(zip(role.entity_refs, role.grounding_quotes, strict=True)):
                    span = mention_spans.get(ref)
                    if span is None or not start <= span[0] < span[1] <= end:
                        raise ValueError("action participant is not source-bound")
                    grounding_span = quote(action.local_id, f"role.{role.role_id}", grounding, start, end, index)
                    if not grounding_span[0] <= span[0] < span[1] <= grounding_span[1]:
                        raise ValueError("action grounding does not cover its participant")
            actions.append(action)
        except ValueError:
            del quotes[checkpoint:]
            rejected.append(action.local_id)

    corrections = []
    for item in checked.corrections:
        checkpoint = len(quotes)
        try:
            bounds = quote(item.local_id, "assertion", item.assertion_quote, source_start, source_end)
            quote(item.local_id, "correction", item.correction_anchor_quote, *bounds)
            fact_evidence(item.corrected_fact, parent_id=item.local_id, bounds=bounds)
            fact_evidence(item.replacement_fact, parent_id=item.local_id, bounds=bounds)
            corrections.append(item)
        except ValueError:
            del quotes[checkpoint:]
            rejected.append(item.local_id)

    retractions = []
    for item in checked.retractions:
        checkpoint = len(quotes)
        try:
            bounds = quote(item.local_id, "assertion", item.assertion_quote, source_start, source_end)
            quote(item.local_id, "retraction", item.retraction_anchor_quote, *bounds)
            fact_evidence(item.retracted_fact, parent_id=item.local_id, bounds=bounds)
            retractions.append(item)
        except ValueError:
            del quotes[checkpoint:]
            rejected.append(item.local_id)

    # Identity operations require a separate historical-entity authority.
    rejected.extend(item.local_id for item in checked.identity_operations)
    retained = ProviderSemanticProposal(mentions=tuple(mentions), facts=tuple(facts), action_states=tuple(actions),
        corrections=tuple(corrections), retractions=tuple(retractions), abstained=checked.abstained)
    return StanzaOnlyCandidateV1.create(schema_version=1, source_id=source_id, source_digest=source_digest,
        source_text_digest=sha256(source_text.encode("utf-8")).hexdigest(), source_start=source_start,
        source_end=source_end, language=language, selection_digest=selection_digest, origin=origin,
        proposal=retained, stanza_analysis=stanza_analysis, quotes=tuple(quotes),
        rejected_members=tuple(rejected), semantic_status="unverified")


def verify_stanza_only_candidate(*, candidate: StanzaOnlyCandidateV1, source_text: str) -> bool:
    """Check retained quote bytes; host authority must also verify source and selection."""
    try:
        checked = StanzaOnlyCandidateV1.model_validate(candidate.model_dump(mode="python"))
    except (TypeError, ValueError):
        return False
    if (sha256(source_text.encode("utf-8")).hexdigest() != checked.source_text_digest
            or checked.source_end > len(source_text)):
        return False
    if checked.stanza_analysis is not None and (
            checked.stanza_analysis.source_text_digest != sha256(
                source_text[checked.source_start:checked.source_end].encode("utf-8")).hexdigest()
            or any(not checked.source_start <= token.start < token.end <= checked.source_end
                   or source_text[token.start:token.end] != token.quote for token in checked.stanza_analysis.tokens)
            or any(not checked.source_start <= name.sentence_start <= name.start < name.end <= name.sentence_end <= checked.source_end
                   or source_text[name.start:name.end] != name.quote for name in checked.stanza_analysis.names)):
        return False
    try:
        rederived = create_stanza_only_candidate(source_id=checked.source_id, source_digest=checked.source_digest,
            source_text=source_text, source_start=checked.source_start, source_end=checked.source_end,
            language=checked.language, selection_digest=checked.selection_digest, origin=checked.origin,
            proposal=checked.proposal, stanza_analysis=checked.stanza_analysis)
    except (TypeError, ValueError):
        return False
    return rederived.proposal == checked.proposal and rederived.quotes == checked.quotes and not rederived.rejected_members


def encode_stanza_only_candidate(candidate: StanzaOnlyCandidateV1) -> bytes:
    checked = StanzaOnlyCandidateV1.model_validate(candidate.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.stanza-only-candidate-codec.v1",
                               "payload": canonical_contract_value(checked)})


def decode_stanza_only_candidate(payload: bytes) -> StanzaOnlyCandidateV1:
    value = decode_typed_value(payload)
    if (not isinstance(value, dict) or set(value) != {"schema", "payload"}
            or value["schema"] != "memorii.semantic-ingestion.stanza-only-candidate-codec.v1"):
        raise ValueError("invalid Stanza-only candidate envelope")
    result = StanzaOnlyCandidateV1.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_stanza_only_candidate(result) != payload:
        raise ValueError("noncanonical Stanza-only candidate")
    return result

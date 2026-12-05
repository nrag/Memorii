"""Selected source-only evidence for a nominal relation to an exact ISO date.

This contract neither writes a fact nor grants publication authority. A host
must enroll the exact language policy and replay both source analyzers before
using an observation at a writer boundary.
"""
from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Literal, Self
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value, encode_typed_value
from memorii.core.memory_evolution.source_graph_parser import SyntaxToken
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalEvidenceItemV3,
    BootstrapProposalFactV3,
    BootstrapSemanticProposalRequestV3,
    PreparedSource,
    ProviderFact,
    ProviderLiteralObject,
    ProviderMention,
    ProviderSemanticProposal,
    _ContentAddressedContract,
    canonical_contract_value,
    restore_closed_wire_enums,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import owned_segment_text
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.nominal_role_profile import RelationalNounPatternV1, RelationalNounScopeV1
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_candidates import _follow
from memorii.core.semantic_ingestion.relational_noun_qualification import (
    RelationalNounLanePolicy,
    RelationalNounSelection,
    _candidate_set,
)
from memorii.core.semantic_ingestion.source_literal_analyzer_replay import retained_literal_analyzer_analyses
from memorii.core.semantic_ingestion.source_literal_date_evidence import is_exact_iso_date
from memorii.core.semantic_ingestion.source_literal_qualification import _contains, _source_matches

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.source_nominal_date_capability import SourceNominalDateContextV1
    from memorii.core.semantic_ingestion.stanza_source_proposals import UnverifiedStanzaSourceProposal


class NominalDateLanePolicyV1(BaseModel):
    """One analyzer's independently selected generic possession construction."""
    pattern: RelationalNounPatternV1
    scope: RelationalNounScopeV1
    governor_lemmas: tuple[str, ...] = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _canonical(self) -> Self:
        if (self.governor_lemmas != tuple(sorted(set(self.governor_lemmas)))
                or any(not item or normalize("NFC", item).casefold() != item for item in self.governor_lemmas)
                or self.pattern.label_mode != "head" or self.pattern.assertion_scope != "sentence"
                or not {("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")}.issubset(
                    self.scope.forbidden_features)):
            raise ValueError("nominal date policy requires a canonical whole-sentence possession pattern")
        return self


class NominalDatePackV1(_ContentAddressedContract):
    schema_version: Literal[1]
    language: str = Field(min_length=1)
    stanza: NominalDateLanePolicyV1
    spacy: NominalDateLanePolicyV1
    pack_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.nominal-date-pack.v1"
    _digest_field = "pack_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=1, **values)


class NominalDateObservationV1(_ContentAddressedContract):
    """Exact source spans jointly supported by both selected source parsers."""
    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    segment_id: str = Field(min_length=1)
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    pack_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    raw_bundle_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    subject_span: tuple[int, int]
    predicate_span: tuple[int, int]
    date_span: tuple[int, int]
    assertion_span: tuple[int, int]
    predicate: str = Field(min_length=1)
    date: str = Field(min_length=1)
    observation_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.nominal-date-observation.v1"
    _digest_field = "observation_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _spans(self) -> Self:
        if (any(start < 0 or end <= start for start, end in
                (self.subject_span, self.predicate_span, self.date_span, self.assertion_span))
                or any(start < self.assertion_span[0] or end > self.assertion_span[1]
                       for start, end in (self.subject_span, self.predicate_span, self.date_span))
                or any(left[0] < right[1] and right[0] < left[1]
                       for left, right in ((self.subject_span, self.predicate_span),
                                           (self.subject_span, self.date_span),
                                           (self.predicate_span, self.date_span)))
                or not is_exact_iso_date(self.date)):
            raise ValueError("nominal date observation has invalid source spans")
        return self


class NominalDateEvidenceV1(_ContentAddressedContract):
    """Bind one normalized literal fact to independently replayable source evidence."""
    schema_version: Literal[1]
    proposal_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    fact_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    observation: NominalDateObservationV1
    literal_evidence: BootstrapProposalEvidenceItemV3
    evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.nominal-date-evidence.v1"
    _digest_field = "evidence_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=1, **values)


def _shared_contained_subject(*, left: tuple[int, int], right: tuple[int, int], raws, policies):
    """Resolve one selected common-noun wrapper only with two exact name witnesses."""
    if left == right:
        return left
    narrow, wide = sorted((left, right), key=lambda value: value[1] - value[0])
    if not (wide[0] <= narrow[0] < narrow[1] <= wide[1]) or narrow == wide:
        return None
    allowed = [set(policy.pattern.type_head_upos) for policy in policies]
    if not all(allowed):
        return None
    witness_sets = []
    wrapper_tokens = []
    for raw, selected_upos in zip(raws, allowed, strict=True):
        analysis = raw.analysis
        if not analysis.tokens:
            return None
        source_ref = analysis.tokens[0].source_span
        witnesses = {(item.source_span.projection_span.start, item.source_span.projection_span.end)
                     for item in analysis.mentions if item.kind in {"named_entity", "noun_phrase"}
                     and (item.source_span.source_id, item.source_span.projection_digest,
                          item.source_span.projection_segment_id, item.source_span.retained_text_artifact) == (
                              source_ref.source_id, source_ref.projection_digest,
                              source_ref.projection_segment_id, source_ref.retained_text_artifact)
                     and wide[0] <= item.source_span.projection_span.start
                     and item.source_span.projection_span.end <= wide[1]}
        witness_sets.append(witnesses)
        tokens = {(item.source_span.projection_span.start, item.source_span.projection_span.end, item.upos)
                  for item in analysis.tokens if wide[0] <= item.source_span.projection_span.start
                  and item.source_span.projection_span.end <= wide[1]
                  and not (narrow[0] <= item.source_span.projection_span.start
                           and item.source_span.projection_span.end <= narrow[1])}
        if not tokens or any(pos not in selected_upos for _, _, pos in tokens):
            return None
        wrapper_tokens.append(tokens)
    alternatives = (witness_sets[0] | witness_sets[1]) - {wide}
    if (wrapper_tokens[0] != wrapper_tokens[1] or witness_sets[0] & witness_sets[1] != {narrow}
            or alternatives != {narrow}):
        return None
    return narrow


def observe_source_nominal_dates(
    *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, pack: NominalDatePackV1,
) -> tuple[NominalDateObservationV1, ...]:
    """Find exact dates under an explicitly selected noun/possession construction.

    A selected pack owns the semantic interpretation of its generic governing
    lemmas. This function never chooses one from a product-specific label.
    """
    try:
        bundle = RawAnalysisBundleV1.model_validate(bundle.model_dump(mode="python"))
        pack = NominalDatePackV1.model_validate(pack.model_dump(mode="python"))
    except (AttributeError, TypeError, ValueError):
        return ()
    if (source.source_id, source.source_digest, source.preparation_fingerprint) != (
            bundle.source_id, bundle.source_digest, bundle.preparation_fingerprint):
        return ()
    segments = tuple(item for item in source.segments if item.segment_id == bundle.segment_id)
    if len(segments) != 1 or bundle.stanza.analysis.language != pack.language or bundle.spacy.analysis.language != pack.language:
        return ()
    segment, = segments
    start, end = segment.owned_projection_span.start, segment.owned_projection_span.end
    projection = source.semantic_text_projection
    parents = tuple(item for item in projection.segments if item.segment_id == segment.parent_projection_segment_id)
    if len(parents) != 1:
        return ()
    parent, = parents
    lanes = (bundle.stanza, bundle.spacy)
    policies = (pack.stanza, pack.spacy)
    lane_policies = tuple(RelationalNounLanePolicy(analyzer_manifest_digest=raw.analysis.analyzer_manifest_digest,
        analyzer_fingerprint=raw.analysis.analyzer_fingerprint, patterns=(policy.pattern.runtime(),),
        scope=policy.scope.runtime()) for raw, policy in zip(lanes, policies, strict=True))
    if lane_policies[0].analyzer_fingerprint == lane_policies[1].analyzer_fingerprint:
        return ()
    route = bundle.stanza.analysis.segment_language_route_digest
    if bundle.spacy.analysis.segment_language_route_digest != route:
        return ()
    selection = RelationalNounSelection(bundle.selection_digest, bundle.source_id, bundle.source_digest,
        bundle.preparation_fingerprint, bundle.segment_id, route, lane_policies[0], lane_policies[1])
    results = []
    text = source.semantic_text
    for raw, policy, lane_policy in zip(lanes, policies, lane_policies, strict=True):
        analysis = raw.analysis
        if any(token.source_span.projection_digest != projection.projection_digest
               or token.source_span.projection_segment_id != parent.segment_id
               or token.source_span.retained_text_artifact != projection.retained_text_artifact
               or token.source_span.text_mapping_proof != parent.text_mapping_proof for token in analysis.tokens):
            return ()
        candidates = _candidate_set(raw=raw, text=text, selection=selection, lane=raw.lane,
                                    policy=lane_policy, segment_start=start, segment_end=end)
        arcs = tuple(arc for arc in analysis.dependencies if not arc.enhanced)
        by_id = {token.token_id: index + 1 for index, token in enumerate(analysis.tokens)}
        arc_by_id = {arc.dependent_token_id: arc for arc in arcs}
        syntax = tuple(SyntaxToken(by_id[token.token_id], by_id.get(arc_by_id[token.token_id].governor_token_id or "", 0),
            arc_by_id[token.token_id].relation, token.lemma, token.upos, frozenset(),
            token.source_span.projection_span.start, token.source_span.projection_span.end) for token in analysis.tokens)
        lane_results = set()
        for candidate in candidates:
            nouns = tuple(token for token in syntax if (token.start, token.end) == candidate.predicate_span)
            if len(nouns) != 1:
                continue
            noun, = nouns
            governor_ids = _follow(noun, policy.pattern.runtime().assertion_path, syntax)
            governors = tuple(token for token in syntax if token.id in governor_ids and token.head == 0
                              and normalize("NFC", token.lemma).casefold() in policy.governor_lemmas)
            if len(governors) != 1:
                continue
            governor, = governors
            date_heads = _follow(noun, policy.pattern.runtime().object_path, syntax)
            if len(date_heads) != 1:
                continue
            date_subtree = set(date_heads)
            pending = list(date_heads)
            while pending:
                head = pending.pop()
                children = {token.id for token in syntax if token.head == head and token.id not in date_subtree}
                date_subtree.update(children)
                pending.extend(children)
            # A date can be a single token or split into multiple source tokens.
            dates = set()
            for first in syntax:
                end_date = first.start + len("0000-00-00")
                if (not first.start <= candidate.object_span[0] < candidate.object_span[1] <= end_date
                        or end_date > end or not is_exact_iso_date(text[first.start:end_date])):
                    continue
                covered = tuple(token for token in syntax if token.start < end_date and first.start < token.end)
                if (covered and covered[0].start == first.start and covered[-1].end == end_date
                        and all(token.id in date_subtree and first.start <= token.start < token.end <= end_date
                                for token in covered)):
                    dates.add((first.start, end_date))
            if len(dates) != 1:
                continue
            date_span, = dates
            lane_results.add((candidate.subject_span, candidate.predicate_span, date_span,
                              candidate.assertion_span, (governor.start, governor.end)))
        results.append(lane_results)
    shared = results[0] & results[1]
    for first in results[0] - shared:
        matches = [second for second in results[1] - shared if first[1:] == second[1:]]
        if len(matches) != 1:
            continue
        second, = matches
        if sum(other[1:] == second[1:] for other in results[0] - shared) != 1:
            continue
        subject = _shared_contained_subject(left=first[0], right=second[0], raws=lanes, policies=policies)
        if subject is not None:
            shared.add((subject, *first[1:]))
    return tuple(NominalDateObservationV1.create(source_id=bundle.source_id, source_digest=bundle.source_digest,
        preparation_fingerprint=bundle.preparation_fingerprint, segment_id=bundle.segment_id,
        selection_digest=bundle.selection_digest, pack_digest=pack.pack_digest, raw_bundle_digest=bundle.bundle_digest,
        subject_span=subject, predicate_span=predicate, date_span=date_span, assertion_span=assertion,
        predicate=text[slice(*predicate)].casefold(), date=text[slice(*date_span)])
        for subject, predicate, date_span, assertion, _governor in sorted(shared))


def source_nominal_date_proposal(*, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
                                 observation: NominalDateObservationV1) -> ProviderSemanticProposal:
    """Convert source spans to an unverified typed-literal candidate only."""
    observation = NominalDateObservationV1.model_validate(observation.model_dump(mode="python"))
    if (source.source_id, source.source_digest, source.preparation_fingerprint) != (
            observation.source_id, observation.source_digest, observation.preparation_fingerprint):
        raise ValueError("nominal date observation is from another source")
    text = source.semantic_text
    subject, predicate, date, assertion = (text[slice(*span)] for span in (observation.subject_span,
        observation.predicate_span, observation.date_span, observation.assertion_span))
    if predicate.casefold() != observation.predicate or date != observation.date or not is_exact_iso_date(date):
        raise ValueError("nominal date observation spans differ from the source")
    return ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="nominal-date:subject", mention_quote=subject, mention_context_quote=assertion),
        ProviderMention(local_id="nominal-date:literal", mention_quote=date, mention_context_quote=assertion),
    ), facts=(ProviderFact(local_id="nominal-date:fact", predicate_id=observation.predicate,
        subject_entity_ref="nominal-date:subject", object=ProviderLiteralObject(literal_type="date", canonical_value=date),
        assertion_quote=assertion, predicate_anchor_quote=predicate, polarity="positive", commitment="asserted"),),
        abstained=False)


def augment_with_source_nominal_dates(
    *, request: BootstrapSemanticProposalRequestV3,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    candidate: UnverifiedStanzaSourceProposal, context: SourceNominalDateContextV1,
) -> UnverifiedStanzaSourceProposal:
    """Append source candidates before the independent recovery qualifier runs."""
    segment = request.segment
    if (candidate.source_text != owned_segment_text(request)
            or (context.bundle.source_id, context.bundle.source_digest, context.bundle.preparation_fingerprint,
                context.bundle.segment_id) != (segment.source_id, segment.source_digest,
                                               segment.preparation_fingerprint, segment.segment_id)):
        raise ValueError("nominal date candidate is from another source")
    original = candidate.proposal
    mentions = list(original.mentions)
    facts = list(original.facts)
    used = {item.local_id for group in (original.mentions, original.facts, original.corrections,
                                        original.retractions, original.action_states, original.identity_operations)
            for item in group}
    for observation in observe_source_nominal_dates(source=source, bundle=context.bundle, pack=context.pack):
        proposed = source_nominal_date_proposal(source=source, observation=observation)
        renamed = {}
        for mention in proposed.mentions:
            matches = tuple(item for item in mentions if item.mention_quote == mention.mention_quote
                            and item.mention_context_quote == mention.mention_context_quote)
            if len(matches) > 1:
                raise ValueError("nominal date candidate has ambiguous existing mentions")
            if matches:
                renamed[mention.local_id] = matches[0].local_id
                continue
            local_id = f"nominal-date:{observation.observation_digest}:{mention.local_id}"
            if local_id in used:
                raise ValueError("nominal date candidate identifiers collide")
            used.add(local_id)
            renamed[mention.local_id] = local_id
            mentions.append(mention.model_copy(update={"local_id": local_id}))
        fact, = proposed.facts
        fact_id = f"nominal-date:{observation.observation_digest}:{fact.local_id}"
        if fact_id in used:
            raise ValueError("nominal date candidate identifiers collide")
        used.add(fact_id)
        facts.append(fact.model_copy(update={"local_id": fact_id,
                                             "subject_entity_ref": renamed[fact.subject_entity_ref]}))
    combined = ProviderSemanticProposal(mentions=tuple(mentions), facts=tuple(facts),
        corrections=original.corrections, retractions=original.retractions, action_states=original.action_states,
        identity_operations=original.identity_operations, abstained=original.abstained and not facts)
    return replace(candidate, proposal=combined)


def qualify_source_nominal_date_fact(
    *, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, pack: NominalDatePackV1, lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    proposal: BootstrapNormalizedProposalV3, fact: BootstrapProposalFactV3,
    literal_evidence: BootstrapProposalEvidenceItemV3,
) -> NominalDateEvidenceV1 | None:
    """Reproduce both parser inputs and match one exact source-bound literal fact."""
    try:
        proposal = BootstrapNormalizedProposalV3.model_validate(proposal.model_dump(mode="python"))
        fact = BootstrapProposalFactV3.model_validate(fact.model_dump(mode="python"))
        literal_evidence = BootstrapProposalEvidenceItemV3.model_validate(literal_evidence.model_dump(mode="python"))
        retained = retained_literal_analyzer_analyses(lane_results)
    except (AttributeError, TypeError, ValueError):
        return None
    if (fact not in proposal.operation_members or fact.object.kind != "literal"
            or fact.object.value.literal_type.value not in {"date", "local_date"} or fact.object.value.unit is not None
            or fact.polarity != "positive" or fact.commitment != "asserted"
            or fact.attributed_to_mention_digest is not None or fact.temporal_qualifiers
            or not is_exact_iso_date(fact.object.value.canonical_value)
            or literal_evidence.quote != fact.object.value.canonical_value):
        return None
    for raw in (bundle.stanza, bundle.spacy):
        literal = retained.get((bundle.segment_id, raw.lane))
        rows = tuple(item for item in lane_results if item.segment_id == bundle.segment_id and item.lane == raw.lane)
        excluded = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
        if (len(rows) != 1 or rows[0].bootstrap_analysis_provenance != proposal.bootstrap_analysis_provenance
                or literal is None or raw.analysis.status != "complete"
                or raw.analysis.model_dump(mode="python", exclude=excluded)
                != literal.model_dump(mode="python", exclude=excluded)):
            return None
    subjects = tuple(item for item in proposal.mentions if item.mention_digest == fact.subject_mention_digest)
    if len(subjects) != 1:
        return None
    subject, = subjects
    spans = ((subject.mention_span, subject.mention_quote), (literal_evidence.span, literal_evidence.quote),
             (fact.assertion.span, fact.assertion.quote), (fact.predicate_anchor.span, fact.predicate_anchor.quote))
    if any(not _source_matches(span, source.semantic_text, quote) or not _contains(fact.assertion.span, span)
           for span, quote in spans):
        return None
    def pair(span):
        return span.projection_span.start, span.projection_span.end
    for observation in observe_source_nominal_dates(source=source, bundle=bundle, pack=pack):
        if ((proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint, proposal.segment_id)
                == (observation.source_id, observation.source_digest, observation.preparation_fingerprint,
                    observation.segment_id)
                and (pair(subject.mention_span), pair(fact.predicate_anchor.span), pair(literal_evidence.span),
                     pair(fact.assertion.span)) == (observation.subject_span, observation.predicate_span,
                                                   observation.date_span, observation.assertion_span)
                and fact.predicate_id.casefold() == observation.predicate
                and fact.object.value.canonical_value == observation.date):
            return NominalDateEvidenceV1.create(proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest,
                                                observation=observation, literal_evidence=literal_evidence)
    return None


def verify_source_nominal_date_evidence(
    *, evidence: NominalDateEvidenceV1,
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    bundle: RawAnalysisBundleV1, pack: NominalDatePackV1, lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    proposal: BootstrapNormalizedProposalV3, fact: BootstrapProposalFactV3,
) -> bool:
    try:
        checked = NominalDateEvidenceV1.model_validate(evidence.model_dump(mode="python"))
        return checked == qualify_source_nominal_date_fact(source=source, bundle=bundle, pack=pack,
            lane_results=lane_results, proposal=proposal, fact=fact, literal_evidence=checked.literal_evidence)
    except (AttributeError, TypeError, ValueError):
        return False


def encode_nominal_date_evidence(value: NominalDateEvidenceV1) -> bytes:
    checked = NominalDateEvidenceV1.model_validate(value.model_dump(mode="python"))
    return encode_typed_value({"kind": "nominal_date_evidence", "version": 1,
                               "payload": canonical_contract_value(checked)})


def decode_nominal_date_evidence(raw: bytes) -> NominalDateEvidenceV1:
    envelope = decode_typed_value(raw)
    if (not isinstance(envelope, dict) or set(envelope) != {"kind", "version", "payload"}
            or envelope["kind"] != "nominal_date_evidence" or envelope["version"] != 1
            or not isinstance(envelope["payload"], dict)):
        raise ValueError("invalid nominal date evidence envelope")
    value = NominalDateEvidenceV1.model_validate(restore_closed_wire_enums(envelope["payload"]))
    if encode_nominal_date_evidence(value) != raw:
        raise ValueError("noncanonical nominal date evidence")
    return value

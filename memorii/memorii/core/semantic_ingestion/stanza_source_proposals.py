"""Produce unverified, source-literal candidates from Stanza dependency output.

The candidates are not qualified memory facts and cannot be used as the
installed Stanza recovery result without a separate semantic qualification
and source-admission path.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Literal

from memorii.core.memory_evolution.source_graph_parser import SyntaxSentence, SyntaxToken, stanza_document_syntax
from memorii.core.semantic_ingestion.contracts import (
    BootstrapSemanticProposalRequestV3,
    ProviderEntityObject,
    ProviderFact,
    ProviderLiteralObject,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.linguistic_adapters import AnalyzerAssetManifest, load_stanza_pipeline
from memorii.core.semantic_ingestion.luna_project_assertion_transport import owned_segment_text
from memorii.core.semantic_ingestion.model_sentence_request import is_verified_model_sentence_request
from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.nominal_role_resources import NominalCandidate
    from memorii.core.semantic_ingestion.relational_noun_candidates import RelationalNounPattern
    from memorii.core.semantic_ingestion.source_clause_evidence import SourceClausePackV1
    from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDecision, SourceLanguageDetector
    from memorii.core.semantic_ingestion.source_literal_date_role import SourceDateRolePackV1


@dataclass(frozen=True)
class StanzaSourceDiagnostic:
    """A source predicate that could not safely form a candidate."""

    anchor_start: int
    anchor_end: int
    reason: Literal[
        "passive_voice_unresolved", "missing_explicit_subject", "missing_direct_object",
        "ambiguous_arguments", "ambiguous_argument_span", "ambiguous_source_quote",
        "no_supported_structure", "scope_requires_independent_qualification",
        "nominal_candidate_limit_exceeded",
    ]


@dataclass(frozen=True)
class UnverifiedStanzaSourceProposal:
    """Source-local proposal requiring independent qualification before use."""

    language: str
    source_text: str
    proposal: ProviderSemanticProposal
    syntax: tuple[SyntaxSentence, ...]
    diagnostics: tuple[StanzaSourceDiagnostic, ...]


@dataclass(frozen=True)
class DetectedStanzaSourceProposal:
    """A source-derived language decision and its optional local candidate."""

    decision: SourceLanguageDecision
    candidate: UnverifiedStanzaSourceProposal | None


@dataclass(frozen=True)
class StanzaSourcePack:
    """Explicitly supplied Stanza assets for one supported language."""

    manifest: AnalyzerAssetManifest
    asset_root: Path
    structure_policy: LiteralStructurePolicy
    package: str = "default_fast"


class StanzaSourceProposalExtractor:
    """Collect literal predicates and named mentions without a domain vocabulary.

    The analyzer is supplied by the caller's language-pack loader; this class
    does not select a language, authorize a model, or write memory. Universal
    Dependencies' grammatical subject/object labels are used only to propose
    source-local candidates; they are not semantic verification.
    """

    def __init__(
        self, analyze: Callable[[str, str], Iterable[SyntaxSentence]], *,
        structure_policies: Mapping[str, LiteralStructurePolicy],
        analyze_presegmented: Callable[[str, str], Iterable[SyntaxSentence]] | None = None,
        relational_noun_patterns: Mapping[str, tuple[RelationalNounPattern, ...]] | None = None,
        nominal_candidate_providers: Mapping[str, Callable[[str], tuple[NominalCandidate, ...]]] | None = None,
        allow_source_bound_iso_dates: bool = False,
        source_date_role_packs: Mapping[str, SourceDateRolePackV1] | None = None,
        source_clause_packs: Mapping[str, SourceClausePackV1] | None = None,
    ) -> None:
        self._analyze = analyze
        self._analyze_presegmented = analyze_presegmented
        if any(not language for language in structure_policies):
            raise ValueError("Stanza language tags must be nonempty")
        self._structure_policies = dict(structure_policies)
        self._relational_noun_patterns = dict(relational_noun_patterns or {})
        self._nominal_candidate_providers = dict(nominal_candidate_providers or {})
        self._allow_source_bound_iso_dates = allow_source_bound_iso_dates
        self._source_date_role_packs = dict(source_date_role_packs or {})
        self._source_clause_packs = dict(source_clause_packs or {})
        if self._source_clause_packs:
            from memorii.core.semantic_ingestion.source_clause_evidence import SourceClausePackV1

            if (not set(self._source_clause_packs).issubset(self._structure_policies)
                    or any(not isinstance(pack, SourceClausePackV1) or pack.language != language
                           for language, pack in self._source_clause_packs.items())):
                raise ValueError("source clause patterns require selected matching language packs")
        if self._source_date_role_packs:
            from memorii.core.semantic_ingestion.source_literal_date_role import SourceDateRolePackV1

            if (not allow_source_bound_iso_dates or not set(self._source_date_role_packs).issubset(self._structure_policies)
                    or any(not isinstance(pack, SourceDateRolePackV1) or pack.language != language
                           for language, pack in self._source_date_role_packs.items())):
                raise ValueError("source date roles require selected matching language packs")
        if not (set(self._relational_noun_patterns) | set(self._nominal_candidate_providers)).issubset(
            self._structure_policies
        ):
            raise ValueError("nominal candidates require an enrolled language pack")
        self._available_languages = tuple(sorted(self._structure_policies))

    @classmethod
    def from_packs(
        cls, packs: Mapping[str, StanzaSourcePack], *,
        relational_noun_patterns: Mapping[str, tuple[RelationalNounPattern, ...]] | None = None,
        nominal_candidate_providers: Mapping[str, Callable[[str], tuple[NominalCandidate, ...]]] | None = None,
        allow_source_bound_iso_dates: bool = False,
        source_date_role_packs: Mapping[str, SourceDateRolePackV1] | None = None,
        source_clause_packs: Mapping[str, SourceClausePackV1] | None = None,
    ) -> StanzaSourceProposalExtractor:
        """Select manifest-bound offline assets from caller-provided language packs."""
        if not packs or any(
            not language or pack.manifest.analyzer_kind != "stanza"
            or language not in pack.manifest.supported_languages
            or not {"tokenize", "pos", "lemma", "depparse", "ner"}.issubset(pack.manifest.processor_configuration)
            for language, pack in packs.items()
        ):
            raise ValueError("each selected language requires a complete Stanza manifest")
        selected = dict(packs)
        pipelines = {}
        lock = Lock()

        def run(text: str, language: str, *, presegmented: bool) -> tuple[SyntaxSentence, ...]:
            with lock:
                if language not in selected:
                    raise ValueError("Stanza language pack is unavailable")
                pack = selected[language]
                key = (language, presegmented)
                if key not in pipelines:
                    pipelines[key] = load_stanza_pipeline(
                        manifest=pack.manifest, asset_root=pack.asset_root, language=language, package=pack.package,
                        presegmented_sentence=presegmented,
                    )
                return tuple(stanza_document_syntax(pipelines[key](text)))

        return cls(
            lambda text, language: run(text, language, presegmented=False),
            analyze_presegmented=lambda text, language: run(text, language, presegmented=True),
            structure_policies={language: pack.structure_policy for language, pack in selected.items()},
            relational_noun_patterns=relational_noun_patterns,
            nominal_candidate_providers=nominal_candidate_providers,
            allow_source_bound_iso_dates=allow_source_bound_iso_dates,
            source_date_role_packs=source_date_role_packs,
            source_clause_packs=source_clause_packs,
        )

    def extract_detected(self, *, text: str, detector: SourceLanguageDetector) -> DetectedStanzaSourceProposal:
        """Select among configured packs using the detector's source-bound result."""
        if not self._available_languages:
            raise ValueError("source language detection requires explicitly configured packs")
        decision = detector.detect(text, available_languages=self._available_languages)
        if decision.source_digest != sha256(text.encode("utf-8")).hexdigest():
            raise ValueError("language decision does not match the supplied source")
        if decision.status != "selected":
            return DetectedStanzaSourceProposal(decision=decision, candidate=None)
        if decision.language is None or decision.language not in self._available_languages:
            raise ValueError("selected language is not an available Stanza pack")
        return DetectedStanzaSourceProposal(
            decision=decision, candidate=self.extract(text=text, language=decision.language),
        )

    def extract(
        self, *, text: str, language: str, model_sentence_request: object | None = None,
    ) -> UnverifiedStanzaSourceProposal:
        if not text or not language:
            raise ValueError("source text and language are required")
        policy = self._structure_policies.get(language)
        if policy is None:
            raise ValueError("Stanza structure policy is unavailable for the selected language")
        mentions: dict[tuple[int, int], ProviderMention] = {}
        facts: list[ProviderFact] = []
        diagnostics: list[StanzaSourceDiagnostic] = []
        presegmented_sentence = is_verified_model_sentence_request(model_sentence_request)
        if presegmented_sentence:
            from memorii.core.semantic_ingestion.model_materialization_contracts import ModelSemanticProposalRequestV3

            if not isinstance(model_sentence_request, ModelSemanticProposalRequestV3):
                raise ValueError("Stanza proposal requires a model sentence proposal request")
            if owned_segment_text(model_sentence_request) != text or (
                model_sentence_request.segment.bootstrap_projection.bootstrap_route.selected_language != language
            ):
                raise ValueError("model sentence request does not match the analyzed source or language")
            if self._analyze_presegmented is None:
                raise ValueError("presegmented Stanza analysis is unavailable")
            syntax = tuple(self._analyze_presegmented(text, language))
        else:
            syntax = tuple(self._analyze(text, language))
        for sentence in syntax:
            tokens = sentence.tokens
            if not tokens:
                continue
            self._validate_offsets(text, sentence)
            predicate_ids = {
                token.head for token in tokens
                if token.head and token.relation in policy.subject_dependencies | policy.object_dependencies
            } | {token.id for token in tokens if token.upos == "VERB" or "Voice=Pass" in token.features}
            if not predicate_ids:
                anchor = tokens[0]
                diagnostics.append(StanzaSourceDiagnostic(anchor.start, anchor.end, "no_supported_structure"))
            for root in (token for token in tokens if token.id in predicate_ids):
                children = [token for token in tokens if token.head == root.id]
                if "Voice=Pass" in root.features or any(token.relation.endswith(":pass") for token in children):
                    diagnostics.append(StanzaSourceDiagnostic(root.start, root.end, "passive_voice_unresolved"))
                    continue
                subjects = [token for token in children if token.relation in policy.subject_dependencies]
                objects = [token for token in children if token.relation in policy.object_dependencies]
                date_role = False
                date_pack = self._source_date_role_packs.get(language)
                if not objects and date_pack is not None:
                    objects = [token for token in children if token.relation in date_pack.stanza.date_dependencies]
                    date_role = bool(objects)
                if not subjects:
                    diagnostics.append(StanzaSourceDiagnostic(root.start, root.end, "missing_explicit_subject"))
                    continue
                if not objects:
                    diagnostics.append(StanzaSourceDiagnostic(root.start, root.end, "missing_direct_object"))
                    continue
                if len(subjects) != 1 or len(objects) != 1:
                    diagnostics.append(StanzaSourceDiagnostic(root.start, root.end, "ambiguous_arguments"))
                    continue
                scope = self._subtree(root.id, tokens, predicate_ids - {root.id})
                clause_pack = self._source_clause_packs.get(language)
                visible = [token for token in scope if token.upos != "PUNCT" and not (
                    clause_pack is not None and token.relation in clause_pack.stanza.coordinator_dependencies
                    and token.lemma in clause_pack.stanza.coordinator_lemmas)]
                start = min(token.start for token in visible)
                end = max(token.end for token in visible)
                assertion = text[start:end]
                predicate = text[root.start:root.end]
                if text.count(assertion) != 1 or assertion.count(predicate) != 1:
                    diagnostics.append(StanzaSourceDiagnostic(root.start, root.end, "ambiguous_source_quote"))
                    continue
                selected_patterns = self._relational_noun_patterns.get(language, ())
                name_upos = frozenset(pos for pattern in selected_patterns for pos in pattern.name_component_upos)
                type_head_upos = frozenset(pos for pattern in selected_patterns for pos in pattern.type_head_upos)
                subject = self._mention(text, assertion, subjects[0], sentence, predicate_ids,
                                        name_upos=name_upos, type_head_upos=type_head_upos)
                obj = self._mention(text, assertion, objects[0], sentence, predicate_ids,
                                    name_upos=name_upos, type_head_upos=type_head_upos)
                if subject is None or obj is None or subject[0] == obj[0]:
                    diagnostics.append(StanzaSourceDiagnostic(root.start, root.end, "ambiguous_argument_span"))
                    continue
                object_value: ProviderEntityObject | ProviderLiteralObject = ProviderEntityObject(entity_ref=obj[1].local_id)
                object_mention = obj[1]
                if self._allow_source_bound_iso_dates:
                    from memorii.core.semantic_ingestion.source_literal_date_evidence import is_exact_iso_date

                    if is_exact_iso_date(object_mention.mention_quote):
                        object_value = ProviderLiteralObject(literal_type="date", canonical_value=object_mention.mention_quote)
                        object_mention = object_mention.model_copy(update={"proposed_type": None})
                if date_role and not isinstance(object_value, ProviderLiteralObject):
                    continue
                mentions.setdefault(subject[0], subject[1])
                mentions.setdefault(obj[0], object_mention)
                facts.append(ProviderFact(
                    local_id=f"fact:{root.start}:{root.end}:{subject[0][0]}:{obj[0][0]}",
                    predicate_id=predicate,
                    subject_entity_ref=subject[1].local_id,
                    object=object_value,
                    assertion_quote=assertion,
                    predicate_anchor_quote=predicate,
                    polarity="negative" if any(
                        {"Polarity=Neg", "PronType=Neg"} & token.features for token in scope
                    ) else "positive",
                    commitment="asserted",
                ))
                diagnostics.append(StanzaSourceDiagnostic(
                    root.start, root.end, "scope_requires_independent_qualification",
                ))
            patterns = self._relational_noun_patterns.get(language, ())
            if patterns:
                from memorii.core.semantic_ingestion.relational_noun_candidates import relational_noun_candidates

                for candidate in relational_noun_candidates(text=text, sentence=sentence, patterns=patterns):
                    assertion = text[slice(*candidate.assertion_span)]
                    anchor = text[slice(*candidate.predicate_span)]
                    endpoints = (candidate.subject_span, candidate.object_span)
                    if (text.count(assertion) != 1 or assertion.count(anchor) != 1
                            or any(assertion.count(text[slice(*span)]) != 1 for span in endpoints)):
                        continue
                    for span, hint in zip(endpoints, (candidate.subject_type_hint, candidate.object_type_hint), strict=True):
                        if span not in mentions:
                            labels = {name.label for name in sentence.names
                                      if (name.start, name.end) == span and name.label}
                            mentions[span] = ProviderMention(
                                local_id=f"mention:{span[0]}:{span[1]}", mention_quote=text[slice(*span)],
                                mention_context_quote=assertion,
                                proposed_type=next(iter(labels)) if len(labels) == 1 else hint if not labels else None,
                            )
                    facts.append(ProviderFact(
                        local_id=(f"relational:{candidate.predicate_span[0]}:{candidate.predicate_span[1]}:"
                                  f"{endpoints[0][0]}:{endpoints[1][0]}"),
                        predicate_id=candidate.predicate, subject_entity_ref=mentions[endpoints[0]].local_id,
                        object=ProviderEntityObject(entity_ref=mentions[endpoints[1]].local_id),
                        assertion_quote=assertion, predicate_anchor_quote=anchor,
                        polarity="positive", commitment="asserted",
                    ))
                    diagnostics.append(StanzaSourceDiagnostic(
                        *candidate.predicate_span, "scope_requires_independent_qualification",
                    ))
        nominal_provider = self._nominal_candidate_providers.get(language)
        if nominal_provider is not None:
            for fact in tuple(facts):
                if not isinstance(fact.object, ProviderEntityObject):
                    continue
                anchors = tuple(token for sentence in syntax for token in sentence.tokens
                                if token.upos == "VERB"
                                and text[token.start:token.end] == fact.predicate_anchor_quote
                                and fact.assertion_quote.count(text[token.start:token.end]) == 1)
                if len(anchors) != 1 or not anchors[0].lemma:
                    continue
                from memorii.core.semantic_ingestion.nominal_role_resources import NominalCandidateLimitExceeded

                try:
                    nominal_candidates = nominal_provider(anchors[0].lemma)
                except NominalCandidateLimitExceeded:
                    diagnostics.append(StanzaSourceDiagnostic(
                        anchors[0].start, anchors[0].end, "nominal_candidate_limit_exceeded"))
                    logger.warning("nominal_candidate_limit_exceeded", extra={
                        "anchor_start": anchors[0].start, "anchor_end": anchors[0].end})
                    continue
                for nominal in nominal_candidates:
                    if nominal.role not in {"subject", "object"} or not nominal.label.strip():
                        continue
                    reversed_roles = nominal.role == "subject"
                    subject_ref = fact.object.entity_ref if reversed_roles else fact.subject_entity_ref
                    object_ref = fact.subject_entity_ref if reversed_roles else fact.object.entity_ref
                    identifier = sha256((nominal.label + "\0" + nominal.role).encode()).hexdigest()[:16]
                    facts.append(ProviderFact(
                        local_id=f"{fact.local_id}:nominal:{identifier}", predicate_id=nominal.label,
                        subject_entity_ref=subject_ref, object=ProviderEntityObject(entity_ref=object_ref),
                        assertion_quote=fact.assertion_quote, predicate_anchor_quote=fact.predicate_anchor_quote,
                        polarity=fact.polarity, commitment=fact.commitment,
                        attributed_to_entity_ref=fact.attributed_to_entity_ref,
                        temporal_qualifier_quotes=fact.temporal_qualifier_quotes,
                    ))
        proposal = ProviderSemanticProposal(
            mentions=tuple(mentions.values()), facts=tuple(facts), abstained=not facts,
        )
        return UnverifiedStanzaSourceProposal(
            language=language, source_text=text, proposal=proposal, syntax=syntax, diagnostics=tuple(diagnostics),
        )

    @staticmethod
    def _validate_offsets(text: str, sentence: SyntaxSentence) -> None:
        token_ids = {token.id for token in sentence.tokens}
        if len(token_ids) != len(sentence.tokens) or any(
            token.id <= 0 or not 0 <= token.start < token.end <= len(text)
            or token.head not in token_ids | {0}
            for token in sentence.tokens
        ) or any(not 0 <= name.start < name.end <= len(text) for name in sentence.names):
            raise ValueError("Stanza analysis is not bound to the supplied source")
        by_id = {token.id: token for token in sentence.tokens}
        for token in sentence.tokens:
            seen = set()
            current = token.id
            while current:
                if current in seen:
                    raise ValueError("Stanza dependency analysis contains a cycle")
                seen.add(current)
                current = by_id[current].head

    @staticmethod
    def _subtree(root_id: int, tokens: tuple[SyntaxToken, ...], excluded: set[int]) -> tuple[SyntaxToken, ...]:
        by_head: dict[int, list[SyntaxToken]] = {}
        for token in tokens:
            by_head.setdefault(token.head, []).append(token)
        pending = [root_id]
        selected = []
        by_id = {token.id: token for token in tokens}
        while pending:
            current = pending.pop()
            selected.append(by_id[current])
            pending.extend(child.id for child in by_head.get(current, ()) if child.id not in excluded)
        return tuple(sorted(selected, key=lambda token: token.start))

    @staticmethod
    def _mention(
        text: str, assertion: str, token: SyntaxToken, sentence: SyntaxSentence, predicate_ids: set[int],
        *, name_upos: frozenset[str] = frozenset(), type_head_upos: frozenset[str] = frozenset(),
    ) -> tuple[tuple[int, int], ProviderMention] | None:
        subtree = StanzaSourceProposalExtractor._subtree(token.id, sentence.tokens, predicate_ids)
        visible = [item for item in subtree if item.upos != "PUNCT"]
        if not visible:
            return None
        start = min(item.start for item in visible)
        end = max(item.end for item in visible)
        selected = {item.id for item in visible}
        if any(item.upos != "PUNCT" and start <= item.start < end and item.id not in selected
               for item in sentence.tokens):
            return None
        if name_upos:
            from memorii.core.semantic_ingestion.relational_noun_candidates import source_argument_name_span

            selected_span = source_argument_name_span(text=text, sentence=sentence, head=token,
                excluded=frozenset(predicate_ids), name_upos=name_upos)
            if selected_span is None:
                return None
            if selected_span != (token.start, token.end) or token.upos in name_upos:
                start, end = selected_span
        names = [name for name in sentence.names if (name.start, name.end) == (start, end)]
        if len(names) > 1:
            return None
        label = names[0].label if names else (
            text[token.start:token.end].casefold()
            if token.upos in type_head_upos and (token.start, token.end) != (start, end) else None
        )
        quote = text[start:end]
        if assertion.count(quote) != 1:
            return None
        return (start, end), ProviderMention(
            local_id=f"mention:{start}:{end}", mention_quote=quote,
            mention_context_quote=assertion, proposed_type=label,
        )


@dataclass(frozen=True)
class QualifiedStanzaSourceRecoveryCandidate:
    """An explicitly qualified result satisfying the installed recovery protocol."""

    proposal: ProviderSemanticProposal
    artifact_bytes: bytes
    analyzer_manifest_digest: str


class StanzaSourceRecovery:
    """Make a local candidate only after a caller-selected independent qualifier.

    This class is not itself an authorization or semantic verifier. Production
    composition must bind a real independent qualifier and the exact analyzer
    manifest to the active capability before selecting this recovery callback.
    """

    def __init__(
        self,
        *,
        extractor: StanzaSourceProposalExtractor,
        analyzer_manifest_digest: str,
        qualify: Callable[[BootstrapSemanticProposalRequestV3, UnverifiedStanzaSourceProposal], ProviderSemanticProposal | None],
        diagnostic_sink: Callable[[tuple[StanzaSourceDiagnostic, ...]], None] | None = None,
        refine_candidate: Callable[[BootstrapSemanticProposalRequestV3, UnverifiedStanzaSourceProposal],
                                   UnverifiedStanzaSourceProposal] | None = None,
        augment_candidate: Callable[[BootstrapSemanticProposalRequestV3, UnverifiedStanzaSourceProposal],
                                    UnverifiedStanzaSourceProposal] | None = None,
    ) -> None:
        if re.fullmatch(r"[0-9a-f]{64}", analyzer_manifest_digest) is None:
            raise ValueError("analyzer manifest digest is invalid")
        self._extractor = extractor
        self._analyzer_manifest_digest = analyzer_manifest_digest
        self._qualify = qualify
        self._diagnostic_sink = diagnostic_sink
        self._refine_candidate = refine_candidate
        self._augment_candidate = augment_candidate

    def recover(self, request: BootstrapSemanticProposalRequestV3) -> QualifiedStanzaSourceRecoveryCandidate | None:
        text = owned_segment_text(request)
        route = request.segment.bootstrap_projection.bootstrap_route
        from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute

        language = route.selected_language if isinstance(route, BootstrapDetectedSegmentLanguageRoute) else route.declared_language
        candidate = self._extractor.extract(
            text=text, language=language, model_sentence_request=request,
        )
        if self._diagnostic_sink is not None:
            self._diagnostic_sink(candidate.diagnostics)
        if self._augment_candidate is not None:
            augmented = self._augment_candidate(request, candidate)
            if (not isinstance(augmented, UnverifiedStanzaSourceProposal)
                    or augmented.source_text != candidate.source_text or augmented.language != candidate.language
                    or augmented.syntax != candidate.syntax or augmented.diagnostics != candidate.diagnostics):
                raise ValueError("source candidate augmentation changed source analysis")
            proposed = ProviderSemanticProposal.model_validate(augmented.proposal.model_dump(mode="python"))
            original = candidate.proposal
            if (proposed.mentions[:len(original.mentions)] != original.mentions
                    or proposed.facts[:len(original.facts)] != original.facts
                    or proposed.corrections != original.corrections or proposed.retractions != original.retractions
                    or proposed.action_states != original.action_states
                    or proposed.identity_operations != original.identity_operations):
                raise ValueError("source candidate augmentation changed existing operations")
            candidate = augmented
        if candidate.proposal.abstained:
            return None
        if self._refine_candidate is not None:
            refined = self._refine_candidate(request, candidate)
            if (not isinstance(refined, UnverifiedStanzaSourceProposal)
                    or refined.source_text != candidate.source_text or refined.language != candidate.language
                    or refined.syntax != candidate.syntax
                    or refined.proposal.model_dump(mode="python", exclude={"mentions"})
                    != candidate.proposal.model_dump(mode="python", exclude={"mentions"})
                    or tuple(item.local_id for item in refined.proposal.mentions)
                    != tuple(item.local_id for item in candidate.proposal.mentions)):
                raise ValueError("source name refinement cannot change source or proposed operations")
            candidate = refined
        qualified = self._qualify(request, candidate)
        if qualified is None or qualified.abstained:
            return None
        if (
            qualified.corrections or qualified.retractions or qualified.action_states or qualified.identity_operations
            or not qualified.facts
            or any(item not in candidate.proposal.facts for item in qualified.facts)
            or any(item not in candidate.proposal.mentions for item in qualified.mentions)
        ):
            raise ValueError("qualified recovery must be a subset of the source proposal")
        required = {
            mention_id for fact in qualified.facts
            for mention_id in (
                fact.subject_entity_ref,
                fact.object.entity_ref if isinstance(fact.object, ProviderEntityObject) else "",
                fact.attributed_to_entity_ref or "",
            ) if mention_id
        }
        if not required.issubset({mention.local_id for mention in qualified.mentions}):
            raise ValueError("qualified recovery is missing an endpoint mention")
        artifact = json.dumps({
            "schema": "memorii.semantic_ingestion.stanza_source_proposal.v1",
            "request_digest": request.request_digest,
            "analyzer_manifest_digest": self._analyzer_manifest_digest,
            "qualified_proposal": qualified.model_dump(mode="json"),
        }, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return QualifiedStanzaSourceRecoveryCandidate(
            proposal=qualified, artifact_bytes=artifact, analyzer_manifest_digest=self._analyzer_manifest_digest,
        )

"""Manifest-bound real analyzer lanes for a selected source-literal capability."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Any, Literal
from unicodedata import category

from memorii.core.memory_evolution.source_graph_parser import (
    NamedSpan,
    SyntaxSentence,
    SyntaxToken,
    stanza_document_syntax,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapLinguisticAnalysisRequestV3,
    BootstrapPredicateEventDetectionRequestV3,
    BootstrapPredicateLanePayloadV3,
    BootstrapTemporalLanePayloadV3,
    BootstrapTemporalResolutionRequestV3,
    DependencyArc,
    LinguisticAnalysis,
    LinguisticFeature,
    LinguisticToken,
    PredicateEventManifest,
    ProjectionTextSpan,
    SegmentLanguageResourceBinding,
    SegmentLocalTextSpan,
    SourceMention,
    SourceSpanReference,
    TemporalResolverManifest,
    contract_digest,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_lanes import CurrentBootstrapV3InstalledLanes
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.linguistic_adapters import (
    AnalyzerAssetManifest,
    LinguisticAdapterUnavailable,
    load_stanza_pipeline,
    verify_local_assets,
)
from memorii.core.semantic_ingestion.model_sentence_request import is_verified_model_sentence_request
from memorii.core.semantic_ingestion.source_literal_clause_analysis import (
    LiteralStructurePolicy,
    build_source_literal_clauses,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
    from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2
    from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SourceLiteralAnalyzerPack:
    """One independently enrolled local analyzer and its structural label policy."""

    manifest: AnalyzerAssetManifest
    asset_root: Path
    structure_policy: LiteralStructurePolicy
    model_path: str = "."
    stanza_package: str = "default_fast"


class SourceLiteralV3LaneSet:
    """Dispatch source-derived languages only to pairs in one verified selection."""

    def __init__(
        self, *, resource_policy: VerifiedBootstrapV3ResourcePolicy, selection: OpenGraphProfileSelectionV2,
        installation_id: str, bootstrap_sidecar_digest: str, asset_root: Path, detector_fingerprint: str,
    ) -> None:
        from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2

        if not isinstance(selection, OpenGraphProfileSelectionV2):
            raise ValueError("source-literal lanes require a V2 selection")
        if len(detector_fingerprint) != 64 or any(char not in "0123456789abcdef" for char in detector_fingerprint):
            raise ValueError("source-literal detector fingerprint is invalid")
        selection.verify_inputs(
            installation_id=installation_id, bootstrap_sidecar_digest=bootstrap_sidecar_digest,
            asset_root=asset_root,
        )
        self._selection = selection
        self._detector_fingerprint = detector_fingerprint
        self._asset_root = asset_root
        self._lanes = {
            pair.language: SourceLiteralV3Lanes(
                resource_policy=resource_policy, language=pair.language,
                stanza_pack=SourceLiteralAnalyzerPack(
                    manifest=pair.stanza.manifest(), asset_root=asset_root,
                    structure_policy=pair.stanza_structure.policy(),
                ),
                spacy_pack=SourceLiteralAnalyzerPack(
                    manifest=pair.spacy.manifest(), asset_root=asset_root,
                    structure_policy=pair.spacy_structure.policy(), model_path=pair.spacy.model_path,
                ),
            ) for pair in selection.language_pairs
        }
        capability = contract_digest(b"memorii.semantic-ingestion.open-graph-proposal-capability.v2", {
            "selection_digest": selection.selection_digest, "resource_policy_digest": resource_policy.policy_digest,
        })
        for language, lane in self._lanes.items():
            lane.proposal_capability_fingerprint = capability
            lane.predicate_manifest = PredicateEventManifest.create(
                language=language, predicate_lemmas=(), inflection_table_digest=selection.selection_digest,
                multi_token_forms=(),
            )
            lane.temporal_manifest = TemporalResolverManifest.create(
                binary_digest=selection.component_fingerprint, ruleset_version="open-source-literal-unresolved-v2",
                locale_map_digest=selection.selection_digest, timezone_policy_digest=selection.selection_digest,
                adapter_schema_digest=selection.selection_digest, supported_construction_families=(),
            )
        self.resource_policy_digest = resource_policy.policy_digest

    @property
    def selection(self) -> OpenGraphProfileSelectionV2:
        return self._selection

    @property
    def detector_fingerprint(self) -> str:
        return self._detector_fingerprint

    @property
    def asset_root(self) -> Path:
        return self._asset_root

    @property
    def first_lane(self) -> SourceLiteralV3Lanes:
        return next(iter(self._lanes.values()))

    def for_language(self, language: str) -> SourceLiteralV3Lanes:
        """Resolve an enrolled language while constructing its detected route."""
        try:
            return self._lanes[language]
        except KeyError as error:
            raise ValueError("language is not enrolled in the analyzer selection") from error

    @property
    def proposal_capability_fingerprint(self) -> str:
        return self.first_lane.proposal_capability_fingerprint

    def predicate(self, request: BootstrapPredicateEventDetectionRequestV3) -> BootstrapPredicateLanePayloadV3:
        return self.for_route(request.segment.bootstrap_projection.bootstrap_route).predicate(request)

    def temporal(self, request: BootstrapTemporalResolutionRequestV3) -> BootstrapTemporalLanePayloadV3:
        return self.for_route(request.segment.bootstrap_projection.bootstrap_route).temporal(request)

    def for_route(self, route: object) -> SourceLiteralV3Lanes:
        if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
            raise ValueError("detected route does not match the enrolled analyzer selection")
        route = BootstrapDetectedSegmentLanguageRoute.model_validate(route.model_dump(mode="python"))
        if (
            route.profile_selection_digest != self._selection.selection_digest
            or route.detector_fingerprint != self._detector_fingerprint
            or route.minimum_probability_ppm != self._selection.minimum_probability_ppm
            or route.minimum_margin_ppm != self._selection.minimum_margin_ppm
            or route.selected_language not in self._lanes
        ):
            raise ValueError("detected route does not match the enrolled analyzer selection")
        lane = self._lanes[route.selected_language]
        expected = SegmentLanguageResourceBinding.create(
            selected_language=route.selected_language,
            proposal_capability_fingerprint=lane.proposal_capability_fingerprint,
            stanza_analyzer_manifest_digest=lane.stanza_manifest.manifest_digest,
            spacy_analyzer_manifest_digest=lane.spacy_manifest.manifest_digest,
            predicate_event_manifest_digest=lane.predicate_manifest.manifest_digest,
            temporal_resolver_manifest_digest=lane.temporal_manifest.manifest_digest,
        )
        if route.manifest_route.resource_binding != expected:
            raise ValueError("detected route analyzer resources are substituted")
        return lane

    def stanza(self, request: BootstrapLinguisticAnalysisRequestV3) -> LinguisticAnalysis | None:
        return self.for_route(request.segment.bootstrap_projection.bootstrap_route).stanza(request)

    def spacy(self, request: BootstrapLinguisticAnalysisRequestV3) -> LinguisticAnalysis | None:
        return self.for_route(request.segment.bootstrap_projection.bootstrap_route).spacy(request)

    def stanza_with_raw(
        self, request: BootstrapLinguisticAnalysisRequestV3, *, selection_digest: str,
    ) -> tuple[LinguisticAnalysis | None, RawSourceAnalysisV1 | None]:
        return self.for_route(request.segment.bootstrap_projection.bootstrap_route).stanza_with_raw(
            request, selection_digest=selection_digest,
        )

    def spacy_with_raw(
        self, request: BootstrapLinguisticAnalysisRequestV3, *, selection_digest: str,
    ) -> tuple[LinguisticAnalysis | None, RawSourceAnalysisV1 | None]:
        return self.for_route(request.segment.bootstrap_projection.bootstrap_route).spacy_with_raw(
            request, selection_digest=selection_digest,
        )

    def require_named_entity_pipelines(
        self, *, stanza_request: BootstrapLinguisticAnalysisRequestV3,
        spacy_request: BootstrapLinguisticAnalysisRequestV3,
    ) -> None:
        """Warm and verify both selected NER pipelines before entering storage locks."""
        stanza = self.for_route(stanza_request.segment.bootstrap_projection.bootstrap_route)
        spacy = self.for_route(spacy_request.segment.bootstrap_projection.bootstrap_route)
        if stanza is not spacy:
            raise ValueError("NER requests must address one selected analyzer pair")
        stanza.require_named_entity_pipelines(stanza_request=stanza_request, spacy_request=spacy_request)


def _spacy_syntax(document: Any) -> tuple[SyntaxSentence, ...]:
    sentences = []
    for sentence in document.sents:
        visible = tuple(token for token in sentence if not token.text.isspace())
        if not visible:
            continue
        indices = {token.i: index for index, token in enumerate(visible, start=1)}
        tokens = []
        for token in visible:
            index = indices[token.i]
            if token.head.i == token.i:
                head = 0
            elif token.head.i in indices:
                head = indices[token.head.i]
            else:
                raise LinguisticAdapterUnavailable("spaCy dependency head is not a retained sentence token")
            tokens.append(SyntaxToken(
                id=index, head=head, relation="root" if head == 0 else token.dep_,
                lemma=(token.lemma_ or token.text).casefold(), upos=token.pos_,
                features=frozenset(str(token.morph).split("|")), start=token.idx, end=token.idx + len(token.text),
            ))
        names = tuple(NamedSpan(entity.start_char, entity.end_char, entity.label_)
                      for entity in getattr(sentence, "ents", ()))
        sentences.append(SyntaxSentence(tokens=tuple(tokens), names=names))
    return tuple(sentences)


class SourceLiteralV3Lanes(CurrentBootstrapV3InstalledLanes):
    """Use two real local model packs for one explicitly selected language.

    The existing predicate and temporal lanes remain unchanged; they are not
    evidence for open semantic meaning. The caller must enroll the supplied
    manifests, qualifier, and code identity before selecting this factory.
    """

    def __init__(
        self, *, resource_policy: VerifiedBootstrapV3ResourcePolicy, language: str,
        stanza_pack: SourceLiteralAnalyzerPack, spacy_pack: SourceLiteralAnalyzerPack,
    ) -> None:
        if (
            not language or stanza_pack.manifest.analyzer_kind != "stanza"
            or spacy_pack.manifest.analyzer_kind != "spacy"
            or language not in stanza_pack.manifest.supported_languages
            or language not in spacy_pack.manifest.supported_languages
            or stanza_pack.manifest.contract().analyzer_fingerprint == spacy_pack.manifest.contract().analyzer_fingerprint
        ):
            raise ValueError("two distinct manifest-bound analyzer packs are required")
        super().__init__(resource_policy=resource_policy)
        self._language = language
        self._packs = {"stanza": stanza_pack, "spacy": spacy_pack}
        self._pipelines: dict[str, Any] = {}
        self._pipeline_lock = Lock()
        self.stanza_manifest = stanza_pack.manifest.contract()
        self.spacy_manifest = spacy_pack.manifest.contract()

    @property
    def resource_policy_digest(self) -> str:
        """Resource policy bound to this selected lane factory."""
        return self._policy.policy_digest

    def stanza(self, request: BootstrapLinguisticAnalysisRequestV3) -> LinguisticAnalysis | None:
        return self._real_analysis(request, kind="stanza")

    def spacy(self, request: BootstrapLinguisticAnalysisRequestV3) -> LinguisticAnalysis | None:
        return self._real_analysis(request, kind="spacy")

    def stanza_with_raw(
        self, request: BootstrapLinguisticAnalysisRequestV3, *, selection_digest: str,
    ) -> tuple[LinguisticAnalysis | None, RawSourceAnalysisV1 | None]:
        return self._with_raw(request, kind="stanza", selection_digest=selection_digest)

    def spacy_with_raw(
        self, request: BootstrapLinguisticAnalysisRequestV3, *, selection_digest: str,
    ) -> tuple[LinguisticAnalysis | None, RawSourceAnalysisV1 | None]:
        return self._with_raw(request, kind="spacy", selection_digest=selection_digest)

    def require_named_entity_pipelines(
        self, *, stanza_request: BootstrapLinguisticAnalysisRequestV3,
        spacy_request: BootstrapLinguisticAnalysisRequestV3,
    ) -> None:
        """Verify selected NER declarations and loaded processors outside storage locks."""
        first, second = stanza_request.segment, spacy_request.segment
        if (first != second
                or stanza_request.analyzer_manifest != self.stanza_manifest
                or spacy_request.analyzer_manifest != self.spacy_manifest):
            raise ValueError("NER requests do not bind the same selected source and manifests")
        for pack in self._packs.values():
            if "ner" not in pack.manifest.processor_configuration:
                raise LinguisticAdapterUnavailable("selected analyzer manifest does not declare NER")
            verify_local_assets(manifest=pack.manifest, asset_root=pack.asset_root)
        presegmented = is_verified_model_sentence_request(stanza_request)
        with self._pipeline_lock:
            stanza = self._pipeline("stanza", presegmented_sentence=presegmented)
            spacy = self._pipeline("spacy")
            processors = getattr(stanza, "processors", None)
            if not isinstance(processors, dict) or processors.get("ner") is None:
                raise LinguisticAdapterUnavailable("selected Stanza pipeline has no enabled NER")
            if "ner" not in getattr(spacy, "pipe_names", ()) or "ner" in getattr(spacy, "disabled", ()):
                raise LinguisticAdapterUnavailable("selected spaCy pipeline has no enabled NER")

    def _with_raw(
        self, request: BootstrapLinguisticAnalysisRequestV3, *, kind: Literal["stanza", "spacy"],
        selection_digest: str,
    ) -> tuple[LinguisticAnalysis | None, RawSourceAnalysisV1 | None]:
        from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
        from memorii.core.semantic_ingestion.source_analysis_phase import phase_raw_analysis

        def capture() -> tuple[LinguisticAnalysis | None, LinguisticAnalysis | None]:
            captured: list[LinguisticAnalysis] = []
            literal = self._real_analysis(request, kind=kind, raw_receiver=captured.append)
            return literal, captured[0] if captured else None

        literal, raw_analysis = phase_raw_analysis(lane_owner=self, lane=kind, request=request, capture=capture)
        raw = (RawSourceAnalysisV1.create(lane=kind, selection_digest=selection_digest, analysis=raw_analysis)
               if raw_analysis is not None else None)
        return literal, raw

    def _pipeline(self, kind: str, *, presegmented_sentence: bool = False) -> Any:
        pack = self._packs[kind]
        cache_key = "stanza_model_sentence" if kind == "stanza" and presegmented_sentence else kind
        if cache_key not in self._pipelines:
            if kind == "stanza":
                pipeline = load_stanza_pipeline(
                    manifest=pack.manifest, asset_root=pack.asset_root, language=self._language,
                    package=pack.stanza_package, presegmented_sentence=presegmented_sentence,
                )
            else:
                verify_local_assets(manifest=pack.manifest, asset_root=pack.asset_root)
                root = pack.asset_root.resolve(strict=True)
                target = root.joinpath(pack.model_path).resolve(strict=True)
                if target != root and root not in target.parents:
                    raise LinguisticAdapterUnavailable("spaCy model path escaped its asset root")
                spacy = import_module("spacy")

                if spacy.__version__ != pack.manifest.library_version:
                    raise LinguisticAdapterUnavailable("spaCy version does not match its manifest")
                pipeline = spacy.load(str(target), exclude=[])
            self._pipelines[cache_key] = pipeline
        return self._pipelines[cache_key]

    def _real_analysis(
        self, request: BootstrapLinguisticAnalysisRequestV3, *, kind: str,
        raw_receiver: Callable[[LinguisticAnalysis], None] | None = None,
    ) -> LinguisticAnalysis | None:
        pack = self._packs[kind]
        expected = pack.manifest.contract()
        segment = request.segment
        route = segment.bootstrap_projection.bootstrap_route
        context = segment.context_text
        language = route.selected_language if isinstance(route, BootstrapDetectedSegmentLanguageRoute) else route.declared_language
        if request.analyzer_manifest != expected or language != self._language:
            raise ValueError("source-literal analyzer manifest or language is substituted")
        start = context.segment_local_span.start + route.unicode_scalar_start - context.projection_span.start
        end = context.segment_local_span.start + route.unicode_scalar_end - context.projection_span.start
        if not 0 <= start < end <= len(segment.segment_text):
            raise ValueError("analyzer child is outside retained source context")
        text = segment.segment_text[start:end]
        if sha256(text.encode("utf-8")).hexdigest() != route.raw_segment_digest:
            raise ValueError("analyzer child text does not match retained route")
        parent_text = segment.segment_text[context.segment_local_span.start:context.segment_local_span.end]
        if sha256(parent_text.encode("utf-8")).hexdigest() != context.projection_span.substring_digest:
            raise ValueError("analyzer parent text does not match retained context")
        model_sentence = is_verified_model_sentence_request(request)
        with self._pipeline_lock:
            document = self._pipeline(kind, presegmented_sentence=model_sentence and kind == "stanza")(text)
            sentences = tuple(stanza_document_syntax(document)) if kind == "stanza" else _spacy_syntax(document)
            noun_chunks = ()
            if kind == "spacy" and raw_receiver is not None:
                try:
                    noun_chunks = tuple(getattr(document, "noun_chunks", ()))
                except NotImplementedError:
                    logger.warning("source_literal_noun_chunks_unavailable", extra={"analyzer_kind": kind})
        if not sentences or not sentences[0].tokens:
            logger.warning("source_literal_analyzer_sentence_structure_unavailable", extra={"analyzer_kind": kind})
            return None
        multiple_trees = len(sentences) != 1
        if multiple_trees:
            logger.warning("source_literal_analyzer_sentence_structure_unavailable", extra={"analyzer_kind": kind})
        words = sentences[0].tokens
        tokens = []
        def source_span(local_start: int, local_end: int) -> SourceSpanReference:
            if not 0 <= local_start < local_end <= len(text):
                raise ValueError("analyzer span falls outside retained child")
            surface = text[local_start:local_end]
            digest = sha256(surface.encode("utf-8")).hexdigest()
            projected_start = route.unicode_scalar_start + local_start
            projected_end = route.unicode_scalar_start + local_end
            segment_start = context.segment_local_span.start + projected_start - context.projection_span.start
            segment_end = context.segment_local_span.start + projected_end - context.projection_span.start
            return SourceSpanReference.create(
                source_id=segment.source_id, projection_digest=context.projection_digest,
                projection_segment_id=context.projection_segment_id, retained_text_artifact=context.retained_text_artifact,
                projection_span=ProjectionTextSpan.create(
                    artifact=context.projection_span.artifact, start=projected_start, end=projected_end,
                    substring_digest=digest,
                ),
                segment_local_span=SegmentLocalTextSpan.create(
                    artifact=context.segment_local_span.artifact, start=segment_start, end=segment_end,
                    substring_digest=digest,
                ),
                text_mapping_proof=context.text_mapping_proof, source_reference=context.source_reference,
            )
        for index, word in enumerate(words):
            span = source_span(word.start, word.end)
            surface = text[word.start:word.end]
            features = []
            for value in word.features:
                if "=" in value:
                    name, value = value.split("=", 1)
                    features.append(LinguisticFeature.create(name=name, value=value))
            tokens.append(LinguisticToken.create(
                source_span=span, surface_text=surface, lemma=word.lemma, upos=word.upos, xpos=None,
                morphological_features=tuple(sorted(features, key=lambda item: (item.name, item.value, item.feature_digest))),
                sentence_index=0, word_index=index, syntactic_word_index=index, multi_word_token_span=None,
            ))
        by_id = {word.id: token for word, token in zip(words, tokens, strict=True)}
        if len(by_id) != len(words):
            raise ValueError("analyzer token identifiers are not unique")
        arcs = []
        for word, token in zip(words, tokens, strict=True):
            if word.head and word.head not in by_id:
                raise ValueError("analyzer dependency head is absent")
            arcs.append(DependencyArc.create(
                dependent_token_id=token.token_id,
                governor_token_id=by_id[word.head].token_id if word.head else None,
                relation=word.relation if word.head else "root", enhanced=False,
            ))
        mentions = []
        candidates: list[tuple[int, int, Literal["named_entity", "noun_phrase"], str | None, int | None]] = (
            [(name.start, name.end, "named_entity", name.label, None) for name in sentences[0].names]
            if raw_receiver is not None else []
        )
        candidates.extend((chunk.start_char, chunk.end_char, "noun_phrase", None, chunk.root.i)
                          for chunk in noun_chunks)
        for mention_start, mention_end, mention_kind, label, model_head in candidates:
            if not 0 <= mention_start < mention_end <= len(text):
                raise LinguisticAdapterUnavailable("analyzer mention leaves the retained source child")
            covered = tuple(word for word in words if mention_start <= word.start and word.end <= mention_end)
            if (not covered or covered[0].start != mention_start or covered[-1].end != mention_end
                    or any(word.start < mention_end and mention_start < word.end and word not in covered for word in words)):
                logger.warning("source_literal_mention_not_token_aligned", extra={"analyzer_kind": kind})
                continue
            ids = {word.id for word in covered}
            heads = tuple(word for word in covered if word.head not in ids)
            if len(heads) != 1:
                logger.warning("source_literal_mention_head_unavailable", extra={"analyzer_kind": kind})
                continue
            if model_head is not None:
                # spaCy's token i is document-global; whitespace was removed in
                # _spacy_syntax, so match the original token by exact offsets.
                root = document[model_head]
                if (heads[0].start, heads[0].end) != (root.idx, root.idx + len(root.text)):
                    logger.warning("source_literal_noun_head_disagreement", extra={"analyzer_kind": kind})
                    continue
            mentions.append(SourceMention.create(
                kind=mention_kind, source_span=source_span(mention_start, mention_end),
                token_ids=tuple(by_id[word.id].token_id for word in covered), head_token_id=by_id[heads[0].id].token_id,
                entity_label=label, coordination_group_id=None,
            ))
        mentions = sorted(mentions, key=lambda item: (item.source_span.reference_digest, item.kind, item.mention_digest))
        analysis = LinguisticAnalysis.create(
            source_id=segment.source_id, source_digest=segment.source_digest,
            preparation_fingerprint=segment.preparation_fingerprint, segment_id=segment.segment_id,
            segment_language_route_digest=route.route_digest, analyzer_manifest_digest=expected.manifest_digest,
            analyzer_fingerprint=expected.analyzer_fingerprint, language=self._language,
            tokens=tuple(tokens), mentions=(), clauses=(), dependencies=tuple(arcs),
            status="partial" if multiple_trees else "complete",
            diagnostics=("multiple_analyzer_trees_unavailable",) if multiple_trees else (),
        )
        if multiple_trees:
            return analysis
        child_is_parent = (route.unicode_scalar_start, route.unicode_scalar_end) == (
            context.projection_span.start, context.projection_span.end,
        )
        if not child_is_parent and any(
            char in "\"'`" or category(char) in {"Pi", "Pf"} for char in parent_text
        ):
            values = {name: getattr(analysis, name) for name in type(analysis).model_fields
                      if name not in {"analysis_digest", "status", "diagnostics"}}
            return LinguisticAnalysis.create(**values, status="partial", diagnostics=("outer_quotation_unverified",))
        if child_is_parent:
            child_context = context
        else:
            digest = sha256(text.encode("utf-8")).hexdigest()
            child_context = SourceSpanReference.create(
                source_id=context.source_id, projection_digest=context.projection_digest,
                projection_segment_id=context.projection_segment_id,
                retained_text_artifact=context.retained_text_artifact,
                projection_span=ProjectionTextSpan.create(
                    artifact=context.projection_span.artifact, start=route.unicode_scalar_start,
                    end=route.unicode_scalar_end, substring_digest=digest,
                ),
                segment_local_span=SegmentLocalTextSpan.create(
                    artifact=context.segment_local_span.artifact, start=start, end=end, substring_digest=digest,
                ),
                text_mapping_proof=context.text_mapping_proof, source_reference=context.source_reference,
            )
        if raw_receiver is not None:
            raw_values = {name: getattr(analysis, name) for name in type(analysis).model_fields
                          if name not in {"analysis_digest", "mentions"}}
            raw_receiver(LinguisticAnalysis.create(**raw_values, mentions=tuple(mentions)))
        return build_source_literal_clauses(
            analysis=analysis, context=child_context, source_text=text, policy=pack.structure_policy,
        )

"""Source-checked project assertion candidates from the offline Stanza lane."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from memorii.core.memory_evolution.models import ClaimValueType, SourceObservation
from memorii.core.memory_evolution.source_graph import (
    SourceGraphEntity,
    SourceGraphProposal,
    SourceGraphRelationship,
    SourceGraphSpan,
    extract_source_graph,
)
from memorii.core.memory_evolution.source_graph_parser import (
    SyntaxAnalyzer,
    SyntaxSentence,
    extract_parser_source_graph,
    project_predicate_terms,
    stanza_document_syntax,
)
from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3, ProviderSemanticProposal
from memorii.core.semantic_ingestion.linguistic_adapters import (
    AnalyzerAssetManifest,
    LinguisticAdapterUnavailable,
    load_stanza_pipeline,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import owned_segment_text
from memorii.core.semantic_ingestion.luna_stanza_profile import recovery_stanza_manifest_digest
from memorii.core.semantic_ingestion.project_assertions import (
    ProjectAssertionHint,
    ProjectAssertionHintResponse,
    ProjectAssertionProviderProposalAdapter,
)
from memorii.domain.enums import SourceModality, SourceType

logger = logging.getLogger(__name__)

_PROCESSORS = frozenset({"tokenize", "mwt", "pos", "lemma", "depparse", "ner"})
_SUPPORTED_PROJECT_RELATIONS = frozenset({"owner", "deadline"})


class _StanzaProjectAssertionArtifact(BaseModel):
    schema_id: Literal["memorii.semantic_ingestion.stanza_project_assertion_artifact"] = (
        "memorii.semantic_ingestion.stanza_project_assertion_artifact"
    )
    schema_version: Literal[1] = 1
    producer: Literal["stanza"] = "stanza"
    corroborator: Literal["deterministic_source_graph"] = "deterministic_source_graph"
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    analyzer_manifest_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    hints: ProjectAssertionHintResponse

    model_config = ConfigDict(extra="forbid", frozen=True)


@dataclass(frozen=True)
class StanzaProjectAssertionResult:
    """Locally authored proposal, with bytes distinct from any provider reply."""

    proposal: ProviderSemanticProposal
    artifact_bytes: bytes
    analyzer_manifest_digest: str
    syntax: tuple[SyntaxSentence, ...] = ()
    source_offset: int = 0


@dataclass(frozen=True)
class _Relation:
    edge: SourceGraphRelationship
    subject: SourceGraphEntity
    value: SourceGraphEntity


class StanzaProjectAssertionRecovery:
    """Emit only English project facts independently supported by both extractors."""

    def __init__(
        self,
        *,
        adapter: ProjectAssertionProviderProposalAdapter,
        analyze: SyntaxAnalyzer,
        analyzer_manifest_digest: str,
        supported_languages: tuple[str, ...] = ("en",),
    ) -> None:
        self._adapter = adapter
        self._analyze = analyze
        self.analyzer_manifest_digest = analyzer_manifest_digest
        self._supported_languages = supported_languages

    @property
    def supported_languages(self) -> tuple[str, ...]:
        """Languages whose local assets this recovery instance can load."""
        return self._supported_languages

    @classmethod
    def from_manifest(
        cls,
        *,
        adapter: ProjectAssertionProviderProposalAdapter,
        manifest: AnalyzerAssetManifest,
        asset_root: Path,
        spanish_manifest: AnalyzerAssetManifest | None = None,
        package: str = "default_fast",
    ) -> StanzaProjectAssertionRecovery:
        if (
            manifest.analyzer_kind != "stanza"
            or "en" not in manifest.supported_languages
            or frozenset(manifest.processor_configuration) != _PROCESSORS
            or not any(path == "resources.json" for path, _ in manifest.files)
            or not any(path.startswith("en/ner/") for path, _ in manifest.files)
            or package != "default_fast"
        ):
            raise LinguisticAdapterUnavailable("project recovery requires a manifest-bound English Stanza NER pipeline")
        if spanish_manifest is not None and (
            spanish_manifest.analyzer_kind != "stanza"
            or spanish_manifest.supported_languages != ("es",)
            or frozenset(spanish_manifest.processor_configuration) != _PROCESSORS
            or not any(path.startswith("es/ner/") for path, _ in spanish_manifest.files)
        ):
            raise LinguisticAdapterUnavailable("project recovery requires a manifest-bound Spanish Stanza NER pipeline")
        lock = Lock()
        pipelines = {}
        manifests = {"en": manifest}
        if spanish_manifest is not None:
            manifests["es"] = spanish_manifest

        def analyze(text: str, language: str) -> tuple[SyntaxSentence, ...]:
            with lock:
                if language not in manifests:
                    raise LinguisticAdapterUnavailable("Stanza language pack is unavailable")
                if language not in pipelines:
                    pipelines[language] = load_stanza_pipeline(
                        manifest=manifests[language], asset_root=asset_root, language=language, package=package,
                    )
                return tuple(stanza_document_syntax(pipelines[language](text)))

        return cls(
            adapter=adapter, analyze=analyze,
            analyzer_manifest_digest=recovery_stanza_manifest_digest(manifest, spanish_manifest),
            supported_languages=tuple(manifests),
        )

    def recover(self, request: BootstrapSemanticProposalRequestV3) -> StanzaProjectAssertionResult | None:
        observation = _admitted_observation(request)
        if observation is None or observation.language not in self._supported_languages:
            return None

        # The exact-match checker reads the source independently of Stanza.
        supported = _single_relation(extract_source_graph(observation))
        if (
            supported is None
            or not _covers_assertion(observation.text, supported.edge.evidence)
            or not _supports_catalog_predicate(request, supported.edge.predicate)
        ):
            return None
        try:
            syntax = tuple(self._analyze(observation.text, observation.language))
            parsed = extract_parser_source_graph(observation, lambda _text, _language: syntax)
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            logger.warning("stanza_project_assertion_recovery_unavailable: %s", type(exc).__name__)
            return None

        if _single_relation(parsed) != supported:
            return None
        try:
            hint = _quote_hint(observation.text, supported, syntax, observation.language)
            if hint is None:
                return None
            response = ProjectAssertionHintResponse(abstained=False, candidates=(hint,))
        except ValidationError:
            return None
        proposal, failure = self._adapter.assess_response(request=request, response_text=response.model_dump_json())
        if failure is not None or proposal is None or proposal.abstained:
            return None
        artifact = _StanzaProjectAssertionArtifact(
            request_digest=request.request_digest,
            analyzer_manifest_digest=self.analyzer_manifest_digest,
            hints=response,
        )
        return StanzaProjectAssertionResult(
            proposal=proposal,
            artifact_bytes=artifact.model_dump_json().encode("utf-8"),
            analyzer_manifest_digest=self.analyzer_manifest_digest,
            syntax=syntax,
            source_offset=request.segment.bootstrap_projection.bootstrap_route.unicode_scalar_start,
        )


def _admitted_observation(request: BootstrapSemanticProposalRequestV3) -> SourceObservation | None:
    segment = request.segment
    governance = segment.segment_governance
    admission = segment.message_admission_identity
    context = segment.context_text.segment_local_span
    route = segment.bootstrap_projection.bootstrap_route
    try:
        text = owned_segment_text(request)
    except ValueError:
        return None
    if (
        route.declared_language not in {"en", "es"}
        or governance.modality is not SourceModality.ASSERTION
        or governance.egress_disposition != "allow_verbatim"
        or request.provider_egress_decision_digest != governance.provider_egress_decision_digest
        or admission is None
        or admission.segment_governance_binding_digest != governance.binding_digest
        or not 0 < len(text) <= 4096
        or context.start < 0
    ):
        return None
    digest = sha256(text.encode("utf-8")).hexdigest()
    if digest != route.raw_segment_digest:
        return None
    return SourceObservation(
        source_id=segment.source_id, text=text, source_type=SourceType.USER, language=route.declared_language,
        modality=governance.modality, source_digest=segment.source_digest,
    )


def _single_relation(graph: SourceGraphProposal) -> _Relation | None:
    if len(graph.relationships) != 1:
        return None
    edge, = graph.relationships
    if edge.predicate not in _SUPPORTED_PROJECT_RELATIONS:
        return None
    entities = {entity.id: entity for entity in graph.entities}
    return _Relation(edge=edge, subject=entities[edge.subject_id], value=entities[edge.object_id])


def _covers_assertion(text: str, span: SourceGraphSpan) -> bool:
    if "\n" in text or "\r" in text or any(mark in text for mark in ('"', "“", "”", "‘", "«", "»", "`")):
        return False
    start = len(text) - len(text.lstrip(" \t"))
    end = len(text.rstrip(" \t").removesuffix("."))
    return (span.start, span.end) == (start, end) and _is_verbatim(text, span)


def _supports_catalog_predicate(request: BootstrapSemanticProposalRequestV3, predicate: str) -> bool:
    value_kind = "entity" if predicate == "owner" else "literal"
    literal_type = None if predicate == "owner" else ClaimValueType.DATE
    rows = [row for row in request.predicate_catalog.predicates if row.predicate_id == f"project_{predicate}"]
    return len(rows) == 1 and (
        rows[0].subject_value_kind,
        rows[0].object_value_kind,
        rows[0].object_literal_type,
        rows[0].supported_commitments,
    ) == ("entity", value_kind, literal_type, ("asserted",))


def _quote_hint(
    text: str, relation: _Relation, syntax: tuple[SyntaxSentence, ...], language: str,
) -> ProjectAssertionHint | None:
    edge, subject, value = relation.edge, relation.subject, relation.value
    quote = edge.evidence
    if (
        subject.type != "project"
        or (edge.predicate == "owner" and value.type != "person")
        or (edge.predicate == "deadline" and (value.type != "time_expression" or not _iso_date(value.mention.text)))
        or not all(_is_verbatim(text, span) for span in (subject.mention, value.mention))
        or _overlaps((subject.mention.start, subject.mention.end), value.mention)
    ):
        return None
    anchors = {
        (token.start, token.end)
        for sentence in syntax
        for token in sentence.tokens
        if quote.start <= token.start < token.end <= quote.end
        and (
            token.lemma in project_predicate_terms(language, edge.predicate)
            or text[token.start:token.end].casefold() in project_predicate_terms(language, edge.predicate)
        )
        and not any(_overlaps((token.start, token.end), span) for span in (subject.mention, value.mention))
    }
    if len(anchors) != 1:
        return None
    start, end = next(iter(anchors))
    return ProjectAssertionHint(
        predicate_id=f"project_{edge.predicate}", assertion_quote=quote.text, subject_quote=subject.mention.text,
        predicate_anchor_quote=text[start:end], value_quote=value.mention.text,
    )


def _is_verbatim(text: str, span: SourceGraphSpan) -> bool:
    return 0 <= span.start < span.end <= len(text) and text[span.start:span.end] == span.text


def _overlaps(offsets: tuple[int, int], span: SourceGraphSpan) -> bool:
    return offsets[0] < span.end and span.start < offsets[1]


def _iso_date(value: str) -> bool:
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False

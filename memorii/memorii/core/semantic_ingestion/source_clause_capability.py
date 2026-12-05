"""Explicit selection and raw analyzer capture for coordinated clauses."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from importlib.resources import files
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    BootstrapSemanticProposalRequestV3,
    PreparedSource,
    _ContentAddressedContract,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_clause_evidence import (
    SourceClauseEvidenceV1,
    SourceClausePackV1,
    qualify_source_clause,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection


def source_clause_component_fingerprint() -> str:
    root = files("memorii.core.semantic_ingestion")
    digest = sha256(b"memorii.semantic-ingestion.source-clause-components.v1\0")
    for name in ("detected_luna_stanza_recovery.py", "detected_stanza_qualification.py", "source_clause_evidence.py",
                 "source_clause_capability.py", "source_clause_overlay.py", "source_clause_rederivation.py",
                 "source_literal_analyzer_replay.py", "source_normalization_stage.py", "stanza_source_proposals.py"):
        digest.update(len(name).to_bytes(4, "big"))
        digest.update(name.encode("utf-8"))
        digest.update(sha256(root.joinpath(name).read_bytes()).digest())
    return digest.hexdigest()


class SourceClauseSelectionV1(_ContentAddressedContract):
    schema_version: Literal[1]
    base_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    component_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    language_packs: tuple[SourceClausePackV1, ...] = Field(min_length=1)
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-clause-selection.v1"
    _digest_field = "selection_digest"

    @classmethod
    def create(cls, **values: object) -> SourceClauseSelectionV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def languages(self) -> Self:
        names = tuple(pack.language for pack in self.language_packs)
        if names != tuple(sorted(set(names))):
            raise ValueError("clause packs must have distinct ordered language tags")
        return self

    def verify_base(self, base: str) -> None:
        checked = type(self).model_validate(self.model_dump(mode="python"))
        if checked.base_selection_digest != base or checked.component_fingerprint != source_clause_component_fingerprint():
            raise ValueError("clause selection differs from the installed base or code")


@dataclass(frozen=True)
class SourceClauseContextV1:
    selection: MentionAnalyzerSelection
    bundle: RawAnalysisBundleV1
    pack: SourceClausePackV1

    def qualify(self, *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
                lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
                source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4) -> SourceClauseEvidenceV1 | None:
        return qualify_source_clause(fact=fact, proposal=proposal, lane_results=lane_results, source=source,
                                     selection=self.selection, bundle=self.bundle, pack=self.pack)


class EnrolledSourceClauseCapability:
    def __init__(self, *, lanes: SourceLiteralV3LaneSet, selection: SourceClauseSelectionV1,
                 is_current: Callable[[], bool]) -> None:
        if not isinstance(lanes, SourceLiteralV3LaneSet) or not isinstance(selection, SourceClauseSelectionV1):
            raise ValueError("clause capability requires selected analyzers")
        selection.verify_base(lanes.selection.selection_digest)
        if (not {pack.language for pack in selection.language_packs}.issubset(
                {pair.language for pair in lanes.selection.language_pairs}) or not is_current()):
            raise ValueError("clause language packs differ from the selected profile")
        self.lanes, self.selection, self._is_current = lanes, selection, is_current

    def is_current(self) -> bool:
        if not self._is_current():
            return False
        try:
            self.selection.verify_base(self.lanes.selection.selection_digest)
        except (OSError, ValueError):
            return False
        return self._is_current()

    def capture(self, *, request: BootstrapSemanticProposalRequestV3,
                material: CurrentBootstrapV3Materialization) -> SourceClauseContextV1 | None:
        if not self.is_current() or request not in material.runtime_authority.proposal_requests:
            return None
        route = request.segment.bootstrap_projection.bootstrap_route
        if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
            return None
        self.lanes.for_route(route)
        packs = tuple(pack for pack in self.selection.language_packs if pack.language == route.selected_language)
        if len(packs) != 1:
            return None
        first, stanza = self.lanes.stanza_with_raw(material.linguistic_request(request, "stanza"),
                                                   selection_digest=self.selection.selection_digest)
        second, spacy = self.lanes.spacy_with_raw(material.linguistic_request(request, "spacy"),
                                                  selection_digest=self.selection.selection_digest)
        if first is None or second is None or stanza is None or spacy is None or not self.is_current():
            return None
        selected = MentionAnalyzerSelection.create(capability_digest=self.selection.selection_digest,
            source_id=request.segment.source_id, source_digest=request.segment.source_digest,
            preparation_fingerprint=request.segment.preparation_fingerprint, segment_id=request.segment.segment_id,
            language_route_digest=route.route_digest, stanza_manifest_digest=stanza.analysis.analyzer_manifest_digest,
            stanza_fingerprint=stanza.analysis.analyzer_fingerprint, spacy_manifest_digest=spacy.analysis.analyzer_manifest_digest,
            spacy_fingerprint=spacy.analysis.analyzer_fingerprint)
        bundle = RawAnalysisBundleV1.create(selection_digest=self.selection.selection_digest,
            source_id=request.segment.source_id, source_digest=request.segment.source_digest,
            preparation_fingerprint=request.segment.preparation_fingerprint, segment_id=request.segment.segment_id,
            stanza=stanza, spacy=spacy)
        return SourceClauseContextV1(selection=selected, bundle=bundle, pack=packs[0])

"""Explicit opt-in selected noun/date source evidence."""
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
    BootstrapProposalEvidenceItemV3,
    BootstrapProposalFactV3,
    BootstrapSemanticProposalRequestV3,
    PreparedSource,
    _ContentAddressedContract,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection
from memorii.core.semantic_ingestion.source_nominal_date_observation import (
    NominalDateEvidenceV1,
    NominalDatePackV1,
    qualify_source_nominal_date_fact,
)


def source_nominal_date_component_fingerprint() -> str:
    root = files("memorii.core.semantic_ingestion")
    digest = sha256(b"memorii.semantic-ingestion.source-nominal-date-components.v1\0")
    for name in ("nominal_role_profile.py", "raw_analysis_capture.py", "relational_noun_candidates.py",
                 "relational_noun_qualification.py", "source_literal_analyzer_replay.py",
                 "source_nominal_date_observation.py", "source_nominal_date_capability.py",
                 "source_nominal_date_publication.py", "source_nominal_date_rederivation.py"):
        digest.update(len(name).to_bytes(4, "big"))
        digest.update(name.encode("utf-8"))
        digest.update(sha256(root.joinpath(name).read_bytes()).digest())
    return digest.hexdigest()


class SourceNominalDateSelectionV1(_ContentAddressedContract):
    schema_version: Literal[1]
    base_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    component_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    language_packs: tuple[NominalDatePackV1, ...] = Field(min_length=1)
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-nominal-date-selection.v1"
    _digest_field = "selection_digest"

    @classmethod
    def create(cls, **values: object) -> Self:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _languages(self) -> Self:
        names = tuple(pack.language for pack in self.language_packs)
        if names != tuple(sorted(set(names))):
            raise ValueError("nominal date packs require distinct sorted languages")
        return self

    def verify_base(self, base: str) -> None:
        checked = type(self).model_validate(self.model_dump(mode="python"))
        if checked.base_selection_digest != base or checked.component_fingerprint != source_nominal_date_component_fingerprint():
            raise ValueError("nominal date selection differs from the installed base or code")


@dataclass(frozen=True)
class SourceNominalDateContextV1:
    selection: MentionAnalyzerSelection
    bundle: RawAnalysisBundleV1
    pack: NominalDatePackV1

    def qualify(self, *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
                lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
                source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4) -> NominalDateEvidenceV1 | None:
        if (fact.object.kind != "literal" or self.selection.capability_digest != self.bundle.selection_digest
                or (self.selection.source_id, self.selection.source_digest, self.selection.preparation_fingerprint,
                    self.selection.segment_id) != (self.bundle.source_id, self.bundle.source_digest,
                    self.bundle.preparation_fingerprint, self.bundle.segment_id)
                or (self.selection.stanza_manifest_digest, self.selection.stanza_fingerprint,
                    self.selection.spacy_manifest_digest, self.selection.spacy_fingerprint,
                    self.selection.language_route_digest) != (
                    self.bundle.stanza.analysis.analyzer_manifest_digest, self.bundle.stanza.analysis.analyzer_fingerprint,
                    self.bundle.spacy.analysis.analyzer_manifest_digest, self.bundle.spacy.analysis.analyzer_fingerprint,
                    self.bundle.stanza.analysis.segment_language_route_digest)
                or self.bundle.spacy.analysis.segment_language_route_digest != self.selection.language_route_digest):
            return None
        matches = tuple(item for item in proposal.mentions if item.mention_quote == fact.object.value.canonical_value
                        and fact.assertion.span.projection_span.start <= item.mention_span.projection_span.start
                        and item.mention_span.projection_span.end <= fact.assertion.span.projection_span.end)
        if len(matches) != 1:
            return None
        mention, = matches
        return qualify_source_nominal_date_fact(source=source, bundle=self.bundle, pack=self.pack,
            lane_results=lane_results, proposal=proposal, fact=fact,
            literal_evidence=BootstrapProposalEvidenceItemV3.create(span=mention.mention_span, quote=mention.mention_quote))


class EnrolledSourceNominalDateCapability:
    def __init__(self, *, lanes: SourceLiteralV3LaneSet, selection: SourceNominalDateSelectionV1,
                 is_current: Callable[[], bool]) -> None:
        if not isinstance(lanes, SourceLiteralV3LaneSet) or not isinstance(selection, SourceNominalDateSelectionV1):
            raise ValueError("nominal date capability requires selected analyzers")
        selection.verify_base(lanes.selection.selection_digest)
        if (not {pack.language for pack in selection.language_packs}.issubset(
                {pair.language for pair in lanes.selection.language_pairs}) or not is_current()):
            raise ValueError("nominal date packs differ from the current source profile")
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
                material: CurrentBootstrapV3Materialization) -> SourceNominalDateContextV1 | None:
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
        chosen = MentionAnalyzerSelection.create(capability_digest=self.selection.selection_digest,
            source_id=request.segment.source_id, source_digest=request.segment.source_digest,
            preparation_fingerprint=request.segment.preparation_fingerprint, segment_id=request.segment.segment_id,
            language_route_digest=route.route_digest, stanza_manifest_digest=stanza.analysis.analyzer_manifest_digest,
            stanza_fingerprint=stanza.analysis.analyzer_fingerprint, spacy_manifest_digest=spacy.analysis.analyzer_manifest_digest,
            spacy_fingerprint=spacy.analysis.analyzer_fingerprint)
        bundle = RawAnalysisBundleV1.create(selection_digest=self.selection.selection_digest,
            source_id=request.segment.source_id, source_digest=request.segment.source_digest,
            preparation_fingerprint=request.segment.preparation_fingerprint, segment_id=request.segment.segment_id,
            stanza=stanza, spacy=spacy)
        return SourceNominalDateContextV1(selection=chosen, bundle=bundle, pack=packs[0])

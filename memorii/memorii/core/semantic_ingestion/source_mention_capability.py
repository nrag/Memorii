"""Opt-in source mention capture using the enrolled language analyzers.

Capture produces source observations only. Publication still requires the
selected proposal, scoped admission, an atomic writer, and replay validation.
"""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
from importlib.resources import files
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3, _ContentAddressedContract
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
from memorii.core.semantic_ingestion.source_mention_observation import (
    MentionAnalyzerSelection,
    SourceMentionObservationResult,
    observe_source_mentions,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2


def source_mention_component_fingerprint() -> str:
    root = files("memorii.core.semantic_ingestion")
    digest = sha256(b"memorii.semantic-ingestion.source-mention-components.v1\0")
    for name in ("detected_mention_qualification.py", "raw_analysis_capture.py", "source_mention_capability.py",
                 "source_mention_observation.py", "source_mention_publication.py", "source_mention_records.py",
                 "source_mention_read.py", "source_mention_rederivation.py", "source_selected_capture.py",
                 "source_syntax_observation.py"):
        digest.update(len(name).to_bytes(4, "big"))
        digest.update(name.encode("utf-8"))
        digest.update(sha256(root.joinpath(name).read_bytes()).digest())
    return digest.hexdigest()


class SourceMentionCapabilitySelection(_ContentAddressedContract):
    """Bind mention behavior to the installed open profile and implementation."""

    schema_version: Literal[1]
    base_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    component_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-mention-capability.v1"
    _digest_field = "selection_digest"

    @classmethod
    def create(cls, **values: object) -> SourceMentionCapabilitySelection:
        return super().create(schema_version=1, **values)

    def verify_inputs(self, *, lanes: SourceLiteralV3LaneSet) -> None:
        selected = type(self).model_validate(self.model_dump(mode="python"))
        if (selected.base_selection_digest != lanes.selection.selection_digest
                or selected.component_fingerprint != source_mention_component_fingerprint()):
            raise ValueError("mention capability does not bind selected base and code")

    def verify_base(self, *, base: OpenGraphProfileSelectionV2) -> None:
        selected = type(self).model_validate(self.model_dump(mode="python"))
        if (selected.base_selection_digest != base.selection_digest
                or selected.component_fingerprint != source_mention_component_fingerprint()):
            raise ValueError("mention capability does not bind selected base and code")


class SourceMentionLabelMappingV1(BaseModel):
    raw_label: str = Field(min_length=1)
    suggested_type: str = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class SourceMentionLabelPackV1(BaseModel):
    """Caller-supplied model metadata; mapped types remain suggestions."""
    language: str = Field(min_length=1)
    stanza_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    labels: tuple[SourceMentionLabelMappingV1, ...] = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _labels(self):
        names = tuple(item.raw_label for item in self.labels)
        if names != tuple(sorted(set(names))):
            raise ValueError("mention model labels must be distinct and sorted")
        return self


class SourceMentionCapabilitySelectionV2(SourceMentionCapabilitySelection):
    """Opt-in Stanza-first, source-tagged suggestions with an explicit model map."""
    schema_version: Literal[2]
    language_packs: tuple[SourceMentionLabelPackV1, ...] = Field(min_length=1)
    _digest_domain = b"memorii.semantic-ingestion.source-mention-capability.v2"

    @classmethod
    def create(cls, **values: object) -> SourceMentionCapabilitySelectionV2:
        return super(SourceMentionCapabilitySelection, cls).create(schema_version=2, **values)

    @model_validator(mode="after")
    def _languages(self):
        languages = tuple(pack.language for pack in self.language_packs)
        if languages != tuple(sorted(set(languages))):
            raise ValueError("mention mapping languages must be distinct and sorted")
        return self

    def verify_base(self, *, base: OpenGraphProfileSelectionV2) -> None:
        super().verify_base(base=base)
        self._verify_packs(base)

    def verify_inputs(self, *, lanes: SourceLiteralV3LaneSet) -> None:
        super().verify_inputs(lanes=lanes)
        self._verify_packs(lanes.selection)

    def _verify_packs(self, base: OpenGraphProfileSelectionV2) -> None:
        for pack in self.language_packs:
            pair = next((item for item in base.language_pairs if item.language == pack.language), None)
            if pair is None or pair.stanza.manifest().contract().analyzer_fingerprint != pack.stanza_fingerprint:
                raise ValueError("mention mapping does not bind the selected Stanza model")


class EnrolledSourceMentionCapability:
    """Capture selected source analyzers without granting publication authority."""

    def __init__(self, *, lanes: SourceLiteralV3LaneSet, selection: SourceMentionCapabilitySelection,
                 is_current: Callable[[], bool]) -> None:
        if (not isinstance(lanes, SourceLiteralV3LaneSet)
                or not isinstance(selection, SourceMentionCapabilitySelection) or not is_current()):
            raise ValueError("mention capability selection is unavailable")
        selection.verify_inputs(lanes=lanes)
        self._lanes, self._selection, self._is_current = lanes, selection, is_current

    @property
    def selection(self) -> SourceMentionCapabilitySelection:
        return self._selection

    @property
    def base_lanes(self) -> SourceLiteralV3LaneSet:
        return self._lanes

    def is_current(self) -> bool:
        if not self._is_current():
            return False
        try:
            self._selection.verify_inputs(lanes=self._lanes)
        except (OSError, ValueError):
            return False
        return self._is_current()

    def capture(
        self, *, request: BootstrapSemanticProposalRequestV3, material: CurrentBootstrapV3Materialization,
    ) -> tuple[MentionAnalyzerSelection, RawAnalysisBundleV1, SourceMentionObservationResult] | None:
        if not self.is_current() or request not in material.runtime_authority.proposal_requests:
            return None
        self._selection.verify_inputs(lanes=self._lanes)
        route = request.segment.bootstrap_projection.bootstrap_route
        if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
            return None
        lane = self._lanes.for_route(route)
        stanza_request = material.linguistic_request(request, "stanza")
        spacy_request = material.linguistic_request(request, "spacy")
        self._lanes.require_named_entity_pipelines(stanza_request=stanza_request, spacy_request=spacy_request)
        first, raw_first = self._lanes.stanza_with_raw(
            stanza_request, selection_digest=self._selection.selection_digest,
        )
        second, raw_second = self._lanes.spacy_with_raw(
            spacy_request, selection_digest=self._selection.selection_digest,
        )
        if first is None or second is None or raw_first is None or raw_second is None:
            raise ValueError("selected mention analyzers are unavailable")
        if not self.is_current():
            return None
        selected = MentionAnalyzerSelection.create(
            capability_digest=self._selection.selection_digest, source_id=request.segment.source_id,
            source_digest=request.segment.source_digest, preparation_fingerprint=request.segment.preparation_fingerprint,
            segment_id=request.segment.segment_id, language_route_digest=route.route_digest,
            stanza_manifest_digest=lane.stanza_manifest.manifest_digest,
            stanza_fingerprint=lane.stanza_manifest.analyzer_fingerprint,
            spacy_manifest_digest=lane.spacy_manifest.manifest_digest,
            spacy_fingerprint=lane.spacy_manifest.analyzer_fingerprint,
        )
        bundle = RawAnalysisBundleV1.create(
            selection_digest=self._selection.selection_digest, source_id=request.segment.source_id,
            source_digest=request.segment.source_digest, preparation_fingerprint=request.segment.preparation_fingerprint,
            segment_id=request.segment.segment_id, stanza=raw_first, spacy=raw_second,
        )
        result = observe_source_mentions(source=material.source, bundle=bundle, selection=selected)
        if result.status != "complete" or not self.is_current():
            return None
        return selected, bundle, result

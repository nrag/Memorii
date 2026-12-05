"""Explicit, inactive-by-default enrollment for source-observed events.

The enrolled class produces and independently checks candidates. It does not
publish a graph member or an execution action; the selected writer must bind
and replay this evidence before any semantic candidate can be committed.
"""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
from importlib.resources import files
from typing import TYPE_CHECKING, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3, _ContentAddressedContract
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_event_observation import EventLanePolicy, SourceEventSelection
from memorii.core.semantic_ingestion.source_event_proposals import SourceEventProposal, build_source_event_proposal
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2


def source_event_component_fingerprint() -> str:
    """Bind selected behavior to the installed event implementation bytes."""
    root = files("memorii.core.semantic_ingestion")
    digest = sha256(b"memorii.semantic-ingestion.source-event-components.v1\0")
    for name in ("raw_analysis_capture.py", "relational_noun_qualification.py", "source_event_capability.py",
                 "source_event_normalization_overlay.py", "source_event_observation.py", "source_event_proposals.py",
                 "source_event_records.py", "source_event_fact_context.py", "source_event_fact_publication.py",
                 "source_event_fact_rederivation.py",
                 "source_event_state_authentication.py", "source_event_state_overlay.py",
                 "source_event_state_publication.py",
                 "source_event_state_publication_v2.py", "source_event_state_read.py", "source_event_state_records.py",
                 "source_event_state_rederivation.py", "source_event_state_rederivation_v2.py"):
        value = root.joinpath(name).read_bytes()
        digest.update(len(name).to_bytes(4, "big"))
        digest.update(name.encode("utf-8"))
        digest.update(sha256(value).digest())
    return digest.hexdigest()


class EventLanguagePack(BaseModel):
    """Language data and exact selected analyzer identities, with no label list."""

    language: str = Field(min_length=1, max_length=64)
    stanza: EventLanePolicy
    spacy: EventLanePolicy
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class SourceEventCapabilitySelection(_ContentAddressedContract):
    """The precise base profile, language data and event code the host selected."""

    schema_version: Literal[1]
    base_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    component_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    language_packs: tuple[EventLanguagePack, ...] = Field(min_length=1)
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-event-capability.v1"
    _digest_field = "selection_digest"

    @classmethod
    def create(cls, **values: object) -> SourceEventCapabilitySelection:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _languages(self) -> Self:
        names = tuple(pack.language for pack in self.language_packs)
        if names != tuple(sorted(set(names))):
            raise ValueError("event language packs must have distinct sorted identifiers")
        return self

    def verify_inputs(self, *, lanes: SourceLiteralV3LaneSet) -> None:
        """Check the selected pack against current base and parser manifests."""
        selected = type(self).model_validate(self.model_dump(mode="python"))
        if (selected.base_selection_digest != lanes.selection.selection_digest
                or selected.component_fingerprint != source_event_component_fingerprint()):
            raise ValueError("event capability does not bind selected base and code")
        for pack in selected.language_packs:
            lane = lanes.for_language(pack.language)
            if ((pack.stanza.analyzer_manifest_digest, pack.stanza.analyzer_fingerprint)
                    != (lane.stanza_manifest.manifest_digest, lane.stanza_manifest.analyzer_fingerprint)
                    or (pack.spacy.analyzer_manifest_digest, pack.spacy.analyzer_fingerprint)
                    != (lane.spacy_manifest.manifest_digest, lane.spacy_manifest.analyzer_fingerprint)):
                raise ValueError("event capability analyzer identities differ from the selected pack")

    def verify_base(self, *, base: OpenGraphProfileSelectionV2) -> None:
        """Validate a persisted event policy against the installed base manifests."""
        if self.base_selection_digest != base.selection_digest or self.component_fingerprint != source_event_component_fingerprint():
            raise ValueError("event capability does not bind selected base and code")
        for pack in self.language_packs:
            pairs = tuple(pair for pair in base.language_pairs if pair.language == pack.language)
            if len(pairs) != 1:
                raise ValueError("event language is absent from selected base")
            stanza, spacy = pairs[0].stanza.manifest().contract(), pairs[0].spacy.manifest().contract()
            if ((pack.stanza.analyzer_manifest_digest, pack.stanza.analyzer_fingerprint)
                    != (stanza.manifest_digest, stanza.analyzer_fingerprint)
                    or (pack.spacy.analyzer_manifest_digest, pack.spacy.analyzer_fingerprint)
                    != (spacy.manifest_digest, spacy.analyzer_fingerprint)):
                raise ValueError("event capability analyzer identities differ from the selected base")


class SelectedSourceEventProposal(BaseModel):
    """A candidate with the exact raw analyses needed to recheck it."""

    selection: SourceEventSelection
    bundle: RawAnalysisBundleV1
    candidate: SourceEventProposal
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _source_binding(self) -> Self:
        observation = self.candidate.observation
        if ((observation.source_id, observation.source_digest, observation.preparation_fingerprint,
             observation.segment_id, observation.selection_digest, observation.raw_bundle_digest)
                != (self.selection.source_id, self.selection.source_digest, self.selection.preparation_fingerprint,
                    self.selection.segment_id, self.selection.selection_digest, self.bundle.bundle_digest)
                or self.bundle.selection_digest != self.selection.capability_digest):
            raise ValueError("selected event proposal does not bind its source evidence")
        return self


class EnrolledSourceEventCapability:
    """Explicitly selected source-only candidate producer for the host."""

    def __init__(
        self, *, lanes: SourceLiteralV3LaneSet, selection: SourceEventCapabilitySelection,
        is_current: Callable[[], bool],
    ) -> None:
        if (not isinstance(lanes, SourceLiteralV3LaneSet)
                or not isinstance(selection, SourceEventCapabilitySelection) or not is_current()):
            raise ValueError("event capability selection is unavailable")
        selection.verify_inputs(lanes=lanes)
        self._lanes, self._selection, self._is_current = lanes, selection, is_current

    @property
    def selection(self) -> SourceEventCapabilitySelection:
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
    ) -> tuple[SourceEventSelection, RawAnalysisBundleV1] | None:
        """Capture independent selected lanes, or leave an unsupported route unresolved."""
        if not self._is_current() or request not in material.runtime_authority.proposal_requests:
            return None
        self._selection.verify_inputs(lanes=self._lanes)
        route = request.segment.bootstrap_projection.bootstrap_route
        if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
            return None
        self._lanes.for_route(route)
        matches = tuple(pack for pack in self._selection.language_packs if pack.language == route.selected_language)
        if len(matches) != 1:
            return None
        pack, = matches
        first, raw_first = self._lanes.stanza_with_raw(
            material.linguistic_request(request, "stanza"), selection_digest=self._selection.selection_digest,
        )
        second, raw_second = self._lanes.spacy_with_raw(
            material.linguistic_request(request, "spacy"), selection_digest=self._selection.selection_digest,
        )
        if first is None or second is None or raw_first is None or raw_second is None:
            raise ValueError("selected event source analyzers are unavailable")
        if not self._is_current():
            return None
        selected = SourceEventSelection.create(
            capability_digest=self._selection.selection_digest, source_id=request.segment.source_id,
            source_digest=request.segment.source_digest, preparation_fingerprint=request.segment.preparation_fingerprint,
            segment_id=request.segment.segment_id, language_route_digest=route.route_digest,
            stanza=pack.stanza, spacy=pack.spacy,
        )
        bundle = RawAnalysisBundleV1.create(
            selection_digest=self._selection.selection_digest, source_id=request.segment.source_id,
            source_digest=request.segment.source_digest, preparation_fingerprint=request.segment.preparation_fingerprint,
            segment_id=request.segment.segment_id, stanza=raw_first, spacy=raw_second,
        )
        return selected, bundle

    def propose(
        self, *, request: BootstrapSemanticProposalRequestV3, material: CurrentBootstrapV3Materialization,
    ) -> SelectedSourceEventProposal | None:
        """Build source-bound candidates from the selected raw lanes."""
        captured = self.capture(request=request, material=material)
        if captured is None:
            return None
        selected, bundle = captured
        candidate = build_source_event_proposal(source=material.source, bundle=bundle, selection=selected)
        if candidate is None or not self._is_current():
            return None
        return SelectedSourceEventProposal(selection=selected, bundle=bundle, candidate=candidate)

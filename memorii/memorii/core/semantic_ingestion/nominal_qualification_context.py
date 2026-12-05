"""Opt-in source-bound nominal qualification before atomic publication exists."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    PreparedSource,
)
from memorii.core.semantic_ingestion.nominal_enrollment import EnrolledNominalCapability
from memorii.core.semantic_ingestion.nominal_role_records import NominalRoleEvidenceRecordV1
from memorii.core.semantic_ingestion.nominal_role_replay import prepare_nominal_role_record
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import source_relational_noun_candidates
from memorii.core.semantic_ingestion.relational_noun_records import (
    RelationalNounRecordV1,
    qualifies_relational_noun_fact,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelPartialPreparedSourceV4,
        ModelPreparedSourceV3,
    )


@dataclass(frozen=True)
class NominalQualificationContext:
    """Explicit selection plus the exact original Stanza/spaCy raw sidecar."""
    enrollment: EnrolledNominalCapability
    bundle: RawAnalysisBundleV1
    source_language: str
    label_language: str

    def __post_init__(self) -> None:
        if (not isinstance(self.enrollment, EnrolledNominalCapability)
                or not isinstance(self.bundle, RawAnalysisBundleV1)
                or self.bundle.selection_digest != self.enrollment.selection.selection_digest
                or not self.source_language or not self.label_language):
            raise ValueError("nominal qualification requires a selected enrollment and bound raw bundle")

    def is_available(
        self, *, lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
        source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4, segment_id: str,
    ) -> bool:
        selection = self.enrollment.selection
        if (self.bundle.selection_digest != selection.selection_digest
                or (self.bundle.source_id, self.bundle.source_digest, self.bundle.preparation_fingerprint,
                    self.bundle.segment_id)
                != (source.source_id, source.source_digest, source.preparation_fingerprint, segment_id)
                or any(raw.analysis.status != "complete" for raw in (self.bundle.stanza, self.bundle.spacy))):
            return False
        routes = tuple(route for route in source.segment_language_routes.routes if route.segment_id == segment_id)
        if (len(routes) != 1
                or (getattr(routes[0], "selected_language", None) or getattr(routes[0], "declared_language", None))
                != self.source_language
                or any(raw.analysis.language != self.source_language for raw in (self.bundle.stanza, self.bundle.spacy))):
            return False
        rows = tuple(lane for lane in lane_results if lane.segment_id == segment_id and lane.lane in {"stanza", "spacy"})
        lanes = {lane.lane: lane for lane in rows}
        if len(rows) != 2 or set(lanes) != {"stanza", "spacy"}:
            return False
        for lane, raw in (("stanza", self.bundle.stanza), ("spacy", self.bundle.spacy)):
            excluded = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
            if raw.analysis.model_dump(mode="python", exclude=excluded) != lanes[lane].lane_payload.analysis.model_dump(
                mode="python", exclude=excluded
            ):
                return False
        return True

    def qualify(
        self, *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
        lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
        source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    ) -> NominalRoleEvidenceRecordV1 | RelationalNounRecordV1 | None:
        if not self.is_available(lane_results=lane_results, source=source, segment_id=proposal.segment_id):
            return None
        selection = self.enrollment.selection
        packs = tuple(pack for pack in selection.language_packs if pack.language == self.source_language)
        if len(packs) != 1:
            return None
        segments = tuple(segment for segment in source.segments if segment.segment_id == proposal.segment_id)
        if len(segments) != 1:
            return None
        if packs[0].relational_noun is not None:
            policy = self.enrollment.relational_policy(language=self.source_language, bundle=self.bundle)
            owned = segments[0].owned_projection_span
            candidates = source_relational_noun_candidates(
                text=source.semantic_text, segment_start=owned.start, segment_end=owned.end,
                raw_lanes=(self.bundle.stanza, self.bundle.spacy), selection=policy,
            )
            for candidate in candidates:
                record = RelationalNounRecordV1.create(
                    selection_digest=selection.selection_digest, raw_bundle_digest=self.bundle.bundle_digest,
                    proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest,
                    predicate=candidate.predicate, predicate_span=candidate.predicate_span,
                    subject_span=candidate.subject_span, object_span=candidate.object_span,
                    assertion_span=candidate.assertion_span,
                )
                if qualifies_relational_noun_fact(record=record, fact=fact, proposal=proposal,
                                                   bundle=self.bundle, source=source, selection=policy):
                    return record
        from memorii.core.semantic_ingestion.source_literal_qualification import source_relation_evidence

        if source_relation_evidence(fact=fact, proposal=proposal, lane_results=lane_results, source=source) is None:
            return None
        replayer = self.enrollment.replayer(source_language=self.source_language, label_language=self.label_language)
        return prepare_nominal_role_record(selection_digest=selection.selection_digest, fact=fact, proposal=proposal,
                                           lane_results=lane_results, source=source, replayer=replayer)

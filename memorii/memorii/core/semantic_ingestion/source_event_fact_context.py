"""Independently qualify generic event-role facts against selected source lanes."""
from __future__ import annotations

from dataclasses import dataclass

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    PreparedSource,
)
from memorii.core.semantic_ingestion.model_prepared_source import ModelPartialPreparedSourceV4, ModelPreparedSourceV3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_event_capability import EnrolledSourceEventCapability
from memorii.core.semantic_ingestion.source_event_observation import SourceEventSelection, observe_source_event
from memorii.core.semantic_ingestion.source_event_records import (
    SourceEventFactRecordV1,
    verify_source_event_fact_record,
)


@dataclass(frozen=True)
class SourceEventFactContextV1:
    capability: EnrolledSourceEventCapability
    selection: SourceEventSelection
    bundle: RawAnalysisBundleV1

    def qualify(self, *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
                lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
                source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4) -> SourceEventFactRecordV1 | None:
        if not self.capability.is_current() or self.selection.capability_digest != self.capability.selection.selection_digest:
            return None
        lanes = tuple(row for row in lane_results if row.segment_id == self.selection.segment_id)
        if len(lanes) != 4 or {row.lane for row in lanes} != {"stanza", "spacy", "predicate_event_detection", "temporal_resolution"}:
            return None
        for name, raw, payload_type in (("stanza", self.bundle.stanza, BootstrapStanzaLanePayloadV3),
                                        ("spacy", self.bundle.spacy, BootstrapSpacyLanePayloadV3)):
            payload = next(row.lane_payload for row in lanes if row.lane == name)
            if not isinstance(payload, payload_type) or raw.analysis.status != "complete":
                return None
            excluded = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
            if (raw.analysis.analyzer_fingerprint != payload.analyzer_fingerprint
                    or raw.analysis.model_dump(mode="python", exclude=excluded)
                    != payload.analysis.model_dump(mode="python", exclude=excluded)):
                return None
        observed = observe_source_event(source=source, bundle=self.bundle, selection=self.selection)
        if observed is None:
            return None
        record = SourceEventFactRecordV1.create(capability_digest=self.capability.selection.selection_digest,
            selection=self.selection, bundle=self.bundle, observation=observed,
            proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest)
        if not verify_source_event_fact_record(record=record, fact=fact, proposal=proposal, source=source,
                capability=self.capability.selection, lanes=self.capability.base_lanes,
                rederived_bundle=self.bundle, is_current=self.capability.is_current):
            return None
        return record

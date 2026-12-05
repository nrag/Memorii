"""A new retained source-normalization overlay, preserving V3 core bytes."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from memorii.core.semantic_ingestion.contracts import (
    BootstrapNativeOperationReductionInputV3,
    BootstrapNormalizationRequestCoreV3,
    _ContentAddressedContract,
)
from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
from memorii.core.semantic_ingestion.nominal_role_records import NominalRoleEvidenceRecordV1
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_records import RelationalNounRecordV1


class NominalNormalizationOverlayV1(_ContentAddressedContract):
    """Bind selected new source evidence to the unchanged V3 normalization core.

    This is a retention envelope, not an authorization decision. Production
    recovery and atomic commit must load it from their own sealed snapshot and
    re-run the selected source and semantic qualifiers.
    """
    schema_version: Literal[1]
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    core: BootstrapNormalizationRequestCoreV3
    planning_context: NominalPlanningContextV1 | None
    selected_operation_inputs: tuple[BootstrapNativeOperationReductionInputV3, ...]
    raw_bundles: tuple[RawAnalysisBundleV1, ...]
    nominal_records: tuple[NominalRoleEvidenceRecordV1, ...]
    relational_records: tuple[RelationalNounRecordV1, ...]
    overlay_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.nominal-normalization-overlay.v1"
    _digest_field = "overlay_digest"

    @classmethod
    def create(cls, **values: object) -> NominalNormalizationOverlayV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def validate_bindings(self) -> NominalNormalizationOverlayV1:
        planning = self.planning_context
        key = self.core.recovery_key
        if planning is not None and (planning.source_id, planning.source_digest, planning.preparation_fingerprint,
                                     planning.operation_fence_digest) != (
            key.source_id, key.source_digest, key.preparation_fingerprint, key.operation_fence_digest
        ):
            raise ValueError("nominal planning context is foreign to the retained source and fence")
        if planning is None and (self.nominal_records or self.relational_records):
            raise ValueError("selected nominal facts require retained planning inputs")
        provenances = self.core.proposal_payload.bootstrap_analysis_provenances
        expected_segments = tuple(provenance.segment_id for provenance in provenances)
        if (tuple(bundle.segment_id for bundle in self.raw_bundles) != expected_segments
                or len(set(expected_segments)) != len(expected_segments)):
            raise ValueError("raw bundles must cover the selected source segments exactly once")
        for bundle, provenance in zip(self.raw_bundles, provenances, strict=True):
            if (bundle.selection_digest != self.selection_digest
                    or (bundle.source_id, bundle.source_digest, bundle.preparation_fingerprint, bundle.segment_id)
                    != (provenance.source_id, provenance.source_digest, provenance.preparation_fingerprint,
                        provenance.segment_id)
                    or bundle.stanza.analysis.segment_language_route_digest != provenance.bootstrap_route_digest
                    or bundle.spacy.analysis.segment_language_route_digest != provenance.bootstrap_route_digest
                    or bundle.stanza.analysis.analyzer_manifest_digest != provenance.stanza_analyzer_manifest_digest
                    or bundle.spacy.analysis.analyzer_manifest_digest != provenance.spacy_analyzer_manifest_digest):
                raise ValueError("raw bundle is foreign to the selected source and parser provenance")
            lanes = {lane.lane: lane for lane in self.core.lane_results if lane.segment_id == bundle.segment_id}
            if (set(lanes) != {"stanza", "spacy", "predicate_event_detection", "temporal_resolution"}
                    or bundle.stanza.analysis.analyzer_fingerprint != lanes["stanza"].lane_payload.analyzer_fingerprint
                    or bundle.spacy.analysis.analyzer_fingerprint != lanes["spacy"].lane_payload.analyzer_fingerprint):
                raise ValueError("raw bundle analyzer identities do not match retained lane results")
            for name, raw in (("stanza", bundle.stanza), ("spacy", bundle.spacy)):
                literal = lanes[name].lane_payload.analysis
                unchanged = {"clauses", "mentions", "status", "diagnostics", "analysis_digest"}
                if raw.analysis.model_dump(mode="python", exclude=unchanged) != literal.model_dump(
                    mode="python", exclude=unchanged
                ):
                    raise ValueError("raw parser result is not the preimage of the retained literal lane")
        proposals = self.core.proposal_payload.normalized_proposals
        operation_ids = tuple(item.operation_id for item in self.selected_operation_inputs)
        if (len(set(operation_ids)) != len(operation_ids)
                or self.selected_operation_inputs != tuple(sorted(
                    self.selected_operation_inputs, key=lambda item: (item.dependency_group.group_id, item.operation_id)
                ))):
            raise ValueError("selected native operation inputs must be unique and canonically ordered")
        for item in self.selected_operation_inputs:
            matching_lanes = tuple(lane for lane in self.core.lane_results if lane.segment_id == item.normalized_proposal.segment_id)
            if (item.normalized_proposal not in proposals or item.lane_results != matching_lanes
                    or item.operation_member not in item.normalized_proposal.operation_members
                    or item.operation_subject not in tuple(subject for group in self.core.interpretation_bundle.subject_sets
                                                           for subject in group.subjects)
                    or item.operation_alignment not in self.core.source_alignment.operation_alignments
                    or item.dependency_group not in self.core.source_alignment.source_dependency_groups):
                raise ValueError("selected native operation is foreign to the retained V3 core")
        for record in self.nominal_records:
            matches = tuple(proposal for proposal in proposals if proposal.proposal_digest == record.proposal_digest)
            if len(matches) != 1 or record.selection_digest != self.selection_digest:
                raise ValueError("nominal record is foreign to selected normalized proposals")
            facts = tuple(fact for fact in matches[0].operation_members
                          if getattr(fact, "fact_digest", None) == record.fact_digest)
            if len(facts) != 1 or not record.binds(selection_digest=self.selection_digest, fact=facts[0],
                                                   proposal=matches[0]):
                raise ValueError("nominal record does not bind a single retained source fact")
        if len({record.evidence_digest for record in self.nominal_records}) != len(self.nominal_records):
            raise ValueError("duplicate nominal evidence record")
        for record in self.relational_records:
            matches = tuple(proposal for proposal in proposals if proposal.proposal_digest == record.proposal_digest)
            if len(matches) != 1:
                raise ValueError("relational noun record is foreign to normalized proposals")
            proposal, = matches
            facts = tuple(fact for fact in proposal.operation_members
                          if getattr(fact, "fact_digest", None) == record.fact_digest)
            bundles = tuple(bundle for bundle in self.raw_bundles if bundle.segment_id == proposal.segment_id)
            if (len(facts) != 1 or len(bundles) != 1
                    or not record.binds(selection_digest=self.selection_digest,
                                        raw_bundle_digest=bundles[0].bundle_digest, fact=facts[0], proposal=proposal)):
                raise ValueError("relational noun record does not bind its source fact and raw bundle")
        if len({record.evidence_digest for record in self.relational_records}) != len(self.relational_records):
            raise ValueError("duplicate relational noun evidence record")
        return self


def encode_nominal_overlay(overlay: NominalNormalizationOverlayV1) -> bytes:
    """Encode the new sidecar independently of the historical V3 codec arms."""
    from memorii.core.memory_evolution.ingestion_contracts import encode_typed_value
    from memorii.core.semantic_ingestion.contracts import canonical_contract_value

    checked = NominalNormalizationOverlayV1.model_validate(overlay.model_dump(mode="python"))
    return encode_typed_value({"schema": "memorii.semantic-ingestion.nominal-overlay-codec.v1",
                               "payload": canonical_contract_value(checked)})


def decode_nominal_overlay(payload: bytes) -> NominalNormalizationOverlayV1:
    """Validate and recover the exact canonical overlay, rejecting foreign bytes."""
    from memorii.core.memory_evolution.ingestion_contracts import decode_typed_value
    from memorii.core.semantic_ingestion.contracts import restore_closed_wire_enums

    value = decode_typed_value(payload)
    if (not isinstance(value, dict) or set(value) != {"schema", "payload"}
            or value["schema"] != "memorii.semantic-ingestion.nominal-overlay-codec.v1"):
        raise ValueError("invalid nominal normalization overlay envelope")
    overlay = NominalNormalizationOverlayV1.model_validate(restore_closed_wire_enums(value["payload"]))
    if encode_nominal_overlay(overlay) != payload:
        raise ValueError("noncanonical nominal normalization overlay")
    return overlay

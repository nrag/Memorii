"""Optional test with a retained controlled installed-run V3 checkpoint."""
import json
import os
from pathlib import Path

import pytest
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizationRequestCoreV3,
    BootstrapSemanticReductionAuthorityMemberV3,
    LinguisticAnalysis,
    decode_semantic_contract,
    encode_semantic_contract,
)
from memorii.core.semantic_ingestion.nominal_normalization_overlay import (
    NominalNormalizationOverlayV1,
    decode_nominal_overlay,
    encode_nominal_overlay,
)
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1


@pytest.mark.skipif(not os.environ.get("MEMORII_REAL_NORMALIZATION_RECORDS"), reason="controlled V3 snapshot unavailable")
def test_separate_overlay_roundtrips_the_real_v3_core_and_rejects_substitution(monkeypatch, tmp_path):
    path = Path(os.environ["MEMORII_REAL_NORMALIZATION_RECORDS"])
    with path.open() as stream:
        members = [record["content"]["member"] for line in stream for record in json.loads(line)["records"]
                   if "member" in record["content"]]
    payloads = [item["canonical_payload"] for item in members if item["kind"] == "bootstrap_normalization_request_core"]
    reductions = [item["canonical_payload"] for item in members if item["kind"] == "bootstrap_semantic_reduction_authority"]
    assert payloads and reductions
    original = payloads[-1].encode()
    core = decode_semantic_contract(original, BootstrapNormalizationRequestCoreV3)
    reduction = decode_semantic_contract(reductions[-1].encode(), BootstrapSemanticReductionAuthorityMemberV3)
    assert reduction.normalization_request_core == core
    bundles = []
    for provenance in core.proposal_payload.bootstrap_analysis_provenances:
        selected = {row.lane: row for row in core.lane_results if row.segment_id == provenance.segment_id}
        captured = []
        for lane in ("stanza", "spacy"):
            literal = selected[lane].lane_payload.analysis
            # The old snapshot did not retain pre-clause raw evidence. For this
            # wire fixture reconstruct matching tokens/arcs; this is not proof
            # that that old run captured or authorized a raw analysis.
            values = {name: getattr(literal, name) for name in type(literal).model_fields
                      if name not in {"analysis_digest", "clauses", "status", "diagnostics"}}
            raw = LinguisticAnalysis.create(**values, clauses=(), status="complete", diagnostics=())
            captured.append(RawSourceAnalysisV1.create(lane=lane, selection_digest="f" * 64, analysis=raw))
        bundles.append(RawAnalysisBundleV1.create(
            selection_digest="f" * 64, source_id=provenance.source_id, source_digest=provenance.source_digest,
            preparation_fingerprint=provenance.preparation_fingerprint, segment_id=provenance.segment_id,
            stanza=captured[0], spacy=captured[1],
        ))
    overlay = NominalNormalizationOverlayV1.create(selection_digest="f" * 64, core=core, planning_context=None, selected_operation_inputs=reduction.operation_inputs,
                                                     raw_bundles=tuple(bundles), nominal_records=(), relational_records=())
    encoded = encode_nominal_overlay(overlay)
    assert decode_nominal_overlay(encoded) == overlay
    assert encode_semantic_contract(overlay.core) == original
    assert overlay.selected_operation_inputs == reduction.operation_inputs
    with pytest.raises(ValueError):
        NominalNormalizationOverlayV1.create(selection_digest="e" * 64, core=core, planning_context=None, selected_operation_inputs=(),
                                               raw_bundles=tuple(bundles), nominal_records=(), relational_records=())
    with pytest.raises(ValueError):
        decode_nominal_overlay(encoded + b" ")

    # Exercise the actual selected stage builder, including its runtime-only
    # planning-context import, against a real retained V3 core and source.
    import base64
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from memorii.core.memory_evolution.source_attributed_open_policy import source_attributed_open_predicate_template
    from memorii.core.semantic_ingestion.contracts import AuthenticatedSourceIntervalEvidence, SourceAuthorityEvidence
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
        build_project_assertions_arbitration_policy,
    )
    from memorii.core.semantic_ingestion.model_prepared_source import decode_model_prepared_source_v3
    from memorii.core.semantic_ingestion.nominal_enrollment import EnrolledNominalCapability
    from memorii.core.semantic_ingestion.nominal_qualification_context import NominalQualificationContext
    from memorii.core.semantic_ingestion.nominal_role_profile import NominalCapabilitySelectionV1
    from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2
    from memorii.core.semantic_ingestion.source_attributed_open_arbitration import open_source_arbitration_template
    from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
    from memorii.core.semantic_ingestion.source_normalization_stage import (
        BootstrapV3SourceNormalizationStage,
        build_selected_nominal_overlay,
    )
    from tests.unit.core.semantic_ingestion.test_source_attributed_open_predicate_policy import _authority

    with path.open() as stream:
        records = [record for line in stream for record in json.loads(line)["records"]]
    key = core.recovery_key
    prepared = next(record for record in records if record.get("source_kind") == "semantic_ingestion_prepared_source"
                    and record["content"]["source_id"] == key.source_id)
    source = decode_model_prepared_source_v3(base64.b64decode(prepared["content"]["prepared_source_wire"]))
    retained = next(record for record in records if record.get("source_kind") == "semantic_ingestion_source"
                    and record["memory_id"] == key.source_id)
    admission = retained["content"]["source_admission"]
    source_evidence = SourceAuthorityEvidence.model_validate(admission["retained_source_authority_evidence"])
    interval_data = admission["retained_source_interval_evidence"]
    interval = None if interval_data is None else AuthenticatedSourceIntervalEvidence.model_validate(interval_data)
    selection = OpenGraphProfileSelectionV2.model_construct(
        selection_digest=source.detected_proofs[0].route.profile_selection_digest)
    capability = NominalCapabilitySelectionV1.model_construct(selection_digest="f" * 64)
    lanes = object.__new__(SourceLiteralV3LaneSet)
    lanes._selection, lanes._asset_root = selection, tmp_path
    enrollment = object.__new__(EnrolledNominalCapability)
    enrollment.selection = capability
    contexts = {bundle.segment_id: NominalQualificationContext(enrollment, bundle, "en", "en") for bundle in bundles}
    policy = open_source_arbitration_template(build_project_assertions_arbitration_policy(at=datetime(2026, 1, 1, tzinfo=UTC)))
    inputs = SimpleNamespace(prepared_source=source, proposal_payload=core.proposal_payload,
        operation_fence_binding=SimpleNamespace(binding_digest=key.operation_fence_digest),
        source_authority_evidence=source_evidence, source_interval_evidence=interval, policy_bundle=policy,
        planning_policy_authority=_authority(source_attributed_open_predicate_template()))
    request = SimpleNamespace(normalization_request_core=core)
    monkeypatch.setattr(NominalCapabilitySelectionV1, "verify_inputs", lambda self, **kwargs: None)
    monkeypatch.setattr(BootstrapV3SourceNormalizationStage, "build_request", staticmethod(lambda _: request))
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_normalization_stage.qualify_selected_nominal_stage",
                        lambda **kwargs: ())
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_normalization_stage._native_reduction_inputs",
                        lambda **kwargs: ())
    returned, constructed = build_selected_nominal_overlay(inputs, selected_lanes=lanes, capability=capability,
                                                           contexts=contexts)
    assert returned is request
    assert constructed.planning_context.source_id == source.source_id
    assert constructed.planning_context.operation_fence_digest == key.operation_fence_digest
    assert decode_nominal_overlay(encode_nominal_overlay(constructed)) == constructed

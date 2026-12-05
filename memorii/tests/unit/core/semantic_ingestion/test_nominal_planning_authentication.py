"""Verify nominal planning inputs against retained ingress and installed policy."""
import base64
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.graph_records import SourceAuthority
from memorii.core.memory_evolution.source_attributed_open_policy import source_attributed_open_predicate_template
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import (
    AuthenticatedSourceIntervalEvidence,
    BootstrapNormalizationRequestCoreV3,
    SourceAuthorityEvidence,
    contract_digest,
    decode_semantic_contract,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    VerifiedBootstrapV3ResourcePolicy,
    build_project_assertions_arbitration_policy,
)
from memorii.core.semantic_ingestion.model_prepared_source import decode_model_prepared_source_v3
from memorii.core.semantic_ingestion.nominal_planning_authentication import authenticate_nominal_planning_context
from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_attributed_open_arbitration import open_source_arbitration_template
from memorii.core.semantic_ingestion.source_normalization_authority import BootstrapPlanningPolicyAuthority


@pytest.mark.skipif(not os.environ.get("MEMORII_REAL_NORMALIZATION_RECORDS"), reason="controlled V3 snapshot unavailable")
def test_authenticator_reconstructs_real_ingress_and_rejects_substitution():
    path = Path(os.environ["MEMORII_REAL_NORMALIZATION_RECORDS"])
    with path.open() as stream:
        records = [record for line in stream for record in json.loads(line)["records"]]
    core_bytes = [record["content"]["member"]["canonical_payload"].encode() for record in records
                  if record["content"].get("member", {}).get("kind") == "bootstrap_normalization_request_core"][-1]
    core = decode_semantic_contract(core_bytes, BootstrapNormalizationRequestCoreV3)
    key = core.recovery_key
    prepared_record = next(record for record in records if record.get("source_kind") == "semantic_ingestion_prepared_source"
                           and record["content"]["source_id"] == key.source_id)
    source = decode_model_prepared_source_v3(base64.b64decode(prepared_record["content"]["prepared_source_wire"]))
    source_record = CanonicalMemoryRecord.model_validate(next(
        record for record in records if record.get("source_kind") == "semantic_ingestion_source"
        and record["memory_id"] == key.source_id
    ))
    selection = OpenGraphProfileSelectionV2.model_construct(selection_digest=source.detected_proofs[0].route.profile_selection_digest)
    resource = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    body = {"predicate_registry_fingerprint": selection.selection_digest,
            "predicate_state_rules": (source_attributed_open_predicate_template(),),
            "action_policy_fingerprint": contract_digest(b"memorii.semantic-ingestion.current-bootstrap-v3-dynamic-authority.v1",
                {"label": "action-policy", "resource_policy_digest": resource.policy_digest})}
    authority = BootstrapPlanningPolicyAuthority(**body, authority_digest=contract_digest(
        b"memorii.semantic-ingestion.bootstrap-planning-policy-authority.v3", body))
    source_evidence = SourceAuthorityEvidence.model_validate(source_record.content["source_admission"]["retained_source_authority_evidence"])
    interval_data = source_record.content["source_admission"]["retained_source_interval_evidence"]
    interval = None if interval_data is None else AuthenticatedSourceIntervalEvidence.model_validate(interval_data)
    policy = open_source_arbitration_template(build_project_assertions_arbitration_policy(at=datetime(2026, 1, 1, tzinfo=UTC)))
    values = dict(source_id=source.source_id, source_digest=source.source_digest,
        preparation_fingerprint=source.preparation_fingerprint, operation_fence_digest=key.operation_fence_digest,
        source_authority_evidence=source_evidence, source_interval_evidence=interval, policy_bundle=policy,
        planning_policy_authority=authority)
    planning = NominalPlanningContextV1.create(**values)
    request = SimpleNamespace(bootstrap_recovery_key=key, normalization_request_core=core)
    args = dict(source=source, request=request, retained_source=source_record, base_selection=selection, resource_policy=resource)
    assert authenticate_nominal_planning_context(**args, planning=planning)
    altered = SourceAuthorityEvidence.create(source_id=source.source_id, source_digest=source.source_digest,
        authority=SourceAuthority(authority_class="authenticated_participant", authenticated_provenance_class="user",
                                  policy_revision="substituted"), provenance_digest="a" * 64)
    assert not authenticate_nominal_planning_context(**args, planning=NominalPlanningContextV1.create(
        **{**values, "source_authority_evidence": altered, "source_interval_evidence": None}))
    wrong_action = BootstrapPlanningPolicyAuthority(**{**body, "action_policy_fingerprint": "a" * 64},
        authority_digest=contract_digest(b"memorii.semantic-ingestion.bootstrap-planning-policy-authority.v3",
                                          {**body, "action_policy_fingerprint": "a" * 64}))
    assert not authenticate_nominal_planning_context(**args, planning=NominalPlanningContextV1.create(
        **{**values, "planning_policy_authority": wrong_action}))

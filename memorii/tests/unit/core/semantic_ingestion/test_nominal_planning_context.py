"""Retained selected planning inputs bind the exact source and fence."""
import pytest
from memorii.core.memory_evolution.graph_records import SourceAuthority
from memorii.core.memory_evolution.source_attributed_open_policy import source_attributed_open_predicate_template
from memorii.core.semantic_ingestion.contracts import SourceAuthorityEvidence
from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
from tests.unit.core.semantic_ingestion.test_nominal_recovery_stage import _fixture
from tests.unit.core.semantic_ingestion.test_source_attributed_open_predicate_policy import (
    _authority,
    _open_arbitration_template,
)


def test_retained_planning_context_is_content_addressed_and_source_bound():
    _, _, _, _, source, _ = _fixture()
    evidence = SourceAuthorityEvidence.create(source_id=source.source_id, source_digest=source.source_digest,
        authority=SourceAuthority(authority_class="authenticated_participant", authenticated_provenance_class="user",
                                  policy_revision="test"), provenance_digest="a" * 64)
    values = dict(source_id=source.source_id, source_digest=source.source_digest,
                  preparation_fingerprint=source.preparation_fingerprint, operation_fence_digest="b" * 64,
                  source_authority_evidence=evidence, source_interval_evidence=None,
                  policy_bundle=_open_arbitration_template(),
                  planning_policy_authority=_authority(source_attributed_open_predicate_template()))
    context = NominalPlanningContextV1.create(**values)
    assert NominalPlanningContextV1.model_validate_json(context.model_dump_json()) == context
    with pytest.raises(ValueError, match="foreign"):
        NominalPlanningContextV1.create(**{**values, "source_digest": "c" * 64})
    changed = context.model_dump(mode="python")
    changed["operation_fence_digest"] = "d" * 64
    with pytest.raises(ValueError, match="digest"):
        NominalPlanningContextV1.model_validate(changed)


def test_extracted_open_policy_preserves_existing_canonical_bytes():
    from datetime import UTC, datetime

    from memorii.core.memory_evolution.ingestion_contracts import encode_typed_value
    from memorii.core.semantic_ingestion.contracts import (
        PredicateTemporalRule,
        PredicateTrustRule,
        SemanticArbitrationPolicyBundle,
        TemporalPolicySnapshot,
        TrustPolicySnapshot,
        canonical_contract_value,
    )
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
        build_project_assertions_arbitration_policy,
    )
    from memorii.core.semantic_ingestion.source_attributed_open_arbitration import open_source_arbitration_template

    base = build_project_assertions_arbitration_policy(at=datetime(2026, 1, 1, tzinfo=UTC))
    marker = source_attributed_open_predicate_template().predicate_id
    trust = base.trust_policy.rule_for("project_owner")
    temporal = base.temporal_policy.rule_for("project_owner")
    original = SemanticArbitrationPolicyBundle.create(
        trust_policy=TrustPolicySnapshot.create(policy_revision="memorii.source-attributed-open.trust.v2",
            system_effective_interval=base.trust_policy.system_effective_interval,
            rules=(PredicateTrustRule.model_validate(trust.model_dump(mode="python") | {"predicate_id": marker}),)),
        temporal_policy=TemporalPolicySnapshot.create(policy_revision="memorii.source-attributed-open.temporal.v2",
            system_effective_interval=base.temporal_policy.system_effective_interval,
            rules=(PredicateTemporalRule.model_validate(temporal.model_dump(mode="python") | {"predicate_id": marker}),)),
        arbitration_as_of=base.arbitration_as_of,
    )
    assert encode_typed_value(canonical_contract_value(open_source_arbitration_template(base))) == encode_typed_value(
        canonical_contract_value(original)
    )

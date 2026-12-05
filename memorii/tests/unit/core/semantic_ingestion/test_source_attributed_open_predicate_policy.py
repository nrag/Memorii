"""A sealed generic predicate policy binds source-local open relationship labels."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from memorii.core.memory_evolution import source_attributed_open_policy
from memorii.core.memory_evolution.bootstrap_graph_planning import _claim_identity_for_resolved_fact
from memorii.core.memory_evolution.graph_records import CanonicalEntityRevisionRef, SourceAuthority, TypeEvidence
from memorii.core.memory_evolution.semantic_state import LineageEvidenceReference, PredicateStateRule
from memorii.core.memory_evolution.source_attributed_open_policy import (
    bind_source_attributed_open_predicate,
    is_source_attributed_open_predicate,
    source_attributed_open_predicate_template,
)
from memorii.core.memory_evolution.time_contracts import TimeInterval
from memorii.core.provider.models import ProviderOperation
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion import (
    source_attributed_open_arbitration,
    source_literal_qualification,
    source_normalization_stage,
)
from memorii.core.semantic_ingestion.contracts import (
    PredicateTemporalRule,
    PredicateTrustRule,
    SemanticArbitrationPolicyBundle,
    TemporalPolicySnapshot,
    TrustPolicySnapshot,
    contract_digest,
)
from memorii.core.semantic_ingestion.source_attributed_open_arbitration import (
    bind_open_source_arbitration,
    validate_open_native_planning_authority,
    validate_open_source_arbitration,
)
from memorii.core.semantic_ingestion.source_normalization_authority import BootstrapPlanningPolicyAuthority
from memorii.core.semantic_ingestion.source_normalization_stage import _planning_construction_authority_for_operation
from tests.unit.core.semantic_ingestion.bootstrap_graph_production_roots_support import graph_fact_proposal
from tests.unit.core.semantic_ingestion.test_bootstrap_graph_observation_retention import _capture_builtin_fact_planning
from tests.unit.core.semantic_ingestion.test_bootstrap_proposal_segment_ownership import _normalize, _proposal
from tests.unit.core.semantic_ingestion.test_semantic_provider_composition import (
    TEST_NOW,
    DeterministicTestHostBootstrapMaterialVerifier,
    _built_in_local_capability,
    _host_ingress,
    _v3_normalization_host_builder,
)


def _closed_rule() -> PredicateStateRule:
    return PredicateStateRule(
        predicate_id="owner", cardinality="single", conflict_behavior="compete_within_slot",
        qualifier_partition_fields=(), value_identity_policy_id="old.value", policy_fingerprint="a" * 64,
    )


def _authority(*rules: PredicateStateRule) -> BootstrapPlanningPolicyAuthority:
    body = {
        "predicate_registry_fingerprint": "b" * 64,
        "predicate_state_rules": tuple(sorted(rules, key=lambda value: value.predicate_id)),
        "action_policy_fingerprint": "c" * 64,
    }
    return BootstrapPlanningPolicyAuthority(
        **body,
        authority_digest=contract_digest(b"memorii.semantic-ingestion.bootstrap-planning-policy-authority.v3", body),
    )


def test_existing_profile_digest_and_unknown_rejection_are_unchanged() -> None:
    rule = _closed_rule()
    authority = _authority(rule)
    assert authority.authority_digest == "f60fd70217e91014ae85ce9f12b91cbbc8b3a9c4971beea961a0eba03f4a0259"
    assert authority.rule_for("owner") == rule
    with pytest.raises(ValueError, match="unavailable"):
        authority.rule_for("restaura")


@pytest.mark.parametrize("label", ("restaura", "仕立てる", "conserva el acervo"))
def test_explicit_open_template_binds_arbitrary_labels_as_source_attributed_data(label: str) -> None:
    template = source_attributed_open_predicate_template()
    authority = _authority(template)
    result = authority.rule_for(label)
    assert result.predicate_id == label
    assert result.cardinality == "multi"
    assert result.conflict_behavior == "accumulate_distinct_values"
    assert result.qualifier_partition_fields == ("source_id",)
    assert is_source_attributed_open_predicate(result)
    assert authority.rule_for("owner") != _closed_rule()
    assert authority.rule_for("owner").cardinality == "multi"
    assert is_source_attributed_open_predicate(authority.rule_for("owner"))
    assert result == authority.rule_for(label)


def test_unselected_or_substituted_template_cannot_enable_open_predicates() -> None:
    template = source_attributed_open_predicate_template()
    substituted = template.model_copy(update={"policy_fingerprint": "d" * 64})
    with pytest.raises(ValueError, match="only its exact template"):
        _authority(substituted)
    with pytest.raises(ValueError, match="only its exact template"):
        _authority(_closed_rule(), template)
    with pytest.raises(ValueError, match="template is invalid"):
        bind_source_attributed_open_predicate(substituted, "restaura")
    with pytest.raises(ValueError, match="not a relationship"):
        _authority(template).rule_for(template.predicate_id)
    with pytest.raises(ValueError, match="label is invalid"):
        _authority(template).rule_for("  ")


def test_open_rule_adds_source_partition_to_the_native_claim_identity() -> None:
    rule = bind_source_attributed_open_predicate(source_attributed_open_predicate_template(), "restaura")
    subject = SimpleNamespace(
        canonical_identity_decision_digest="subject-decision", entity_revision_id="entity-revision",
        logical_entity_id="entity-logical",
    )
    proof = SimpleNamespace(required_scope_set_digest="scope-set", authorized_scope_identity="user:one",
                            sealed_snapshot_digest="b" * 64)
    decision = SimpleNamespace(decision_digest="subject-decision", proof=proof)
    canonical = SimpleNamespace(cluster_decisions=(decision,), authorized_scope_identity="user:one",
                                sealed_snapshot_digest="b" * 64)
    target = SimpleNamespace(canonical_identity_authority=SimpleNamespace(authority=canonical))
    fact = SimpleNamespace(predicate_id="restaura", object=SimpleNamespace(
        value=SimpleNamespace(literal_type=SimpleNamespace(value="text"), canonical_value="painting")
    ))

    def identity(source: str):
        authority = SimpleNamespace(source_id=source, required_scope_set_digest="scope-set", predicate_state_rule=rule)
        return _claim_identity_for_resolved_fact(
            fact=fact, authority=authority, subject=subject, object_target=None, target_resolution_authority=target,
        )

    first = identity("source:one")
    second = identity("source:two")
    assert first.assertion_key_at_recording.slot.qualifier_partition == (("source_id", "source:one"),)
    assert second.assertion_key_at_recording.slot.qualifier_partition == (("source_id", "source:two"),)
    assert first.assertion_key_at_recording.slot != second.assertion_key_at_recording.slot


def test_native_type_evidence_accepts_an_open_source_attributed_type_label() -> None:
    """Record encoding preserves a qualified label; it does not qualify it."""
    evidence = TypeEvidence.create(
        operation_id="operation:one", codec_fingerprint="a" * 64,
        evidence_id="evidence:one",
        entity_reference=CanonicalEntityRevisionRef(entity_revision_id="revision:one", logical_entity_id="entity:one"),
        asserted_type="restaurador de manuscritos", origin="certified_source_assertion",
        source_evidence=(LineageEvidenceReference(source_id="source:one", start=0, end=5, evidence_digest="b" * 64),),
        authority=SourceAuthority(authority_class="authenticated_participant", authenticated_provenance_class="user",
                                  policy_revision="policy:one"),
        recorded_at=datetime(2026, 1, 1, tzinfo=UTC), proof_policy_fingerprint="c" * 64,
    )
    reloaded = TypeEvidence.model_validate_json(evidence.model_dump_json())
    assert reloaded == evidence
    assert reloaded.asserted_type == "restaurador de manuscritos"
    assert reloaded.source_evidence[0].source_id == "source:one"


def _open_arbitration_template() -> SemanticArbitrationPolicyBundle:
    marker = source_attributed_open_predicate_template().predicate_id
    interval = TimeInterval(start=datetime(2025, 1, 1, tzinfo=UTC), end=None)
    trust = TrustPolicySnapshot.create(
        policy_revision="test-trust", system_effective_interval=interval,
        rules=(PredicateTrustRule(predicate_id=marker, eligible_authority_classes=frozenset({"participant"}),
                                  authority_rank_by_class={"participant": 3}),),
    )
    temporal = TemporalPolicySnapshot.create(
        policy_revision="test-temporal", system_effective_interval=interval,
        rules=(PredicateTemporalRule(predicate_id=marker, valid_time_requirement="optional", allow_open_end=True),),
    )
    return SemanticArbitrationPolicyBundle.create(
        trust_policy=trust, temporal_policy=temporal, arbitration_as_of=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_open_arbitration_binds_authorized_templates_to_source_and_arbitrary_labels() -> None:
    template = _open_arbitration_template()
    planning = _authority(source_attributed_open_predicate_template())
    bundle = bind_open_source_arbitration(
        template_bundle=template, planning_authority=planning, source_id="source:one", source_digest="d" * 64,
        predicate_ids=("restaura", "仕立てる", "restaura"),
    )
    assert bundle.trust_policy.rule_for("restaura").authority_rank_by_class == {"participant": 3}
    assert bundle.temporal_policy.rule_for("仕立てる").valid_time_requirement == "optional"
    assert bundle == bind_open_source_arbitration(
        template_bundle=template, planning_authority=planning, source_id="source:one", source_digest="d" * 64,
        predicate_ids=("仕立てる", "restaura"),
    )
    validate_open_source_arbitration(bundle=bundle, source_id="source:one", source_digest="d" * 64,
                                     planning_authority=planning)
    with pytest.raises(ValueError, match="source-bound"):
        validate_open_source_arbitration(bundle=bundle, source_id="source:two", source_digest="d" * 64,
                                         planning_authority=planning)


def test_open_arbitration_rejects_unselected_or_changed_policy_rules() -> None:
    template = _open_arbitration_template()
    planning = _authority(source_attributed_open_predicate_template())
    with pytest.raises(ValueError, match="selected planning"):
        bind_open_source_arbitration(template_bundle=template, planning_authority=_authority(_closed_rule()),
                                     source_id="source:one", source_digest="d" * 64, predicate_ids=("owner",))
    bundle = bind_open_source_arbitration(template_bundle=template, planning_authority=planning,
                                         source_id="source:one", source_digest="d" * 64, predicate_ids=("owner",))
    rules = tuple(PredicateTrustRule.model_validate(rule.model_dump(mode="python") | {
        "authority_rank_by_class": {"participant": 99},
    }) if rule.predicate_id == "owner" else rule for rule in bundle.trust_policy.rules)
    changed = SemanticArbitrationPolicyBundle.create(
        trust_policy=TrustPolicySnapshot.create(
            policy_revision=bundle.trust_policy.policy_revision,
            system_effective_interval=bundle.trust_policy.system_effective_interval, rules=rules,
        ),
        temporal_policy=bundle.temporal_policy, arbitration_as_of=bundle.arbitration_as_of,
    )
    with pytest.raises(ValueError, match="source-bound"):
        validate_open_source_arbitration(bundle=changed, source_id="source:one", source_digest="d" * 64,
                                         planning_authority=planning)


def test_native_writer_reconstructs_open_template_and_rejects_source_substitution() -> None:
    planning = _authority(source_attributed_open_predicate_template())
    bundle = bind_open_source_arbitration(
        template_bundle=_open_arbitration_template(), planning_authority=planning,
        source_id="source:one", source_digest="d" * 64, predicate_ids=("restaura",),
    )
    authority = SimpleNamespace(
        predicate_state_rule=planning.rule_for("restaura"),
        predicate_trust_rule=bundle.trust_policy.rule_for("restaura"),
        arbitration_policy_bundle=bundle,
        predicate_registry_fingerprint=planning.predicate_registry_fingerprint,
        action_policy_fingerprint=planning.action_policy_fingerprint,
        source_id="source:one", source_digest="d" * 64,
    )
    validate_open_native_planning_authority(authority)
    authority.source_id = "source:two"
    with pytest.raises(ValueError, match="source-bound"):
        validate_open_native_planning_authority(authority)


def test_open_template_alone_does_not_turn_placeholder_consensus_into_a_writable_fact() -> None:
    """A structural state rule and bound policies cannot establish source meaning."""
    fact, = _normalize(_proposal("fact", with_owned_fact=True)).operation_members
    planning = _authority(source_attributed_open_predicate_template())
    policy = bind_open_source_arbitration(
        template_bundle=_open_arbitration_template(), planning_authority=planning,
        source_id="source:one", source_digest="d" * 64, predicate_ids=(fact.predicate_id,),
    )
    route = SimpleNamespace(segment_id="child", parent_projection_segment_id="parent", route_digest="e" * 64)
    binding = SimpleNamespace(segment_id="parent", binding_digest="f" * 64)
    admission = SimpleNamespace(segment_governance_binding_digest=binding.binding_digest)
    artifact = SimpleNamespace(segment_governance=SimpleNamespace(bindings=(binding,)),
                               message_admissions=SimpleNamespace(identities=(admission,)))
    source = SimpleNamespace(segment_language_routes=SimpleNamespace(routes=(route,)),
                             segment_governance_carriers=SimpleNamespace(bindings=(binding,)),
                             message_admission_carriers=SimpleNamespace(identities=(admission,)),
                             governance_carrier_artifact=artifact)
    assert _planning_construction_authority_for_operation(
        core=SimpleNamespace(proposal_payload=SimpleNamespace(normalized_proposals=()), lane_results=()),
        operation_id="operation", operation_execution_id="execution",
        member=fact, segment_id="child", dependency_group_id="group", prepared_source=source,
        source_authority_evidence=SimpleNamespace(), source_interval_evidence=None,
        policy_bundle=policy, planning_policy_authority=planning,
    ) is None


def test_real_normalization_closure_binds_open_policies_but_does_not_promote_placeholder_semantics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise real source/lane closure while keeping unqualified facts unresolved."""
    original = source_normalization_stage._native_reduction_inputs
    captured = {}

    def capture(**kwargs):
        captured.update(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(source_normalization_stage, "_native_reduction_inputs", capture)
    _capture_builtin_fact_planning(monkeypatch)
    captured["planning_policy_authority"] = _authority(source_attributed_open_predicate_template())
    captured["policy_bundle"] = _open_arbitration_template()
    inputs = original(**captured)
    assert inputs
    assert all(item.planning_construction_authority is None for item in inputs)


def test_native_group_writer_invokes_open_policy_verifier(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the real writer hook while a closed fixture supplies its data."""
    checked = []
    monkeypatch.setattr(source_attributed_open_policy, "uses_source_attributed_open_value_policy", lambda _rule: True)
    monkeypatch.setattr(source_attributed_open_arbitration, "validate_open_native_planning_authority", checked.append)
    monkeypatch.setattr(source_literal_qualification, "qualifies_open_source_literal_fact", lambda **_kwargs: True)
    _capture_builtin_fact_planning(monkeypatch, fail_group_commit=False)
    assert checked


def test_native_group_writer_rejects_open_policy_substitution_before_graph_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.integration.test_observation_ledger_activation import _signed_monitoring_authority

    checked = []

    def reject(authority):
        checked.append(authority)
        raise ValueError("controlled substituted policy")

    monkeypatch.setattr(source_attributed_open_policy, "uses_source_attributed_open_value_policy", lambda _rule: True)
    monkeypatch.setattr(source_attributed_open_arbitration, "validate_open_native_planning_authority", reject)
    normalization, _ = _v3_normalization_host_builder(proposal=graph_fact_proposal())
    service = ProviderMemoryService(
        now_provider=lambda: TEST_NOW,
        host_bootstrap_capability=_built_in_local_capability(),
        host_bootstrap_material_verifier=DeterministicTestHostBootstrapMaterialVerifier(),
        source_normalization_host_bundle_builder=normalization,
        verified_capability_monitoring_authorities=(_signed_monitoring_authority(),),
    )
    result = service.sync_event(
        operation=ProviderOperation.CHAT_USER_TURN, content="Atlas owner is Bob.",
        operation_id="open-policy-substitution", task_id="task:retention", user_id="user:alice",
        authenticated_host_ingress=_host_ingress(),
    )
    assert checked
    assert result.blocked_reasons["semantic_ingestion"] == "graph_transaction_authority_unavailable"
    assert not any(
        item.record_kind == "claim_assertion"
        for item in service._semantic_atomic_store.semantic_replay_state().materialized_records
    )

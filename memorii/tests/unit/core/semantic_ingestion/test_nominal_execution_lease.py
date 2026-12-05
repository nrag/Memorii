"""The selected nominal path must publish its latest renewable lease."""
from datetime import UTC, datetime, timedelta
from threading import enumerate as enumerate_threads
from types import SimpleNamespace

from memorii.core.semantic_ingestion.contracts import SemanticArbitrationPolicyBundle
from memorii.core.semantic_ingestion.source_normalization_execution import SourceNormalizationExecutionOwner


def test_nominal_stage_receives_claim_and_binding_after_context_capture(monkeypatch):
    owner = object.__new__(SourceNormalizationExecutionOwner)
    owner._authorization_is_current = lambda: True
    owner._bootstrap_v3_proposal_producer = None
    def produce(**_):
        assert any(thread.name == "memorii-selected-analysis-lease" for thread in enumerate_threads())
        return object()

    owner._bootstrap_v3_recovery_producer = SimpleNamespace(produce=produce)
    owner._bootstrap_v3_evidence_producer = SimpleNamespace(produce=lambda **_: ())
    owner._bootstrap_v3_interpreter = SimpleNamespace(
        interpret=lambda **_: SimpleNamespace(bundle=object(), alignment=object()))
    owner._nominal_capability = object()
    owner._nominal_context_provider = lambda source: {"segment": source}
    owner._event_state_capability = owner._event_state_context_provider = None
    owner._mention_capability = owner._mention_material_provider = owner._syntax_capability = None
    owner._literal_date_selection = owner._date_role_capability = owner._date_role_context_provider = None
    owner._clause_capability = owner._clause_context_provider = None
    owner._recovery_repository = object()
    owner._recovery_key = lambda **_: object()
    now = datetime.now(UTC)
    owner._trusted_time = SimpleNamespace(server_time=lambda: now)
    sequence = []

    def make_claim(index):
        return SimpleNamespace(expires_server_time=now + timedelta(hours=1), control_snapshot=SimpleNamespace(
            control_record=SimpleNamespace(operation_lease_binding=SimpleNamespace(
                lease_expires_at=now + timedelta(hours=1), index=index))), index=index)

    def renew(*, claim):
        next_claim = make_claim(claim.index + 1)
        sequence.append(next_claim)
        return next_claim

    owner._renew = renew
    captured = []
    owner._bootstrap_v3_stage = SimpleNamespace(normalize=lambda inputs, **kwargs: captured.append((inputs, kwargs)))
    monkeypatch.setattr(SemanticArbitrationPolicyBundle, "create", classmethod(lambda cls, **kwargs: object()))
    invocation = SimpleNamespace(source=object(), source_authority_evidence=object(), source_interval_evidence=None)
    derivation = SimpleNamespace(bootstrap_v3_runtime_authority=SimpleNamespace(
        proposal_requests=(), payload_limit_authority=object()), capability_registry=object(),
        graph_dependent_execution_policy=object(), trust_policy=object(), temporal_policy=object(),
        arbitration_as_of=object(), bootstrap_planning_policy_authority=object())
    publication = SimpleNamespace(operation_fence_binding=object(), writer_commit_binding=object(),
                                  expected_operation_generation=1, expected_artifact_generation=1)
    owner._normalize_bootstrap_v3(invocation=invocation, handoff=object(), claim=make_claim(0),
        authority=SimpleNamespace(derivation=derivation, publication=publication),
        direct_proposal_producer=None, resume_without_dispatch=False)
    inputs, kwargs = captured[0]
    assert inputs.bootstrap_recovery_claim is sequence[-1]
    assert inputs.operation_lease_binding == sequence[-1].control_snapshot.control_record.operation_lease_binding
    assert kwargs["nominal_contexts"] == {"segment": invocation.source}

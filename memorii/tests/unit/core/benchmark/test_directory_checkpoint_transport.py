from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from memorii.core.benchmark.directory_checkpoint_transport import (
    DirectoryCheckpointEgressSource,
    DirectoryCheckpointTransport,
    build_directory_checkpoint_normalization,
    build_governed_live_normalization,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapSegmentAnalysisInputV3,
    BootstrapSemanticProposalRequestV3,
    MessageAdmissionIdentity,
    SegmentGovernanceBinding,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.egress import (
    InMemoryEgressPolicyRepository,
    ProviderEgressBinding,
    ProviderEgressDecision,
    SignedEgressPolicyCommand,
)
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OPENAI_PROJECT_ASSERTIONS_MODEL,
    OpenAIResponsesSdkError,
)
from memorii.core.semantic_ingestion.project_assertions import (
    PROJECT_ASSERTIONS_PROMPT,
    ProjectAssertionProviderProposalAdapter,
)
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.domain.enums import ExtractionFailureCode, ProviderAttemptStatus
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)


class _Signer:
    def __init__(self) -> None:
        self._key = Ed25519PrivateKey.generate()

    def verify(self, *, signer_id: str, payload: bytes, signature: bytes) -> bool:
        if signer_id != "launcher":
            return False
        try:
            self._key.public_key().verify(signature, payload)
        except InvalidSignature:
            return False
        return True

    def is_eligible(self, *, signer_id: str, at: datetime) -> bool:
        return signer_id == "launcher" and at.utcoffset() is not None

    def apply(
        self, repository: InMemoryEgressPolicyRepository, *, action: str, at: datetime,
        expected_revision: int, decision: ProviderEgressDecision | None = None,
    ) -> None:
        command = SignedEgressPolicyCommand.model_validate({
            "command_id": action, "action": action, "policy_id": "directory", "expected_revision": expected_revision,
            "issued_at": at, "signer_id": "launcher", "decision": decision, "signature": b"unsigned",
        })
        repository.apply(
            command.model_copy(update={"signature": self._key.sign(command.signed_payload())}),
            control_plane_principal="launcher",
        )


@dataclass(frozen=True)
class _Endpoint:
    create: Callable[..., object]


@dataclass(frozen=True)
class _Sdk:
    responses: _Endpoint


@pytest.mark.parametrize(("mode", "selected_model", "actual_model", "has_output", "failure"), (
    ("controlled", None, None, True, None),
    ("controlled", "gpt-6-luna", "gpt-6-luna", True, None),
    ("controlled", "gpt-6-luna", "gpt-4.1-nano", True, ExtractionFailureCode.OUTPUT_VALIDATION),
    ("installed", "gpt-6-luna", "gpt-6-luna", True, None),
    ("installed", "gpt-6-luna", "gpt-6-luna-2026-12-01", True, ExtractionFailureCode.OUTPUT_VALIDATION),
    ("installed", "gpt-6-luna", None, True, ExtractionFailureCode.SCHEMA_VALIDATION),
    ("installed", "gpt-6-luna", "gpt-6-luna", False, ExtractionFailureCode.SCHEMA_VALIDATION),
    ("installed", "gpt-6-luna", None, False, ExtractionFailureCode.SCHEMA_VALIDATION),
))
def test_directory_transport_dispatches_exact_current_source_and_records_attempts(
    monkeypatch, mode: str, selected_model: str | None, actual_model: str | None,
    has_output: bool, failure: ExtractionFailureCode | None,
) -> None:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    text = "Atlas owner is Bob."
    source = build_bootstrap_freeform_prepared_source(source_id="directory-source", source_digest="a" * 64, source_text=text)
    packaged_profile = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    extraction_model = selected_model or OPENAI_PROJECT_ASSERTIONS_MODEL
    release_sha256 = "9" * 64
    profile = (
        packaged_profile.for_extraction_model(selected_model, release_sha256=release_sha256)
        if selected_model is not None else packaged_profile
    )
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=profile).materialize(source=source)
    request = material.runtime_authority.proposal_requests[0]
    binding = ProviderEgressBinding(
        tenant_id="tenant", source_id=source.source_id, source_digest=source.source_digest,
        segment_id=request.segment.parent_projection_segment_id,
        classification="scenario_test", provider="openai", model=extraction_model,
        region="test", retention_mode="fixture", training_use=False,
    )
    decision = ProviderEgressDecision.create(
        binding=binding, policy_id="directory", policy_revision=1, policy_fingerprint="b" * 64,
        expires_at=now + timedelta(minutes=5),
    )
    governance = SegmentGovernanceBinding.create(**(
        request.segment.segment_governance.model_dump(mode="python", exclude={"binding_digest"}) | {
            "data_classification": "scenario_test", "provider_egress_decision_digest": decision.decision_digest,
            "segment_id": binding.segment_id, "egress_disposition": "allow_verbatim",
        }
    ))
    principal = "c" * 64
    admission = MessageAdmissionIdentity.create(
        delivery_principal_binding_digest=principal, authenticated_source_reference="fixture",
        authenticated_source_reference_key_digest="d" * 64, message_bytes_digest=sha256(text.encode()).hexdigest(),
        segment_governance_binding_digest=governance.binding_digest,
    )
    segment = BootstrapSegmentAnalysisInputV3.create(**(
        {name: getattr(request.segment, name) for name in BootstrapSegmentAnalysisInputV3.model_fields if name != "input_digest"}
        | {"segment_governance": governance, "message_admission_identity": admission}
    ))
    issued_request = BootstrapSemanticProposalRequestV3.create(**(
        {name: getattr(request, name) for name in BootstrapSemanticProposalRequestV3.model_fields if name != "request_digest"}
        | {"segment": segment, "provider_egress_decision_digest": decision.decision_digest}
    ))

    signer = _Signer()
    repository = InMemoryEgressPolicyRepository(signature_verifier=signer, lifecycle_verifier=signer)
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    sdk_calls: list[dict[str, object]] = []
    constructions: list[dict[str, object]] = []
    credential_reads: list[None] = []
    payload = json.dumps({"abstained": False, "candidates": [{
        "predicate_id": "project_owner", "assertion_quote": text,
        "subject_quote": "Atlas", "predicate_anchor_quote": "owner", "value_quote": "Bob",
    }]})

    def create(**kwargs: object) -> object:
        sdk_calls.append(kwargs)
        if len(sdk_calls) == 1:
            raise OpenAIResponsesSdkError("controlled first dispatch failure")
        return SimpleNamespace(output_text=payload if has_output else None, model=actual_model)

    def sdk_factory(**kwargs: object) -> _Sdk:
        constructions.append(kwargs)
        return _Sdk(_Endpoint(create))

    def credential_resolver() -> str:
        credential_reads.append(None)
        return "fixture-credential"

    def verify_issued(candidate: BootstrapSemanticProposalRequestV3) -> None:
        if candidate != issued_request:
            raise ValueError("request was not issued")

    allowed = DirectoryCheckpointEgressSource(binding, text.encode(), principal)
    transport_arguments = (
        {"sdk_factory": sdk_factory}
        if mode == "controlled" else {"credential_resolver": credential_resolver}
    )
    if mode == "installed":
        # Exercise the real SDK import/credential route with a network-free
        # test module and the same before-dispatch authority checks.
        monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=sdk_factory, OpenAIError=OpenAIResponsesSdkError))
    transport = DirectoryCheckpointTransport(
        resource_policy=profile, proposal_capability_fingerprint=issued_request.proposal_capability_fingerprint,
        adapter=ProjectAssertionProviderProposalAdapter(
            semantic_contract_digest=profile.catalog_digest, resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        ),
        egress_policy=repository, sources=(allowed,), authorization_is_current=lambda: True,
        verify_issued_request=verify_issued, now_provider=lambda: now, **transport_arguments,
    )
    assert transport(issued_request) is None and not constructions and not credential_reads and not transport.attempts()
    signer.apply(repository, action="install", at=now, expected_revision=0, decision=decision)
    swapped = issued_request.model_copy(update={"segment": segment.model_copy(update={"segment_text": "swapped"})})
    assert transport(swapped) is None and not constructions
    unissued = issued_request.model_copy(update={"request_digest": "f" * 64})
    assert transport(unissued) is None and not constructions
    wrong_manifest = issued_request.model_copy(update={"proposer_manifest": issued_request.proposer_manifest.model_copy(
        update={"model_artifact_fingerprint": "f" * 64},
    )})
    assert transport(wrong_manifest) is None and not constructions and not credential_reads
    assert transport(issued_request) is None
    accepted = transport(issued_request)
    if failure is None:
        assert accepted is not None and not accepted[0].abstained
        assert [fact.predicate_id for fact in accepted[0].facts] == ["project_owner"]
        assert accepted[1] == payload.encode("utf-8")
    else:
        assert accepted is None
    signer.apply(repository, action="revoke", at=now, expected_revision=1)
    assert transport(issued_request) is None
    assert len(constructions) == len(sdk_calls) == 2
    expected_key = "memorii-directory-checkpoint-controlled-sdk" if mode == "controlled" else "fixture-credential"
    assert constructions[0] == {"api_key": expected_key, "timeout": 10.0, "max_retries": 0}
    assert len(credential_reads) == (0 if mode == "controlled" else 2)
    assert sdk_calls[0]["input"] == [
        {"role": "system", "content": [{"type": "input_text", "text": PROJECT_ASSERTIONS_PROMPT}]},
        {"role": "user", "content": [{"type": "input_text", "text": text}]},
    ]
    assert sdk_calls[0] == sdk_calls[1]
    assert sdk_calls[0]["model"] == extraction_model
    attempts = transport.attempts()
    assert [item.outcome for item in attempts] == ["sdk_error", "response_received"]
    assert [item.ordinal for item in attempts] == [1, 2]
    assert len({item.attempt_id for item in attempts}) == 2
    assert all(item.request_digest == issued_request.request_digest for item in attempts)
    assert all(item.requested_model == extraction_model for item in attempts)
    assert attempts[0].actual_model is None
    assert attempts[0].provider_status == ProviderAttemptStatus.PROVIDER_ERROR
    assert attempts[0].failure_code == ExtractionFailureCode.PROVIDER_ERROR
    assert attempts[1].actual_model == actual_model
    assert attempts[1].semantic_validation == ("accepted" if failure is None else "invalid_evidence")
    assert attempts[1].failure_code == failure
    assert attempts[1].provider_status == (
        ProviderAttemptStatus.SCHEMA_ERROR if failure == ExtractionFailureCode.SCHEMA_VALIDATION
        else ProviderAttemptStatus.SUCCEEDED
    )

    clock = [now]
    if mode == "controlled":
        composition = build_directory_checkpoint_normalization(
            resource_policy=profile, egress_policy=repository, sources=(allowed,), sdk_factory=sdk_factory,
            authorization_is_current=lambda: True, now_provider=lambda: clock[0],
        )
    else:
        with pytest.raises(ValueError, match="egress model does not match"):
            build_governed_live_normalization(
                resource_policy=packaged_profile, extraction_model="gpt-5.4-nano",
                extraction_model_release_sha256=release_sha256, egress_policy=repository,
                sources=(allowed,), credential_resolver=credential_resolver,
                authorization_is_current=lambda: True, now_provider=lambda: clock[0],
            )
        composition = build_governed_live_normalization(
            resource_policy=packaged_profile, extraction_model=extraction_model,
            extraction_model_release_sha256=release_sha256, egress_policy=repository,
            sources=(allowed,), credential_resolver=credential_resolver,
            authorization_is_current=lambda: True, now_provider=lambda: clock[0],
        )
        assert profile.provider_binding_digest != packaged_profile.provider_binding_digest
        assert profile.policy_digest != packaged_profile.policy_digest
        assert profile.provider_model_release_sha256 == release_sha256
        different_release = packaged_profile.for_extraction_model(extraction_model, release_sha256="8" * 64)
        assert different_release.provider_binding_digest != profile.provider_binding_digest
        assert different_release.policy_digest != profile.policy_digest
        assert packaged_profile.provider_model is None
    assert composition.new_normalization_builder().bootstrap_v3_resource_policy == profile
    assert composition.new_normalization_builder().authority_provider is not composition.new_normalization_builder().authority_provider
    assert composition.egress_policy is repository and composition.attempts() == ()
    policy = composition.policy_provider.current_policy(source_id=source.source_id, source_digest=source.source_digest)
    clock[0] += timedelta(seconds=1)
    assert composition.policy_provider.current_policy(source_id=source.source_id, source_digest=source.source_digest) == policy
    owner = next(rule for rule in policy.arbitration_bundle.trust_policy.rules if rule.predicate_id == "project_owner")
    assert owner.eligible_authority_classes == frozenset({"enrolled_directory", "authenticated_participant"})
    assert owner.authority_rank_by_class == {"enrolled_directory": 20, "authenticated_participant": 10}

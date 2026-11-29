"""Join real signed native capture to the local installed semantic writer."""

from datetime import UTC, datetime, timedelta

import pytest
from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest, ManagedHostEnrollment
from memorii.core.harness_state.native_memory_authority import (
    NativeMemoryAuthority,
    NativeMemoryAuthorityError,
    NativeMemoryDeploymentRequest,
)
from memorii.core.harness_state.native_memory_recall import NativeMemoryRecallRequest, read_native_memory_in_fence
from memorii.core.harness_state.native_memory_submission import (
    activate_native_memory_processing,
    submit_native_observation_fact,
)
from memorii.core.harness_state.native_sources import NativeSourceCaptureRequest, NativeSourceService
from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
from memorii.core.memory_evolution import bootstrap_group_primary
from memorii.core.semantic_ingestion.contracts import (
    ProviderCorrection,
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
from memorii.core.storage_administration.operator import mint_owner_capability
from memorii.core.storage_administration.service import StorageAdministrationService


def test_native_writer_commits_exact_signed_source_and_reuses_terminal(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    with StorageAdministrationService(tmp_path / "installation") as administration:
        administration.initialize()
        owner = mint_owner_capability(administration, "owner:test")
        enrolled = ManagedHostEnrollment(administration)
        expiry = datetime.now(UTC) + timedelta(hours=2)
        source = NativeSourceScope(kind="pi", session_id="session:earlier")
        profile = NativeCaptureProfile(agent_id="agent:local", language="en")
        credential_file = tmp_path / "credential"
        enrollment = enrolled.enroll(
            HostEnrollmentRequest(
                operation_id="enroll-earlier", principal="operator:test", source=source, goal="Track project ownership",
                expires_at=expiry, native_capture_profile=profile,
            ),
            capability=owner, credential_file=credential_file,
        )
        eligible = NativeMemoryAuthority(administration)
        eligible.configure(
            NativeMemoryDeploymentRequest(
                task_id=enrollment.task_id, principal="operator:test", agent_id=profile.agent_id, expires_at=expiry,
            ),
            capability=owner,
        )
        grant = eligible.issue(enrollment.command_grant_id, ("process", "recall"), capability=owner)
        activate_native_memory_processing(administration, capability=owner, grant=grant)
        spool = open_managed_spool(administration)
        native = NativeSourceService(administration, enrolled.credentials, spool, None, enrollment=enrolled)
        evidence = "Mars Venus 001 project owner is Ada."
        secret = credential_file.read_text()
        receipt = native.capture(secret, NativeSourceCaptureRequest(
            task_id=enrollment.task_id, source=source, delivery_id="project-owner", text=evidence,
        ))
        assert receipt.operation_origin is not None
        entry = spool.find(receipt.operation_origin)
        assert entry is not None
        proposal = ProviderSemanticProposal(
            mentions=(
                ProviderMention(
                    local_id="project", mention_quote="Mars Venus 001", mention_context_quote=evidence,
                    proposed_type="ProjectId",
                ),
                ProviderMention(
                    local_id="owner", mention_quote="Ada", mention_context_quote=evidence, proposed_type="PersonName",
                ),
            ),
            facts=(ProviderFact(
                local_id="claim", predicate_id="project_owner", subject_entity_ref="project",
                object=ProviderEntityObject(entity_ref="owner"), assertion_quote=evidence,
                predicate_anchor_quote="owner", polarity="positive", commitment="asserted",
            ),),
            abstained=False,
        )

        def submit():
            return submit_native_observation_fact(
                administration, capability=owner, entry=entry, proposal=proposal, evidence_quote=evidence,
            )

        first = submit()
        assert first.response.status == "committed", first.response
        assert len(first.projection_ids) == 1
        assert submit() == first
        with administration.verified_operation_context():
            recalled = read_native_memory_in_fence(
                administration,
                NativeMemoryRecallRequest(task_id=enrollment.task_id, source=source, query="Mars Venus 001 owner"),
                deployment=grant.deployment,
            )
        assert [(fact.predicate_id, fact.subject, fact.object) for fact in recalled.facts] == [
            ("project_owner", "Mars Venus 001", "Ada"),
        ]
        assert evidence not in recalled.model_dump_json()
        replacement = " Correction: Mars Venus 001 project owner is Bob."
        corrected_fact = proposal.facts[0]
        correction = ProviderSemanticProposal(
            mentions=proposal.mentions + (
                ProviderMention(
                    local_id="replacement-project", mention_quote="Mars Venus 001",
                    mention_context_quote=replacement, proposed_type="ProjectId",
                ),
                ProviderMention(
                    local_id="replacement-owner", mention_quote="Bob",
                    mention_context_quote=replacement, proposed_type="PersonName",
                ),
            ),
            corrections=(ProviderCorrection(
                local_id="correct-project-owner", corrected_fact=corrected_fact,
                replacement_fact=corrected_fact.model_copy(update={
                    "local_id": "replacement-claim", "subject_entity_ref": "replacement-project",
                    "object": ProviderEntityObject(entity_ref="replacement-owner"), "assertion_quote": replacement,
                }),
                assertion_quote=replacement, correction_anchor_quote="Correction",
            ),),
            abstained=False,
        )
        receipt2 = native.capture(secret, NativeSourceCaptureRequest(
            task_id=enrollment.task_id, source=source, delivery_id="correct-project-owner",
            text=evidence + replacement,
        ))
        assert receipt2.operation_origin is not None
        entry2 = spool.find(receipt2.operation_origin)
        assert entry2 is not None
        corrected = submit_native_observation_fact(
            administration, capability=owner, entry=entry2, proposal=correction, evidence_quote=replacement,
        )
        assert corrected.response.status == "committed", corrected.response
        assert len(corrected.projection_ids) == 1
        decoded_types: list[str] = []
        decode = bootstrap_group_primary.decode_semantic_contract

        def observe_decode(raw, contract):
            decoded_types.append(contract.__name__)
            return decode(raw, contract)

        with monkeypatch.context() as patch, administration.verified_operation_context():
            patch.setattr(bootstrap_group_primary, "decode_semantic_contract", observe_decode)
            revised_recall = read_native_memory_in_fence(
                administration,
                NativeMemoryRecallRequest(task_id=enrollment.task_id, source=source, query="Mars Venus 001 owner"),
                deployment=grant.deployment,
            )
        assert tuple(fact.object for fact in revised_recall.facts) == ("Bob",)
        assert decoded_types == [
            "BootstrapGraphGroupCommitRequestV3", "BootstrapGraphGroupCommitReloadV3",
        ] * 2
        later = native.capture(secret, NativeSourceCaptureRequest(
            task_id=enrollment.task_id, source=source, delivery_id="later-user-question", text="What is next?",
        ))
        assert receipt.source_admission is not None and later.source_admission is not None
        assert later.source_admission.source_id != receipt.source_admission.source_id
        eligible.revoke(grant.grant_id, capability=owner)
        with pytest.raises(NativeMemoryAuthorityError, match="grant is unavailable"):
            submit()

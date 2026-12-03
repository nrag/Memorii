from datetime import UTC, datetime, timedelta

import pytest
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
)
from memorii.core.memory_evolution.directory_source import OwnershipSubjectV1
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedHostIngress
from memorii.core.memory_evolution.time_contracts import TimeInterval
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.provider.catalog_read_workflow import CatalogReadHostRequest
from memorii.core.provider.directory_read import (
    DirectoryReportEvidence,
    RankedOwnershipEvidenceRequestV1,
    RankedOwnershipEvidenceResponseV1,
    _row_covers,
    read_directory_reports,
    read_ranked_ownership_evidence,
    verify_project_owner_claim_provenance,
)
from memorii.core.scoped_context.authority import InProcessScopedReadAuthority, ScopedNamespaceGrantRow
from memorii.core.semantic_ingestion.catalog_authority import AuthenticatedPrincipalAgent
from memorii.core.semantic_ingestion.contracts import PredicateTrustRule, TrustPolicySnapshot
from memorii.core.storage_administration.revoked_identity_view import RevokedIdentityView
from memorii.domain.enums import CommitStatus, MemoryDomain
from tests.fixtures.semantic_ingestion.scenario_fixture_authority import _ScenarioIngressResolver


def test_report_read_denies_without_current_grant_and_scope():
    now = datetime.now(UTC)
    release = BootstrapProfileReleaseBuilder.build(enabled=True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=release.payloads, enabled=True)
    resolver = _ScenarioIngressResolver()
    host_ingress = AuthenticatedHostIngress(
        provider_identity="scenario-test-host", principal_handle="host", session_handle="session", received_at=now
    )
    ingress = resolver.resolve(host_ingress, now)
    authority = InProcessScopedReadAuthority(now_provider=lambda: now)
    handle = authority.provision(
        host_task_id="scenario-task",
        host_state_id="state",
        rows=(
            ScopedNamespaceGrantRow(
                domain=MemoryDomain.SEMANTIC, user_id="scenario-principal", agent_id="scenario-agent"
            ),
        ),
        expires_at=now + timedelta(minutes=1),
    )
    host = CatalogReadHostRequest(
        handle=handle,
        task_id="scenario-task",
        state_id="state",
        installation_partition_id="scenario-tenant",
        session_id="scenario-session",
        authenticated=AuthenticatedPrincipalAgent(principal_id="scenario-principal", agent_id="scenario-agent"),
        fact_scope="task:scenario-task",
        binding_is_current=lambda: True,
    )
    request = RankedOwnershipEvidenceRequestV1(
        subject=OwnershipSubjectV1(
            connector_namespace="org_directory",
            tenant_partition_id="scenario-tenant",
            fact_scope="task:scenario-task",
            kind="project",
            external_id="opaque-project",
        ),
        reference_time=now,
    )
    kwargs = dict(
        ingress=ingress,
        resolve_current_ingress=lambda: ingress,
        host_request=host,
        host_authority=authority,
        memory_plane=MemoryPlaneService(),
        atomic_store=None,
        verified_profile=profile,
        report_policy_digest="1" * 64,
        suppression_view=lambda records: RevokedIdentityView.empty(),
        now_provider=lambda: now,
    )
    assert read_directory_reports(request, **kwargs).status == "denied"
    policy = TrustPolicySnapshot.create(
        policy_revision="test-policy",
        system_effective_interval=TimeInterval(start=now - timedelta(days=1), end=now + timedelta(days=1)),
        rules=(
            PredicateTrustRule(
                predicate_id="project_owner",
                eligible_authority_classes=frozenset({"official"}),
                authority_rank_by_class={"official": 1},
            ),
        ),
    )
    result = read_ranked_ownership_evidence(request, trust_policy=policy, **kwargs)
    assert result.status == "denied" and result.selected is None and not result.reports
    authority.revoke(handle)
    assert read_directory_reports(request, **kwargs).status == "denied"
    mismatch = request.model_copy(
        update={"subject": request.subject.model_copy(update={"tenant_partition_id": "other"})}
    )
    assert read_directory_reports(mismatch, **kwargs).status == "denied"


def test_empty_ranked_response_cannot_carry_report_content():
    report = DirectoryReportEvidence(
        source_id="source",
        content_digest="1" * 64,
        observed_at=datetime.now(UTC),
        quote="someone said Iris",
        owner_start=13,
        owner_end=17,
        proposition_start=0,
        proposition_end=17,
    )
    with pytest.raises(ValueError, match="content-free"):
        RankedOwnershipEvidenceResponseV1(status="empty", reports=(report,))


def test_one_namespace_row_must_cover_every_selected_id_and_report_namespace():
    projection = CanonicalMemoryRecord(
        memory_id="claim", domain=MemoryDomain.SEMANTIC, text="", status=CommitStatus.COMMITTED, user_id="alice", agent_id="agent", task_id=None
    )
    report = CanonicalMemoryRecord(
        memory_id="source", domain=MemoryDomain.TRANSCRIPT, text="", status=CommitStatus.COMMITTED, user_id="alice", agent_id="agent", task_id="other"
    )
    projection_row = ScopedNamespaceGrantRow(
        domain=MemoryDomain.SEMANTIC, user_id="alice", agent_id="agent", allowed_record_ids=frozenset({"claim"})
    )
    foreign_row = ScopedNamespaceGrantRow(
        domain=MemoryDomain.SEMANTIC,
        user_id="alice",
        agent_id="agent",
        task_id="other",
        allowed_record_ids=frozenset({"source", "claim"}),
    )
    assert not any(
        _row_covers(row, projection, required_ids=frozenset({"claim", "source"}))
        for row in (projection_row, foreign_row)
    )
    assert not _row_covers(projection_row, report, required_ids=frozenset({"source"}))
    assert _row_covers(foreign_row, report, required_ids=frozenset({"source"}))


def test_claim_provenance_rejects_expired_policy_before_inspecting_claim():
    now = datetime.now(UTC)
    policy = TrustPolicySnapshot.create(
        policy_revision="test-policy",
        system_effective_interval=TimeInterval(start=now - timedelta(days=2), end=now - timedelta(days=1)),
        rules=(
            PredicateTrustRule(
                predicate_id="project_owner",
                eligible_authority_classes=frozenset({"official"}),
                authority_rank_by_class={"official": 1},
            ),
        ),
    )
    assert (
        verify_project_owner_claim_provenance(
            detached=None,
            projection=None,
            subject=None,
            ingress=None,
            atomic_store=None,
            verified_profile=None,  # type: ignore[arg-type]
            trust_policy=policy,
            server_time=now,
            reference_time=now,
        )
        is None
    )

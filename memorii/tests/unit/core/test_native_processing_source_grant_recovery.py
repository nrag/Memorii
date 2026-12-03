"""Positive source issuance must extend only the exact sealed provider inventory."""

from datetime import UTC, datetime

import pytest
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.persistence.runtime_contracts import canonical_runtime_digest
from memorii.core.semantic_ingestion.catalog_authority import (
    AuthenticatedPrincipalAgent,
    SourceScopeGrant,
    StructuredGrantState,
    structured_grant_state_record_id,
)
from memorii.core.storage_administration.provider_authority_recovery import (
    ProviderAuthorityInventory,
    provider_authority_coordinate,
    require_exact_native_processing_source_grant_issuance,
)
from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility


def _source_record(deployment: str, session: str, *, active: bool = True) -> CanonicalMemoryRecord:
    scope = "session:" + session
    grant = SourceScopeGrant(
        grant_id="native-processing-source:" + canonical_runtime_digest((deployment, scope)),
        grant_version=1, source_scope=scope, authenticated=AuthenticatedPrincipalAgent(principal_id="holder", agent_id="agent"),
    )
    state = StructuredGrantState(schema_version=1, grant_kind="source", grant=grant, active=active)
    return CanonicalMemoryRecord(
        memory_id=structured_grant_state_record_id("source", grant.grant_id),
        domain=MemoryDomain.EXECUTION, text="", content={"state": state.model_dump(mode="json")},
        status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_structured_grant_state",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC), visibility=MemoryRecordVisibility.INTERNAL_CONTROL,
    )


def _inventory(*records: CanonicalMemoryRecord) -> ProviderAuthorityInventory:
    return ProviderAuthorityInventory(records=tuple(sorted(
        (provider_authority_coordinate(record) for record in records), key=lambda row: row.record_id_digest,
    )))


def test_sealed_processing_addition_keeps_historical_denials_and_rejects_other_edits() -> None:
    deployment = "1" * 64
    issued = _source_record(deployment, "2" * 64)
    denied = _source_record(deployment, "3" * 64, active=False)
    existing = _source_record(deployment, "4" * 64)
    retained = _inventory(existing, denied)
    before = _inventory(existing)
    after = _inventory(existing, issued)

    def reconcile(
        selected: ProviderAuthorityInventory, expected_deployment: str = deployment,
    ) -> ProviderAuthorityInventory:
        return require_exact_native_processing_source_grant_issuance(
            retained, before, selected, issued, deployment_digest=expected_deployment,
        )

    assert reconcile(after) == _inventory(existing, denied, issued)
    with pytest.raises(RecoveryAuthorityError, match="one active native source"):
        reconcile(after, "5" * 64)
    with pytest.raises(RecoveryAuthorityError, match="changed other selected authority"):
        reconcile(_inventory(_source_record(deployment, "4" * 64, active=False), issued))
    with pytest.raises(RecoveryAuthorityError, match="must be absent"):
        require_exact_native_processing_source_grant_issuance(
            retained, before, _inventory(existing, _source_record(deployment, "3" * 64)),
            _source_record(deployment, "3" * 64), deployment_digest=deployment,
        )

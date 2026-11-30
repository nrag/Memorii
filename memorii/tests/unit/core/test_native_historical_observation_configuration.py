"""Authenticate an expired original deployment only for archive replay."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from memorii.core.harness_state.native_memory_authority import (
    NativeMemoryAuthorityError,
    NativeMemoryDeployment,
    NativeMemoryGrant,
    verify_signed_native_deployment,
)
from memorii.core.harness_state.write_authority import NativeSourceScope
from memorii.core.persistence.key_owner import NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE, LocalSigningKeyOwner
from memorii.core.persistence.runtime_contracts import canonical_runtime_digest
from memorii.core.semantic_ingestion.catalog_authority import ThreePredicateSeedCatalogAuthorityRepository
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    CurrentBootstrapV3AuthorityError,
    CurrentReleaseBootstrapV3HostMaterialBuilder,
    native_bootstrap_package_digest,
    native_local_bootstrap_authorization,
    verify_native_historical_observation_configuration,
)


def _expired_deployment(package_digest: str) -> NativeMemoryDeployment:
    payload = {
        "kind": "deployment", "protocol_version": 1, "task_id": "task", "principal": "holder", "agent_id": "agent",
        "installation_id": "installation", "repository_id": "repository", "generation_id": "original-generation",
        "package_digest": package_digest,
        "catalog_digest": ThreePredicateSeedCatalogAuthorityRepository().resolve_base().catalog_digest,
        "issued_at": "2021-01-01T00:00:00Z", "expires_at": "2021-01-01T01:00:00Z",
    }
    return NativeMemoryDeployment.model_validate({**payload, "deployment_id": canonical_runtime_digest(payload)})


def test_expired_original_deployment_selects_only_the_archive_verifier(tmp_path: Path) -> None:
    signer = LocalSigningKeyOwner(tmp_path / "keys")
    signer.create_key("archive")
    signer.create_key("other")
    original = signer.public_key_bytes("archive")

    def envelope(payload: NativeMemoryDeployment | NativeMemoryGrant) -> bytes:
        body = payload.model_dump(mode="json")
        signature = signer.sign("archive", NATIVE_MEMORY_AUTHORITY_SIGNATURE_PURPOSE, canonical_runtime_digest(body))
        return json.dumps({"payload": body, "signature": signature}).encode()

    expired = _expired_deployment(native_bootstrap_package_digest())
    raw = envelope(expired)
    with pytest.raises(NativeMemoryAuthorityError, match="signature is invalid"):
        verify_signed_native_deployment(raw, public_key=signer.public_key_bytes("other"))
    grant = NativeMemoryGrant(
        grant_id="native-memory-grant:" + canonical_runtime_digest((expired.deployment_id, "credential")),
        deployment=expired, credential_id="credential", command_grant_id="credential", command_grant_epoch=1,
        source=NativeSourceScope(kind="pi", session_id="source"), permissions=("recall",), expires_at=expired.expires_at,
    )
    with pytest.raises(NativeMemoryAuthorityError, match="requires a deployment envelope"):
        verify_signed_native_deployment(envelope(grant), public_key=original)

    verified = verify_signed_native_deployment(raw, public_key=original)
    assert verified == expired
    history, target = verify_native_historical_observation_configuration(verified)
    assert target.registry_history is history
    assert target.configuration.now_provider() == expired.issued_at
    assert target.configuration.expires_at == expired.expires_at < datetime.now(UTC)
    with pytest.raises(CurrentBootstrapV3AuthorityError, match="authorization is unavailable"):
        CurrentReleaseBootstrapV3HostMaterialBuilder.build(
            authorization=native_local_bootstrap_authorization(verified),
            now=datetime.now(UTC), native_authority_is_current=lambda: True,
        )

    wrong_package = verify_signed_native_deployment(envelope(_expired_deployment("a" * 64)), public_key=original)
    with pytest.raises(CurrentBootstrapV3AuthorityError, match="package is substituted"):
        verify_native_historical_observation_configuration(wrong_package)

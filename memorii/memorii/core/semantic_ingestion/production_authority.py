"""Verified production authority for public semantic-ingestion composition."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from re import fullmatch
from typing import NoReturn, cast

from memorii.core.memory_evolution.bootstrap_profile import (
    HostBootstrapCapability,
    HostBootstrapMaterialVerifier,
    HostVerifiedBootstrapMaterial,
)
from memorii.core.memory_evolution.capability_monitoring import (
    CapabilityAuthorizationCheckpoint,
    CapabilityEvidenceWindow,
    CapabilityEvidenceWindowProvider,
    CapabilityMonitoringPolicy,
)
from memorii.core.memory_evolution.deployment_authorization import (
    ArtifactDeploymentAuthorizationCurrentTrustVerifier,
    DeploymentAuthorizationArtifact,
    DeploymentAuthorizationArtifactVerifier,
    DeploymentAuthorizationCurrentTrustVerifier,
    DeploymentAuthorizationError,
    Ed25519DeploymentAuthorizationKeyring,
    InstalledProductionRevocationReader,
)
from memorii.core.memory_evolution.directory_source import HostOwnershipIntakeAuthority
from memorii.core.memory_evolution.ingestion_contracts import (
    AuthenticatedIngressContextResolver,
    encode_typed_value,
)
from memorii.core.semantic_ingestion.contracts import contract_digest

_FACTORY_SYMBOL = (
    "memorii.core.semantic_ingestion.production_authority."
    "build_verified_production_host_authority"
)
_VERIFICATION_SYMBOL = (
    "memorii.core.memory_evolution.bootstrap_profile."
    "HostBootstrapMaterialVerifier.verify"
)
_ISSUANCE_TOKEN = object()
_MONITORING_ISSUANCE_TOKEN = object()


def _installed_path(value: object, *, failure: str) -> Path:
    if not isinstance(value, str):
        raise ValueError(failure)
    path = Path(value)
    if not path.is_absolute():
        raise ValueError(failure)
    current = path
    while current.parent != current:
        if current.is_symlink():
            raise ValueError(failure)
        current = current.parent
    return path


def _installed_bytes(path: Path, *, failure: str) -> bytes:
    try:
        value = path.read_bytes()
    except OSError as exc:
        raise ValueError(failure) from exc
    if not value:
        raise ValueError(failure)
    return value


class _InstalledCapabilityEvidenceWindowProvider:
    """Read bounded scheduler evidence from a fixed operator-owned file."""

    def __init__(self, evidence_path: Path) -> None:
        self._evidence_path = evidence_path

    def load_evidence_windows(
        self, *, max_items: int
    ) -> tuple[CapabilityEvidenceWindow, ...]:
        if not isinstance(max_items, int) or max_items < 1:
            raise ValueError("installed monitoring evidence limit")
        try:
            raw = _installed_bytes(
                self._evidence_path, failure="installed monitoring evidence"
            )
            decoded = json.loads(raw)
        except (TypeError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError("installed monitoring evidence") from exc
        if not isinstance(decoded, list):
            raise ValueError("installed monitoring evidence")
        windows = tuple(CapabilityEvidenceWindow.model_validate(item) for item in decoded)
        if len(windows) > max_items:
            windows = windows[:max_items]
        return windows


def build_installed_capability_monitoring_authorities(
    *,
    configuration: object,
    server_time: datetime,
    now_provider: Callable[[], datetime],
) -> tuple[VerifiedCapabilityMonitoringAuthority, ...]:
    """Build monitoring only from a closed, operator-installed authority set.

    Configuration contains public verification material and absolute artifact
    coordinates.  It contains no signer and is rejected as a unit on any
    malformed, substituted, expired, unknown-key, or revoked authority.
    """
    required = {
        "public_keys",
        "deployment_authorization_path",
        "monitoring_policy_path",
        "initial_evidence_path",
        "ongoing_evidence_path",
        "revocation_reader_root",
    }
    if type(configuration) is not dict or set(configuration) != required:
        raise ValueError("installed capability monitoring configuration")
    keys_value = configuration["public_keys"]
    if type(keys_value) is not dict:
        raise ValueError("installed capability monitoring configuration")
    try:
        keys = {
            str(reference): bytes.fromhex(str(encoded))
            for reference, encoded in keys_value.items()
        }
        keyring = Ed25519DeploymentAuthorizationKeyring(keys)
        artifact_path = _installed_path(
            configuration["deployment_authorization_path"],
            failure="installed capability monitoring configuration",
        )
        policy_path = _installed_path(
            configuration["monitoring_policy_path"],
            failure="installed capability monitoring configuration",
        )
        initial_path = _installed_path(
            configuration["initial_evidence_path"],
            failure="installed capability monitoring configuration",
        )
        ongoing_path = _installed_path(
            configuration["ongoing_evidence_path"],
            failure="installed capability monitoring configuration",
        )
        revocation_root = _installed_path(
            configuration["revocation_reader_root"],
            failure="installed capability monitoring configuration",
        )
        policy = CapabilityMonitoringPolicy.model_validate_json(
            _installed_bytes(policy_path, failure="installed monitoring policy")
        )
        initial = CapabilityEvidenceWindow.model_validate_json(
            _installed_bytes(initial_path, failure="installed monitoring baseline")
        )
        raw_authorization = _installed_bytes(
            artifact_path, failure="installed deployment authorization"
        )
        reader = InstalledProductionRevocationReader().from_fixed_configuration(
            {"reader_root": str(revocation_root)}, now_provider=now_provider
        )
        authority = build_verified_capability_monitoring_authority(
            deployment_authorization_bytes=raw_authorization,
            deployment_authorization_verifier=DeploymentAuthorizationArtifactVerifier(keyring),
            deployment_authorization_current_trust_verifier=(
                ArtifactDeploymentAuthorizationCurrentTrustVerifier(
                    artifact_verifier=DeploymentAuthorizationArtifactVerifier(keyring),
                    current_trust_check=reader,
                )
            ),
            policy=policy,
            initial_evidence=initial,
            evidence_provider=_InstalledCapabilityEvidenceWindowProvider(ongoing_path),
            server_time=server_time,
        )
    except (DeploymentAuthorizationError, TypeError, ValueError) as exc:
        raise ValueError("installed capability monitoring authority") from exc
    if authority is None:
        raise ValueError("installed capability monitoring authority")
    return (authority,)


@dataclass(frozen=True)
class ProductionAuthorityOperationToken:
    """Non-serializable identity marker for a factory-issued authority."""

    def __reduce__(self) -> NoReturn:
        raise TypeError("production authority operation tokens are not serializable")


@dataclass(frozen=True)
class ProductionAuthorityCompositionReceipt:
    """Ephemeral receipt issued only after production material verification."""

    authority_digest: str
    verified_material_digest: str
    verification_digest: str
    trust_domain: str
    factory_symbol: str
    verification_symbol: str
    _token: ProductionAuthorityOperationToken

    def __reduce__(self) -> NoReturn:
        raise TypeError("production authority receipts are not serializable")


@dataclass(frozen=True)
class VerifiedProductionHostAuthority:
    """Opaque verified inputs consumed by the public production roots only."""

    _capability: HostBootstrapCapability
    _verifier: HostBootstrapMaterialVerifier
    _material: HostVerifiedBootstrapMaterial
    _ingress_resolver: AuthenticatedIngressContextResolver
    _structured_submission_authority_resolver: object | None
    receipt: ProductionAuthorityCompositionReceipt
    _issuance_token: object


@dataclass(frozen=True)
class VerifiedCapabilityMonitoringAuthority:
    """Signed capability-baseline authority plus its host evidence source."""

    _policy: CapabilityMonitoringPolicy
    _initial_evidence: CapabilityEvidenceWindow
    _evidence_provider: CapabilityEvidenceWindowProvider
    _deployment_artifact: DeploymentAuthorizationArtifact
    _deployment_authorization_bytes: bytes
    _current_trust_verifier: DeploymentAuthorizationCurrentTrustVerifier
    _issuance_token: object


def capability_monitoring_authority_is_current(
    authority: VerifiedCapabilityMonitoringAuthority, *, server_time: datetime
) -> bool:
    """Revalidate the retained signed deployment coordinates at each use."""
    artifact = authority._deployment_artifact
    try:
        return authority._current_trust_verifier.verify_current(
            raw=authority._deployment_authorization_bytes, server_time=server_time,
            purpose="semantic_ingestion_capability_baseline", target_kind="capability_baseline",
            target_artifact_digest=artifact.target_artifact_digest,
            capability_fingerprint=authority._policy.capability_fingerprint,
            authority_snapshot_digest=artifact.authority_snapshot_digest,
            active_epoch=artifact.active_epoch,
        ) == artifact
    except DeploymentAuthorizationError:
        return False


@contextmanager
def capability_monitoring_authority_current_use(
    authority: VerifiedCapabilityMonitoringAuthority, *, server_time: datetime
) -> Iterator[bool]:
    """Hold the host-owned revocation linearizer for one group CAS."""
    artifact = authority._deployment_artifact
    manager = authority._current_trust_verifier.verify_current_use(
        raw=authority._deployment_authorization_bytes,
        server_time=server_time,
        purpose="semantic_ingestion_capability_baseline",
        target_kind="capability_baseline",
        target_artifact_digest=artifact.target_artifact_digest,
        capability_fingerprint=authority._policy.capability_fingerprint,
        authority_snapshot_digest=artifact.authority_snapshot_digest,
        active_epoch=artifact.active_epoch,
    )
    with ExitStack() as stack:
        try:
            current = stack.enter_context(manager)
        except DeploymentAuthorizationError:
            yield False
            return
        yield current == artifact


def capability_monitoring_authority_checkpoint(
    authority: VerifiedCapabilityMonitoringAuthority,
) -> CapabilityAuthorizationCheckpoint:
    """Expose the complete signed deployment coordinate set for durable binding."""
    artifact = authority._deployment_artifact
    values = {
        "capability_fingerprint": authority._policy.capability_fingerprint,
        "monitoring_policy_digest": authority._policy.policy_digest,
        "deployment_authorization_digest": artifact.authorization_digest,
        "deployment_artifact_raw_digest": sha256(authority._deployment_authorization_bytes).hexdigest(),
        "target_artifact_digest": artifact.target_artifact_digest,
        "approval_release_digest": artifact.verified_capability_baseline_approval_release_digest,
        "expires_at": artifact.expires_at,
        "signer_subject_id": artifact.signer_subject_id,
        "signing_key_reference": artifact.signing_key_reference,
        "authority_snapshot_digest": artifact.authority_snapshot_digest,
        "active_epoch": artifact.active_epoch,
    }
    assert values["approval_release_digest"] is not None
    return CapabilityAuthorizationCheckpoint(
        **values,
        checkpoint_digest=contract_digest(
            b"memorii.semantic-ingestion.capability-authorization-checkpoint.v1", values
        ),
    )


def build_verified_capability_monitoring_authority(
    *,
    deployment_authorization_bytes: bytes,
    deployment_authorization_verifier: DeploymentAuthorizationArtifactVerifier,
    deployment_authorization_current_trust_verifier: DeploymentAuthorizationCurrentTrustVerifier,
    policy: CapabilityMonitoringPolicy,
    initial_evidence: CapabilityEvidenceWindow,
    evidence_provider: CapabilityEvidenceWindowProvider,
    server_time: datetime,
) -> VerifiedCapabilityMonitoringAuthority | None:
    """Bind a monitor policy to a verified signed capability-baseline release."""

    if not hasattr(evidence_provider, "load_evidence_windows"):
        return None
    try:
        policy = CapabilityMonitoringPolicy.model_validate_json(
            policy.model_dump_json()
        )
        initial_evidence = CapabilityEvidenceWindow.model_validate_json(
            initial_evidence.model_dump_json()
        )
        raw = bytes(deployment_authorization_bytes)
        artifact = deployment_authorization_verifier.verify(raw, server_time=server_time)
    except (DeploymentAuthorizationError, TypeError, ValueError):
        return None
    baseline_digest = contract_digest(
        b"memorii.semantic-ingestion.capability-monitoring-baseline.v1",
        {
            "monitoring_policy_digest": policy.policy_digest,
            "initial_evidence_window_digest": initial_evidence.evidence_window_digest,
        },
    )
    if (
        artifact.purpose != "semantic_ingestion_capability_baseline"
        or artifact.target_kind != "capability_baseline"
        or artifact.target_artifact_digest != baseline_digest
        or artifact.capability_fingerprint != policy.capability_fingerprint
        or initial_evidence.capability_fingerprint != policy.capability_fingerprint
        or initial_evidence.monitoring_policy_digest != policy.policy_digest
        or artifact.verified_capability_baseline_approval_release_digest is None
        or artifact.active_epoch != 1
    ):
        return None
    current = deployment_authorization_current_trust_verifier.verify_current(
        raw=raw, server_time=server_time,
        purpose="semantic_ingestion_capability_baseline", target_kind="capability_baseline",
        target_artifact_digest=baseline_digest,
        capability_fingerprint=policy.capability_fingerprint,
        authority_snapshot_digest=artifact.authority_snapshot_digest,
        active_epoch=artifact.active_epoch,
    )
    if current != artifact:
        return None
    return VerifiedCapabilityMonitoringAuthority(
        _policy=policy,
        _initial_evidence=initial_evidence,
        _evidence_provider=evidence_provider,
        _deployment_artifact=artifact,
        _deployment_authorization_bytes=raw,
        _current_trust_verifier=deployment_authorization_current_trust_verifier,
        _issuance_token=_MONITORING_ISSUANCE_TOKEN,
    )


def verified_capability_monitoring_authority_inputs(
    authorities: tuple[VerifiedCapabilityMonitoringAuthority, ...],
) -> tuple[
    tuple[CapabilityMonitoringPolicy, ...],
    CapabilityEvidenceWindowProvider | None,
    tuple[CapabilityEvidenceWindow, ...],
]:
    """Return verified monitor inputs and signed initialization coordinates."""

    if any(
        type(authority) is not VerifiedCapabilityMonitoringAuthority
        or authority._issuance_token is not _MONITORING_ISSUANCE_TOKEN
        for authority in authorities
    ):
        raise ValueError("verified capability monitoring authority is invalid")
    providers = {id(authority._evidence_provider) for authority in authorities}
    if len(providers) > 1:
        raise ValueError(
            "verified capability monitoring authorities use different evidence providers"
        )
    return (
        tuple(authority._policy for authority in authorities),
        authorities[0]._evidence_provider if authorities else None,
        tuple(authority._initial_evidence for authority in authorities),
    )


def build_verified_production_host_authority(
    *,
    host_bootstrap_capability: HostBootstrapCapability,
    host_bootstrap_material_verifier: HostBootstrapMaterialVerifier,
    server_time: datetime,
) -> VerifiedProductionHostAuthority | None:
    """Verify production host material once before public-root composition."""

    try:
        presentation = host_bootstrap_capability.load_bootstrap_material_presentation()
        material = (
            host_bootstrap_material_verifier.verify(
                presentation=presentation,
                required_trust_domain="production",
                server_time=server_time,
            )
            if presentation is not None
            else None
        )
    except (ImportError, OSError, RuntimeError, TypeError, ValueError):
        return None
    if (
        material is None
        or material.trust_domain != "production"
        or material.release_evidence.trust_domain != "production"
        or (
            material.ownership_intake_authority is not None
            and type(material.ownership_intake_authority) is not HostOwnershipIntakeAuthority
        )
    ):
        return None
    resolver = material.authenticated_ingress_resolver
    if not hasattr(resolver, "resolve"):
        return None
    structured_resolver = material.structured_submission_authority_resolver
    structured_resolver_digest = (
        material.structured_submission_authority_resolver_binding_digest
    )
    if (
        (structured_resolver is None) != (structured_resolver_digest is None)
        or (
            structured_resolver is not None
            and (
                not hasattr(structured_resolver, "resolve_submission_authority")
                or not isinstance(structured_resolver_digest, str)
                or fullmatch(r"[0-9a-f]{64}", structured_resolver_digest) is None
                or getattr(structured_resolver, "resolver_binding_digest", None)
                != structured_resolver_digest
            )
        )
    ):
        return None
    material_digest = _material_digest(material)
    verification_digest = sha256(
        encode_typed_value(
            {
                "verified_material_digest": material_digest,
                "release_evidence_digest": material.release_evidence.evidence_digest,
                "trust_domain": material.trust_domain,
            }
        )
    ).hexdigest()
    authority_digest = sha256(
        encode_typed_value(
            {
                "verified_material_digest": material_digest,
                "verification_digest": verification_digest,
                "trust_domain": material.trust_domain,
            }
        )
    ).hexdigest()
    receipt = ProductionAuthorityCompositionReceipt(
        authority_digest=authority_digest,
        verified_material_digest=material_digest,
        verification_digest=verification_digest,
        trust_domain="production",
        factory_symbol=_FACTORY_SYMBOL,
        verification_symbol=_VERIFICATION_SYMBOL,
        _token=ProductionAuthorityOperationToken(),
    )
    return VerifiedProductionHostAuthority(
        _capability=host_bootstrap_capability,
        _verifier=host_bootstrap_material_verifier,
        _material=material,
        _ingress_resolver=cast(AuthenticatedIngressContextResolver, resolver),
        _structured_submission_authority_resolver=structured_resolver,
        receipt=receipt,
        _issuance_token=_ISSUANCE_TOKEN,
    )


def verified_production_authority_inputs(
    authority: VerifiedProductionHostAuthority,
) -> tuple[
    HostBootstrapCapability,
    HostVerifiedBootstrapMaterial,
    AuthenticatedIngressContextResolver,
]:
    """Return factory-issued inputs, rejecting substituted opaque bundles."""

    if (
        type(authority) is not VerifiedProductionHostAuthority
        or authority._issuance_token is not _ISSUANCE_TOKEN
        or authority.receipt._token is None
        or authority.receipt.trust_domain != "production"
    ):
        raise ValueError("verified production host authority is invalid")
    ownership = authority._material.ownership_intake_authority
    if (
        (ownership is not None and type(ownership) is not HostOwnershipIntakeAuthority)
        or _material_digest(authority._material) != authority.receipt.verified_material_digest
    ):
        raise ValueError("verified production host material is substituted")
    return authority._capability, authority._material, authority._ingress_resolver


def verified_production_structured_submission_authority_resolver(
    authority: VerifiedProductionHostAuthority,
) -> object | None:
    """Return only the resolver sealed into factory-verified host material."""

    if (
        type(authority) is not VerifiedProductionHostAuthority
        or authority._issuance_token is not _ISSUANCE_TOKEN
        or authority.receipt._token is None
        or authority.receipt.trust_domain != "production"
    ):
        raise ValueError("verified production host authority is invalid")
    return authority._structured_submission_authority_resolver


def _material_digest(material: HostVerifiedBootstrapMaterial) -> str:
    body = {
        "artifact_payloads": material.artifact_payloads.model_dump(mode="python"),
        "release_evidence": material.release_evidence.model_dump(mode="python"),
        "profile_enabled": material.profile_enabled,
        "trust_domain": material.trust_domain,
    }
    if material.structured_submission_authority_resolver is not None:
        body["structured_submission_authority_resolver_binding_digest"] = (
            material.structured_submission_authority_resolver_binding_digest
        )
    if material.ownership_intake_authority is not None:
        body["ownership_intake_authority_binding_digest"] = material.ownership_intake_authority.binding_digest()
    return sha256(
        encode_typed_value(body)
    ).hexdigest()


__all__ = [
    "ProductionAuthorityCompositionReceipt",
    "ProductionAuthorityOperationToken",
    "VerifiedProductionHostAuthority",
    "VerifiedCapabilityMonitoringAuthority",
    "build_verified_capability_monitoring_authority",
    "build_installed_capability_monitoring_authorities",
    "capability_monitoring_authority_is_current",
    "capability_monitoring_authority_checkpoint",
    "build_verified_production_host_authority",
    "verified_capability_monitoring_authority_inputs",
    "verified_production_authority_inputs",
    "verified_production_structured_submission_authority_resolver",
]

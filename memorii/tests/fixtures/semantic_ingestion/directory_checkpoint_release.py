"""External test issuer for a one-run, publicly verified traceability release."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import cast

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from memorii.core.benchmark.directory_checkpoint_authority import DiagnosticReleaseInputs
from memorii.tools.semantic_ingestion_acceptance_watermark_store import (
    TraceabilityReleaseWatermarkStore,
    WatermarkAdvanced,
)
from memorii.tools.semantic_ingestion_signature_verifier import Ed25519SignatureVerifier, Ed25519VerificationKeyBinding
from memorii.tools.semantic_ingestion_traceability_registry import TraceabilityRegistry
from memorii.tools.semantic_ingestion_traceability_release import VerifierHeldTrustMaterial
from tests.fixtures.semantic_ingestion.current_release_chain import (
    BOOTSTRAP_PROFILE_TRUST_ANCHOR_DIGEST,
    _current_chain,
)

_PROFILES = ("profile-a", "profile-b", "profile-r", "profile-c", "profile-r2")
_DOMAIN = b"memorii:directory-checkpoint:release-public-key:v1\0"


def _time(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def build_directory_checkpoint_release(
    *,
    now: datetime,
    watermark_store: TraceabilityReleaseWatermarkStore,
    bootstrap_profile_coordinate: dict[str, object] | None = None,
    bootstrap_profile_trust_anchor_digest: str = BOOTSTRAP_PROFILE_TRUST_ANCHOR_DIGEST,
) -> tuple[DiagnosticReleaseInputs, str]:
    """Issue a one-run release and return signed bytes and public pins only."""
    if now.utcoffset() is None:
        raise ValueError("directory checkpoint provisioner requires an aware clock")
    private_keys = tuple(Ed25519PrivateKey.generate() for _ in _PROFILES)
    public_keys = tuple(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) for key in private_keys)
    bindings = tuple(
        Ed25519VerificationKeyBinding(profile, public_key, sha256(_DOMAIN + public_key).hexdigest(), _DOMAIN)
        for profile, public_key in zip(_PROFILES, public_keys, strict=True)
    )
    signers = {
        (binding.profile_id, binding.public_key_digest): private_key
        for binding, private_key in zip(bindings, private_keys, strict=True)
    }

    def sign(profile: str, key_digest: str, preimage: bytes) -> bytes:
        return signers[profile, key_digest].sign(preimage)

    key_a, key_b, key_recovery, key_c, key_recovery_two = (binding.public_key_digest for binding in bindings)
    chain = _current_chain(
        bootstrap_profile_coordinate=bootstrap_profile_coordinate,
        bootstrap_profile_trust_anchor_digest=bootstrap_profile_trust_anchor_digest,
        release_issued_at=_time(now - timedelta(seconds=1)),
        release_expires_at=_time(now + timedelta(hours=1)),
        signature_signer=sign,
        key_digests=(key_a, key_b, key_recovery, key_c, key_recovery_two),
    )
    material = replace(
        cast(VerifierHeldTrustMaterial, chain["material"]),
        verify_signature=Ed25519SignatureVerifier(bindings).verify,
    )
    release = DiagnosticReleaseInputs(
        registry=cast(TraceabilityRegistry, chain["registry"]),
        bootstrap_artifact=cast(bytes, chain["bootstrap"]),
        recovery_artifact=cast(bytes, chain["recovery"]),
        lifecycle_artifact=cast(bytes, chain["lifecycle"]),
        release_artifact=cast(bytes, chain["release"]),
        active_pointer_artifact=cast(bytes, chain["pointer"]),
        release_history_artifact=cast(bytes, chain["history"]),
        verifier_material=material,
        watermark_store=watermark_store,
        expected_release_roots=cast(dict[str, str], chain["roots"]),
    )
    release_digest = cast(str, chain["release_digest"])
    if not isinstance(watermark_store.provision(1, 1, release_digest), WatermarkAdvanced):
        raise ValueError("could not provision the directory checkpoint release watermark")
    return release, release_digest

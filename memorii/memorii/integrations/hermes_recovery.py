"""Trusted deployment inputs for Hermes on a recovered managed installation."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.persistence.factory import PersistentMemorySelection, PublishedMemoryPlaneStore
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    local_level2_bootstrap_authorization_from_sidecar,
    resolve_historical_local_observation_configuration,
)
from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
from memorii.core.storage_administration.managed_spool_selection import managed_spool_lease
from memorii.core.storage_administration.operator import OwnerCapability
from memorii.core.storage_administration.provider_serving_lease import provider_lifetime_lease
from memorii.core.storage_administration.read_grant_recovery import open_live_recovery_owner
from memorii.core.storage_administration.replacement_restore import HistoricalReplayConfiguration
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.integrations.hermes_local_authority import load_retained_local_level2_authority


@dataclass(frozen=True)
class HermesRecoveryDeployment:
    installation_root: Path
    custody_path: Path
    trust_path: Path
    control_recovery_key_file: Path
    capability: OwnerCapability
    historical_replay: HistoricalReplayConfiguration


_deployment: ContextVar[HermesRecoveryDeployment | None] = ContextVar("hermes_recovery_deployment", default=None)


def load_historical_hermes_replay(
    *, installation_root: Path, profile_file: Path,
) -> HistoricalReplayConfiguration:
    """Reconstruct a candidate whose writer and checkpoint must match the signed archive."""
    root = installation_root.parent.resolve() / installation_root.name
    if root.name != "memorii" or root.is_symlink():
        raise ValueError("historical Hermes replay requires the canonical profile installation root")
    sidecar, issued_at = load_retained_local_level2_authority(profile_file=profile_file, hermes_home=root.parent)
    authorization = local_level2_bootstrap_authorization_from_sidecar(sidecar, now=issued_at)
    history, target = resolve_historical_local_observation_configuration(authorization)
    return HistoricalReplayConfiguration(history, target)


@contextmanager
def configure_hermes_recovery(deployment: HermesRecoveryDeployment) -> Iterator[None]:
    """Run stock Hermes startup under configuration supplied by its trusted launcher."""
    token = _deployment.set(deployment)
    try:
        yield
    finally:
        _deployment.reset(token)


def open_hermes_recovery(
    storage_root: Path, *, validate_authority: Callable[[], None],
) -> tuple[PersistentMemorySelection, LiveRecoveryAuthority, PublishedMemoryPlaneStore] | None:
    deployment = _deployment.get()
    if deployment is None:
        return None
    if deployment.installation_root.resolve() != storage_root.resolve():
        raise ValueError("Hermes recovery configuration belongs to another installation")
    with ExitStack() as lifetime, ExitStack() as startup:
        lifetime.enter_context(provider_lifetime_lease(storage_root))
        administration = startup.enter_context(StorageAdministrationService(storage_root, use_registered_writers=True))
        lifetime.enter_context(managed_spool_lease(administration))
        owner = open_live_recovery_owner(
            administration, custody_path=deployment.custody_path, trust_path=deployment.trust_path,
            key_file=deployment.control_recovery_key_file,
        )
        recovery = LiveRecoveryAuthority.acquire(
            owner, capability=deployment.capability, historical_replay=deployment.historical_replay,
        )
        with recovery.semantic_write_lease(), administration.publication_release_context(blocking=True) as (state, publication):
            recovery.require_active_semantic_in_fence(state, publication)
            validate_authority()
        published = PublishedMemoryPlaneStore(
            administration, administration.memory_plane_store(),
            validate_authority=validate_authority, semantic_custody=recovery,
        )
        memory_plane = MemoryPlaneService(
            record_store=published, revoked_view=RefreshingRevokedIdentityView(storage_root / "control"),
        )
        administration._provider_lifetime = lifetime.pop_all()
        startup.pop_all()
    return PersistentMemorySelection(administration, memory_plane), recovery, published

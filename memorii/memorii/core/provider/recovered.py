"""Scoped reads over the independently sealed replacement generation."""

from __future__ import annotations

from pydantic import ValidationError

from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import MemoryPlaneCorruptionError
from memorii.core.persistence.factory import PublishedMemoryPlaneStore
from memorii.core.scoped_context.contracts import ScopedContextActivation, ScopedContextRequest, ScopedContextStatus
from memorii.core.scoped_context.service import (
    ScopedContextAssembler,
    ScopedSnapshotBackendError,
    ScopedSnapshotDecodeError,
)
from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
from memorii.core.storage_administration.service import StorageAdministrationError


class RecoveredScopedProvider:
    """Expose only the scoped read supported by the sealed read-only generation."""

    def __init__(self, recovery: LiveRecoveryAuthority) -> None:
        if type(recovery) is not LiveRecoveryAuthority:
            raise TypeError("recovered scope requires its installed custody authority")
        self._recovery = recovery
        self._publication_digest = recovery.recovered_publication.payload_digest()
        administration = recovery.administration
        self._plane = MemoryPlaneService(
            record_store=PublishedMemoryPlaneStore(administration, administration.memory_plane_store()),
        )
        historical = recovery.recovered_historical_replay
        verified = recovery.recovered_semantic_context
        writers = SemanticWriterAdmissionStore(
            self._plane, bounded_preplanning_ownership_manifest(),
            typed_value_registry_history=historical.registry_history, observation_activation_target=historical.activation_target,
        )
        verifier = SemanticIngestionAtomicStore(
            self._plane, writers, typed_value_registry_history=historical.registry_history,
            observation_activation_target=historical.activation_target,
        )
        verifier.bind_recovered_observation_runtime(
            prefix=verified.prefix, governance=verified.governance, recovery_id=recovery.recovered_plan_digest,
            verification_only=True,
        )
        self._assembler = ScopedContextAssembler(legacy_bootstrap_v3_projection_verifier=verifier)

    def retrieve_context(
        self, request: ScopedContextRequest, *, opaque_host_ingress: object,
    ) -> ScopedContextActivation:
        try:
            request = ScopedContextRequest.model_validate(request.model_dump(mode="python"))
        except (AttributeError, ValidationError):
            return _empty(ScopedContextStatus.INVALID_REQUEST)
        try:
            with self._recovery.recovered_provider_release(
                expected_publication_digest=self._publication_digest,
                handle=opaque_host_ingress, task_id=request.host_task_id, state_id=request.host_state_id,
            ) as release:
                revision, records = self._plane.read_snapshot()
                result = self._assembler.assemble(
                    request=request, revision=revision, records=release.revoked.filter_records(records), grant=release.grant,
                )
                if result.status not in {ScopedContextStatus.COMPLETE, ScopedContextStatus.PARTIAL_OPTIONAL}:
                    return result
                receipt = self._recovery.recovered_scoped_read_authority.authorize_release(release.grant)
                if receipt is None:
                    return _empty(ScopedContextStatus.DENIED)
                return ScopedContextActivation.model_validate(
                    result.model_dump(mode="python") | {"authority_binding_receipt": receipt},
                )
        except (OSError, StorageAdministrationError, MemoryPlaneCorruptionError, ScopedSnapshotBackendError, ScopedSnapshotDecodeError):
            return _empty(ScopedContextStatus.DENIED)


def _empty(status: ScopedContextStatus) -> ScopedContextActivation:
    return ScopedContextActivation(
        status=status,
        request_task_id=None,
        request_state_id=None,
        authority_binding_receipt=None,
        memory_snapshot_revision=None,
        mandatory_items=(),
        optional_items=(),
        omissions=(),
        structured_outcome=None,
    )

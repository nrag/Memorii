"""Bind one committed native observation to an explicit owner release."""

from memorii.core.harness_state.consumer import ManagedSpoolEntry
from memorii.core.harness_state.native_sources import resolve_native_source_binding
from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedIngressContext, OperationFenceBinding
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.runtime_contracts import OperationOrigin, RuntimeCommandReceipt
from memorii.core.provider.runtime_source_authority import RuntimeSourceAuthorityError, RuntimeSourceTaskBinding
from memorii.core.provider.runtime_source_release import (
    RuntimeSourceReleaseAuthority,
    RuntimeSourceReleaseGrant,
)
from memorii.core.storage_administration.operator import OwnerCapability, require_owner_capability
from memorii.core.storage_administration.service import StorageAdministrationService


def issue_native_source_release(
    administration: StorageAdministrationService, *, capability: OwnerCapability, entry: ManagedSpoolEntry,
) -> RuntimeSourceReleaseGrant:
    """Issue the canonical lifecycle grant from the original signed native intake."""
    require_owner_capability(administration, capability)
    with administration.verified_operation_context() as (state, finalized):
        require_owner_capability(administration, capability)
        ingress, fence, binding = native_source_release_coordinates(administration, entry, state, finalized)

    def resolve_ingress() -> AuthenticatedIngressContext | None:
        _, finalized = administration.current_publication_in_fence()
        current = resolve_native_source_binding(administration, entry.delivery.command, entry.operation_origin.coordinate, finalized)
        return current[0] if current == (ingress, fence, binding) else None

    return RuntimeSourceReleaseAuthority(administration).issue(
        capability=capability, observation_origin=entry.operation_origin, binding=binding,
        operation_fence=fence, resolve_ingress=resolve_ingress,
    )


def require_committed_native_observation(entry: ManagedSpoolEntry) -> OperationOrigin:
    """Validate the closed native observation envelope before resolving live authority."""
    if entry.state != "committed":
        raise RuntimeSourceAuthorityError("denied: expected one committed native observation entry")
    return _observation_origin(entry)


def _observation_origin(entry: ManagedSpoolEntry) -> OperationOrigin:
    delivery = entry.delivery
    request = delivery.command
    proof = entry.operation_origin
    origin = proof.coordinate
    if (
        request.kind != "record_observation"
        or request.operation_id != origin.operation_id
        or request.managed_intent_digest() != origin.request_digest
        or delivery.transport_message_id != request.operation_id
        or delivery.producer_binding != origin.client_namespace
    ):
        raise RuntimeSourceAuthorityError("denied: expected one committed native observation entry")
    return proof


def native_source_release_coordinates(
    administration: StorageAdministrationService, entry: ManagedSpoolEntry,
    state: InstallationControlState, finalized: RuntimePublicationState,
) -> tuple[AuthenticatedIngressContext, OperationFenceBinding, RuntimeSourceTaskBinding]:
    """Resolve exact original intake under the caller's verified publication fence."""
    proof = require_committed_native_observation(entry)
    return _resolve_observation(administration, entry, proof, state, finalized)


def native_receipt_coordinates(
    administration: StorageAdministrationService, entry: ManagedSpoolEntry, receipt: RuntimeCommandReceipt,
    state: InstallationControlState, finalized: RuntimePublicationState,
) -> tuple[AuthenticatedIngressContext, OperationFenceBinding, RuntimeSourceTaskBinding]:
    """The committed observation may precede acknowledgement in the intake spool."""
    proof = _observation_origin(entry)
    if (
        receipt.status != "committed" or receipt.source_admission is None
        or receipt.operation_origin != proof.coordinate or receipt.origin_proof_digest != proof.proof_digest()
        or entry.delivery.command.task_id != receipt.source_admission.task_id
        or entry.delivery.command.source_digest != receipt.source_admission.provider_source_digest
    ):
        raise RuntimeSourceAuthorityError("unavailable: inconsistent native observation")
    return _resolve_observation(administration, entry, proof, state, finalized)


def _resolve_observation(
    administration: StorageAdministrationService, entry: ManagedSpoolEntry, proof: OperationOrigin,
    state: InstallationControlState, finalized: RuntimePublicationState,
) -> tuple[AuthenticatedIngressContext, OperationFenceBinding, RuntimeSourceTaskBinding]:
    origin = proof.coordinate

    if (
        state.mode != "active"
        or origin.installation_id != finalized.installation_id
        or origin.repository_id != finalized.repository_id
        or origin.generation_id != finalized.data_generation_id
        or not administration.verify_operation_origin(proof)
    ):
        raise RuntimeSourceAuthorityError("denied: native observation proof is unavailable")
    return resolve_native_source_binding(administration, entry.delivery.command, origin, finalized)

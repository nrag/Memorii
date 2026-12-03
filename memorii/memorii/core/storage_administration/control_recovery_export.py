"""Collect typed control recovery evidence from storage and deny owners."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import TypeAdapter

from memorii.core.harness_state.grant_registry import GrantDenialSnapshot
from memorii.core.harness_state.write_authority import COMMAND_GRANT_OWNER_ID, CommandGrantDenialSnapshot
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.persistence.key_owner import INSTALLATION_CONTROL_RECOVERY_SIGNATURE_PURPOSE
from memorii.core.provider.runtime_source_release import RuntimeSourceReleaseDenialSnapshot
from memorii.core.storage_administration.active_authority import ACTIVE_AUTHORITY_MEMBER, ActiveAuthorityCommitments
from memorii.core.storage_administration.catalog_policy_recovery import (
    CATALOG_POLICY_MEMBER,
    CatalogPolicyRecoverySnapshot,
)
from memorii.core.storage_administration.historical_semantic_receipt import HistoricalSemanticReceiptIssuer
from memorii.core.storage_administration.provider_authority_recovery import ProviderAuthorityInventory
from memorii.core.storage_administration.recovery_authority import (
    InstallationControlRecoveryBundle,
    RecoveryAuthorityError,
    RecoveryBundleMember,
    decode_recovery_json,
)
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.core.storage_administration.suppression_journal import SuppressionRecord
from memorii.core.storage_administration.writer_recovery_witness import (
    SEMANTIC_WRITER_MEMBER,
    SemanticWriterRecoveryWitness,
)
from memorii.stores.sqlite.control import ControlDatabase
from memorii.stores.sqlite.private_storage import (
    open_private_file,
    read_private_file,
    require_private_directory,
    write_private_file,
)

_SUPPRESSION_RECORD = TypeAdapter(SuppressionRecord)
MAX_RECOVERY_METADATA_BYTES = 16 * 1024 * 1024
COMMAND_GRANT_DENIAL_MEMBER = (COMMAND_GRANT_OWNER_ID, "deny_state")
SOURCE_RELEASE_DENIAL_MEMBER = ("runtime-source-release", "deny_state")
PROVIDER_AUTHORITY_MEMBER = ("provider-authority", "deny_state")
HISTORICAL_RECEIPT_ISSUER_MEMBER = ("semantic-receipt-issuer", "authority_commitment")
_MAX_RECEIPT_ISSUER_BYTES = 8192


def require_historical_receipt_issuer_scope(
    issuer: HistoricalSemanticReceiptIssuer, *,
    installation_id: str, repository_id: str, custody_id: str, signer_fingerprint: str,
) -> None:
    if (issuer.installation_id, issuer.repository_id, issuer.custody_id) != (
        installation_id, repository_id, custody_id,
    ):
        raise RecoveryAuthorityError("denied: historical receipt issuer belongs to another custody scope")
    if hashlib.sha256(issuer.public_key).hexdigest() == signer_fingerprint:
        raise RecoveryAuthorityError("denied: historical receipt issuer must be separate from the custody signer")


def read_historical_receipt_issuer(
    manifest: InstallationControlRecoveryBundle, verified_directory: Path,
) -> HistoricalSemanticReceiptIssuer | None:
    """Read an enrollment from an already authenticated bundle extraction."""
    for position, member in enumerate(manifest.members):
        if (member.owner_id, member.kind) == HISTORICAL_RECEIPT_ISSUER_MEMBER:
            if member.schema_version != 1 or member.size_bytes > _MAX_RECEIPT_ISSUER_BYTES:
                raise RecoveryAuthorityError("unsupported_configuration: historical receipt issuer codec is unsupported")
            payload = read_private_file(
                verified_directory / f"member-{position:03d}.snapshot", limit=member.size_bytes + 1,
            )
            if len(payload) != member.size_bytes or hashlib.sha256(payload).hexdigest() != member.digest:
                raise RecoveryAuthorityError("integrity_error: historical receipt issuer member differs from custody")
            issuer = HistoricalSemanticReceiptIssuer.model_validate(decode_recovery_json(payload))
            if issuer.digest() != member.source_coordinate:
                raise RecoveryAuthorityError("integrity_error: historical receipt issuer coordinate differs")
            require_historical_receipt_issuer_scope(
                issuer, installation_id=manifest.installation_id, repository_id=manifest.repository_id,
                custody_id=manifest.custody_id, signer_fingerprint=manifest.signer_fingerprint,
            )
            return issuer
    return None


def read_recovery_suppressions(directory: Path) -> tuple[SuppressionRecord, ...]:
    """Read pinned v2 suppression records from one current owner directory."""
    if not directory.exists() and not directory.is_symlink():
        return ()
    require_private_directory(directory)
    records = []
    for path in sorted(directory.glob("forget-*.json")):
        content = read_private_file(path, limit=MAX_RECOVERY_METADATA_BYTES + 1)
        if len(content) > MAX_RECOVERY_METADATA_BYTES:
            raise ValueError("recovery suppression record exceeds the supported size")
        records.append(_SUPPRESSION_RECORD.validate_python(decode_recovery_json(content)))
    by_id = {record.suppression_id: record for record in records}
    if len(by_id) != len(records):
        raise ValueError("recovery suppression identifiers are not unique")
    return tuple(record.model_copy(update={"authority_capability_digest": None})
                 for record in sorted(records, key=lambda record: record.suppression_id))


def recovery_suppression_digests(
    suppressions: tuple[tuple[SuppressionRecord, ...], tuple[SuppressionRecord, ...]],
) -> tuple[str, str]:
    return (
        hashlib.sha256(_metadata_bytes([record.model_dump(mode="json") for record in suppressions[0]])).hexdigest(),
        hashlib.sha256(_metadata_bytes([record.model_dump(mode="json") for record in suppressions[1]])).hexdigest(),
    )


def _metadata_bytes(value: object) -> bytes:
    content = json.dumps(value, sort_keys=True).encode("utf-8")
    if len(content) > MAX_RECOVERY_METADATA_BYTES:
        raise ValueError("recovery metadata exceeds the supported size")
    return content


def export_control_recovery(
    service: StorageAdministrationService, *, snapshot: Path, state: InstallationControlState,
    publication: RuntimePublicationState, custody_id: str, output: Path,
    suppressions: tuple[tuple[SuppressionRecord, ...], tuple[SuppressionRecord, ...]],
    grant_denials: GrantDenialSnapshot | None,
    command_denials: CommandGrantDenialSnapshot | None,
    source_release_denials: RuntimeSourceReleaseDenialSnapshot | None,
    provider_authority: ProviderAuthorityInventory | None,
    active_authority: ActiveAuthorityCommitments | None = None,
    catalog_policy: CatalogPolicyRecoverySnapshot | None = None,
    writer_witness: SemanticWriterRecoveryWitness | None = None,
    receipt_issuer: HistoricalSemanticReceiptIssuer | None = None,
) -> tuple[InstallationControlRecoveryBundle, tuple[Path, ...]]:
    """Build the signed manifest after the verified live views are pinned."""
    with ControlDatabase(snapshot, journal_verifier=service._verify_journal_signature) as control:
        control.validate_journal()
        if control.read_control_state() != state or control.read_publication_state(publication.repository_id) != publication:
            raise ValueError("recovery control copy does not match pinned authority")
        if service._trust_registry_digest(control=control) != publication.trust_registry_digest:
            raise ValueError("recovery control copy trust differs from its signed publication")
        journal = control.read_journal()
        binding = control.read_managed_spool_binding()
        payloads = {
            ("storage-owner", "control_journal"): [entry.model_dump(mode="json") for entry in journal],
            ("storage-owner", "finalized_publications"): [publication.model_dump(mode="json")],
            ("storage-owner", "public_trust"): [entry.model_dump(mode="json") for entry in control.list_trust_entries()],
            ("storage-owner", "participant_inventory"): {
                "managed_spool": None if binding is None else binding.model_dump(mode="json"),
            },
            ("active", "suppression"): [record.model_dump(mode="json") for record in suppressions[0]],
            ("archived", "suppression"): [record.model_dump(mode="json") for record in suppressions[1]],
        }
    if grant_denials is not None:
        payloads["read-grants", "deny_state"] = grant_denials.model_dump(mode="json")
    if command_denials is not None:
        payloads[COMMAND_GRANT_DENIAL_MEMBER] = command_denials.model_dump(mode="json")
    if source_release_denials is not None:
        payloads[SOURCE_RELEASE_DENIAL_MEMBER] = source_release_denials.model_dump(mode="json")
    if provider_authority is not None:
        payloads[PROVIDER_AUTHORITY_MEMBER] = provider_authority.model_dump(mode="json")
    if catalog_policy is not None:
        catalog_policy.require_partition(publication.repository_id)
        catalog_policy.require_inventory(provider_authority)
    if writer_witness is not None:
        writer_witness.require_inventory(publication.repository_id, provider_authority)
    if active_authority is not None:
        if active_authority.generation_id != publication.data_generation_id:
            raise ValueError("active authority commitment belongs to another generation")
        payloads[ACTIVE_AUTHORITY_MEMBER] = active_authority.model_dump(mode="json")
    if receipt_issuer is not None:
        receipt_issuer = HistoricalSemanticReceiptIssuer.model_validate(receipt_issuer)
        require_historical_receipt_issuer_scope(
            receipt_issuer, installation_id=publication.installation_id, repository_id=publication.repository_id,
            custody_id=custody_id, signer_fingerprint=service._signing.public_key_fingerprint(service._signer_key_id),
        )
        payloads[HISTORICAL_RECEIPT_ISSUER_MEMBER] = receipt_issuer.model_dump(mode="json")
    sources = {("storage-owner", "control_snapshot"): snapshot}
    for (owner, kind), payload in payloads.items():
        path = output / f"{owner}-{kind}.json"
        write_private_file(path, _metadata_bytes(payload), exclusive=True)
        sources[owner, kind] = path
    if catalog_policy is not None:
        owner, kind = CATALOG_POLICY_MEMBER
        path = output / f"{owner}-{kind}.json"
        # Provider coordinates already commit to the journal record's exact nested field order.
        write_private_file(path, catalog_policy.model_dump_json().encode(), exclusive=True)
        sources[CATALOG_POLICY_MEMBER] = path
    if writer_witness is not None:
        owner, kind = SEMANTIC_WRITER_MEMBER
        path = output / f"{owner}-{kind}.json"
        write_private_file(path, writer_witness.model_dump_json().encode(), exclusive=True)
        sources[SEMANTIC_WRITER_MEMBER] = path
    journal_tip = journal[-1].entry_digest
    members, paths = [], []
    for (owner, kind), path in sorted(sources.items()):
        digest = hashlib.sha256()
        with open_private_file(path) as source:
            while chunk := source.read(1 << 20):
                digest.update(chunk)
        coordinate = journal_tip
        if owner == "read-grants" and grant_denials is not None:
            coordinate = grant_denials.digest()
        if (owner, kind) == COMMAND_GRANT_DENIAL_MEMBER and command_denials is not None:
            coordinate = command_denials.digest()
        if (owner, kind) == SOURCE_RELEASE_DENIAL_MEMBER and source_release_denials is not None:
            coordinate = source_release_denials.digest()
        if (owner, kind) == PROVIDER_AUTHORITY_MEMBER and provider_authority is not None:
            coordinate = provider_authority.digest()
        if (owner, kind) == CATALOG_POLICY_MEMBER and catalog_policy is not None:
            coordinate = catalog_policy.digest()
        if (owner, kind) == ACTIVE_AUTHORITY_MEMBER and active_authority is not None:
            coordinate = active_authority.digest()
        if (owner, kind) == SEMANTIC_WRITER_MEMBER and writer_witness is not None:
            coordinate = writer_witness.digest()
        if (owner, kind) == HISTORICAL_RECEIPT_ISSUER_MEMBER and receipt_issuer is not None:
            coordinate = receipt_issuer.digest()
        members.append(RecoveryBundleMember.model_validate({
            "owner_id": owner, "kind": kind, "schema_version": 1, "size_bytes": path.stat().st_size, "digest": digest.hexdigest(),
            "source_coordinate": coordinate,
        }))
        paths.append(path)
    signer_key_id = service._signer_key_id
    manifest = InstallationControlRecoveryBundle(
        installation_id=publication.installation_id, repository_id=publication.repository_id,
        custody_id=custody_id, generation_id=publication.data_generation_id,
        control_revision=state.control_revision, journal_ordinal=len(journal), journal_tip=journal_tip,
        eligibility_epoch=state.eligibility_epoch, publication_digest=publication.payload_digest(),
        trust_registry_digest=publication.trust_registry_digest,
        signer_fingerprint=service._signing.public_key_fingerprint(signer_key_id), signer_key_id=signer_key_id,
        members=tuple(members), signature="0" * 128,
    )
    return manifest.model_copy(update={"signature": service._signing.sign(
        signer_key_id, INSTALLATION_CONTROL_RECOVERY_SIGNATURE_PURPOSE, manifest.unsigned_digest(),
    )}), tuple(paths)

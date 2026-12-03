"""Pin the exact publication and SQLite view for a bounded catalog release."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from time import monotonic
from typing import TYPE_CHECKING

from memorii.core.memory_plane.file_lock import locked_file
from memorii.core.persistence.contracts import InstallationControlState, RuntimePublicationState
from memorii.core.storage_administration.service import InstallationIntegrityError
from memorii.stores.sqlite.catalog_publication_proof import (
    CatalogPublicationProof,
    has_catalog_publication_proof,
    read_catalog_publication_proof,
)
from memorii.stores.sqlite.catalog_selection import has_catalog_selection_lookup
from memorii.stores.sqlite.partition import PartitionDataRepository
from memorii.stores.sqlite.private_storage import require_private_directory, require_private_sqlite
from memorii.stores.sqlite.raw_memory_payloads import validate_raw_schema

if TYPE_CHECKING:
    from memorii.core.storage_administration.service import StorageAdministrationService

CATALOG_RELEASE_SECONDS = 2.0


@contextmanager
def catalog_publication_view_in_fence(
    administration: StorageAdministrationService,
    partition: PartitionDataRepository,
    state: InstallationControlState,
    publication: RuntimePublicationState,
    *,
    deadline: float,
) -> Iterator[CatalogPublicationProof | None]:
    """Yield a proof for the current v8 view, or identify a legacy format."""
    path = administration.partition_path()
    if path != partition.database_path:
        raise InstallationIntegrityError("catalog partition selection changed; reopen the installation")
    if (
        state.installation_id != publication.installation_id
        or state.eligibility_epoch != publication.eligibility_epoch
        or administration._trust_registry_digest() != publication.trust_registry_digest
    ):
        reason = "catalog control authority does not match the signed publication"
        administration._quarantine_state(reason, before_digest=publication.payload_digest())
        raise InstallationIntegrityError(reason)
    lock_path = path.with_name(path.name + ".lock")
    with locked_file(lock_path, exclusive=False, private=True, blocking=False):
        require_private_directory(path.parent)
        require_private_sqlite(path)
        identity = administration._partition_file_identity(path)
        with closing(sqlite3.connect(
            path.absolute().as_uri() + "?mode=ro", isolation_level=None, timeout=0, uri=True,
        )) as connection:
            connection.row_factory = sqlite3.Row
            connection.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
            cookie = partition.verification_cookie(connection)
            connection.execute("BEGIN DEFERRED")
            snapshot = None
            if partition.uses_raw_memory_payloads(connection):
                validate_raw_schema(connection)
                if not has_catalog_selection_lookup(connection) or not has_catalog_publication_proof(connection):
                    raise InstallationIntegrityError("current catalog publication proof is unavailable")
                row = partition.read_publication_row(connection, bounded=True)
                if (
                    row is None or row["tuple_digest"] != publication.payload_digest()
                    or not administration._matches_signed_publication(row, publication)
                    or partition.read_revision_state(connection) != (
                        publication.vector.memory_write_revision, publication.vector.memory_data_revision,
                    )
                ):
                    reason = "catalog data does not match the signed publication"
                    administration._quarantine_state(reason, before_digest=publication.payload_digest())
                    raise InstallationIntegrityError(reason)
                snapshot = read_catalog_publication_proof(
                    connection,
                    publication=publication,
                    expected_catalogs=partition.materialization_catalog_names(connection),
                    verify_signature=lambda purpose, digest, signature: administration._signing.verify(
                        administration._signer_key_id, purpose, digest, signature,
                    ),
                )
            if monotonic() >= deadline:
                raise TimeoutError("catalog release exceeded its deadline")
            yield snapshot
            # data_version can only observe an external SQLite commit after
            # our read snapshot ends. The cooperative partition lock stays held.
            connection.execute("COMMIT")
            require_private_sqlite(path)
            if (
                partition.verification_cookie(connection) != cookie
                or administration._partition_file_identity(path) != identity
                or administration.partition_path() != path
                or administration.current_publication_in_fence() != (state, publication)
            ):
                reason = "catalog publication changed during metadata release"
                administration._quarantine_state(reason, before_digest=publication.payload_digest())
                raise InstallationIntegrityError(reason)
            if monotonic() >= deadline:
                raise TimeoutError("catalog release exceeded its deadline")

"""Serialize managed provider lifetimes with initial custody registration."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from memorii.core.memory_plane.file_lock import locked_file
from memorii.core.storage_administration.service import InstallationPermissionsError, StorageAdministrationError
from memorii.stores.sqlite.private_storage import PrivateStorageError, require_private_directory


@contextmanager
def provider_lifetime_lease(root: Path, *, exclusive: bool = False) -> Iterator[None]:
    """Take the owner-only provider lease before acquiring publication or custody locks."""
    control = root / "control"
    with ExitStack() as lease:
        try:
            require_private_directory(root)
            require_private_directory(control)
            lease.enter_context(locked_file(
                control / "provider-serving.lock", exclusive=exclusive, private=True, blocking=False,
            ))
        except PrivateStorageError as exc:
            raise InstallationPermissionsError(
                "unsafe installation permissions; run memorii-operator repair-permissions"
            ) from exc
        except BlockingIOError as exc:
            if exclusive:
                raise StorageAdministrationError("conflict: stop managed providers before registering recovery custody") from exc
            raise StorageAdministrationError("conflict: provider startup overlaps recovery custody registration") from exc
        yield

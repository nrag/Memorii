"""Historical replay inputs shared by installed recovery commands."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from memorii.stores.sqlite.private_storage import read_private_file

if TYPE_CHECKING:
    from argparse import ArgumentParser

    from memorii.core.storage_administration.historical_semantic_receipt import HistoricalSemanticArchiveBinding
    from memorii.core.storage_administration.replacement_restore import HistoricalReplayConfiguration
    from memorii.core.storage_administration.service import StorageAdministrationService


def add_historical_replay_options(parser: ArgumentParser, *, allow_hermes: bool = False) -> None:
    source = parser.add_mutually_exclusive_group() if allow_hermes else parser
    source.add_argument(
        "--historical-native-deployment-file", type=Path,
        help="Private copy of the original installation's signed native deployment envelope",
    )
    if allow_hermes:
        source.add_argument(
            "--historical-hermes-profile-file", type=Path,
            help="Private copy of the original Hermes profile authorization for historical replay",
        )


def load_native_historical_replay(
    path: Path, *, public_key: bytes, archive: HistoricalSemanticArchiveBinding,
) -> HistoricalReplayConfiguration:
    from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
    from memorii.core.storage_administration.replacement_restore import HistoricalReplayConfiguration

    limit = 16 << 10
    raw = read_private_file(path, limit=limit + 1)
    if not 0 < len(raw) <= limit:
        raise RecoveryAuthorityError("invalid_request: recovery input is empty or over its byte limit")
    return HistoricalReplayConfiguration.from_signed_native_deployment(raw, public_key=public_key, archive=archive)


def load_selected_historical_replay(
    administration: StorageAdministrationService, *, custody_root: Path, public_key: bytes,
    native_deployment_file: Path | None, hermes_profile_file: Path | None = None,
) -> HistoricalReplayConfiguration | None:
    from memorii.core.storage_administration.recovery_authority import (
        RecoveryAuthorityError,
        require_separate_recovery_media,
    )
    from memorii.core.storage_administration.replacement_restore import load_replacement_activation_for_authority

    path = native_deployment_file or hermes_profile_file
    if path is None:
        return None
    require_separate_recovery_media(administration.installation_root, custody_root, path)
    with administration.verified_operation_context() as (_, publication):
        marker = load_replacement_activation_for_authority(
            administration, installation_id=publication.installation_id, repository_id=publication.repository_id,
        )
        if marker is None or marker.semantic_proof is None or marker.historical_receipt is None:
            raise RecoveryAuthorityError("denied: no selected semantic replacement can authenticate historical replay")
        archive = marker.historical_receipt.archive
    try:
        if hermes_profile_file is not None:
            from memorii.integrations.hermes_recovery import load_historical_hermes_replay

            return load_historical_hermes_replay(installation_root=administration.installation_root, profile_file=path)
        return load_native_historical_replay(path, public_key=public_key, archive=archive)
    except ValueError as exc:
        raise RecoveryAuthorityError("denied: historical replay input could not be authenticated") from exc

"""Stage explicitly configured open-graph assets and select them for Hermes."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphProfileSelectionV2,
    OpenGraphStanzaPack,
    StanzaOnlyProfileSelectionV1,
)


class OpenGraphSetupConfig(BaseModel):
    """The asset-preparation tool's closed V2 detector and language-pack config."""

    language_model: OpenGraphAsset
    language_runtime_version: str = Field(min_length=1, max_length=64)
    minimum_probability_ppm: int = Field(ge=0, le=1_000_000)
    minimum_margin_ppm: int = Field(ge=0, le=1_000_000)
    language_pairs: tuple[OpenGraphLanguagePair, ...] = Field(min_length=1, max_length=128)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _unique_languages(self) -> OpenGraphSetupConfig:
        languages = tuple(pair.language for pair in self.language_pairs)
        if languages != tuple(sorted(set(languages))):
            raise ValueError("language packs must be unique and sorted")
        return self


class StanzaOnlySetupConfig(BaseModel):
    """Closed detector and Stanza inventory for unverified source candidates."""

    language_model: OpenGraphAsset
    language_runtime_version: str = Field(min_length=1, max_length=64)
    minimum_probability_ppm: int = Field(ge=0, le=1_000_000)
    minimum_margin_ppm: int = Field(ge=0, le=1_000_000)
    stanza_packs: tuple[OpenGraphStanzaPack, ...] = Field(min_length=1, max_length=128)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _unique_languages(self) -> StanzaOnlySetupConfig:
        languages = tuple(pack.language for pack in self.stanza_packs)
        if languages != tuple(sorted(set(languages))):
            raise ValueError("Stanza packs must be unique and sorted")
        return self


def _unique_json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("open graph configuration has duplicate keys")
        result[key] = value
    return result


def _reject_numeric_constant(_value: str):
    raise ValueError("invalid numeric constant")


def _digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def _checked_file(root: Path, relative: str) -> Path:
    path = root / relative
    current = root
    for component in Path(relative).parts:
        current /= component
        if current.is_symlink():
            raise ValueError("open graph assets cannot contain symbolic links")
    resolved = path.resolve(strict=True)
    if root not in resolved.parents or not resolved.is_file():
        raise ValueError("open graph asset is not a regular file within its root")
    return path


def _destination_parent(root: Path, relative: str) -> Path:
    current = root
    for component in Path(relative).parts[:-1]:
        current /= component
        if current.is_symlink():
            raise ValueError("open graph asset destination contains a symbolic link")
        current.mkdir(mode=0o700, exist_ok=True)
        if not current.is_dir():
            raise ValueError("open graph asset destination is not a directory")
    return current


def _stage_selected_assets(*, home: Path, root: Path, members: tuple[OpenGraphAsset, ...], directory: str) -> None:
    inventory = {}
    for asset in members:
        previous = inventory.setdefault(asset.relative_path, asset.sha256)
        if previous != asset.sha256:
            raise ValueError("conflicting open graph asset inventories")
    sources = {}
    for relative, expected in sorted(inventory.items()):
        source = _checked_file(root, relative)
        if _digest(source) != expected:
            raise ValueError("open graph source asset hash mismatch")
        sources[relative] = source
    authority_root = home / "memorii"
    if authority_root.is_symlink() or not authority_root.is_dir():
        raise ValueError("local authorization root is unavailable")
    destination = authority_root / directory
    if destination.is_symlink():
        raise ValueError("open graph destination cannot be a symbolic link")
    destination.mkdir(mode=0o700, exist_ok=True)
    for relative, source in sources.items():
        target = destination / relative
        parent = _destination_parent(destination, relative)
        if target.is_symlink():
            raise ValueError("open graph destination asset cannot be a symbolic link")
        if target.exists():
            if not target.is_file() or _digest(target) != inventory[relative]:
                raise ValueError("existing open graph destination asset differs")
            continue
        with tempfile.NamedTemporaryFile(prefix=".asset-", dir=parent) as temporary:
            with source.open("rb") as source_file:
                shutil.copyfileobj(source_file, temporary, length=1024 * 1024)
            temporary.flush()
            if _digest(Path(temporary.name)) != inventory[relative]:
                raise ValueError("open graph asset changed during staging")
            try:
                os.link(temporary.name, target)
            except FileExistsError:
                if target.is_symlink() or not target.is_file() or _digest(target) != inventory[relative]:
                    raise ValueError("concurrent open graph destination differs") from None


def select_configured_open_graph_profile(*, hermes_home: Path, config_path: Path, assets: Path,
                                         model: str, model_release_sha256: str) -> OpenGraphProfileSelectionV2:
    """Reject new selections of the retired dual-analyzer setup."""
    raise ValueError('spaCy-backed open graph selection has been retired')


def select_configured_stanza_only_profile(*, hermes_home: Path, config_path: Path, assets: Path,
                                          model: str, model_release_sha256: str) -> StanzaOnlyProfileSelectionV1:
    """Stage verified detector and Stanza assets under existing owner consent."""
    from memorii.integrations.hermes_local_authority import (
        load_local_level2_authority,
        select_local_stanza_only_profile,
    )

    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}", model):
        raise ValueError("provider model identifier is invalid")
    if not re.fullmatch(r"[0-9a-f]{64}", model_release_sha256) or model_release_sha256 == "0" * 64:
        raise ValueError("an explicit provider model identity digest is required")
    if config_path.is_symlink() or not config_path.is_file() or config_path.stat().st_size > 1024 * 1024:
        raise ValueError("Stanza-only configuration is unavailable or too large")
    try:
        parsed = json.loads(config_path.read_text(encoding="utf-8"), object_pairs_hook=_unique_json_pairs,
                            parse_constant=_reject_numeric_constant)
        config = StanzaOnlySetupConfig.model_validate(parsed)
    except (UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise ValueError("Stanza-only configuration is invalid") from exc
    if assets.is_symlink():
        raise ValueError("Stanza-only asset root cannot be a symbolic link")
    root = assets.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Stanza-only asset root is not a directory")
    home = hermes_home.expanduser().resolve(strict=False)
    load_local_level2_authority(hermes_home=home)
    members = (config.language_model, *(asset for pack in config.stanza_packs for asset in pack.assets))
    _stage_selected_assets(home=home, root=root, members=members, directory="stanza-only-assets")
    return select_local_stanza_only_profile(hermes_home=home, model=model,
        model_release_sha256=model_release_sha256, language_model=config.language_model,
        language_runtime_version=config.language_runtime_version, minimum_probability_ppm=config.minimum_probability_ppm,
        minimum_margin_ppm=config.minimum_margin_ppm, stanza_packs=config.stanza_packs)
